"""Tests for the capabilities surface (gencc_link.mcp.capabilities)."""

from __future__ import annotations

import re

from gencc_link.mcp.capabilities import (
    TOOLS,
    build_capabilities,
    capabilities_version,
)


class TestBuildCapabilities:
    def test_twelve_tools(self) -> None:
        caps = build_capabilities()
        assert len(caps["tools"]) == 12
        assert len(TOOLS) == 12

    def test_batch_tools_listed(self) -> None:
        caps = build_capabilities()
        assert "get_genes_curations" in caps["tools"]
        assert "get_diseases_curations" in caps["tools"]

    def test_has_classifications(self) -> None:
        caps = build_capabilities()
        assert caps["classifications"]
        definitive = next(c for c in caps["classifications"] if c["title"] == "Definitive")
        assert definitive["rank"] == 6
        # Ordered best -> worst.
        ranks = [c["rank"] for c in caps["classifications"]]
        assert ranks == sorted(ranks, reverse=True)

    def test_response_modes(self) -> None:
        caps = build_capabilities()
        assert set(caps["response_modes"]) == {"minimal", "compact", "standard", "full"}
        assert caps["response_modes_list"] == ["minimal", "compact", "standard", "full"]

    def test_error_codes(self) -> None:
        caps = build_capabilities()
        # Closed six-value enum (Response-Envelope v1): no bespoke codes.
        assert set(caps["error_codes_list"]) == {
            "invalid_input",
            "not_found",
            "ambiguous_query",
            "upstream_unavailable",
            "rate_limited",
            "internal",
        }
        # annotated form: operational-only codes marked, query-reachable codes not
        codes = {e["code"]: e for e in caps["error_codes"]}
        assert codes["internal"]["operational_only"] is True
        assert codes["upstream_unavailable"]["operational_only"] is True
        assert codes["rate_limited"]["operational_only"] is True
        assert codes["invalid_input"]["operational_only"] is False
        assert codes["ambiguous_query"]["operational_only"] is False

    def test_tool_defaults_and_conflict_semantics(self) -> None:
        caps = build_capabilities()
        td = caps["tool_defaults"]
        assert td["get_gene_disease_assertion"] == "standard"
        assert td["search_genes"] == "compact" and td["find_curations"] == "compact"
        cs = caps["conflict_semantics"]
        assert set(cs["supporting"]) == {
            "Definitive",
            "Strong",
            "Moderate",
            "Supportive",
            "Limited",
        }
        assert "No Known Disease Relationship" in cs["against"]
        assert "Refuted Evidence" in cs["against"]
        assert "Disputed Evidence" in cs["against"]
        assert cs["excluded"] == ["Animal Model Only"]
        assert "ambiguous_query_example" in caps

    def test_capabilities_version_16_hex(self) -> None:
        caps = build_capabilities()
        version = caps["capabilities_version"]
        assert len(version) == 16
        assert re.fullmatch(r"[0-9a-f]{16}", version)

    def test_data_status_valid(self) -> None:
        caps = build_capabilities()
        assert caps["data"]["status"] in {"ready", "unavailable"}

    def test_resources_listed(self) -> None:
        caps = build_capabilities()
        assert "gencc://capabilities" in caps["resources"]


class TestCapabilitiesVersion:
    def test_stable_across_calls(self) -> None:
        assert capabilities_version() == capabilities_version()

    def test_matches_surface(self) -> None:
        caps = build_capabilities()
        assert capabilities_version() == caps["capabilities_version"]


class TestEvalAdditions:
    def test_inheritance_modes_data_derived(self, service) -> None:
        from gencc_link.mcp.capabilities import build_capabilities
        from gencc_link.mcp.service_adapters import (
            reset_gencc_service,
            set_service_for_testing,
        )

        set_service_for_testing(service)
        try:
            caps = build_capabilities()
            titles = {m["title"] for m in caps["inheritance_modes"]}
            assert {"Autosomal dominant", "Autosomal recessive"} <= titles
            assert all("curie" in m for m in caps["inheritance_modes"])
        finally:
            set_service_for_testing(None)
            reset_gencc_service()

    def test_data_notes_document_passthrough(self) -> None:
        caps = build_capabilities()
        assert any("assertion_criteria_url" in note for note in caps["data_notes"])
        assert any("submission level" in note for note in caps["data_notes"])

    def test_inheritance_modes_empty_without_service(self) -> None:
        # Direct call with no service injected degrades gracefully.
        caps = build_capabilities()
        assert isinstance(caps["inheritance_modes"], list)

    def test_moi_in_parameter_conventions(self) -> None:
        caps = build_capabilities()
        assert "moi" in caps["parameter_conventions"]

    def test_canonical_gene_args_documented(self) -> None:
        caps = build_capabilities()
        conv = caps["parameter_conventions"]
        # gene_symbol is the single polymorphic gene identifier (accepts a symbol
        # OR an HGNC CURIE); the separate hgnc_id alias was consolidated into it.
        assert "gene_symbol" in conv
        assert "hgnc_id" not in conv

    def test_response_fields_document_new_fields(self) -> None:
        caps = build_capabilities()
        for field in (
            "matched",
            "citation_ref",
            "request_id",
            "field_errors",
            "cursor",
            "next_cursor",
            "received",
            "duplicates",
            "tool_defaults",
            "conflict_semantics",
        ):
            assert field in caps["response_fields"]
        # cursor is now general, not find_curations-only
        assert "all paged tools" in caps["response_fields"]["cursor"].lower()

    def test_research_use_resource_listed(self) -> None:
        caps = build_capabilities()
        assert "gencc://research-use" in caps["resources"]

    def test_capabilities_version_stable_vs_live_data(self) -> None:
        # Data-derived additions live outside the hashed static surface.
        assert build_capabilities()["capabilities_version"] == capabilities_version()
