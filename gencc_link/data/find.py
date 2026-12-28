"""Submission-filtered query helpers for ``find_curations``.

Extracted from :mod:`gencc_link.data.repository` so the read path stays within
the per-module line budget. Every function takes an open ``sqlite3`` connection;
aggregation is already pre-computed by the ingest builder, so these only build
WHERE clauses and read rows.

Submission-level filters (``classification``, ``submitter``, ``moi``) are pushed
directly into an ``EXISTS`` correlated subquery against ``submissions``, keeping
the SQL bind-variable count constant regardless of how many pairs match.
``matched_for_pairs`` then builds the triggering-submission detail only for the
returned page (bounded by page ``limit``).
"""

from __future__ import annotations

import sqlite3

from gencc_link.constants import (
    AGAINST_CLASSIFICATIONS,
    CLASSIFICATION_RANKS,
    SUPPORTING_CLASSIFICATIONS,
)

_MIN_SUPPORTING_RANK = min(CLASSIFICATION_RANKS[t] for t in SUPPORTING_CLASSIFICATIONS)
_MAX_AGAINST_RANK = max(CLASSIFICATION_RANKS[t] for t in AGAINST_CLASSIFICATIONS)
_SUPPORTING_SORTED = tuple(sorted(SUPPORTING_CLASSIFICATIONS))
_AGAINST_SORTED = tuple(sorted(AGAINST_CLASSIFICATIONS))


def _conflict_predicate() -> tuple[str, list[object]]:
    """SQL predicate evaluating live conflict semantics (handles prebuilt snapshots)."""
    sup_ph = ",".join("?" for _ in _SUPPORTING_SORTED)
    ag_ph = ",".join("?" for _ in _AGAINST_SORTED)
    sql = (
        "(gd.has_conflict = 1 OR ("
        "gd.consensus_rank IS NOT NULL AND gd.min_rank IS NOT NULL "
        "AND gd.consensus_rank >= ? AND gd.min_rank <= ? "
        "AND EXISTS (SELECT 1 FROM submissions s WHERE s.gene_curie = gd.gene_curie "
        f"AND s.disease_curie = gd.disease_curie AND s.classification_title IN ({sup_ph})) "
        "AND EXISTS (SELECT 1 FROM submissions s WHERE s.gene_curie = gd.gene_curie "
        f"AND s.disease_curie = gd.disease_curie AND s.classification_title IN ({ag_ph}))"
        "))"
    )
    return sql, [_MIN_SUPPORTING_RANK, _MAX_AGAINST_RANK, *_SUPPORTING_SORTED, *_AGAINST_SORTED]


def _submission_clauses(
    *,
    prefix: str = "",
    gene_curie: str | None = None,
    disease_curie: str | None = None,
    classification: list[str] | None = None,
    submitter: list[str] | None = None,
    moi: str | None = None,
) -> tuple[list[str], list[object]]:
    """Build ``submissions`` predicate clauses and bind params."""
    clauses: list[str] = []
    params: list[object] = []
    if gene_curie is not None:
        clauses.append(f"{prefix}gene_curie = ?")
        params.append(gene_curie)
    if disease_curie is not None:
        clauses.append(f"{prefix}disease_curie = ?")
        params.append(disease_curie)
    if classification:
        placeholders = ",".join("?" for _ in classification)
        clauses.append(f"{prefix}classification_title IN ({placeholders})")
        params.extend(classification)
    if submitter:
        placeholders = ",".join("?" for _ in submitter)
        clauses.append(
            f"({prefix}submitter_title IN ({placeholders}) "
            f"OR {prefix}submitter_curie IN ({placeholders}))"
        )
        params.extend(submitter)
        params.extend(submitter)
    if moi:
        clauses.append(f"{prefix}moi_title = ? COLLATE NOCASE")
        params.append(moi)
    return clauses, params


