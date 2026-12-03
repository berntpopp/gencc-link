"""Regression tests for TTLCache deepcopy, EXISTS find_assertions, meta cache, and SQLite pool."""

from __future__ import annotations

import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from gencc_link.data.repository import GenCCRepository
from gencc_link.exceptions import DataUnavailableError
from gencc_link.services.cache import TTLCache


def _payload(result: Any) -> dict[str, Any]:
    sc = getattr(result, "structured_content", None)
    if isinstance(sc, dict):
        return sc
    return json.loads(result.content[0].text)


def test_ttl_cache_isolates_caller_mutations() -> None:
    cache = TTLCache(maxsize=16, ttl=60)
    original = {"genes": [{"gene_curie": "HGNC:1100"}], "nested": {"k": [1, 2]}}
    cache.put("k1", original)
    # Mutating the original dict after put must not corrupt the cache.
    original.pop("genes")
    original["nested"]["k"].append(3)

    first = cache.get("k1")
    assert first == {"genes": [{"gene_curie": "HGNC:1100"}], "nested": {"k": [1, 2]}}
    assert first is not None
    # Mutating the returned copy must not corrupt subsequent reads.
    first.pop("genes")
    second = cache.get("k1")
    assert second == {"genes": [{"gene_curie": "HGNC:1100"}], "nested": {"k": [1, 2]}}


async def test_search_genes_cache_hit_preserves_next_commands(mcp_client: Any) -> None:
    """B2 regression: Call 1 vs Call 2 of search_genes must return identical next_commands."""
    first = _payload(await mcp_client.call_tool("search_genes", {"query": "BRCA"}))
    second = _payload(await mcp_client.call_tool("search_genes", {"query": "BRCA"}))

    assert first["success"] is True
    assert second["success"] is True
    assert first["results"] == second["results"]
    assert first["_meta"]["next_commands"]
    assert first["_meta"]["next_commands"] == second["_meta"]["next_commands"]


def test_find_assertions_handles_over_sqlite_bind_limit(tmp_path: Path) -> None:
    """EXISTS subquery uses constant bind vars even when >16,384 pairs match."""
    db_path = tmp_path / "large.sqlite"
    schema = (Path(__file__).resolve().parents[1] / "gencc_link" / "data" / "schema.sql").read_text(
        encoding="utf-8"
    )
    n_pairs = 20_000
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(schema)
        conn.executemany(
            "INSERT INTO gene_disease (gene_curie, gene_symbol, disease_curie, disease_title, "
            "n_submissions, n_submitters, consensus_classification, consensus_rank, "
            "min_classification, min_rank, has_conflict) VALUES (?, ?, ?, ?, 1, 1, 'Definitive', 6, "
            "'Definitive', 6, 0)",
            [(f"HGNC:{i}", f"G{i:05d}", f"MONDO:{i:07d}", f"Disease {i}") for i in range(n_pairs)],
        )
        conn.executemany(
            "INSERT INTO submissions (sgc_id, gene_curie, gene_symbol, disease_curie, "
            "disease_title, classification_title, submitter_curie, submitter_title, "
            "moi_title, classification_rank) VALUES (?, ?, ?, ?, ?, 'Definitive', 'GENCC:1', "
            "'ClinGen', 'Autosomal dominant', 6)",
            [
                (f"SGC-{i}", f"HGNC:{i}", f"G{i:05d}", f"MONDO:{i:07d}", f"Disease {i}")
                for i in range(n_pairs)
            ],
        )
        conn.execute(
            "INSERT INTO meta (id, schema_version, source_format, source_url, row_count, "
            "gene_count, disease_count, submitter_count, build_utc) "
            "VALUES (1, '1', 'new', 'https://example.test', ?, ?, ?, 1, '2026-06-01T00:00:00Z')",
            (n_pairs, n_pairs, n_pairs),
        )
        conn.commit()
    finally:
        conn.close()

    repo = GenCCRepository(db_path)
    try:
        page, total, matched = repo.find_assertions(
            classification=["Definitive"], limit=10, offset=0
        )
        assert total == n_pairs
        assert len(page) == 10
        assert len(matched) == 10
        for item in page:
            assert (item.gene_curie, item.disease_curie) in matched
    finally:
        repo.close()


def test_get_meta_cached_per_repository(built_db_path: Path) -> None:
    repo = GenCCRepository(built_db_path)
    try:
        meta1 = repo.get_meta()
        # Closing proves the second call returns the cached BuildMeta without hitting SQLite.
        repo.close()
        meta2 = repo.get_meta()
        assert meta1 is meta2
    finally:
        repo.close()


def test_pool_pragmas_concurrent_reads_and_inflight_close(built_db_path: Path) -> None:
    repo = GenCCRepository(built_db_path)
    try:
        with repo._connection() as conn:
            assert conn.execute("PRAGMA query_only").fetchone()[0] == 1
            assert conn.execute("PRAGMA temp_store").fetchone()[0] == 2
            assert conn.execute("PRAGMA cache_size").fetchone()[0] == -2000

        def worker(_idx: int) -> int:
            genes, total = repo.search_genes("BRCA", limit=5, offset=0)
            assert total >= 1 and genes
            return total

        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(worker, range(48)))
        assert len(results) == 48
        assert repo._pool._created <= 4

        entered = threading.Event()
        release = threading.Event()
        held: list[sqlite3.Connection] = []

        def holder() -> None:
            with repo._connection() as conn:
                held.append(conn)
                entered.set()
                release.wait(timeout=5.0)

        t = threading.Thread(target=holder)
        t.start()
        assert entered.wait(timeout=5.0)
        repo.close()
        release.set()
        t.join(timeout=5.0)
        assert not t.is_alive()

        with pytest.raises(sqlite3.ProgrammingError):
            held[0].execute("SELECT 1")
        with pytest.raises(DataUnavailableError):
            repo.search_genes("BRCA", limit=5, offset=0)
    finally:
        repo.close()


def test_npm_compose_declares_allowed_origins() -> None:
    text = Path("docker/docker-compose.npm.yml").read_text(encoding="utf-8")
    assert 'GENCC_LINK_ALLOWED_ORIGINS=["https://gencc-link.genefoundry.org"]' in text


def test_pool_open_connection_closes_conn_on_pragma_error(
    built_db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gencc_link.data import pool as pool_mod

    closed = False

    class _FailingConn:
        row_factory: object = None

        def execute(self, _sql: str) -> None:
            raise sqlite3.OperationalError("boom")

        def close(self) -> None:
            nonlocal closed
            closed = True

    monkeypatch.setattr(pool_mod.sqlite3, "connect", lambda *_a, **_kw: _FailingConn())
    with pytest.raises(DataUnavailableError):
        pool_mod.ReadOnlySqlitePool(built_db_path)
    assert closed is True
