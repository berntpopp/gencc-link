"""Static string resources for MCP tool descriptions, instructions, and docs."""

from __future__ import annotations

from gencc_link.constants import (
    CLASSIFICATION_ORDER,
    DATA_LICENSE,
    RECOMMENDED_CITATION,
    RESEARCH_USE_NOTICE,
)

GENCC_SERVER_INSTRUCTIONS = (
    "GenCC-Link grounds gene-disease validity questions in the Gene Curation "
    "Coalition (GenCC) dataset, which harmonizes curated assertions from member "
    "organizations (ClinGen, Genomics England PanelApp, Orphanet, Ambry, Invitae, "
    "Illumina, and more). Canonical workflow: search_genes / search_diseases to "
    "resolve free text to a HGNC or MONDO id -> get_gene_curations (all diseases "
    "for a gene, with the strongest classification and a conflict flag) or "
    "get_disease_curations (all genes for a "
    "disease) -> get_gene_disease_assertion for the per-submitter breakdown with "
    "classifications, modes of inheritance, PMIDs, and evidence URLs. For several "
    "genes or diseases at once use get_genes_curations / get_diseases_curations "
    "(max 20 per call; unresolvable inputs come back in `unresolved`). Use "
    "find_curations to filter by classification, submitter, or mode of "
    "inheritance (e.g. Definitive autosomal-dominant genes from ClinGen; "
    "ids_only=true returns just id pairs for cheap paging). Each "
    "gene-disease pair carries a strongest_classification and a has_conflict flag "
    "(supporting vs. refuting submitters). Results are JSON with a `success` "
    "flag, a plain-English `headline`, `_meta.next_commands`, and a citation "
    "(full `recommended_citation` in full mode; `citation_short` + `citation_ref` "
    "to gencc://citation otherwise). "
    "response_mode (minimal|compact|standard|full) trims "
    "tokens; start compact. Call get_server_capabilities or read "
    "gencc://capabilities for the full surface. " + RESEARCH_USE_NOTICE
)

GENCC_USAGE_NOTES = (
    "Resolve text with search_genes/search_diseases (FTS-backed), then "
    "get_gene_curations or get_disease_curations for the aggregated view, or "
    "get_gene_disease_assertion for one pair's full submitter breakdown. "
    "get_genes_curations / get_diseases_curations batch up to 20 genes/diseases "
    "in one call (misses listed in `unresolved`). "
    "find_curations filters by classification(s), submitter(s), moi, gene, "
    "disease, or has_conflict with limit/offset paging (ids_only=true for just id "
    "pairs). response_mode=compact is "
    "the default; widen to standard/full for per-submitter detail and raw "
    "submissions. search_* and get_*_curations also page via a release-bound "
    "cursor: follow truncated.next_cursor (surfaced as _meta.next_commands[0]) for "
    "refresh-safe paging. Follow _meta.next_commands to advance without guessing the "
    "next tool. Paste recommended_citation verbatim."
)

GENCC_REFERENCE_NOTES = (
    "Classification ranks (strong -> weak): "
    + " > ".join(CLASSIFICATION_ORDER)
    + ". strongest_classification is the highest-rank assertion across submitters "
    "(not an agreement measure); "
    "min_classification is the weakest. has_conflict is true when a supporting "
    "classification (Definitive/Strong/Moderate/Supportive/Limited) and an against "
    "classification (Disputed Evidence/Refuted Evidence/No Known Disease Relationship) "
    "coexist for one pair (Animal Model Only is excluded). "
    "Error codes: invalid_input, not_found, ambiguous_query, "
    "upstream_unavailable, rate_limited, internal. ambiguous_query arises "
    "only from resolve_identifier(kind='auto') when the text exactly matches both "
    "a gene symbol and a disease title; re-run with kind='gene' or kind='disease'. "
    "Errors carry retryable "
    "+ recovery_action. Disease ids are harmonized to MONDO; OMIM disease names "
    "are restricted by licensing and may be absent. Identifiers: gene_curie is "
    "HGNC (e.g. HGNC:10896); disease_curie is MONDO (e.g. MONDO:0008426). "
    "find_curations classification/submitter/moi filters match at the submission "
    "level (any submitter), not the consensus; each result row's matched field "
    "names the triggering submission. Out-of-vocabulary filter values return "
    "invalid_input with the accepted set (matching is case-insensitive). "
    "All paged tools (search_genes, search_diseases, get_gene_curations, "
    "get_disease_curations, find_curations) page by limit/offset within a data "
    "release, or by an opaque truncated.next_cursor that is release-bound "
    "(refresh-safe); offsets and cursors are only valid for the gencc_release shown "
    "in _meta, and a stale cursor is rejected as invalid_input. Batch "
    "get_genes_curations/get_diseases_curations are non-paged. In full mode "
    "get_gene_disease_assertion returns the harmonized per-submitter submitters[] "
    "plus a raw-extras submissions[] (sgc_id, notes, original disease ids, version) "
    "and no pair-level union pmids; correlate a submission to a submitter via "
    "submitter_title. The invalid_input "
    "envelope includes field_errors: a list of {field, reason}. Some "
    "passthrough fields are verbatim from submitters: assertion_criteria_url may "
    "be non-URL; submitted_as_date mixes formats (a normalized submitted_as_date_iso "
    "is added in standard/full); the pmids array is normalised."
)

GENCC_LICENSE_NOTE = (
    f"GenCC data is released under {DATA_LICENSE} (public domain dedication). "
    "Attribution to GenCC and the contributing source organizations is requested. "
    "The GenCC download excludes OMIM disease text due to licensing restrictions. "
    + RESEARCH_USE_NOTICE
)

__all__ = [
    "GENCC_LICENSE_NOTE",
    "GENCC_REFERENCE_NOTES",
    "GENCC_SERVER_INSTRUCTIONS",
    "GENCC_USAGE_NOTES",
    "RECOMMENDED_CITATION",
    "RESEARCH_USE_NOTICE",
]
