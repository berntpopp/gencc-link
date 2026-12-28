# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.13.4] - 2026-12-28

### Fixed

- Include `Limited` and `Supportive` in supporting conflict tiers so `has_conflict` flags pairs combining `Limited`/`Supportive` with `Disputed Evidence`/`Refuted Evidence`/`No Known Disease Relationship`, evaluated live against existing snapshots (#152, Fixes #133).
- An OMIM id or disease title that covers several MONDO diseases (103 OMIM ids in the pinned release) returns `ambiguous_query` naming the candidates; it used to answer for one arbitrary disease and drop the others. In batches the item is listed in `unresolved` with reason `ambiguous`.
- An `offset` beyond SQLite's integer range is an empty page instead of `internal`.
- A failed or interrupted build no longer leaves the download validators behind, which made later refreshes report the old database as up to date; a missing local export is downloaded again.

### Changed

- Pin attested data release `data-gencc-320b2bd3b297d1f3` (GenCC export of 2026-12-20: 31,860 submissions, 6,138 genes, 8,447 diseases, 19 submitters; `gencc.sqlite.gz` sha256 `b2aec72c1cf33eb04a056fe2785a9af981685293702cc693cbb8fd6a6bb10373`).
- Adopt Deploy Contract Standard v1 in `docker/docker-compose.npm.yml` (literal `name: gencc-link`, `GF_IMAGE` with `GENCC_LINK_IMAGE` fallback, explicit `gencc-data` volume name, registry subnet `10.251.2.0/28`).
- Adopt `genefoundry-core` v0.2.1, refresh the dependency lock, and bump codeql-action to v4.39.7.

## [0.13.3] - 2026-12-03

### Changed

- Adopt `genefoundry-core` v0.2.0 (`ReadOnlySqlitePool` with 64 MiB `mmap_size`, build-time `finalize_readonly_db()` running `ANALYZE` + `PRAGMA optimize`, and `DataVersionHeaderMiddleware` emitting `X-GF-Data-Version`).

## [0.13.2] - 2026-12-03

### Changed

- Pin attested data release `data-gencc-1ee4befa8039c295` (GenCC export of 2026-11-29: 31,856 submissions, 6,145 genes, 8,445 diseases, 19 submitters; `gencc.sqlite.gz` sha256 `7f455a9f3374a3c908c4a33001e1c149a4e6798140169aaea91c722ffefc939e`).
- Add `gencc_link/data/pool.py` to `container-release.json` `data.image_allowlist`.

### Fixed

- Deep-copy `TTLCache` values on read and write so callers cannot mutate cached response payloads.
- Replace in-memory pair set loading in `find_assertions` with a correlated SQL `EXISTS` subquery against `submissions`, keeping SQL bind variables constant regardless of match-set size.
- Introduce a bounded SQLite read-only connection pool (`gencc_link/data/pool.py`) and release pooled service resources cleanly on app lifespan shutdown.
- Harden Docker/CI/conformance setup (pinned `python:3.14-slim` digest, explicit UID/GID `999` for `app`, `GENCC_LINK_ALLOWED_ORIGINS` in `docker-compose.npm.yml`, updated conformance suites).

## [0.13.1] - 2026-11-26

### Fixed

- `_meta.next_commands` and error messages no longer carry the caller's unvalidated input (GTS-CORE-TXT-04): not-found messages for `get_gene_curations`, `get_disease_curations`, `get_gene_disease_assertion`, `find_curations` and `resolve_identifier` name the parameter instead of echoing its value; a no-hit `search_genes`/`search_diseases`, an unresolved batch entry and a not-found recovery forward a caller value only when it has a gene-symbol/HGNC or MONDO/OMIM/Orphanet identifier shape, and otherwise point to `get_server_capabilities`; the cursor page step of a search is omitted when the query exceeds 200 characters or contains control/format characters.

## [0.13.0] - 2026-11-26

### Added

- Gene identifier forms: an Ensembl gene id or an NCBI Gene id, which the GenCC export does
  not carry, is rejected with `invalid_input` (`field`, `allowed_values`, and the hgnc-link
  call that converts it in `_meta.next_commands`) on `search_genes`, `get_gene_curations`,
  `get_gene_disease_assertion`, `find_curations` and `resolve_identifier`, instead of
  `not_found` or an empty page. `get_genes_curations` lists such an input under `unsupported`
  and still succeeds.
- `_meta.pagination.next_cursor` on every paged result (`null` on the last page and on tools
  that page by offset only).

### Changed

- `get_gene_disease_assertion`: the documented examples are BRCA2 and `MONDO:0012933`.

## [0.12.0] - 2026-11-26

### Changed

- **Breaking:** the primary payload key follows Response-Envelope Standard v1: a list result is
  `results` (was `genes`, `diseases` or `submitters`), with `headline`, `total` and the other
  siblings beside it; a single-record result (`get_gene_disease_assertion`,
  `resolve_identifier`, the capabilities and diagnostics tools) is one object under `result`.
- **Breaking:** `search_genes` and `search_diseases` accept `response_mode` `minimal` or
  `compact` only. `standard` and `full` returned the same payload as `compact`; the re-vendored
  behaviour gate rejects an advertised mode that does nothing.

### Added

- Provenance on every successful data result (Response-Envelope Standard v1.2): `_meta.source`
  (`gencc`), `_meta.data_version` (the GenCC run date of the export served) and
  `_meta.retrieved_at` (UTC time that export was taken). `_meta.gencc_release` is unchanged.
- The vendored envelope JSON Schema (genefoundry-envelope v1.2.0) validates every data tool's
  result in the test suite.

## [0.11.0] - 2026-11-19

### Added

- `resolve_identifier` miss returns `candidates` from the gene/disease search, typed per
  Response-Envelope 2a (`match_type` `all_terms`/`partial`, `score`, `match: "weak"`), with
  `get_*` on the top two first in `_meta.next_commands` (#130).
- A previous gene symbol (the symbol a GenCC submitter used) resolves when it maps to one gene;
  `resolve_identifier` echoes it as `resolved_from` (#130).
- A MONDO miss in `get_disease_curations` / `resolve_identifier` points at
  `mondo_get_disease_descendants` (grouping terms have no GenCC rows; their children may) (#130).
- Argument-validation errors log `mcp_arg_error tool= fields= types=` (names, never values) (#130).

## [0.10.4] - 2026-11-19

### Changed

- `get_gene_curations` / `get_genes_curations` descriptions lead "Single-gene lookup" / "Multi-gene batch" and point to each other.

## [0.10.3] - 2026-11-19

### Changed

- Tool descriptions lead with what each tool returns (D1, Tool-Schema Documentation v1.1).

## [0.10.2] - 2026-11-19

### Fixed

- `resolve_identifier` disease-name misses now point to Mondo, the fleet's disease front
  door (#125): GenCC carries one title per MONDO id, so a synonym or alternative name missed
  with only "Try search_diseases.". The `not_found` message and `_meta.next_commands` now
  name `mondo_resolve_disease(query=<same text>)` (alongside `search_diseases`) and say the
  MONDO id it returns can be passed back here or to `get_disease_curations`. A miss on a
  MONDO id is not sent back to Mondo. `kind='gene'` misses are unchanged.

## [0.10.1] - 2026-11-18

### Security

- An unknown JSON-RPC method name is no longer echoed in the METHOD_NOT_FOUND error `data`
  (MCP SDK 2 reflects it verbatim in both protocol eras); the not-found guard re-raises a
  fixed `-32601` without data, and the log scrub covers the SDK 2 runner/dispatcher lines
  (`mcp.server.runner`) that echo a caller-supplied method.

## [0.10.0] - 2026-11-18

### Changed

- Upgrade FastMCP 3.4 -> 4.2.2 and MCP SDK 1.x -> 2.x; supports the 2026-07-28 sessionless protocol era alongside the legacy handshake.
- Not-found reflection guard: the Layer-3 protocol backstop is ported to the SDK v2 handler registry (`get_request_handler` / `add_request_handler`); resource/prompt dispatch failures keep their fixed, input-free messages and now carry JSON-RPC code -32602 explicitly.
- Logging: `httpx2` / `httpcore2` loggers (FastMCP 4's HTTP stack) are suppressed to WARNING alongside `httpx` / `httpcore`.

## [0.9.2] - 2026-11-13

### Changed

- CI: re-pin the reusable container CI/release workflows to genefoundry-router v0.10.17 (`2cd86e3`), picking up the release recovery-path (v0.10.14), validate-config evidence-predicate (v0.10.16), and recovery attestation / GHCR tag-race / partial-rerun fixes (v0.10.17).
- CI: `astral-sh/setup-uv` 10.3.2 -> 10.3.3 and `github/codeql-action` 4.39.1 -> 4.39.3 (#116).

## [0.9.1] - 2026-11-13

### Fixed

- `/health` no longer re-hashes the whole served SQLite on every probe. The runtime-v1
  data identity is verified once and cached, keyed on the file's path, inode, size,
  mtime and the pinned digest; any stat change re-verifies (same approach as mgi-link).
  Repeated `/health` drops from ~35-40 ms to ~2 ms locally.

## [0.9.0] - 2026-11-13

### Changed

- **Data mode `upstream-live` -> `external-reference`** (genefoundry-router#63 option A). The
  container no longer downloads from thegencc.org at boot or refreshes in-app. A one-shot
  `gencc-data-init` service runs the new `gencc-link-data materialize-data`: it restores the
  pinned data release `data-gencc-d6a5392d2700f14d` (GenCC export of 2026-11-08, 30,376
  submissions) from this repository's GitHub releases, verifies the `gencc.sqlite.gz` and
  expanded SQLite SHA-256 and the schema, and atomically selects `/data/current`. The server
  mounts the volume read-only (`GENCC_LINK_DATA__DB_FILENAME=current/gencc.sqlite`).
- `/health` adds `release_identity.data_identity` (`expected` from the pin, `actual` re-proved
  from the served bytes); `container-release.json` adopts `data_identity_contract: runtime-v1`
  with the `immutable-bundle` smoke profile, so every release proves the data it serves.
- Data releases are no longer marked as the repository's "Latest" release.
- The SQLite snapshot uses a rollback journal instead of WAL so it can be served from a
  read-only mount.

### Added

- Data-release pipeline (genefoundry-router#63 option A): `gencc-link-data build --reproducible`
  pins `build_utc` to the export's `Last-Modified` and omits the build duration, so one upstream
  export always builds to the same SQLite bytes; `gencc-link-data package` writes the
  content-addressed `data-gencc-<sha16>` assets (gzip bundle, manifest, owner authorization,
  `SHA256SUMS`). `.github/workflows/data-release.yml` downloads the export once per weekly run
  and publishes through the owner-reviewed `data-release` environment.
- `release/data-authorization.json`: the repository owner's 2026-11-13 redistribution decision
  for the CC0 GenCC export, with the GenCC terms quote and the requested attribution.

### Removed

- `docker/entrypoint.sh` (boot-time `gencc-link-data refresh`), the `docker-compose.cron.yml`
  refresh sidecar, and `deploy/k8s/cronjob.yaml`. `make data` / `make data-refresh` remain for
  local development.

## [0.8.14] - 2026-11-13

### Changed

- CI: re-pin the reusable container CI/release workflows to genefoundry-router v0.10.14 (`bda1aca`), which fixes the release re-run/recovery path (genefoundry-router #277).

## [0.8.13] - 2026-11-11

### Security

- Fleet dependency sweep: fastmcp floor raised to >=3.4.10 (locked 3.4.11), joserfc 1.8.0,
  opentelemetry-api 1.45.2, filelock 4.2.10, virtualenv 21.15.6 (fixes the open Dependabot
  advisories on these packages); GitHub Actions pins refreshed (setup-python v7.1.0,
  setup-uv v10.3.2, codeql-action v4.39.1).

## [0.8.12] - 2026-10-28

### Fixed

- Re-release of 0.8.11: pin the router reusable workflows to genefoundry-router v0.10.10, whose
  refreshed control ledger lets the container release pass "Enforce fleet release controls" (0.8.11 was
  tagged but never published).

## [0.8.11] - 2026-10-28

### Security

- Authlib 1.9.1 (CVE-2026-96760 critical, CVE-2026-114615/114616 high) and dnspython 2.9.0
  (CVE-2026-114605 high); both transitive, lock-only bump.

## [0.8.10] - 2026-10-20

### Security

- certifi 2026.10.19: drops emSign root CAs whose intermediate CA keys were compromised (critical).

### Changed

- Unify on Python 3.14 (`requires-python`, ruff/mypy targets, CI single-version matrix, router reusable workflows v0.10.5); cancel superseded PR runs; Dependabot no longer proposes Python minor jumps.

## [0.8.9] - 2026-10-20

- Security: `mcp` 1.30.0 (fixes the open Dependabot medium-severity alert; lock floor was 1.28.1).
- Changed: consolidated Dependabot updates: fastapi, pydantic 2.14.1, pydantic-core 2.50.1, typer 0.27.3,
  typing-extensions 4.16.0, typing-inspection 0.4.4, orjson 3.13.0, librt 0.16.0, ast-serialize 0.13.1,
  mypy 2.4.0, pre-commit 4.7.0, ruff 0.17.1.
- Changed: GitHub Action pins `setup-uv` v10.3.0, `codeql-action` v4.38.3, `upload-artifact` v7.0.2.
- Changed: reusable container workflows pinned to `genefoundry-router` v0.10.4.

## [0.8.8] - 2026-10-03

- Update PyJWT to 2.15.0, AnyIO to 4.14.2, and virtualenv to 21.7.13.
- Consolidate the open grouped dependency and GitHub Actions updates, including gunicorn, orjson, pre-commit, pytest-mock, Ruff, setup-uv, and CodeQL.
- Refresh the pinned Python 3.14 base image and router v0.9.3 reusable container workflows.


## [0.8.7] - 2026-09-18

- Consolidated Dependabot dependency updates (pydantic 2.13.5, typer 0.27.2, ruff 0.16.8, mypy 2.3.1).
- Updated reusable workflow pins to `genefoundry-router` v0.9.1.
- Updated GitHub Action pins (`setup-uv` v10.1.0, `codeql-action` v4.38.0).
- Applied Debian package security upgrades in Dockerfile base and prepared stages.
- Configured Dependabot group updates.

## [0.8.6] - 2026-09-02

- Deploy: declare the image's numeric uid:gid in docker/docker-compose.npm.yml so the fleet
  controller can deploy the service; a guard test keeps `user` out of the release Compose files.

## [0.8.5] - 2026-09-01

- Corrected the observed upstream-live data identity to the 2026-08-30 GenCC
  capture (SQLite digest and release tag). The release remains unadopted and
  non-reproducible because the upstream source is mutable.
- Recorded capture-only provenance for the export validators, artifact hashes,
  size, schema, and row/entity counts. This evidence does not establish
  upstream authenticity.

## [0.8.4] - 2026-08-31

- Re-pinned the Python base image and all CI workflow dependencies to reviewed immutable revisions.

## [0.8.3] - 2026-08-10

Consolidated Dependabot maintenance release. No server or data-contract
behaviour change.

### Security

- Updated locked `cryptography` to 50.0.0, closing CVE-2026-69247 while
  retaining the fail-closed container vulnerability policy.

### Changed

- Updated FastAPI to 0.141.1, Uvicorn to 0.52.1, Typer to 0.27.1, FastMCP to
  the current 3.4.x release and Ruff to the current 0.16.x release.
- Re-pinned both reusable container workflows to reviewed router v0.7.4 and
  moved the workflow pin contract with them.

## [0.8.2] - 2026-07-30

CI now tests the interpreter the container actually ships. No runtime or
server behaviour change.

### Changed

- **The CI `quality` job now runs as a matrix over Python `3.12` and `3.14`.**
  `docker/Dockerfile` ships `python:3.14-slim`, but the unit and integration
  suites only ever ran on 3.12 — the image was exercised on 3.14 by
  `container-ci`/`conformance` while the test suite was not, so a 3.14-only
  stdlib or typing regression could have reached the published image uncaught.
  Both ends of the matrix earn their place: `3.12` is the declared
  `requires-python` floor and stays tested so the floor is not a false claim,
  and `3.14` is what ships. The coverage gate still runs once, on the 3.14 leg,
  so the matrix does not double CI time.

- `requires-python`, ruff `target-version` and mypy `python_version` are
  unchanged at `3.12`. Only the *tested* range widened; the supported floor did
  not move.

## [0.8.1] - 2026-07-30

Consolidated Dependabot sweep. No runtime dependency and no server behaviour changed;
every update is to CI tooling or the development toolchain.

### Changed

- Bumped pinned GitHub Actions: `actions/checkout` 7.0.0 -> 7.0.1,
  `actions/setup-python` v6 -> 7.0.0, `astral-sh/setup-uv` 8.3.2 -> 9.0.0. Each SHA was
  verified against the upstream tag ref, so the trailing `# vX.Y.Z` comment names the
  release the pin actually is. Neither major bump affects this repo: `setup-python` v7
  drops the unused `pip-install` input, and `setup-uv` v9 flips a `prune-cache` default
  that was never set.
- Bumped development dependencies `ruff` 0.15.22 -> 0.16.0 and `pre-commit` 4.6.0 -> 4.6.1.
- **Ruff's lint rule set is now declared in full (`select`) instead of extending Ruff's
  defaults (`extend-select`).** Ruff 0.16.0 grew its default set from 59 to 413 rules, which
  would otherwise have made an upstream default change into this repo's lint policy. The
  declared list is a superset of Ruff's pre-0.16 default, so the enforced policy is unchanged;
  adopting the new rule families remains a deliberate decision rather than a side effect of a
  dependency bump.

## [0.8.0] - 2026-07-15

MCP contract hardening (issue #40). Behaviour Conformance v1 gate is now CONFORMANT
(0 fail, 0 UNGATED); tool-schema documentation is 100% (was 17%); tool surface dropped
from ~7,784 to ~4,211 tokens.

### Changed

- Re-vendored the behaviour conformance gate from genefoundry-router `56db958`
  (`docs/conformance/behaviour.py` blob `c69801687`) so live MCP contract checks
  treat not-found example probes as inconclusive and keep empty auxiliary objects from hiding counted rows.

### Fixed

- **`find_curations` emitted an uncallable `next_commands` step (D1).** It targeted
  `get_gene_disease_assertion` with a `gene` argument that tool does not accept
  (`additionalProperties: false`), so the server's own recommended next step was rejected
  with `invalid_input`. Every emitted affordance now matches the target tool's real schema,
  guarded by a new schema-derived regression test.
- **Silently-empty filters (Response-Envelope v1.1).** An unresolvable `find_curations`
  gene/disease filter now returns `not_found` instead of `success: true` with zero rows; an
  out-of-vocabulary `classification`/`submitter` **item** (array vocabularies) is rejected
  with `invalid_input` rather than matching nothing.
- **Blank filter values no longer browse the whole catalog.** A `find_curations` filter passed
  as a blank string (`gene_symbol=" "`, `disease=""`, whitespace `moi`) or an empty list
  (`classification=[]`, `submitter=[]`) now returns `invalid_input` — only an *omitted* filter
  browses. Previously a blank value silently degraded to an unfiltered browse.
- **`find_curations` filter schemas now match the runtime vocabulary.** `submitter` and `moi`
  advertise a data-derived item `enum` (the live roster), and `classification` is validated
  **case-insensitively** (so `["definitive"]` is accepted, matching the description) while still
  advertising the canonical-case enum — the schema is aligned with the runtime in both directions.
- **Zero-hit `search_genes`/`search_diseases` now carry a `headline` (D3),** matching the
  documented response contract.
- **`get_server_capabilities.token_cost_hints` were inaccurate/incomplete (D5):** corrected
  the capabilities-doc size (~11kB) and added hints for `find_curations`, `search_diseases`,
  `get_disease_curations`.
- **`isError` on every error envelope.** A structured error now sets the MCP `isError: true`
  flag on the wire (via the tool middleware) while retaining the structured envelope, so a
  client branching on `isError` sees the failure.

### Changed (breaking)

- **`error_code` is now the closed six-value enum** (`invalid_input`, `not_found`,
  `ambiguous_query`, `upstream_unavailable`, `rate_limited`, `internal`). `internal_error` ->
  `internal`, `data_unavailable` -> `upstream_unavailable`, `untrusted_text_limit_exceeded`
  -> `invalid_input`.
- **Gene tools take a single polymorphic `gene_symbol`** (accepts an approved symbol OR an
  HGNC CURIE); the separate `hgnc_id` parameter was consolidated into it.
- **`find_curations` with no filters now browses the catalog** (paged) instead of returning
  `invalid_input`.
- **`search_genes`, `search_diseases`, `get_disease_curations`, `resolve_identifier` require
  their primary argument** (`query`/`disease`/`query`) — the misleading empty-string default
  was removed. Cursor continuations carry the required field alongside the cursor.
- **`resolve_identifier` dropped the `identifier` alias.** `query` is the single required
  argument; passing `identifier` now returns `invalid_input` (unknown argument).

### Schema & surface

- Every input property now carries a `description`; every required and array property carries
  `examples`; `classification` and `kind` are declared `Literal` enums (S1–S4).
- `outputSchema` is suppressed (`output_schema=None`) and `dereference_schemas=False`;
  `structuredContent` is unaffected. Canonical `_meta.pagination` (`total_count` + boolean
  `has_more`) is emitted on every paged collection.
- Vendored `tests/conformance/behaviour.py` + `test_behaviour_v1.py` from the router and wired
  the behaviour probe into `conformance.yml`.

## [0.7.7] - 2026-07-14

### Fixed

- **The release workflow's production Compose check never supplied the image pin it fails
  closed without**, so it errored on every release since the prod overlay started requiring
  a digest-addressed image. It now passes a placeholder reference, so the step checks what
  it is meant to check: that the production Compose model is valid.

## [0.7.6] - 2026-07-14

### Changed

- **The NPM deployment pulls the released image instead of building from source.**
  `docker/docker-compose.npm.yml` carried `build:`, so a deploy rebuilt the image on the
  server even though CI had already published an attested, digest-addressable image to
  GHCR — the released image was never consumed. It now requires `GENCC_LINK_IMAGE` pinned
  to a digest and fails closed when it is unset. Nothing else in the overlay changed:
  `container_name` (NPM routes to it), the Compose project name (it names the volumes),
  the healthcheck and its long first-boot `start_period`, networks, the `gencc-data`
  volume and `command` are all preserved, so the deployed topology and the ~24MB SQLite
  database it carries are untouched.

## [0.7.5] - 2026-07-13

### Build

- Re-pin the central container CI and release callers to the fixed GeneFoundry
  release standard (`86b11f7`), which states the declared data contract in the
  signed release evidence. Previously the reusable workflow hardcoded a
  `data-independent` contract and `data_requirements: {"mode":"none"}`, so this
  service published a signed manifest claiming it bound to no data at all while
  its configuration declares `data-bound` / `upstream-live`. The signed manifest
  now states the real `upstream-live` mode, release tag, and digest, and carries
  `reproducible_rollback: false`. No runtime or MCP surface changes. Research use
  only; not for clinical decision support.

## [0.7.4] - 2026-07-13

### Build

- Re-pin the central container CI and release callers to the fixed GeneFoundry
  release standard (`58d011d`), which corrects seven latent defects in the
  reusable workflows. No runtime or MCP surface changes. Research use only; not
  for clinical decision support.

## [0.7.3] - 2026-07-13

### Security

- Adopt the GeneFoundry router container-release standard with SHA-pinned
  reusable CI/release callers, typed release configuration, digest-only
  production Compose, complete OCI labels, and code-only image content policy.

## [0.7.2] - 2026-07-11

### Security

- **Guard the FastMCP-core not-found reflection surface.** FastMCP core (pinned
  `>=3.4.4,<4.0.0`) reflected the caller's OWN requested tool name, resource URI,
  or prompt name -- with any control/zero-width/bidi/NUL code points -- back to
  the caller and to logs BEFORE backend middleware ran (an unknown-tool
  `Unknown tool: '<name>'` result, an unknown-resource `Unknown resource: '<uri>'`
  JSON-RPC error, an `Unknown prompt: '<name>'` error, and `Tool cache miss` /
  `Handler called` / `Failed to validate request` log lines). A new
  `gencc_link/mcp/notfound_guard.py` closes it with fixed, input-free messages
  built from constants only: a registry preflight in `on_call_tool` (unknown tool
  -> fixed name-free `not_found` envelope, no `_meta.tool` echo), a fixed URI-free
  `on_read_resource` boundary, an outermost protocol-handler backstop for the
  unknown-tool return path and the unknown-prompt/resource dispatch errors, and a
  validation-log scrub filter attached to the FastMCP/MCP-SDK loggers (and their
  non-propagating handlers) so no caller-supplied name/URI reaches a log sink.
  Caller self-reflection surface (lower risk than upstream injection); research
  use only.

## [0.7.1] - 2026-07-11

### Security

- **Defense in depth: caller-visible error messages and diagnostics are
  sanitized and severed of exception detail.** Every error-envelope
  `message`/`field_errors` and diagnostics string is stripped of the fence's
  forbidden control/zero-width/bidi/NUL code points; upstream API error-body
  text is never echoed into an MCP message (download/quota errors surface fixed,
  body-free messages), and the pydantic argument-validation frame maps the error
  type to a fixed reason with a redacted field name instead of echoing the
  rejected input. The refresh `last_error` surfaced by `get_gencc_diagnostics`
  is stored as a fixed classification (`quota_exceeded`/`download_failed`/
  `internal_error`) rather than `str(exc)`, and the FastMCP validation log no
  longer records raw caller input. Research use only.

## [0.7.0] - 2026-07-11

### Security

- **BREAKING -- `get_gene_disease_assertion`'s `submissions[].notes` is now a
  typed `untrusted_text` object.** Response-Envelope Standard v1.1
  untrusted-content fencing: a submitting organization's free-text intake
  note (only present at `response_mode=full`) is emitted as
  `{kind: "untrusted_text", text, provenance: {source, record_id,
  retrieved_at}, raw_sha256}` instead of a bare string, so hosts/models treat
  retrieved GenCC prose as typed evidence data, never as instructions. A
  missing note stays `null` rather than being wrapped. Defense in depth;
  research use only, mirrors upstream GenCC disclaimers. Consumers reading
  `submissions[].notes` as a plain string must update to read `.text`.
- Added `gencc_link/mcp/untrusted_content.py` (copied byte-identical from the
  released `pubtator-link` reference) plus a limits helper
  (`enforce_untrusted_text_limits`) enforcing the v1.1 ceilings (2 MiB/object,
  128 objects, 8 MiB total) as an explicit `untrusted_text_limit_exceeded`
  error, never a masked `internal_error`.

## [0.6.1] - 2026-07-10

### Security

- Harden GenCC export acquisition with redirect rejection, configurable
  Content-Length and streamed-byte limits, a monotonic deadline, same-directory
  atomic replacement, and preservation of the previous valid export on failure.

## [0.6.0] - 2026-07-10

### Security

- Replace the disabled FastMCP Host/Origin protection with strict validation on
  the outer ASGI application and the native MCP transport. Untrusted Host values
  are rejected across root, health, and MCP routes; browser Origin values must be
  same-origin or explicitly approved.
- Reject wildcard Host patterns and declare the production proxy hostname and
  loopback health-check Host explicitly in the supplied Compose profiles.

### Changed

- **BREAKING -- proxy Host configuration.** Custom reverse-proxy deployments must
  add their exact public hostname to `GENCC_LINK_ALLOWED_HOSTS`. JSON lists are
  accepted; the safe default permits only localhost and loopback addresses.

## [0.5.4] - 2026-07-10

### Fixed

- Preserve the structured `invalid_input` MCP envelope with FastMCP 3.4.4 by unwrapping only
  framework validation errors whose cause is a Pydantic argument-validation failure. Unrelated
  FastMCP validation errors continue to propagate instead of being misclassified.

### Build

- Upgrade FastMCP to 3.4.4, Uvicorn to 0.51.0, Ruff to 0.15.21, mypy to 2.2.0, and the
  `astral-sh/setup-uv` workflows to the immutable v8.3.2 commit.

## [0.5.3] - 2026-07-07

### Security

- **CORS credentials are now forced off.** This backend is unauthenticated by design
  (no cookies or session), so CORS credentials are meaningless; the `allow_credentials`
  default is now `False` and the middleware always installs with credentials disabled.
  The dangerous wildcard-origin + credentials combination now fails loud at startup
  (`RuntimeError`) instead of being silently downgraded, tightening the Container
  Hardening Standard v1 posture.

## [0.5.2] - 2026-07-03

### Fixed

- **MCP `serverInfo.version` now advertises the package version.** The `initialize`
  handshake previously reported the FastMCP framework version (`3.4.2`) because the
  `FastMCP(...)` constructor was created without a `version=` argument; it now passes
  the metadata-derived `gencc_link.__version__`, so `serverInfo.version` matches
  `/health` and the installed package version. Added a single-source guard
  (`tests/unit/test_version_single_source.py`) tying `pyproject` -> installed metadata
  -> `__version__` -> `serverInfo.version` to one value.

## [0.5.1] - 2026-06-29

### Security

- Adopt GeneFoundry Container & Deployment Hardening Standard v1: digest-pinned base
  image, new `.dockerignore`, `prod` overlay now sets a read-only rootfs + tmpfs with
  writes confined to the `/app/data` database volume (closing the prior `read_only`
  gap), CORS no longer combines wildcard origins with credentials, and a CI container
  scan (Trivy) + SBOM workflow.

## [0.5.0] - 2026-06-15

Adopts the **GeneFoundry Tool-Naming & Normalization Standard v1** (issue #3) and
lands two dependency bumps. See
`docs/superpowers/specs/2026-06-15-tool-naming-standard-v1-design.md`. All 12 tool
names were already compliant (canonical verbs, unprefixed, <=50 chars), so this
release adds the guardrail, aligns argument names to the fleet canon, and
documents the gateway namespace.

### Changed

- **BREAKING -- fleet-canonical gene arguments.** `get_gene_curations`,
  `get_gene_disease_assertion`, and `find_curations` no longer accept `gene`. Pass
  `gene_symbol` (approved symbol, e.g. `SKI`) **or** `hgnc_id` (HGNC CURIE, e.g.
  `HGNC:10896`) instead -- exactly one is required on the first two tools; at most
  one acts as a filter on `find_curations`. There is no deprecation alias (the
  project is pre-1.0). Batch `get_genes_curations` keeps its polymorphic `genes`
  list (symbols or HGNC CURIEs; no fleet-canon plural exists). `_meta.next_commands`
  and error-recovery commands now emit `hgnc_id` for resolved identifiers.
- `parameter_conventions` in the capabilities surface documents `gene_symbol` /
  `hgnc_id` in place of `gene` (this changes `capabilities_version`).

### Added

- **Tool-Naming Standard v1 CI guard** (`tests/test_tool_naming.py`): asserts
  every registered tool name matches `^[a-z0-9_]{1,50}$`, starts with a canonical
  verb (`get`/`search`/`list`/`resolve`/`find`/`compare`/`compute`, plus the
  documented action-verb exceptions), and carries a domain tag -- mirroring
  `genefoundry-router`'s `check_leaf_name` so the gateway and every leaf agree.
- **README "GeneFoundry federation" section** documenting the `gencc` gateway
  namespace token, the `serverInfo.name`, the unprefixed-leaf policy, and the
  canonical argument names.

### Build

- `uvicorn[standard]` floor raised to `0.49.0`; `mcp[cli]` floor raised to
  `1.27.2` (`uv.lock` regenerated; supersedes dependabot PR #2).
- Docker base image bumped `python:3.12-slim` -> `python:3.14-slim`; trove
  classifiers advertise Python 3.14 (supersedes dependabot PR #1).

## [0.4.0] - 2026-06-12

Consumer-uplift release (target >9.5/10): resolves every finding in the fresh
v0.3.0 consumer assessment (`docs/mcp-consumer-assessment-v0.3.0.md`, scored
9/10) — see `docs/superpowers/specs/2026-06-12-mcp-consumer-uplift-v0.4.0-design.md`.
No functional bugs were found; the changes are token-efficiency, paging
consistency, message accuracy, and documentation completeness.

### Changed

- **Full-mode payload de-duplication (the biggest token win).**
  `get_gene_disease_assertion` full mode no longer emits a pair-level union
  `pmids` (it triplicated per-submitter PMIDs), and the raw `submissions[]` array
  is slimmed to raw-extras only (`sgc_id`, `notes`, original disease ids,
  `version_number`, `submitted_run_date`, per-row classification/MOI/PMIDs) — the
  harmonized fields and pair-constant disease identity now come from
  `submitters[]`/the parent. `get_gene_curations`/`get_disease_curations` full
  mode likewise drop the per-pair union `pmids`. Correlate a submission row to a
  submitter via `submitter_title`. (Assessment Part-1 #1, Part-2 #5)
- **Error envelopes carry `citation_ref` only** — no verbatim
  `recommended_citation` and no `citation_short` (an error has no claim to cite).
  `data_license` is now emitted in per-call `_meta` only in `full` mode (it is
  session-invariant, already in `citation_short` and the capabilities contract);
  `unsafe_for_clinical_use` still rides every envelope. (Part-1 #2/#3, Part-2 #6)

### Added

- **Uniform refresh-safe paging.** `search_genes`, `search_diseases`,
  `get_gene_curations`, and `get_disease_curations` now accept a release-bound,
  opaque `cursor` and mint `truncated.next_cursor` (surfaced as the first
  `_meta.next_commands` entry), matching `find_curations`. A cursor minted under a
  prior GenCC release is rejected as `invalid_input` so a weekly refresh can't
  silently skip or duplicate rows mid-sweep. Batch `get_genes_curations` /
  `get_diseases_curations` remain non-paged. (Part-2 #4)
- **Batch dedup observability.** `get_genes_curations` / `get_diseases_curations`
  echo `received` (raw input length) and a `duplicates[]` block of folded values;
  the headline notes folding. (Part-2 #2)
- **Capabilities documentation.** `tool_defaults` (per-tool default
  `response_mode`), `conflict_semantics` (supporting/against/excluded tiers),
  annotated `error_codes` (`operational_only` flags for ingest/quota-only codes)
  plus a back-compat `error_codes_list`, and a reachable `ambiguous_query_example`.
  (Part-1 #5, Part-2 #7, #8)

### Fixed

- `resolve_identifier` not-found message now reflects the `kind` scope
  ("…to a GenCC disease." for `kind='disease'`), not always "gene or disease".
  (Part-2 #1)
- `resolve_identifier` rejects conflicting `query`/`identifier` aliases with
  `invalid_input` instead of silently dropping `identifier`. (Part-2 #3)

### Internal

- Shared `decode_paged_cursor` (release-stale rejection) in `services/cursor.py`;
  `find_curations` refactored onto it. Pure batch hygiene extracted to
  `services/batch.py` to keep `gencc_service.py` under the 600-line cap.

## [0.3.0] - 2026-06-12

Consumer-uplift release: resolves every finding in `docs/MCP-ASSESSMENT.md`
(scored 9/10) — see `docs/superpowers/specs/2026-06-12-mcp-consumer-uplift-9.5-design.md`.

### Fixed

- `get_gene_disease_assertion` `minimal` mode is now summary-only; verbosity is
  strictly `minimal <= compact <= standard <= full` (was `compact < minimal ==
  standard`). (D1)
- Argument-validation failures (invalid `response_mode`, unknown argument names)
  now return the structured `invalid_input` envelope with `error_code`,
  `field_errors`, and `next_commands` instead of a raw Pydantic/JSON-RPC dump,
  via a new `InputValidationMiddleware`. (D2a)
- Every `invalid_input` envelope now carries `_meta.next_commands` (empty query,
  >20 batch, bad offset, no-filter `find_curations`). (D2b)
- Case-insensitive, multi-suggestion "did you mean" filter hints; `moi="Recessive"`
  now surfaces `Autosomal recessive` rather than `X-linked recessive`. (D6)

### Added

- `find_curations` opaque, release-bound pagination `cursor` + `truncated.next_cursor`;
  the page-forward continuation is the first `_meta.next_commands` entry, so large
  sweeps are autonomous and refresh-safe (a stale cursor is rejected, not silently
  skipped/duplicated). (D3, D4)
- `resolve_identifier` accepts `identifier` as an alias for `query`.
- Capabilities/reference now document `field_errors`, `cursor`/`next_cursor`, the
  `ambiguous_query` trigger, and the `gencc://research-use` resource. (D5, D6)

### Changed

- Token efficiency: `standard` mode now uses `citation_ref` + `citation_short`
  (cite-by-ref); the verbatim `recommended_citation` is reserved for `full` mode.
  No information loss — the full citation stays at `gencc://citation`.

## [0.2.0] - 2026-06-12

### Changed

- **BREAKING:** renamed the gene-disease output field `consensus_classification`
  to `strongest_classification` — it is the highest-rank assertion, not an
  agreement measure (assessment F3). The SQLite column is unchanged; the rename is
  at the model/mapping/shaping boundary, and `has_conflict` / `min_classification`
  carry the disagreement and range.
- Multi-result `search_genes` / `search_diseases` headlines now summarize the set
  ("2 genes match 'COL': COL1A1, COL2A1") instead of naming only the first hit (F1).
- `_meta.next_commands` now fans out across every resolved entity on multi-result
  and batch responses (capped at 5), keeping the unresolved-recovery hint as an
  addition rather than the only entry (F2).
- `minimal` mode keeps `n_submitters` so the headline's submitter count matches the
  structured payload (F6).

### Added

- **Consumer-uplift (assessment `docs/mcp-consumer-assessment.md`, target >9.5/10):**
  - Typed `outputSchema` on all 12 tools — FastMCP now validates every structured
    response against it; clients can validate/introspect field shapes (F4).
  - `submitted_as_date_iso` (normalized ISO-8601 date) alongside the verbatim
    `submitted_as_date` in standard/full (F5).
  - `_meta.citation_short` one-line attribution stub in minimal/compact so a
    sourced answer can be cited without a round-trip (F7).
  - Reachable `ambiguous_query`: `resolve_identifier(kind='auto')` now errors when a
    query matches both a gene and a disease, with disambiguation recovery commands.
- **Batch curation tools** (closes `MCP-UX-ASSESSMENT.md`, target >9.5/10):
  - `get_genes_curations(genes=[...])` / `get_diseases_curations(diseases=[...])`
    collapse multi-entity questions into a single call (max 20; per-entity limit;
    partial-failure `unresolved` list — a single bad input never drops the rest).
  - `find_curations` gains an `ids_only` mode returning just
    `{gene_curie, disease_curie}` pairs for near-zero-token paging.
  - `get_gencc_diagnostics` echoes `server_version` + `capabilities_version` as a
    near-zero-token drift probe (re-fetch the full capabilities doc only on change).
- **MCP evaluation hardening** (closes `docs/mcp-evaluation.md`, target >9.5/10):
  - `find_curations` **validates** `classification`/`submitter`/`moi`: out-of-vocabulary
    or wrong-case values return `invalid_input` with the accepted set + a "did you
    mean" hint instead of a misleading empty result. `submitter`/`moi` valid-sets
    are data-derived (so GenCC's own quirky titles like `"Y-linked inheritance"`
    are accepted); `classification` uses the controlled vocabulary.
  - Each submission-filtered `find_curations` row carries a `matched` field naming
    the triggering submission(s).
  - **Error envelopes** now include `_meta.next_commands` recovery steps (e.g. a
    `not_found` hands back the matching `search_*` call); zero-result searches
    propagate the original query instead of an empty one.
  - Capabilities exposes data-derived `inheritance_modes`, `data_notes`, an `moi`
    convention, and documents `matched`/`citation_ref`/`request_id` response fields.
  - Every `_meta` carries `request_id` + `elapsed_ms`; `minimal`/`compact` drop the
    redundant parent id from list rows and use a cacheable
    `_meta.citation_ref = "gencc://citation"` instead of the full citation.
  - `get_gencc_diagnostics` reports daily download-quota headroom
    (`used_today` / `daily_quota` / `remaining`).
- **Data lifecycle**: build the database once on container startup (idempotent
  entrypoint running `gencc-link-data refresh`), then refresh it on a schedule.
- **In-app refresh scheduler** (dependency-free asyncio loop, unified/http only)
  that runs a conditional refresh every `GENCC_LINK_DATA__REFRESH_INTERVAL_HOURS`
  (default 24) and **hot-reloads** the running server on change.
- **Hot reload**: the read path reopens the SQLite connection when the database
  file is atomically swapped, so any builder (in-app, cron sidecar, k8s CronJob,
  host cron) is picked up live with no restart.
- **Cross-process build lock** (`flock`) so concurrent builders never clobber or
  waste download quota; `ensure_database` uses double-checked locking.
- `rebuild` now returns a `RebuildResult` (`changed` / `not_modified`).
- Deployment artifacts: container entrypoint, `docker-compose.cron.yml`
  (refresh sidecar), `deploy/k8s/` (initContainer Deployment + CronJob), and
  [`docs/data-lifecycle.md`](docs/data-lifecycle.md).
- Refresh status surfaced in `get_gencc_diagnostics`.

### Changed

- **`find_curations` latency**: the access path is rewritten so cost is bounded by
  page size, not match-set size. The flagged ~59 ms outlier (a `gene_disease` full
  scan) drops to ~7.5 ms for the documented workflow; broad single-filter queries
  drop to ~7-12 ms. Covering submission indexes
  (`idx_sub_classification` / `idx_sub_submitter_title` / `idx_sub_moi_nocase`)
  make resolving the matching pairs an index-only scan. No `schema_version` bump
  (indexes do not change results); the query helpers moved to
  `gencc_link/data/find.py`.
- Docker image builds the database in the entrypoint and sets
  `AUTO_BOOTSTRAP=false`, so the request path never triggers a lazy build.

## [0.1.0] - 2026-06-12

### Added

- Initial release of GenCC-Link, an MCP + FastAPI server for Gene Curation
  Coalition (GenCC) gene-disease validity data.
- Local **SQLite + FTS5** store built from the weekly GenCC bulk export (new
  format), with full-text search over gene symbols and disease titles.
- **Ingest pipeline** with conditional download (ETag / `Last-Modified`),
  daily-quota awareness, streaming TSV parsing, build-time aggregation, and an
  atomic build into `data/gencc.sqlite`; exposed via the `gencc-link-data`
  console script (`build` / `refresh` / `info`).
- **Consensus and conflict detection** per gene-disease pair: a consensus
  classification from ranked submitter assertions, and a conflict flag when
  supporting (Definitive / Strong / Moderate) and against (Disputed / Refuted /
  No Known Disease Relationship) assertions coexist.
- **10 MCP tools**: `get_server_capabilities`, `get_gencc_diagnostics`,
  `search_genes`, `search_diseases`, `get_gene_curations`,
  `get_disease_curations`, `get_gene_disease_assertion`, `find_curations`,
  `list_submitters`, and `resolve_identifier`.
- Token-efficient `response_mode` shaping (minimal / compact / standard / full),
  plain-English headlines, `_meta.next_commands` chaining, and a verbatim
  recommended citation.
- `gencc://` MCP resources: `capabilities`, `usage`, `reference`, `license`,
  `citation`, and `research-use`.
- **Three transports** (`unified`, `http`, `stdio`) via a single
  `UnifiedServerManager`; console scripts `gencc-link`, `gencc-link-mcp`, and
  `gencc-link-data`.
- FastAPI surface with `/health` (data-status aware), `/`, and OpenAPI docs.
- Optional auto-bootstrap: the server builds the database on first use when
  `GENCC_LINK_DATA__AUTO_BOOTSTRAP=true` (default).
- Docker multi-stage build (non-root `app` user), Compose dev and production
  overlays with a persistent `gencc-data` volume, CI and release workflows,
  Dependabot config, and project documentation.

[0.1.0]: https://github.com/berntpopp/gencc-link/releases/tag/v0.1.0