def submission_where(
    *,
    gene_curie: str | None,
    disease_curie: str | None,
    classification: list[str] | None,
    submitter: list[str] | None,
    moi: str | None,
) -> tuple[str, list[object]]:
    """Build the ``submissions`` WHERE clause (leading `` WHERE ``) and its params."""
    clauses, params = _submission_clauses(
        gene_curie=gene_curie,
        disease_curie=disease_curie,
        classification=classification,
        submitter=submitter,
        moi=moi,
    )
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def matched_for_pairs(
    conn: sqlite3.Connection,
    pairs: set[tuple[str, str]],
    *,
    classification: list[str] | None,
    submitter: list[str] | None,
    moi: str | None,
) -> dict[tuple[str, str], list[dict[str, str | None]]]:
    """Distinct triggering submissions for each of ``pairs`` (the returned page)."""
    if not pairs:
        return {}
    where, params = submission_where(
        gene_curie=None,
        disease_curie=None,
        classification=classification,
        submitter=submitter,
        moi=moi,
    )
    values = ",".join("(?,?)" for _ in pairs)
    pair_clause = f"(gene_curie, disease_curie) IN (VALUES {values})"
    where = f"{where} AND {pair_clause}" if where else f" WHERE {pair_clause}"
    params = [*params, *[value for pair in pairs for value in pair]]
    sql = (
        "SELECT gene_curie, disease_curie, submitter_title, classification_title, "
        f"moi_title FROM submissions{where}"
    )
    out: dict[tuple[str, str], list[dict[str, str | None]]] = {}
    seen: set[tuple[str, str, str | None, str | None, str | None]] = set()
    for row in conn.execute(sql, params):
        key = (row["gene_curie"], row["disease_curie"])
        dedupe = (*key, row["submitter_title"], row["classification_title"], row["moi_title"])
        if dedupe in seen:
            continue
        seen.add(dedupe)
        out.setdefault(key, []).append(
            {
                "submitter_title": row["submitter_title"],
                "classification_title": row["classification_title"],
                "moi_title": row["moi_title"],
            }
        )
    return out


def gene_disease_page(
    conn: sqlite3.Connection,
    *,
    gene_curie: str | None,
    disease_curie: str | None,
    classification: list[str] | None = None,
    submitter: list[str] | None = None,
    moi: str | None = None,
    has_conflict: bool | None,
    limit: int,
    offset: int,
) -> tuple[list[sqlite3.Row], int]:
    """Return one ordered ``gene_disease`` page plus the total match count.

    Submission-level filters (``classification``, ``submitter``, ``moi``) are
    evaluated via ``EXISTS (SELECT 1 FROM submissions s ...)`` so SQL bind
    variables stay constant even when tens of thousands of pairs match.
    """
    clauses: list[str] = []
    params: list[object] = []
    if gene_curie is not None:
        clauses.append("gd.gene_curie = ?")
        params.append(gene_curie)
    if disease_curie is not None:
        clauses.append("gd.disease_curie = ?")
        params.append(disease_curie)
    if has_conflict is not None:
        pred_sql, pred_params = _conflict_predicate()
        clauses.append(pred_sql if has_conflict else f"NOT {pred_sql}")
        params.extend(pred_params)

    sub_clauses, sub_params = _submission_clauses(
        prefix="s.",
        classification=classification,
        submitter=submitter,
        moi=moi,
    )
    if sub_clauses:
        sub_pred = " AND ".join(
            [
                "s.gene_curie = gd.gene_curie",
                "s.disease_curie = gd.disease_curie",
                *sub_clauses,
            ]
        )
        clauses.append(f"EXISTS (SELECT 1 FROM submissions s WHERE {sub_pred})")
        params.extend(sub_params)

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    total = int(conn.execute(f"SELECT COUNT(*) FROM gene_disease gd{where}", params).fetchone()[0])
    page = conn.execute(
        f"SELECT gd.* FROM gene_disease gd{where} "
        "ORDER BY gd.consensus_rank DESC, gd.gene_symbol, gd.disease_title LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return page, total
