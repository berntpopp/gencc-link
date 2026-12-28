"""Read-only SQLite repository for the built GenCC database.

Implements :class:`gencc_link.data.base.GenCCRepositoryProtocol` over a
read-only ``sqlite3`` connection. All aggregation is pre-computed by the ingest
builder, so this layer only reads rows and maps them onto the pydantic record
models. FTS5 queries are carefully sanitized to never pass raw user text into
``MATCH`` (which can raise), with a ``LIKE`` fallback for pathological input.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING

from gencc_link.constants import (
    AGAINST_CLASSIFICATIONS,
    CLASSIFICATION_RANKS,
    SUPPORTING_CLASSIFICATIONS,
)
from gencc_link.data import find
from gencc_link.data.pool import ReadOnlySqlitePool
from gencc_link.data.queries import (
    assertion_from_row,
    disease_summary_from_row,
    gene_summary_from_row,
    json_list,
    like_pattern,
    sanitize_fts_query,
    submission_from_row,
)
from gencc_link.exceptions import AmbiguousQueryError, DataUnavailableError
from gencc_link.models import (
    BuildMeta,
    DiseaseSummary,
    GeneDiseaseAssertion,
    GeneSummary,
    SubmissionRecord,
    SubmitterSummary,
)
from gencc_link.services.consensus import has_classification_conflict

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

_OMIM_PREFIX = "OMIM:"
_MONDO_PREFIX = "MONDO:"
_HGNC_PREFIX = "HGNC:"
_MIN_SUPPORTING_RANK = min(CLASSIFICATION_RANKS[t] for t in SUPPORTING_CLASSIFICATIONS)
_MAX_AGAINST_RANK = max(CLASSIFICATION_RANKS[t] for t in AGAINST_CLASSIFICATIONS)


class GenCCRepository:
    """Read-only access to the built GenCC SQLite database.

    The connection is opened in read-only mode and kept open for the lifetime of
    the instance. Call :meth:`close` to release it.
    """

    def __init__(self, db_path: Path | str) -> None:
        """Open a read-only connection to the GenCC database.

        Args:
            db_path: Filesystem path to the built SQLite database.

        Raises:
            DataUnavailableError: If the database file does not exist or cannot
                be opened in read-only mode.
        """
        self._path = Path(db_path)
        if not self._path.exists():
            raise DataUnavailableError(
                f"GenCC database not found at {self._path}. Build it first with `make data`."
            )
        self._pool = ReadOnlySqlitePool(self._path)
        self._meta_cache: BuildMeta | None = None

    def _connection(self) -> AbstractContextManager[sqlite3.Connection]:
        return self._pool.connection()

    @property
    def _conn(self) -> sqlite3.Connection:
        """Legacy read-only connection handle for callers/tests inspecting SQLite directly."""
        return self._pool.compat_connection()

    # -- provenance --------------------------------------------------------------

    def get_meta(self) -> BuildMeta:
        """Return build provenance from the ``meta`` table (cached per repository)."""
        if self._meta_cache is not None:
            return self._meta_cache
        try:
            row = self._pool.fetchone("SELECT * FROM meta WHERE id = 1")
        except sqlite3.Error as exc:
            raise DataUnavailableError(
                f"GenCC database at {self._path} is unreadable: {exc}. Rebuild it with `make data`."
            ) from exc
        if row is None:
            raise DataUnavailableError(
                f"GenCC database at {self._path} has no build metadata. "
                "Rebuild it with `make data`."
            )
        meta = BuildMeta(
            schema_version=row["schema_version"],
            source_format=row["source_format"],
            source_url=row["source_url"],
            source_etag=row["source_etag"],
            source_last_modified=row["source_last_modified"],
            gencc_run_date=row["gencc_run_date"],
            row_count=row["row_count"],
            gene_count=row["gene_count"],
            disease_count=row["disease_count"],
            submitter_count=row["submitter_count"],
            build_utc=row["build_utc"],
            build_duration_s=row["build_duration_s"],
        )
        self._meta_cache = meta
        return meta

    # -- genes -------------------------------------------------------------------

    def search_genes(self, query: str, *, limit: int, offset: int) -> tuple[list[GeneSummary], int]:
        """FTS/exact search over the gene catalog.

        Args:
            query: HGNC CURIE (exact) or free text matched against gene symbols.
            limit: Maximum number of rows in the returned page.
            offset: Number of leading rows to skip.

        Returns:
            A ``(page, total_hits)`` tuple; ``total_hits`` is the full match
            count before pagination.
        """
        query = query.strip()
        if query.upper().startswith(_HGNC_PREFIX):
            row = self._pool.fetchone(
                "SELECT * FROM genes WHERE gene_curie = ? COLLATE NOCASE", (query,)
            )
            curies = [row["gene_curie"]] if row else []
        else:
            curies = self._gene_curies_for_text(query)

        total = len(curies)
        page_curies = curies[offset : offset + limit]
        return [self._gene_summary(c) for c in page_curies], total

    def _gene_curies_for_text(self, query: str) -> list[str]:
        """Return ranked, de-duplicated gene_curies for a free-text query.

        Exact (case-insensitive) symbol matches rank first, followed by FTS
        results in BM25 order. Falls back to ``LIKE`` if FTS5 raises.
        """
        ordered: list[str] = []
        seen: set[str] = set()

        exact_rows = self._pool.fetchall(
            "SELECT gene_curie FROM genes WHERE gene_symbol = ? COLLATE NOCASE",
            (query,),
        )
        for row in exact_rows:
            curie = row["gene_curie"]
            if curie not in seen:
                seen.add(curie)
                ordered.append(curie)

        for curie in self._gene_fts_curies(query):
            if curie not in seen:
                seen.add(curie)
                ordered.append(curie)
        return ordered

    def _gene_fts_curies(self, query: str) -> list[str]:
        """Run the gene FTS query (with LIKE fallback) and return gene_curies."""
        match = sanitize_fts_query(query)
        if match is not None:
            try:
                rows = self._pool.fetchall(
                    "SELECT f.gene_curie AS gene_curie FROM genes_fts f "
                    "JOIN genes g ON g.gene_curie = f.gene_curie "
                    "WHERE genes_fts MATCH ? ORDER BY rank",
                    (match,),
                )
                return [row["gene_curie"] for row in rows]
            except sqlite3.Error:
                pass  # Fall through to LIKE on any FTS5 syntax error.
        rows = self._pool.fetchall(
            "SELECT gene_curie FROM genes "
            "WHERE gene_symbol LIKE ? ESCAPE '\\' ORDER BY gene_symbol",
            (like_pattern(query),),
        )
        return [row["gene_curie"] for row in rows]

    def _gene_has_live_conflict(self, gene_curie: str) -> bool:
        """Evaluate live conflict semantics when a prebuilt snapshot has has_conflict=0."""
        rows = self._pool.fetchall(
            "SELECT classification_titles_json FROM gene_disease "
            "WHERE gene_curie = ? AND consensus_rank >= ? AND min_rank <= ?",
            (gene_curie, _MIN_SUPPORTING_RANK, _MAX_AGAINST_RANK),
        )
        return any(
            has_classification_conflict(json_list(r["classification_titles_json"])) for r in rows
        )

    def _hydrate_gene_summary(self, row: sqlite3.Row) -> GeneSummary:
        summary = gene_summary_from_row(row)
        if not summary.has_conflict and self._gene_has_live_conflict(summary.gene_curie):
            return summary.model_copy(update={"has_conflict": True})
        return summary

    def _gene_summary(self, gene_curie: str) -> GeneSummary:
        """Load a single ``genes`` row and build a :class:`GeneSummary`."""
        row = self._pool.fetchone("SELECT * FROM genes WHERE gene_curie = ?", (gene_curie,))
        assert row is not None
        return self._hydrate_gene_summary(row)

    def resolve_gene(self, identifier: str) -> GeneSummary | None:
        """Resolve an exact HGNC CURIE or gene symbol to a gene summary.

        A symbol that is not a current GenCC symbol falls back to the symbol a
        submitter used (``submitted_as_hgnc_symbol``, i.e. a previous HGNC symbol)
        when it maps to exactly one gene.

        Args:
            identifier: An ``HGNC:nnnn`` CURIE or an exact (current or previous) symbol.

        Returns:
            The matching :class:`GeneSummary`, or ``None`` if not found.
        """
        identifier = identifier.strip()
        if identifier.upper().startswith(_HGNC_PREFIX):
            row = self._pool.fetchone(
                "SELECT * FROM genes WHERE gene_curie = ? COLLATE NOCASE",
                (identifier,),
            )
        else:
            row = self._pool.fetchone(
                "SELECT * FROM genes WHERE gene_symbol = ? COLLATE NOCASE",
                (identifier,),
            )
            if row is None:
                # ponytail: unindexed scan (~4 ms on the 30k-row release, misses only);
                # index submitted_as_hgnc_symbol if the export grows ~10x.
                prev = self._pool.fetchall(
                    "SELECT DISTINCT gene_curie FROM submissions "
                    "WHERE submitted_as_hgnc_symbol = ? COLLATE NOCASE LIMIT 2",
                    (identifier,),
                )
                if len(prev) == 1:  # an ambiguous previous symbol is left to search
                    return self._gene_summary(prev[0]["gene_curie"])
        return self._hydrate_gene_summary(row) if row else None

    # -- diseases ----------------------------------------------------------------

    def search_diseases(
        self, query: str, *, limit: int, offset: int
    ) -> tuple[list[DiseaseSummary], int]:
        """FTS/exact search over the disease catalog.

        Args:
            query: A MONDO/OMIM CURIE (exact) or free text matched against
                disease titles.
            limit: Maximum number of rows in the returned page.
            offset: Number of leading rows to skip.

        Returns:
            A ``(page, total_hits)`` tuple.
        """
        query = query.strip()
        upper = query.upper()
        if upper.startswith(_MONDO_PREFIX) or upper.startswith(_OMIM_PREFIX):
            curies = self._disease_curies_for_curie(query)
        else:
            curies = self._disease_fts_curies(query)

        total = len(curies)
        page_curies = curies[offset : offset + limit]
        return [self._disease_summary(c) for c in page_curies], total

    def _disease_curies_for_curie(self, curie: str) -> list[str]:
        """Resolve a disease CURIE to harmonized disease_curies.

        Tries an exact ``diseases.disease_curie`` match first. For OMIM curies
        with no direct hit, maps via ``submissions.disease_original_curie`` to
        the harmonized ``disease_curie``.
        """
        row = self._pool.fetchone(
            "SELECT disease_curie FROM diseases WHERE disease_curie = ? COLLATE NOCASE",
            (curie,),
        )
        if row:
            return [row["disease_curie"]]
        if curie.upper().startswith(_OMIM_PREFIX):
            rows = self._pool.fetchall(
                "SELECT DISTINCT disease_curie FROM submissions "
                "WHERE disease_original_curie = ? COLLATE NOCASE ORDER BY disease_curie",
                (curie,),
            )
            return [r["disease_curie"] for r in rows]
        return []

    def _disease_fts_curies(self, query: str) -> list[str]:
        """Run the disease FTS query (with LIKE fallback); return disease_curies."""
        match = sanitize_fts_query(query)
        if match is not None:
            try:
                rows = self._pool.fetchall(
                    "SELECT f.disease_curie AS disease_curie FROM diseases_fts f "
                    "JOIN diseases d ON d.disease_curie = f.disease_curie "
                    "WHERE diseases_fts MATCH ? ORDER BY rank",
                    (match,),
                )
                return [row["disease_curie"] for row in rows]
            except sqlite3.Error:
                pass
        rows = self._pool.fetchall(
            "SELECT disease_curie FROM diseases "
            "WHERE disease_title LIKE ? ESCAPE '\\' ORDER BY disease_title",
            (like_pattern(query),),
        )
        return [row["disease_curie"] for row in rows]

    def _disease_summary(self, disease_curie: str) -> DiseaseSummary:
        """Load a single ``diseases`` row and build a :class:`DiseaseSummary`."""
        row = self._pool.fetchone(
            "SELECT * FROM diseases WHERE disease_curie = ?", (disease_curie,)
        )
        assert row is not None
        return disease_summary_from_row(row)

    def resolve_disease(self, identifier: str) -> DiseaseSummary | None:
        """Resolve an exact disease CURIE (MONDO/OMIM) or title to a summary.

        Args:
            identifier: A disease CURIE, an exact disease title, or an OMIM
                curie that maps via the original submission curie.

        Returns:
            The matching :class:`DiseaseSummary`, or ``None`` if not found.

        Raises:
            AmbiguousQueryError: When an OMIM id or title covers several GenCC
                diseases; picking one would silently drop the others' curations.
        """
        identifier = identifier.strip()
        upper = identifier.upper()
        if upper.startswith(_MONDO_PREFIX) or upper.startswith(_OMIM_PREFIX):
            curies = self._disease_curies_for_curie(identifier)
        else:
            rows = self._pool.fetchall(
                "SELECT disease_curie FROM diseases WHERE disease_title = ? COLLATE NOCASE "
                "ORDER BY disease_curie",
                (identifier,),
            )
            curies = [row["disease_curie"] for row in rows]
        if len(curies) > 1:
            raise AmbiguousQueryError(
                f"The disease matches {len(curies)} GenCC diseases ({', '.join(curies[:5])}); "
                "re-run with one of these MONDO ids.",
                candidates=curies,
            )
        return self._disease_summary(curies[0]) if curies else None

    # -- gene-disease assertions -------------------------------------------------

    def get_gene_disease_pairs(self, gene_curie: str) -> list[GeneDiseaseAssertion]:
        """All aggregated disease assertions for a gene (submitters populated).

        Args:
            gene_curie: The HGNC CURIE of the gene.

        Returns:
            Assertions ordered by consensus strength then disease title.
        """
        rows = self._pool.fetchall(
            "SELECT * FROM gene_disease WHERE gene_curie = ? "
            "ORDER BY consensus_rank DESC, disease_title",
            (gene_curie,),
        )
        return [assertion_from_row(row) for row in rows]

    def get_disease_gene_pairs(self, disease_curie: str) -> list[GeneDiseaseAssertion]:
        """All aggregated gene assertions for a disease (submitters populated).

        Args:
            disease_curie: The harmonized disease CURIE.

        Returns:
            Assertions ordered by consensus strength then gene symbol.
        """
        rows = self._pool.fetchall(
            "SELECT * FROM gene_disease WHERE disease_curie = ? "
            "ORDER BY consensus_rank DESC, gene_symbol",
            (disease_curie,),
        )
        return [assertion_from_row(row) for row in rows]

    def get_gene_disease(self, gene_curie: str, disease_curie: str) -> GeneDiseaseAssertion | None:
        """One aggregated gene-disease assertion (submitters populated).

        Args:
            gene_curie: The HGNC CURIE of the gene.
            disease_curie: The harmonized disease CURIE.

        Returns:
            The matching assertion, or ``None`` if the pair has no submissions.
        """
        row = self._pool.fetchone(
            "SELECT * FROM gene_disease WHERE gene_curie = ? AND disease_curie = ?",
            (gene_curie, disease_curie),
        )
        return assertion_from_row(row) if row else None

    def get_submissions(self, gene_curie: str, disease_curie: str) -> list[SubmissionRecord]:
        """Raw submission rows for a gene-disease pair (for full-detail views).

        Args:
            gene_curie: The HGNC CURIE of the gene.
            disease_curie: The harmonized disease CURIE.

        Returns:
            Submission records ordered strongest classification first.
        """
        rows = self._pool.fetchall(
            "SELECT * FROM submissions WHERE gene_curie = ? AND disease_curie = ? "
            "ORDER BY classification_rank DESC",
            (gene_curie, disease_curie),
        )
        return [submission_from_row(row) for row in rows]

    def find_assertions(
        self,
        *,
        gene: str | None = None,
        disease: str | None = None,
        classification: list[str] | None = None,
        submitter: list[str] | None = None,
        moi: str | None = None,
        has_conflict: bool | None = None,
        limit: int,
        offset: int,
    ) -> tuple[list[GeneDiseaseAssertion], int, dict[tuple[str, str], list[dict[str, str | None]]]]:
        """Filter aggregated gene-disease assertions.

        Submission-level filters (``classification``, ``submitter``, ``moi``) are
        pushed into an ``EXISTS`` subquery against ``submissions`` so SQL bind
        variables remain constant regardless of match-set size; ``matched`` is
        built only for the returned page.

        Returns:
            A ``(page, total, matched_by_pair)`` tuple. ``total`` is the distinct
            pair count; ``matched_by_pair`` maps each returned
            ``(gene_curie, disease_curie)`` to the distinct submissions that
            satisfied a submission-level filter (empty when none is active).
        """
        gene_curie: str | None = None
        if gene is not None:
            resolved = self.resolve_gene(gene)
            if resolved is None:
                return [], 0, {}
            gene_curie = resolved.gene_curie

        submission_filtered = bool(classification) or bool(submitter) or bool(moi)
        with self._connection() as conn:
            page_rows, total = find.gene_disease_page(
                conn,
                gene_curie=gene_curie,
                disease_curie=disease,
                classification=classification,
                submitter=submitter,
                moi=moi,
                has_conflict=has_conflict,
                limit=limit,
                offset=offset,
            )
            matched: dict[tuple[str, str], list[dict[str, str | None]]] = {}
            if submission_filtered and page_rows:
                page_pairs = {(r["gene_curie"], r["disease_curie"]) for r in page_rows}
                matched = find.matched_for_pairs(
                    conn, page_pairs, classification=classification, submitter=submitter, moi=moi
                )
        return [assertion_from_row(row) for row in page_rows], total, matched

    def distinct_moi(self) -> list[tuple[str, str | None]]:
        """Return distinct ``(moi_title, moi_curie)`` present in the submissions table."""
        rows = self._pool.fetchall(
            "SELECT moi_title, MAX(moi_curie) AS curie FROM submissions "
            "WHERE moi_title IS NOT NULL AND moi_title != '' "
            "GROUP BY moi_title ORDER BY moi_title"
        )
        return [(row["moi_title"], row["curie"]) for row in rows]

    # -- submitters --------------------------------------------------------------

    def list_submitters(self) -> list[SubmitterSummary]:
        """Return all submitting organizations with contribution counts.

        Returns:
            Submitters ordered by submission volume (descending).
        """
        rows = self._pool.fetchall("SELECT * FROM submitters ORDER BY n_submissions DESC")
        return [
            SubmitterSummary(
                submitter_curie=row["submitter_curie"],
                submitter_title=row["submitter_title"],
                n_submissions=row["n_submissions"],
                n_genes=row["n_genes"],
                n_diseases=row["n_diseases"],
            )
            for row in rows
        ]

    # -- lifecycle ---------------------------------------------------------------

    def close(self) -> None:
        """Release all pooled database connections."""
        self._pool.close()
