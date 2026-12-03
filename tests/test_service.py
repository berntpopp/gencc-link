"""Tests for the GenCCService orchestration layer (via the sample database)."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from gencc_link.data.repository import GenCCRepository
from gencc_link.exceptions import AmbiguousQueryError, InvalidInputError, NotFoundError
from gencc_link.models import BuildMeta, DiseaseSummary, GeneSummary
from gencc_link.services.gencc_service import GenCCService


class _BothMatchRepo:
    """Minimal repo stub: the token 'AMBIG' resolves to BOTH a gene and a disease."""

    def resolve_gene(self, identifier: str) -> GeneSummary | None:
        if identifier.upper() == "AMBIG":
            return GeneSummary(
                gene_curie="HGNC:9",
                gene_symbol="AMBIG",
                n_submissions=1,
                n_diseases=1,
                n_submitters=1,
            )
        return None

    def resolve_disease(self, identifier: str) -> DiseaseSummary | None:
        if identifier.upper() == "AMBIG":
            return DiseaseSummary(
                disease_curie="MONDO:9",
                disease_title="AMBIG",
                n_submissions=1,
                n_genes=1,
                n_submitters=1,
            )
        return None


def test_resolve_identifier_auto_ambiguous_raises() -> None:
    svc = GenCCService(_BothMatchRepo(), cache_size=0, cache_ttl=0)  # type: ignore[arg-type]
    with pytest.raises(AmbiguousQueryError) as exc:
        svc.resolve_identifier("AMBIG", kind="auto")
    assert "HGNC:9" in str(exc.value)
    assert "MONDO:9" in str(exc.value)


def test_resolve_identifier_kind_gene_not_ambiguous() -> None:
    svc = GenCCService(_BothMatchRepo(), cache_size=0, cache_ttl=0)  # type: ignore[arg-type]
    out = svc.resolve_identifier("AMBIG", kind="gene")
    assert out["gene"]["gene_symbol"] == "AMBIG"
    assert out["disease"] is None


def test_resolve_not_found_message_is_kind_scoped(service: GenCCService) -> None:
    with pytest.raises(NotFoundError) as g:
        service.resolve_identifier("NOTATHING", kind="gene")
    assert "GenCC gene." in str(g.value) and "disease" not in str(g.value)
    with pytest.raises(NotFoundError) as d:
        service.resolve_identifier("NOTATHING", kind="disease")
    assert "GenCC disease." in str(d.value) and "gene or disease" not in str(d.value)
    assert "mondo_resolve_disease" in str(d.value)  # #125
    assert "NOTATHING" not in str(d.value)  # GTS-CORE-TXT-04: the query is never echoed
    with pytest.raises(NotFoundError) as a:
        service.resolve_identifier("NOTATHING", kind="auto")
    assert "gene or disease" in str(a.value)


class TestSearchGenes:
    def test_hits_total_headline(self, service: GenCCService) -> None:
        out = service.search_genes("SKI")
        assert out["count"] >= 1
        assert out["total"] >= 1
        assert "headline" in out
        assert any(g["gene_symbol"] == "SKI" for g in out["genes"])

    def test_truncation_with_small_limit(self, service: GenCCService) -> None:
        # Broad prefix search across genes with limit 1 -> truncated.
        out = service.search_genes("COL1A1", limit=1)
        # Single match exact; ensure no error and structure ok.
        assert out["count"] == 1

    def test_truncation_block_on_paged_search(self, service: GenCCService) -> None:
        # A query matching many genes with a tiny limit shows a truncation block.
        out = service.search_genes("a", limit=1)
        if out["total"] > 1:
            assert "truncated" in out

    def test_empty_query_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.search_genes("   ")

    def test_bad_response_mode_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.search_genes("SKI", response_mode="verbose")

    def test_limit_below_one_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.search_genes("SKI", limit=0)

    def test_negative_offset_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.search_genes("SKI", offset=-1)


class TestSearchDiseases:
    def test_by_title(self, service: GenCCService) -> None:
        out = service.search_diseases("Fabry")
        assert out["total"] >= 1
        assert any("Fabry" in (d["disease_title"] or "") for d in out["diseases"])
        assert "headline" in out

    def test_by_mondo_curie(self, service: GenCCService) -> None:
        out = service.search_diseases("MONDO:0010526")
        assert out["total"] == 1

    def test_empty_query_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.search_diseases("")


class TestGetGeneCurations:
    def test_ski(self, service: GenCCService) -> None:
        out = service.get_gene_curations("SKI")
        assert out["gene"]["gene_symbol"] == "SKI"
        assert out["total"] == 1
        assert out["diseases"][0]["disease_curie"] == "MONDO:0008426"
        assert "headline" in out

    def test_truncation(self, service: GenCCService) -> None:
        out = service.get_gene_curations("COL1A1", limit=1)
        assert out["count"] == 1
        # COL1A1 has 3 diseases -> truncated.
        assert "truncated" in out

    def test_not_found(self, service: GenCCService) -> None:
        with pytest.raises(NotFoundError):
            service.get_gene_curations("NOTAGENE")

    def test_empty_gene_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.get_gene_curations("")


class TestGetDiseaseCurations:
    def test_by_curie(self, service: GenCCService) -> None:
        out = service.get_disease_curations("MONDO:0008426")
        assert out["disease"]["disease_curie"] == "MONDO:0008426"
        assert out["total"] >= 1
        assert any(g["gene_symbol"] == "SKI" for g in out["genes"])

    def test_not_found(self, service: GenCCService) -> None:
        with pytest.raises(NotFoundError):
            service.get_disease_curations("MONDO:9999999")

    def test_empty_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.get_disease_curations("  ")


class TestGetGeneDiseaseAssertion:
    def test_gla_conflict(self, service: GenCCService) -> None:
        out = service.get_gene_disease_assertion("GLA", "MONDO:0010526")
        assert out["assertion"]["has_conflict"] is True
        assert out["assertion"]["strongest_classification"] == "Definitive"
        assert "CONFLICT" in out["headline"]

    def test_full_mode_adds_submissions(self, service: GenCCService) -> None:
        out = service.get_gene_disease_assertion("GLA", "MONDO:0010526", response_mode="full")
        assert "submissions" in out
        assert len(out["submissions"]) >= 1
        assert "submitters" in out["assertion"]

    def test_minimal_mode_is_summary_only(self, service: GenCCService) -> None:
        # minimal -> summary only: no per-submitter array, no raw submissions (D1).
        out = service.get_gene_disease_assertion("SKI", "MONDO:0008426", response_mode="minimal")
        assert "submitters" not in out["assertion"]
        assert "submitter_titles" not in out["assertion"]  # compact-only
        assert "submissions" not in out
        assert out["assertion"]["strongest_classification"]

    def test_gene_not_found(self, service: GenCCService) -> None:
        with pytest.raises(NotFoundError):
            service.get_gene_disease_assertion("NOPE", "MONDO:0010526")

    def test_disease_not_found(self, service: GenCCService) -> None:
        with pytest.raises(NotFoundError):
            service.get_gene_disease_assertion("GLA", "MONDO:9999999")

    def test_no_link(self, service: GenCCService) -> None:
        # Both exist but are not linked.
        with pytest.raises(NotFoundError):
            service.get_gene_disease_assertion("SKI", "MONDO:0010526")

    def test_empty_gene_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.get_gene_disease_assertion("", "MONDO:0010526")

    def test_empty_disease_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.get_gene_disease_assertion("GLA", "")


class TestFindCurations:
    def test_has_conflict(self, service: GenCCService) -> None:
        out = service.find_curations(has_conflict=True)
        assert out["total"] == 2
        symbols = {r["gene_symbol"] for r in out["results"]}
        assert symbols == {"GLA", "LMNA"}

    def test_classification_filter(self, service: GenCCService) -> None:
        out = service.find_curations(classification=["Definitive"])
        assert out["total"] >= 1
        assert "filters" in out

    def test_submitter_filter(self, service: GenCCService) -> None:
        out = service.find_curations(submitter=["ClinGen"])
        assert out["total"] >= 1

    def test_moi_filter(self, service: GenCCService) -> None:
        out = service.find_curations(moi="Autosomal dominant")
        assert out["total"] >= 1

    def test_gene_filter(self, service: GenCCService) -> None:
        out = service.find_curations(gene="SKI")
        assert out["total"] == 1

    def test_no_filter_browses_the_catalog(self, service: GenCCService) -> None:
        # With no filters, find_curations browses the whole catalog (paged),
        # rather than erroring -- so the behaviour gate can build a valid call.
        out = service.find_curations()
        assert out["total"] >= len(out["results"]) >= 1

    def test_ids_only_returns_just_pairs(self, service: GenCCService) -> None:
        full = service.find_curations(classification=["Definitive"])
        ids = service.find_curations(classification=["Definitive"], ids_only=True)
        assert ids["total"] == full["total"]
        assert ids["results"], "expected matches"
        for row in ids["results"]:
            assert set(row.keys()) == {"gene_curie", "disease_curie"}

    def test_unknown_gene_filter_is_not_found(self, service: GenCCService) -> None:
        # An unresolvable gene filter ERRORS (not a silent empty success).
        with pytest.raises(NotFoundError):
            service.find_curations(gene="NOTAGENE")


class TestListSubmitters:
    def test_count_and_order(self, service: GenCCService) -> None:
        out = service.list_submitters()
        assert out["count"] == 3
        titles = [s["submitter_title"] for s in out["submitters"]]
        # Ordered by submission volume desc; Ambry/ClinGen (11) before Orphanet (9).
        assert titles[-1] == "Orphanet"
        assert set(titles) == {"Ambry Genetics", "ClinGen", "Orphanet"}


class TestResolveIdentifier:
    def test_gene(self, service: GenCCService) -> None:
        out = service.resolve_identifier("SKI", kind="gene")
        assert out["gene"]["gene_symbol"] == "SKI"
        assert out["disease"] is None

    def test_disease(self, service: GenCCService) -> None:
        out = service.resolve_identifier("MONDO:0008426", kind="disease")
        assert out["disease"]["disease_curie"] == "MONDO:0008426"
        assert out["gene"] is None

    def test_auto_gene(self, service: GenCCService) -> None:
        out = service.resolve_identifier("GLA")
        assert out["gene"] is not None

    def test_not_found(self, service: GenCCService) -> None:
        with pytest.raises(NotFoundError) as exc:
            service.resolve_identifier("totally-unknown-xyz")
        assert exc.value.candidates == []

    def test_miss_returns_typed_candidates(self, service: GenCCService) -> None:
        """#130: an inexact disease name returns ranked, typed near matches."""
        with pytest.raises(NotFoundError) as exc:
            service.resolve_identifier("muscular dystrophy", kind="disease")
        cands = exc.value.candidates
        assert {c["label"] for c in cands} == {
            "Duchenne muscular dystrophy",
            "Emery-Dreifuss muscular dystrophy",
        }
        assert all(c["match_type"] == "all_terms" and "match" not in c for c in cands)
        assert cands[0]["score"] >= cands[-1]["score"] > 0
        assert "candidates" in str(exc.value)

    def test_miss_partial_candidate_is_weak(self, service: GenCCService) -> None:
        with pytest.raises(NotFoundError) as exc:
            service.resolve_identifier("Marf", kind="disease")
        (cand,) = exc.value.candidates
        assert cand["label"] == "Marfan syndrome"
        assert cand["match_type"] == "partial" and cand["match"] == "weak"

    def test_previous_symbol_resolves(self, built_db_path: Path, tmp_path: Path) -> None:
        """#130: a symbol a submitter used (previous HGNC symbol) resolves, echoed."""
        db = tmp_path / "prev.sqlite"
        shutil.copy(built_db_path, db)
        with sqlite3.connect(db) as conn:
            conn.execute(
                "UPDATE submissions SET submitted_as_hgnc_symbol = 'OLDSKI' "
                "WHERE gene_symbol = 'SKI'"
            )
        repo = GenCCRepository(db)
        try:
            out = GenCCService(repo, cache_size=0, cache_ttl=0).resolve_identifier("oldski")
        finally:
            repo.close()
        assert out["gene"]["gene_symbol"] == "SKI"
        assert out["resolved_from"] == {
            "input": "oldski",
            "form": "previous_symbol",
            "resolved_to": out["gene"]["gene_curie"],
        }

    def test_current_symbol_has_no_resolved_from(self, service: GenCCService) -> None:
        assert "resolved_from" not in service.resolve_identifier("ski", kind="gene")

    def test_empty_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.resolve_identifier("")

    def test_bad_kind_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.resolve_identifier("SKI", kind="protein")


class TestMeta:
    def test_get_meta(self, service: GenCCService) -> None:
        meta = service.get_meta()
        assert isinstance(meta, BuildMeta)
        assert meta.row_count == 31


class TestCache:
    def test_repeated_search_returns_cached_copy(
        self, service: GenCCService, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = 0
        orig = service._repo.search_genes

        def counting(*args: object, **kwargs: object) -> object:
            nonlocal calls
            calls += 1
            return orig(*args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(service._repo, "search_genes", counting)
        first = service.search_genes("SKI")
        second = service.search_genes("SKI")
        assert calls == 1
        assert first == second
        assert first is not second

    def test_disease_cache(self, service: GenCCService, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = 0
        orig = service._repo.search_diseases

        def counting(*args: object, **kwargs: object) -> object:
            nonlocal calls
            calls += 1
            return orig(*args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(service._repo, "search_diseases", counting)
        first = service.search_diseases("Fabry")
        second = service.search_diseases("Fabry")
        assert calls == 1
        assert first == second
        assert first is not second

    def test_cache_disabled(self, repository) -> None:
        svc = GenCCService(repository, cache_size=0, cache_ttl=3600)
        first = svc.search_genes("SKI")
        second = svc.search_genes("SKI")
        # With cache disabled, distinct objects each call.
        assert first is not second
        assert first == second


class TestFindValidation:
    def test_invalid_classification_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError) as e:
            service.find_curations(classification=["Pathogenic"])
        assert e.value.field == "classification"

    def test_invalid_submitter_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError) as e:
            service.find_curations(submitter=["NotARealLab"])
        assert e.value.field == "submitter"

    def test_invalid_moi_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError) as e:
            service.find_curations(moi="Recessive")
        assert e.value.field == "moi"

    def test_case_insensitive_classification_returns_data(self, service: GenCCService) -> None:
        lower = service.find_curations(classification=["definitive"])
        canon = service.find_curations(classification=["Definitive"])
        assert lower["total"] == canon["total"] and lower["total"] > 0

    def test_case_insensitive_submitter_returns_data(self, service: GenCCService) -> None:
        out = service.find_curations(submitter=["clingen"])
        assert out["total"] >= 1

    def test_matched_present_in_compact(self, service: GenCCService) -> None:
        out = service.find_curations(classification=["Refuted Evidence"], response_mode="compact")
        assert out["results"]
        assert all("matched" in r for r in out["results"])
        first = out["results"][0]["matched"]
        assert any(m["classification_title"] == "Refuted Evidence" for m in first)

    def test_matched_absent_in_minimal(self, service: GenCCService) -> None:
        out = service.find_curations(classification=["Refuted Evidence"], response_mode="minimal")
        assert all("matched" not in r for r in out["results"])

    def test_no_matched_without_submission_filter(self, service: GenCCService) -> None:
        out = service.find_curations(has_conflict=True)
        assert all("matched" not in r for r in out["results"])

    def test_canonical_filters_echoed(self, service: GenCCService) -> None:
        out = service.find_curations(classification=["definitive"])
        assert out["filters"]["classification"] == ["Definitive"]


class TestRowTrim:
    def test_gene_curations_drops_gene_id_in_compact(self, service: GenCCService) -> None:
        out = service.get_gene_curations("SKI", response_mode="compact")
        assert out["gene"]["gene_curie"]
        assert all("gene_curie" not in d for d in out["diseases"])

    def test_gene_curations_keeps_gene_id_in_standard(self, service: GenCCService) -> None:
        out = service.get_gene_curations("SKI", response_mode="standard")
        assert all("gene_curie" in d for d in out["diseases"])

    def test_disease_curations_drops_disease_id_in_compact(self, service: GenCCService) -> None:
        out = service.get_disease_curations("MONDO:0008426", response_mode="compact")
        assert out["disease"]["disease_curie"]
        assert all("disease_curie" not in g for g in out["genes"])


class TestBatchCurations:
    def test_genes_curations_two_hits(self, service: GenCCService) -> None:
        out = service.get_genes_curations(["SKI", "GLA"])
        assert out["requested"] == 2
        assert out["count"] == 2
        symbols = {b["gene"]["gene_symbol"] for b in out["results"]}
        assert {"SKI", "GLA"} <= symbols
        assert "unresolved" not in out

    def test_genes_curations_dedupes_preserving_order(self, service: GenCCService) -> None:
        out = service.get_genes_curations(["SKI", "ski", "SKI"])
        assert out["requested"] == 1  # distinct queried (back-compat)
        assert out["received"] == 3  # raw input length
        assert out["duplicates"] == ["ski", "SKI"]  # folded duplicates echoed
        assert "duplicate(s) folded" in out["headline"]
        assert out["count"] == 1

    def test_genes_curations_no_duplicates_block_when_unique(self, service: GenCCService) -> None:
        out = service.get_genes_curations(["SKI", "GLA"])
        assert out["received"] == 2
        assert "duplicates" not in out

    def test_genes_curations_partial_unresolved(self, service: GenCCService) -> None:
        out = service.get_genes_curations(["SKI", "NOTAGENE"])
        assert out["count"] == 1
        assert out["unresolved"] == [{"input": "NOTAGENE", "reason": "not_found"}]

    def test_genes_curations_all_unresolved_still_succeeds(self, service: GenCCService) -> None:
        out = service.get_genes_curations(["NOPE1", "NOPE2"])
        assert out["count"] == 0
        assert len(out["unresolved"]) == 2

    def test_genes_curations_empty_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.get_genes_curations([])

    def test_genes_curations_over_cap_raises(self, service: GenCCService) -> None:
        with pytest.raises(InvalidInputError):
            service.get_genes_curations([f"G{i}" for i in range(21)])

    def test_genes_curations_limit_per_gene(self, service: GenCCService) -> None:
        out = service.get_genes_curations(["SKI"], limit_per_gene=1)
        assert out["results"][0]["count"] <= 1

    def test_diseases_curations_two_hits(self, service: GenCCService) -> None:
        out = service.get_diseases_curations(["MONDO:0008426", "MONDO:0010526"])
        assert out["requested"] == 2
        assert out["count"] >= 1
        assert all("genes" in b for b in out["results"])


class TestFindCurationsCursor:
    def test_truncation_has_next_cursor(self, service: GenCCService) -> None:
        page = service.find_curations(classification=["Definitive"], limit=2, offset=0)
        assert page["total"] > 2
        assert "next_cursor" in page["truncated"]

    def test_cursor_resumes_same_query(self, service: GenCCService) -> None:
        first = service.find_curations(classification=["Definitive"], limit=2, offset=0)
        cursor = first["truncated"]["next_cursor"]
        second = service.find_curations(cursor=cursor)
        assert second["total"] == first["total"]
        first_ids = {(r["gene_curie"], r["disease_curie"]) for r in first["results"]}
        second_ids = {(r["gene_curie"], r["disease_curie"]) for r in second["results"]}
        assert first_ids.isdisjoint(second_ids)  # no overlap across the page boundary

    def test_stale_cursor_rejected(self, service: GenCCService) -> None:
        from gencc_link.services.cursor import encode_cursor

        stale = encode_cursor(
            release="1999-01-01",
            offset=0,
            limit=2,
            filters={"classification": ["Definitive"]},
        )
        with pytest.raises(InvalidInputError) as exc:
            service.find_curations(cursor=stale)
        assert exc.value.field == "cursor"


class TestCrossToolPagingCursor:
    """Release-bound cursor paging extended to search_* and get_*_curations."""

    def test_search_genes_mints_and_follows_cursor(self, service: GenCCService) -> None:
        first = service.search_genes("col", limit=1)  # COL1A1, COL2A1 -> 2 hits
        assert "truncated" in first and "next_cursor" in first["truncated"]
        tok = first["truncated"]["next_cursor"]
        second = service.search_genes("ignored-by-cursor", cursor=tok)
        ids1 = {g["gene_curie"] for g in first["genes"]}
        ids2 = {g["gene_curie"] for g in second["genes"]}
        assert ids1 and ids2 and ids1.isdisjoint(ids2)

    def test_search_diseases_mints_and_follows_cursor(self, service: GenCCService) -> None:
        first = service.search_diseases("syndrome", limit=1)
        assert "truncated" in first and "next_cursor" in first["truncated"]
        tok = first["truncated"]["next_cursor"]
        second = service.search_diseases("ignored", cursor=tok)
        ids1 = {d["disease_curie"] for d in first["diseases"]}
        ids2 = {d["disease_curie"] for d in second["diseases"]}
        assert ids1 and ids2 and ids1.isdisjoint(ids2)

    def test_gene_curations_mints_and_follows_cursor(self, service: GenCCService) -> None:
        first = service.get_gene_curations("COL1A1", limit=1)  # 3 diseases -> pages
        assert "truncated" in first and "next_cursor" in first["truncated"]
        tok = first["truncated"]["next_cursor"]
        second = service.get_gene_curations("ignored", cursor=tok)
        assert second["count"] >= 1
        assert second["gene"]["gene_symbol"] == "COL1A1"  # restored from the cursor

    def test_paging_cursor_rejects_stale_release(self, service: GenCCService) -> None:
        from gencc_link.services.cursor import encode_cursor

        stale = encode_cursor(release="1999-01-01", offset=1, limit=1, filters={"query": "col"})
        with pytest.raises(InvalidInputError):
            service.search_genes("col", cursor=stale)
        stale_g = encode_cursor(
            release="1999-01-01", offset=1, limit=1, filters={"gene": "HGNC:2197"}
        )
        with pytest.raises(InvalidInputError):
            service.get_gene_curations("COL1A1", cursor=stale_g)
        stale_d = encode_cursor(
            release="1999-01-01", offset=1, limit=1, filters={"disease": "MONDO:0008426"}
        )
        with pytest.raises(InvalidInputError):
            service.get_disease_curations("MONDO:0008426", cursor=stale_d)
