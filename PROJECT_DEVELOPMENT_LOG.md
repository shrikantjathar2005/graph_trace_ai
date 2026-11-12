# GraphTrace AI — Project Development Log

## Project Status

Current Milestone: Milestone 4.1.1 (Java AST Extraction & Deterministic Identity) — Verified  
Status: Completed (409 tests collected, 353 passed, 56 skipped, 0 failures, 0 warnings)  
Budget Constraint: ₹0 (Zero-Cost Policy strictly enforced)  
Last Updated: 12 November 2026  

---

## Development History

### Entry 033 — Milestone 4.1.1: Java AST Extraction & Deterministic Identity Implementation
Date: 12 November 2026  
Status: Completed  
Objective:
Implement the first Java parsing milestone using the finalized architecture and tree-sitter Java grammar. Extend the common domain models in `src/parsers/models.py` without parallel packages. Implement deterministic Java entity IDs and canonical erased signatures complying with JLS §§4.6, 8.4.1, 8.4.2 in `src/parsers/java/identity.py`. Implement `JavaAstParser` conforming to the `LanguageParser` interface in `src/parsers/java/ast_parser.py`. Create unit tests in `tests/unit/parsers/java/` and protect regression baselines.

Implementation Summary:
1. Environment & Grammar Provenance:
   - Python 3.14.2 on Darwin Apple Silicon.
   - Verified runtime: `tree-sitter==0.26.0`, `tree-sitter-java==0.23.5`.
   - Verified package distribution version reporting via `importlib.metadata.version()`.
   - Pinned `tree-sitter-java==0.23.5` in `requirements.txt`.
2. Common Domain Model Extensions (`src/parsers/models.py`):
   - Preserved backward compatibility for existing Python AST parser.
   - Introduced immutable structured types:
     * `AnnotationLiteralValue`: String, integer, float, boolean, enum constant, class literal.
     * `AnnotationArrayValue`: Array of annotation values.
     * `ExtractedAnnotation`: Immutable annotation model with source coordinates and raw text.
     * `ExtractedField`: Structured class field metadata (avoiding graph node bloat).
     * `ExtractedRecordComponent`: Explicit Java 14+ record components.
     * `DeclaredParameter`: Detailed parameter signature metadata (modifiers, annotations, declared type, canonical type, is_varargs, generic_bound).
   - Extended `ExtractedClass`: `declaration_kind` (`class`, `interface`, `enum`, `record`), `modifiers`, `type_parameters`, `implemented_interfaces`, `annotations`, `fields`, `record_components`.
   - Extended `ExtractedMethod`: `is_constructor`, `canonical_parameters`, `declared_parameters`, `type_parameters`, `modifiers`, `annotations`, `throws_declarations`, `is_synthetic`.
   - Extended `ExtractedImport`: `is_static`, `is_wildcard`.
   - Extended `ExtractedCallSite`: `method_name`, `receiver_expression`, `argument_count`.
3. Java Identity Builder (`src/parsers/java/identity.py`):
   - Implemented `normalize_type_to_canonical()`:
     * Erases type arguments (`List<String>` -> `List`).
     * Erases type variables using leftmost bounds (`<T extends Number>` -> `Number`, unbounded `<T>` -> `Object`).
     * Converts varargs to array (`T...` -> `T[]`) while preserving `is_varargs=True`.
     * Excludes return types from method signatures per JLS §8.4.2.
   - Implemented `build_java_class_id()` and `build_java_class_symbol_key()`.
   - Implemented `build_java_method_id()` and `build_java_method_symbol_key()` with deterministic disambiguation `#index` for duplicate signatures in malformed source code.
4. Java AST Parser (`src/parsers/java/ast_parser.py`):
   - Subclasses `LanguageParser` (`language_name="java"`, matches `.java` files).
   - Extracts package declarations, single/wildcard/static imports, classes, interfaces, enums, records, explicit methods/constructors, fields, record components, annotations with complex arguments, and syntactic call sites.
   - Distinguishes record components from explicit fields; compiler-generated record accessors are not synthesized with fake coordinates.
   - Preserves 1-based source coordinates and handles per-file syntax errors without crashing repository parsing.
5. Unit Testing & Verification:
   - Added 19 comprehensive unit tests in `tests/unit/parsers/java/`:
     * `test_java_identity.py`: Primitive overloads, varargs, arrays/multidimensional arrays, generic erasure, bounded type variables, constructor overloads, collision disambiguation, nested class identities.
     * `test_java_ast_parser.py`: Packages, single/wildcard/static imports, multiple top-level declarations, nested/inner classes, interfaces with default methods, enums, records with components and custom methods, method/constructor overloads, generics with bounds and visibility, fields, annotations (positional, named, array, nested, enum, class literal), call sites (direct, attribute, constructor), syntax error resilience, multi-file error isolation.
   - Regression Verification: All 334 existing unit tests and 19 new Java parser unit tests pass (total 353 passed, 56 live integration skipped without running server). Existing Python AST parser behavior completely preserved.

---

## Development History

### Entry 030 — Post-Implementation Validation: Archive Preflight Security, Lockfile Preservation, and Configuration Compatibility
Date: 12 November 2026  
Status: Completed  
Objective:
Perform comprehensive post-implementation correctness and reliability audit of commit 814d2ac. Audit directory/file exclusions, preserve dependency lockfiles and repository configurations, evaluate archive-entry heap memory safety before `ZipFile.infolist()` parsing, test dual-limit configuration compatibility, validate synthetic 13,358-entry archive performance, and verify workspace state isolation.

Audit & Remediation Summary:
1. Exclusion Audit & Lockfile Preservation (`src/domain/models.py`):
   - Audited all entries in `ignored_directories` and `ignored_file_names`.
   - Classified items into: (a) Definitely generated/disposable, (b) Dependency/cache directories, (c) Potentially meaningful source/config, and (d) Configurable exclusions.
   - Removed dependency lockfiles (`package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `poetry.lock`) and useful configuration files (`.gitignore`, `.gitattributes`, `.editorconfig`, `.pylintrc`) from default `ignored_file_names`. Default exclusions now solely target desktop OS metadata junk (`.DS_Store`, `Thumbs.db`).
2. Archive-Entry Memory Safety & Central Directory Preflight (`src/services/zip_extractor.py`):
   - Identified that `zipfile.ZipFile(path)`'s `__init__` reads the central directory table and eagerly instantiates a `ZipInfo` Python object for every single entry into memory (`filelist` and `NameToInfo`) before `infolist()` is returned. For an archive with millions of entries, this would allocate hundreds of megabytes in heap RAM.
   - Discovered that spoofed EOCD declared entry counts do not bound `ZipFile`, which loops until `total >= cd_size`.
   - Implemented `_preflight_check_central_directory(zip_path, archive_size)`:
     * Parses End-of-Central-Directory (EOCD and ZIP64 EOCD via standard library `zipfile._EndRecData`) reading only trailing bytes.
     * Validates declared entry count $\le \text{max\_archive\_entries}$.
     * Bounds central directory size and verifies offset within file bounds.
     * Executes fast bounded preflight jump scan through 46-byte record headers without decoding filenames or allocating `ZipInfo` objects, aborting immediately if actual entry count exceeds `max_archive_entries`.
3. Configuration Compatibility & Validation (`src/domain/models.py`):
   - Validated dual-limit behavior: `max_accepted_files` is canonical and authoritative over legacy `max_file_count` when conflicting values are passed.
   - Synchronized alias when either is passed in isolation or both with identical values.
   - Enforced `gt=0` constraints on all size, count, ratio, and chunk parameters.
   - Enforced invariant: `max_archive_entries` cannot be less than `max_accepted_files`.
4. Empirical Validation of 13,358-Entry Archive:
   - Evaluated 13,358-entry synthetic benchmark repository (10,000 `.git/objects/`, 3,300 `node_modules/`, and 58 project files).
   - Extracted cleanly in **0.09s**, accepted 56 files, ignored 13,302 noise items. Zero ignored entries written to disk; lockfiles and configs preserved.
   - Explicitly noted that the original uploaded user file was unlinked during route cleanup, so actual-archive verification on that exact file remains pending.
5. Workspace State Verification (`public/app.js`, `public/index.html`, `public/styles.css`):
   - Verified 6 discrete workspace states: `live`, `connected_no_snapshot`, `ingesting`, `ingestion_failed`, `degraded`, `offline`.
   - Verified that sample data (6 entities, 5 relationships) is explicitly labeled as illustrative demo preview and never claims live intelligence.
   - Confirmed only Python AST analysis is supported (no Java / Spring Boot parser claims).
6. Testing:
   - Added unit tests for central directory preflight guards, spoofed EOCD detection, and corrupted CD offsets in `tests/unit/test_zip_extractor.py`.
   - Added unit tests for all 5 configuration compatibility cases in `tests/unit/test_ingestion.py`.
   - Added integration tests for workspace states and disclaimers in `tests/integration/test_frontend_integration.py`.
   - Test suite: **381 passed out of 381 tests** (317 unit, 64 integration, 0 skipped, 0 failed).

---

### Entry 029 — Repository Ingestion Safety Limit Separation, Noise Pruning, and Workspace Status Hardening
Date: 11 November 2026  
Status: Completed  
Objective:
Investigate and fix repository upload failure (`Repository ingestion failed: ZIP contains 13358 files, exceeding limit of 5000`), separate raw archive safety limits from accepted-file limits, eliminate disk extraction of noise directories, provide structured diagnostic feedback, and eliminate UI status inconsistencies between sample and live modes.

Root Cause Analysis:
1. `SecureZipExtractor.extract()` inspected `len(zf.infolist()) > config.max_file_count` (5,000) immediately upon opening the archive, counting raw central directory entries (loose `.git` objects/refs, `node_modules` trees, directory markers) before filtering.
2. `SecureZipExtractor` previously extracted all entries unconditionally to disk, relying on subsequent `os.walk` pruning in `IngestionService`.
3. `PipelineService.process_zip_archive` caught `ZipExtractionError` within a broad `except Exception:` block and returned a failed result, which `repositories.py` converted into a generic HTTP 500 error instead of delegating to FastAPI's HTTP 400 `zip_extraction_handler`.
4. At initial load or with no snapshot selected, `public/app.js` set `Connected to local Neo4j backend (Snapshot: None). Real code intelligence active.` while displaying illustrative sample data (6 entities, 5 relationships), misleading users into thinking sample metrics were live repository metrics.

Implementation & Remediation Summary:
1. Limit Separation & Noise Exclusions (`src/domain/models.py`):
   - Introduced `max_archive_entries: int = 100_000` (safeguard against zip bombs with massive raw entry trees).
   - Introduced `max_accepted_files: int = 5,000` (budget for eligible project files retained for extraction and AST parsing).
   - Preserved `max_file_count: int = 5,000` as synchronized legacy alias via `@model_validator(mode="before")`.
   - Expanded `ignored_directories` (`.git`, `.svn`, `.hg`, `.bzr`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.coverage`, `htmlcov`, `node_modules`, `.npm`, `.yarn`, `.venv`, `venv`, `env`, `ENV`, `.env`, `.gradle`, `.m2`, `target`, `build`, `dist`, `out`, `.idea`, `.vscode`, `.tox`, `caches`, `.cache`, `generated`, `.generated`, `bin`, `obj`, `binaries`).
   - Expanded `ignored_file_names` (`.DS_Store`, `Thumbs.db`, `.gitignore`, `.gitattributes`, `package-lock.json`, `yarn.lock`, `poetry.lock`, `pnpm-lock.yaml`, `.pylintrc`, `.editorconfig`).
2. Streaming Noise Pruning & Extraction Security (`src/services/zip_extractor.py`):
   - Implemented `is_ignored_archive_member()` verifying path segments against ignored directories (supporting root-level and deeply nested directories) and basenames against ignored files.
   - Enforced `max_archive_entries` check against raw archive entry count.
   - Skipped directory markers (`member.is_dir() or member.filename.endswith("/")`).
   - Skipped ignored entries *during streaming archive extraction* without decompressing or writing to disk. Ignored entries do not consume the accepted file budget.
   - Enforced `accepted_files_count > max_accepted_files` (5,000) on eligible files only, raising structured `ZipExtractionError`.
   - Retained all existing streaming zip protections: active byte counting against header spoofing, individual file size caps (10 MB), cumulative extracted size caps (250 MB), compression ratio guards (< 100:1), Zip Slip path traversal rejection, and symlink rejection (`stat.S_ISLNK`).
3. Pipeline & API Error Propagation (`src/services/pipeline_service.py`, `src/api/schemas/response.py`, `src/api/main.py`):
   - `PipelineService.process_zip_archive` performs compensating rollback and re-raises `ZipExtractionError` and `PathSecurityError`.
   - Added diagnostic fields to `ErrorResponse`: `raw_entry_count`, `accepted_file_count`, `max_archive_entries`, `max_accepted_files`, `ignored_by_reason`, and `recommendation`.
   - Updated `zip_extraction_handler` in `main.py` to populate structured diagnostic payload for HTTP 400 Bad Request responses.
4. Workspace Status & Feedback Clarity (`public/app.js`, `public/index.html`, `public/styles.css`):
   - Created centralized `updateWorkspaceStatus()` distinguishing 6 discrete states: `live`, `connected_no_snapshot`, `ingesting`, `ingestion_failed`, `degraded`, and `offline`.
   - Updated `overviewPage()`: when no live snapshot is selected, metrics are explicitly labeled "Sample entities (Illustrative demo nodes)", "Sample relationships (Illustrative demo links)", etc., with clear disclaimer that sample data is shown.
   - Updated upload feedback in `setupUploadListeners`: on ingestion failure, renders structured diagnostic box displaying total archive entries, accepted code files, ignored breakdown by reason, and recommendation, keeping details visible for developer review.
5. Verification & Test Suite:
   - Added 5 regression tests in `tests/unit/test_zip_extractor.py` covering archives with >5k raw entries but <5k accepted files, deeply nested excluded directories, accepted file budget exhaustion with structured breakdown, raw entry limit violation, and disk write avoidance for ignored entries.
   - Added structured error response test in `tests/unit/test_api_routes.py`.
   - Executed full test suite: **369 passed out of 369 tests** (308 unit tests, 61 live Neo4j integration tests, 0 failures, 0 skipped).

---

### Entry 028 — Milestone 3.3 Post-Implementation Audit: Credential Isolation, SSRF Security, and Citation Integrity
Date: 11 November 2026  
Status: Completed  
Objective:
Perform a comprehensive security, correctness, and isolation audit of the completed Bring Your Own API Key (BYOK) Multi-Provider LLM Integration (Milestone 3.3).

Audit & Remediation Summary:
1. Provider Model Catalog:
   - Modernized presets across OpenAI (`gpt-4o` recommended, `gpt-4o-mini`, `o3-mini`, `gpt-4-turbo`), Google Gemini (`gemini-2.0-flash` recommended default, `gemini-1.5-flash`, `gemini-1.5-pro`), Anthropic Claude (`claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`, `claude-3-opus-20240229`), and Generic OpenAI-compatible endpoints.
   - Added support for manual custom model ID entry across all providers (with UI toggle between preset and custom ID).
   - Added dynamic model discovery via `GET /api/v1/llm/providers/models` and adapter `list_models()` implementations.
2. Credential Lifecycle & Secret Leakage Prevention:
   - Enforced atomic configuration updates: invalid configuration attempts leave previously valid credentials intact in process RAM.
   - Enforced cross-provider key isolation: submitting `api_key: "KEEP_EXISTING"` when switching provider types is strictly rejected to prevent cross-provider key reuse.
   - Added `sanitize_error_text()` helper redacting Bearer tokens, API keys, and sensitive authorization headers from exception strings and client responses.
   - Documented local single-user architecture in code and system documentation (no multi-tenant isolation claimed).
3. SSRF & Custom Endpoint Security:
   - External non-loopback endpoints strictly require `https` (plain `http` permitted only for loopback `127.0.0.1` and `localhost`).
   - Blocked RFC 1918 private subnets, IPv4-mapped IPv6 ranges (`::ffff:...`), link-local, multicast, and cloud metadata IPs (`169.254.169.254`, `metadata.google.internal`).
   - Blocked internal domains (`.internal`, `.local`, `.corp`, `.onion`).
   - Implemented DNS pre-resolution verifying all resolved IPs against private ranges to prevent DNS rebinding attacks.
   - Disabled client redirects (`follow_redirects=False`) to prevent open-redirect SSRF bypasses.
   - Enforced 10 MB maximum response payload limit (`MAX_RESPONSE_BYTES`) to defend against memory exhaustion denial of service.
4. Citation Integrity & Epistemic Semantics:
   - Completely prohibited citation manufacturing in `ResponseValidator`: removed old fallback that attached `bundle.items[0].id` when LLM omitted claims. Unsubstantiated assertions are now strictly flagged as `UNSUPPORTED` with zero cited IDs.
   - Documented epistemic verification semantics: validator proves citation referential integrity (checking that cited IDs exist in the retrieved bundle) rather than semantic truth entailment.
5. Repository Data-Sharing Privacy & Usage Accounting:
   - Added explicit UI privacy disclosures before external transmission.
   - Added `include_source_excerpts: bool = True` option in `LLMExplainRequest`, `PromptBuilder`, and UI checkbox (`Transmit source code excerpts to LLM`), allowing developers to transmit structural graph metadata only without raw source code slices.
   - Parsed and reported `token_usage` (`prompt_tokens`, `completion_tokens`, `total_tokens`) and request `latency_ms` across all provider adapters.
6. Testing & Live Verification:
   - Expanded unit test suite from 22 to 31 tests in `tests/unit/test_llm.py`, covering atomic configuration preservation, cross-provider key reuse rejection, absence of citation manufacturing, SSRF with IPv4-mapped IPv6, DNS rebinding prevention, 10 MB response limits, multi-provider token usage extraction, privacy source slice exclusion, secret sanitization, and dynamic model listing.
   - Documented manual live smoke-test procedure for developer verification with live API keys.
   - Verified 100% green test suite: **363 passed out of 363 tests** across all unit and live Neo4j integration tests.

---

### Entry 027 — Milestone 3.3 Bring Your Own API Key (BYOK) Multi-Provider LLM Integration
Date: 11 November 2026  
Status: Completed  
Objective:
Implement a provider-independent LLM reasoning layer enabling users to configure their own API keys and select their preferred language model provider (OpenAI, Google Gemini, Anthropic Claude, or Generic OpenAI-compatible endpoints) to generate grounded explanations strictly bound to deterministic evidence bundles with citation verification.

Implementation Summary:
1. Zero-Cost Policy Enforcement (₹0):
   - GraphTrace AI pays $0 for external model inference. Users provide their own keys and bear inference costs.
   - All automated unit and integration tests use mocked network responses via `unittest.mock` and `httpx.Response` with zero live billable API calls.
2. In-Memory Credential Security (`CredentialManager`):
   - Created `src/llm/credential_manager.py`: Stores active configurations strictly in volatile backend process RAM (`_active_config`).
   - Write-only credentials: Keys are never written to disk, SQLite, or Neo4j, never returned across public GET endpoints, and never logged.
   - Masked key rendering (`mask_api_key`): Produces safe strings like `sk-...1234` or `AIz...6789`.
   - Purged immediately upon application restart or explicit `DELETE /api/v1/llm/providers/configure`.
3. SSRF Protection (`src/llm/security.py`):
   - Validates user-supplied custom base URLs to prevent Server-Side Request Forgery.
   - Forbids access to cloud metadata services (`169.254.169.254`, `metadata.google.internal`), private RFC1918 subnets, and non-HTTP schemes.
   - Permits developer loopback (`127.0.0.1`, `localhost`) for local proxy/model testing.
4. Provider Adapters (`src/llm/providers/`):
   - **OpenAI**: Chat completions via `https://api.openai.com/v1/chat/completions` with JSON mode.
   - **Google Gemini**: Generative Language API via `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `responseMimeType: "application/json"`.
   - **Anthropic Claude**: Messages API via `https://api.anthropic.com/v1/messages` with `anthropic-version: 2023-06-01` and markdown code fence extraction fallback.
   - **Generic OpenAI-Compatible**: Custom base URLs with endpoint normalization and SSRF verification.
   - Normalized error mapping: Maps HTTP 401/403 to `ProviderAuthenticationError`, 429 to `ProviderRateLimitError`, timeouts to `ProviderTimeoutError`, and 5xx/malformed responses to `ProviderResponseError`.
5. Deterministic Prompt Construction (`PromptBuilder`):
   - Constructed structured, injection-resistant prompts wrapping code excerpts and evidence in untrusted data blocks.
   - Enforces strict grounding rules: answer solely from provided facts and cite evidence item IDs for every assertion.
6. Independent Citation Validation (`ResponseValidator`):
   - Cross-checks all cited `evidence_ids` against the authoritative `EvidenceBundle`.
   - Evaluates grounding statuses: `grounded` (all valid), `partially_grounded` (mixed valid/invalid), `flagged` (hallucinated IDs), and `unsupported` (no citations).
7. REST API Endpoints (`src/api/routes/llm.py`):
   - `GET /api/v1/llm/providers`: Catalog of providers and recommended models.
   - `GET /api/v1/llm/providers/status`: Masked configuration report.
   - `POST /api/v1/llm/providers/configure`: Volatile credential storage.
   - `DELETE /api/v1/llm/providers/configure`: Credential purging.
   - `POST /api/v1/llm/providers/test`: Lightweight ping test.
   - `POST /api/v1/llm/explain`: Grounded explanation generation with citation verification.
8. Frontend Integration (`public/`):
   - `public/api.js`: Added 6 client methods for LLM configuration, status, testing, and explanation.
   - `public/index.html`: Added AI Provider Settings modal (`#ai-settings-dialog`) and topbar action button.
   - `public/styles.css`: Added styles for citation pills, grounded claim cards, status badges, and highlight animations.
   - `public/app.js`: Integrated BYOK settings dialog, added "✳ Ask AI (BYOK)" tab in Evidence Explorer, wired one-click citation jumping to evidence item cards with flash highlight, and updated Assistant workspace.
9. Testing:
   - Created `tests/unit/test_llm.py` with 22 comprehensive unit tests covering all components.
   - Full test suite verified: **354 passed out of 354 tests** (0 failed, 0 skipped, 0 warnings).

---

### Entry 026 — Milestone 3.2 Evidence Explorer User Interface
Date: 11 November 2026  
Status: Completed  
Objective:
Build a dedicated Evidence Explorer in the frontend (`public/`) that allows developers to inspect the multi-dimensional, deterministic `EvidenceBundle` produced by Milestone 3.1 without executing code or calling external paid APIs.

Implementation Summary:
1. Navigation & Entry Points:
   - Added dedicated `Evidence explorer` navigation button (`data-view="evidence"`) under `TRACE` in `public/index.html`.
   - Added "Evidence" tab to the Node Inspector (`public/app.js` -> `inspector(n)` and `inspectorContent(n)`) displaying top-ranked items, certainty pills, truncation alerts, and quick launch button.
   - Added `🔍 Evidence Explorer` action button in the Node Inspector footer.
2. 7 Structured Evidence Panels (`evidencePage`):
   - **Section A: Target Component**: Name, type, qualified symbol key, file coordinates, repository and snapshot metadata, docstring, and quick graph/source navigation buttons.
   - **Section B: Requirements**: Segregates Direct Verified implementations (with reviewer attribution and notes), Direct Proposed implementations (pending review), and Transitive requirement associations with dependency path visualization (`path_via`).
   - **Section C: Dependencies & Callers**: Outgoing calls/imports and incoming callers with line numbers, relationship types, certainty badges, and node navigation buttons.
   - **Section D: Change Impact Blast Radius**: Direct dependents (depth 1), transitive dependents (depth $\ge 2$), intermediate path entities, and representative path display.
   - **Section E: Testing**: Direct verified test cases with framework badges (`pytest`/`unittest`), proposed test mappings, transitively associated tests via upstream callers, and prominent coverage gap alerts when no verified tests exist.
   - **Section F: Source Evidence**: Persistent source code slices from `SourceStore`, line coordinate boundaries, truncation indicators, and 64-character SHA-256 cryptographic integrity digests.
   - **Section G: Prioritized Evidence Items**: Complete monotonic ranking hierarchy (Tiers 1–11) with `#1` to `#N` badges, 13-member taxonomy tags, certainty badges, human verification status, and retrieval explanations.
3. Certainty Visualization & Verification Decoupling:
   - Designed distinct CSS badges in `public/styles.css`: `Deterministic` (blue), `Human Verified` (green), `Heuristic` (amber), and `Unresolved` (purple).
   - Strictly decoupled relationship certainty from human verification status, preventing misleading equivalences.
4. Truncation, Invariant Warnings & Missing Evidence Alerts:
   - Rendered prominent truncation warning banner detailing exact reasons from `bundle.truncation_reasons`.
   - Rendered invariant warning banner for `bundle.warnings`.
   - Rendered explicit missing evidence dimensions banner for `bundle.missing_evidence`.
   - Displayed heuristic inclusion flag (`bundle.include_heuristic`).
5. Interactive Navigation & State Isolation:
   - Reset old results immediately upon snapshot switch or target component selection change, preventing stale data display.
   - Enabled one-click navigation to select nodes in the Knowledge Graph or view source code with line highlighting while preserving repository/snapshot context.
6. Testing & Boundary Documentation:
   - Extended `tests/integration/test_frontend_integration.py` to verify static template elements, stylesheet rules, API client functions, and end-to-end evidence retrieval workflow.
   - Accurately documented testing boundary: HTTP-level TestClient verification; browser JavaScript execution is not performed because headless browser automation frameworks (Playwright/Selenium) are not installed in the zero-cost venv.
   - Full test suite verified: **332 passed out of 332 tests** against live Neo4j.

---

### Entry 025 — Milestone 3.1 Post-Implementation Correctness Audit
Date: 10 November 2026  
Status: Completed  
Objective:
Audit the completed deterministic Evidence Retrieval Engine (commit `72b61ce`) across evidence completeness, provenance, snapshot isolation, retrieval bounds, ranking determinism, dependency-aware truncation invariants, and frontend client contracts prior to introducing local open-weight LLMs.

Audit Findings & Enhancements:
1. Reconciled Evidence Taxonomy Count:
   - Corrected documentation and docstring discrepancies: confirmed exactly **13 discrete enum members** in `EvidenceType` (`TARGET_ENTITY`, `DIRECT_DEPENDENCY`, `CALLER`, `RELATED_CLASS`, `REQUIREMENT_VERIFIED`, `REQUIREMENT_PROPOSED`, `REQUIREMENT_TRANSITIVE`, `TEST_DIRECT_VERIFIED`, `TEST_DIRECT_PROPOSED`, `TEST_TRANSITIVE`, `IMPACT_DIRECT`, `IMPACT_TRANSITIVE`, `SOURCE_EXCERPT`).
   - Cleanly separated evidence certainty (`EvidenceCertainty`), relationship resolution status (`deterministic`/`heuristic`/`unresolved`), human verification status (`EvidenceVerificationStatus`), and static test association from runtime execution.
2. Dependency-Aware Truncation & Graph Invariant Preservation:
   - Fixed naive item truncation in `EvidenceRetriever`: when `max_evidence_items` truncates the unified items list, post-ranking synchronization ensures that:
     - Retained relationships in `bundle.dependency_relationships` have both `source_id` and `target_id` present in `bundle.code_entities` (eliminating dangling references).
     - Retained change impact items and requirements preserve all intermediate path entities in `bundle.code_entities`.
     - Sub-collections (`requirements`, `tests`, `dependency_relationships`, `source_excerpts`) remain strictly aligned with ranked items.
     - `bundle.is_truncated` and detailed `bundle.truncation_reasons` accurately account for retained items and tier caps.
3. Query-Level Retrieval Bounds & Graph Protection:
   - Enhanced `GraphReader.find_outgoing_dependencies` and `find_incoming_callers` to accept `limit: Optional[int] = None`, appending Cypher `LIMIT $limit` to prevent high-cardinality symbol fan-out before Python ranking.
   - Projected `coalesce(r.relationship_nature, 'deterministic')` and `coalesce(r.resolution_status, 'deterministic')` in Cypher queries, populating `DependencyEdge` and `CallerNode`.
4. Heuristic & Unresolved Relationship Handling:
   - Default retrieval strictly excludes heuristic relationships across dependencies, callers, requirements, and test associations.
   - Tagged unresolved references with `certainty = EvidenceCertainty.UNRESOLVED` and prevented them from being treated as valid traversable dependencies.
   - Added `include_heuristic: bool` to `EvidenceBundle` schema to record requested provenance configuration.
5. Deterministic Ranking & Tie-Breaking:
   - Updated `EvidenceRanker` to employ strict 4-element tie-breaking tuples `(tier, sub_tier, primary_tie_breaker, item.id)`, guaranteeing 100% stable, repeatable ranking independent of database iteration order.
   - Clarified in documentation that ranking reflects architectural directness, verification provenance, and graph proximity without claiming semantic relevance or probability of correctness.
6. Validation Invariant Hardening:
   - Hardened `EvidenceValidator` to verify 64-character hexadecimal SHA-256 digests on source excerpts, validate relationship endpoint existence in `code_entities`, ensure intermediate path entity presence, and verify snapshot boundaries.
7. Schema Re-exports & Frontend API Contract:
   - Re-exported `EvidenceRetrievalRequest` in `src/api/schemas/request.py` and `EvidenceBundle` in `src/api/schemas/response.py`.
   - Confirmed `public/api.js` provides `window.GraphTraceAPI.retrieveEvidence(payload)`, and documented that a dedicated UI visual evidence explorer page/modal is scheduled for Milestone 3.2.
8. Comprehensive Verification:
   - Added 8 audit unit tests in `tests/unit/test_evidence.py` and 2 live Neo4j integration tests in `tests/integration/test_evidence_live_integration.py`.
   - Executed full test suite: **332 passed out of 332 tests** (0 failed, 0 skipped, 0 warnings).

---

### Entry 024 — Milestone 3.1 Deterministic Evidence Retrieval Engine
Date: 10 November 2026  
Status: Completed  
Objective:
Build a deterministic evidence-retrieval layer in `src/evidence/` that brings together information from the software knowledge graph (requirements, code structure, AST dependencies, change-impact blast radius, test associations, and persistent source excerpts) into an immutable, self-contained, auditable `EvidenceBundle`. Strictly enforce zero LLM hallucinations by relying exclusively on authoritative graph facts and explicit human verification.

Implementation Summary:
1. Domain & Transfer Models (`src/evidence/models.py`):
   - Defined enums: `EvidenceType` (10 classification types), `EvidenceCertainty` (`deterministic`, `human_verified`, `heuristic`), and `EvidenceVerificationStatus` (`verified`, `proposed`, `rejected`, `not_applicable`).
   - Defined structured evidence items: `CodeEntityEvidence`, `RequirementEvidence`, `TestEvidence` (annotated with `__test__ = False` for pytest compatibility), `SourceExcerptEvidence`, `DependencyRelationshipEvidence`, `EvidenceItem`, `EvidenceStatistics`, `EvidenceRetrievalRequest`, and `EvidenceBundle`.
   - Defined custom exceptions: `EvidenceError`, `EvidenceTargetNotFoundError`, `EvidenceSnapshotNotCompletedError`, `EvidenceValidationError`.
2. Deterministic Priority Ranking (`src/evidence/evidence_ranker.py`):
   - Implemented `EvidenceRanker` ordering all gathered evidence items into a monotonic 11-tier hierarchy (`rank = 1..N`):
     - Tier 1: Target Entity (`target_entity`)
     - Tier 2: Direct Verified Requirements (`requirement_verified`)
     - Tier 3: Direct Verified Tests (`test_direct_verified`)
     - Tier 4: Direct AST Dependencies (`direct_dependency`)
     - Tier 5: Direct AST Callers (`caller`)
     - Tier 6: Direct Change Impact Blast Radius (`impact_direct`, depth 1)
     - Tier 7: Direct Proposed Requirements & Tests (`requirement_proposed`, `test_direct_proposed`)
     - Tier 8: Transitive Change Impact Blast Radius (`impact_transitive`, depth $\ge 2$)
     - Tier 9: Transitive Tests & Requirements (`test_transitive`, `requirement_transitive`)
     - Tier 10: Persistent Source Code Excerpts (`source_excerpt`)
     - Tier 11: Heuristic or Inferred Relationships (excluded by default unless `include_heuristic=True`)
   - Enforced hard `max_evidence_items` truncation limits with explicit `is_truncated` and `truncation_reasons` tracking.
3. Invariant Verification & Consistency (`src/evidence/evidence_validator.py`):
   - Enforces target entity existence and snapshot match.
   - Verifies snapshot ID consistency across all items, preventing cross-snapshot pollution.
   - Verifies relationship endpoints against known entity IDs.
   - Validates source slice line coordinates against total file lines and validates SHA-256 digests.
   - Guarantees `REJECTED` requirement and test links are strictly omitted from active evidence collections.
   - Records explicit missing evidence dimensions in `bundle.missing_evidence`.
4. Multi-Source Evidence Retrieval Coordinator (`src/evidence/evidence_retriever.py`):
   - Orchestrates `GraphReader` (target entity, direct dependencies, callers), `TraceabilityService` (reverse requirements), `ImpactAnalyzer` (change blast radius), `TestIntelligenceService` (direct and transitive tests), and `SourceStore` (persistent source slice with SHA-256 digest).
5. REST API & Dependency Injection (`src/api/routes/evidence.py`, `src/api/dependencies.py`):
   - Implemented `POST /api/v1/evidence/retrieve` returning `EvidenceBundle`.
   - Translated domain errors into proper HTTP status codes: 404 for missing target or snapshot, 400 for incomplete snapshot or validation failure, 422 for boundary violations.
6. Frontend Client Integration (`public/api.js`):
   - Added `retrieveEvidence(payload)` method to `window.GraphTraceAPI` for UI consumption.
7. Verification & Automated Test Suite:
   - Created comprehensive unit test suite in `tests/unit/test_evidence.py` (9 tests).
   - Added API route tests in `tests/unit/test_api_routes.py` (6 tests).
   - Added live Neo4j end-to-end integration test in `tests/integration/test_evidence_live_integration.py` (3 tests).
   - Total test suite: **322 passed, 0 failures, 0 warnings** in 12.24s against live Neo4j Community instance.

---

### Entry 023 — Milestone 2.6 Post-Implementation Correctness Audit
Date: 10 November 2026  
Status: Completed  
Objective:
Audit the completed Test Intelligence & Test-to-Code Traceability Engine (M2.6) across static test discovery, relationship accuracy, coverage definitions, test identity, snapshot isolation, concurrency safety, and the distinction between static association and runtime execution.

Audit Findings & Enhancements Completed:
1. Static Test Detection Hardening (`src/testing/models.py`, `src/testing/test_detector.py`):
   - Defined `TestEntityRole` enum with 5 distinct roles: `TEST_CASE`, `FIXTURE`, `SETUP_TEARDOWN`, `TEST_HELPER`, `ORDINARY_CODE`.
   - Excluded pytest fixtures (`@pytest.fixture`) and unittest lifecycle fixtures (`setUp`, `tearDown`, `setUpClass`, `tearDownClass`) from being returned as runnable test cases in `detect_tests_in_file`.
   - Parameterized tests recognized as `TEST_CASE`. Functions in production files classified as `ORDINARY_CODE`.
   - Non-test functions inside test files classified as `TEST_HELPER`.
2. Test-to-Code Mapping Hardening (`src/testing/test_mapper.py`):
   - Added `test_file_entity_ids` check and `is_test_file` path check in `map_direct_calls` to prevent test-to-test helper calls or calls to fixtures from creating `TESTS` mappings to production code.
3. Multi-Label Node Schema Resilience (`src/graph/queries.py`):
   - Replaced fragile `labels(n)[0]` with `coalesce(head([lbl IN labels(n) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(n)[0]) AS type` in `GET_CLASSES_AND_FUNCTIONS_BY_SNAPSHOT`, `COUNT_NODES_AND_RELATIONSHIPS_BY_SNAPSHOT`, `SEARCH_ENTITIES_BY_SNAPSHOT`, `COUNT_ENTITIES_BY_SNAPSHOT`, and `GET_SNAPSHOT_GRAPH`.
   - Replaced `labels(n)[0] = $entity_type` with `$entity_type IN labels(n)`.
   - Prevents secondary `:TestCase` labels from overriding the primary AST entity type (`Function`, `Method`) in API responses and entity lookups.
4. Concurrency Safety & Relationship Creation (`src/testing/queries.py`, `src/testing/test_intelligence_service.py`):
   - Replaced `MERGE` with Cypher `CREATE` in `CREATE_MANUAL_TEST_MAPPING` so concurrent duplicate attempts hit `constraint_rel_tests_id` and fail fast with `DuplicateTestMappingError` (HTTP 409).
   - Added validation guards: `HeuristicPromotionError` (HTTP 400) when creating heuristic mappings directly as `VERIFIED`, `VerificationAttributionError` (HTTP 400) when transitioning or creating `VERIFIED` mappings without `verified_by`, and `CrossRepositoryMappingError` (HTTP 400) when entities belong to different repositories.
5. Dual Requirement-to-Test Traceability Query Scoping (`src/testing/queries.py`):
   - Updated `COUNT_REQUIREMENT_TEST_TRACEABILITY` and `GET_REQUIREMENT_TEST_TRACEABILITY` to match `s:Snapshot` and `req:Requirement {repository_id: s.repository_id}` rather than non-existent `req.snapshot_id`, and require `(imp.status = 'verified' AND test_rel.status = 'verified')` for `has_verified_test`.
   - Updated `GET_INDIRECT_TESTS_FOR_ENTITY` to filter out rejected mappings (`AND r.status <> 'rejected'`).
6. API Route Path Handling & Error Codes (`src/api/routes/testing.py`, `tests/unit/test_api_routes.py`):
   - Added HTTP 400 mappings for `CrossRepositoryMappingError`, `HeuristicPromotionError`, and `VerificationAttributionError`.
   - Verified that greedy path converter `{test_entity_id:path}` correctly handles slashes (e.g. `func:snap1:tests/unit/test_auth.py:test_login:test_login`) without shadowing `/tests/{test_entity_id:path}/source`.
7. Frontend State Management & Honest Terminology (`public/app.js`):
   - Updated `switchSnapshot` to reset `liveTests`, `liveTestingCoverage`, `selectedTestEntity`, `selectedTestSource`, `selectedTestMappings`, `liveUnmappedEntities`, and `liveReqTests`.
   - Renamed indirect test associations in Node Inspector to "Transitively Associated Tests (Upstream Callers)" with explicit static reachability disclaimers.
8. Comprehensive Automated Testing & Metric Scoping:
   - Hardened `TestDetector` to strictly reject `Test*` classes with `__init__` constructor per pytest collection conventions, and confirmed `@pytest.mark.parametrize` on helpers does not produce test cases.
   - Enforced snapshot isolation across all coverage Cypher queries by scoping to `(s:Snapshot {id: $snapshot_id, status: 'completed'})`.
   - Expanded unit tests to 248 tests, covering incomplete snapshot rejection, fixture exclusions, lifecycle hook exclusions, parameterized helper non-collection, `__init__` constructor rejection, cross-repo rejection, reviewer attribution, path-like IDs, and coverage calculation.
   - Live Neo4j integration test suite: 56 passing tests across all modules.
   - Total test suite: **304 passed, 0 failures, 0 warnings** in 9.06s.

---

### Entry 022 — Milestone 2.6 Test Intelligence and Test-to-Code Traceability Engine
Date: 10 November 2026  
Status: Completed  
Objective:
Build a deterministic, static AST Test Intelligence and Test-to-Code Traceability Engine connecting test functions/methods to the code entities they exercise (pytest and unittest conventions), preserving source coordinates, calculating verified test-mapping coverage, identifying unmapped eligible components, and integrating with M2.4 Change Impact Analysis. Strictly static AST analysis with zero dynamic execution of uploaded code.

Work Completed:
1. Schema & Taxonomy (`src/resolution/models.py`, `src/graph/models.py`, `src/graph/schema.py`):
   - Added `RelationshipType.TESTS = "TESTS"` and `NodeLabel.TEST_CASE = "TestCase"`.
   - Created database uniqueness constraints `constraint_rel_tests_id` on `()-[r:TESTS]-() REQUIRE r.id IS UNIQUE` and `constraint_testcase_id` on `(t:TestCase) REQUIRE t.id IS UNIQUE`. Total schema statements increased from 22 to 24.
2. Test Domain Package (`src/testing`):
   - `models.py`: Immutable frozen Pydantic models (`TestFramework`, `TestDiscoveryMethod`, `TestMappingStatus`, `TestMappingMethod`, `TestArtifact`, `TestToCodeMapping`, `TestCoverageMetrics`, `TestTraceabilityItem`, `ForwardTestTraceabilityItem`, `UnmappedCodeEntity`, `RequirementTestTraceabilityItem`, `ImpactedTestItem`). Explicitly annotated with `__test__ = False` to prevent pytest collection warnings.
   - `test_detector.py`: Pure static detector identifying pytest (`test_*` functions/methods, `Test*` classes, decorators, imports) and unittest (`TestCase` inheritance, `test_*` methods, lifecycle fixtures) conventions while safely excluding utility helper functions.
   - `test_mapper.py`: Analyzes direct AST call sites from test functions to production targets in the knowledge graph, skipping unresolved calls (`target_id is None`) and test-to-test calls. Generates deterministic mapping IDs `map_test:<clean_test_id>:<clean_target_id>:<snapshot_id>`.
   - `queries.py`: Cypher queries for batch test tagging, mapping persistence, listing, single test lookup, mapping retrieval, status updates, deletion, coverage metrics, unmapped discovery, requirement-test chaining, and impact test annotations.
   - `test_intelligence_service.py`: Orchestrates discovery, persistence, listing, test source slice retrieval via `SourceStore`, manual mapping, review lifecycle (PROPOSED, VERIFIED, REJECTED), coverage calculation, and impact test lookup.
3. Pipeline Ingestion Integration (`src/services/pipeline_service.py`):
   - `PipelineService` automatically discovers and persists tests and mappings during snapshot ingestion following graph persistence and source store commitment.
4. FastAPI Endpoints under `/api/v1` (`src/api/routes/testing.py`, `src/api/routes/__init__.py`, `src/api/dependencies.py`):
   - 10 new REST endpoints: `GET /snapshots/{id}/tests`, `GET /snapshots/{id}/testing/coverage`, `GET /snapshots/{id}/testing/unmapped`, `GET /snapshots/{id}/testing/requirements`, `GET /entities/{id}/tests`, `GET /tests/{id}`, `GET /tests/{id}/source`, `POST /tests/{id}/mappings`, `PATCH /test-mappings/{id}`, `DELETE /test-mappings/{id}`.
   - Mounted `testing_router` before `entities_router` in `src/api/routes/__init__.py` to prevent wildcard path shadowing.
   - Annotated change impact analysis endpoint (`GET /entities/{id}/impact`) with associated test coverage (`associated_tests`, `has_verified_test`, `test_status_summary`).
5. Presentation & UI Integration (`public/`):
   - Added all 9 test API methods to `public/api.js`.
   - Added badge styling, split layout, test filters, subnav to `public/styles.css`.
   - Implemented Test Intelligence Explorer (`testsPage`), auditable metrics bar, test catalog with framework filters, persistent test source slice viewer, exercised targets table, unmapped production code tab, requirement-to-test matrix tab, and Node Inspector "Tests" tab with verification controls in `public/app.js`.
6. Testing & Live Verification:
   - Automated unit tests (`tests/unit/test_testing.py`, `tests/unit/test_api_routes.py`): 235 passed in 1.11s.
   - Live Neo4j integration tests (`tests/integration/test_testing_live_integration.py`): 6 passed in 0.99s.
   - Full test suite: **291 passed, 0 failures, 0 warnings** in 6.47s.

---

### Entry 021 — Milestone 2.5 Post-Implementation Audit & Verification
Date: 10 November 2026  
Status: Completed  
Objective:
Audit the completed Requirement-to-Code Traceability Engine (M2.5) across requirement identity, document provenance, re-import semantics, mapping uniqueness and concurrency, human verification lifecycle, direct vs transitive traceability distinction, auditable coverage metrics, snapshot isolation, and parser validation.

Audit Findings & Enhancements Completed:
1. Requirement Identity & Namespacing:
   - Enforced globally unique internal database ID format: `req:{repository_id}:{requirement_set_id}:{requirement_id}`.
   - Retained explicit `external_id` (e.g. `REQ-001`, `AUTH-02`) for external business keys.
   - Verified that independent software repositories with identical external requirement IDs remain completely isolated with zero collisions.
   - Verified that requirement sets within the same repository preserve separate historical nodes without collision.
2. Document Provenance Preservation:
   - Added `document_format` (`json`, `csv`, `markdown`, `text`) to `RequirementArtifact` domain model, Neo4j schema, and `RequirementResponse` API schema.
   - Enriched location tracking: Markdown preserves line number and heading text (`line {N} ({heading})`) or bullet coordinates; CSV preserves row index; text paragraphs preserve line and paragraph index.
   - Document filename (`document_name`), content hash (`content_hash`), and import timestamp (`created_at`) survive import and are returned across all API endpoints.
3. Re-import & Versioning Invariants:
   - Implemented idempotent re-import: re-importing identical requirement content (same SHA-256 digest) into the same requirement set succeeds idempotently and preserves original creation timestamps and snapshot mappings.
   - Implemented conflict detection: attempting to overwrite an existing requirement with conflicting content in the same requirement set is rejected with `RequirementConflictError` (HTTP 409). Revisions must be imported under a new `requirement_set_id` to preserve historical evidence.
4. Mapping Uniqueness & Concurrency Protection:
   - Deterministic mapping ID derivation: `map:{clean_req_node_id}:{clean_entity_id}:{snapshot_id}`.
   - Derived from full requirement node ID, target entity ID, and snapshot ID.
   - Backed by Neo4j's `constraint_rel_implements_id` uniqueness constraint on `()-[r:IMPLEMENTS]-()`.
   - Replaced Cypher `MERGE ... ON MATCH SET` with `CREATE (r)-[m:IMPLEMENTS ...]->(target)` to ensure concurrent or repeated mapping creations cannot silently overwrite or downgrade existing verification statuses.
   - Duplicate sequential or concurrent requests fail cleanly with `DuplicateMappingError` (HTTP 409).
5. Human Verification Semantics & Attribution:
   - Transitioning to `VERIFIED` status strictly mandates a supplied reviewer attribution (`verified_by`).
   - Documented that `verified_by` records submitted human attribution rather than authenticated identities (the application operates without an authentication subsystem).
   - Heuristic mappings must begin as `PROPOSED` and cannot be created directly as `VERIFIED`.
   - Rejected mappings are excluded from active forward traces and do not count toward verified coverage.
   - In UI, prompted reviewer attribution when promoting mappings to `VERIFIED`.
6. Direct versus Transitive Traceability Distinction:
   - Direct traceability returns `is_direct = True`, `transitive_distance = 0`, `path_via = ()`.
   - Transitive caller propagation returns `is_direct = False`, `transitive_distance >= 1`, with ordered dependency path (`path_via`) and relationship evidence.
   - Verified that transitive associations do not inflate verified implementation coverage.
7. Auditable Traceability Coverage Calculation:
   - Scoped both `TRACEABILITY_COVERAGE_QUERY` and `TOTAL_MAPPINGS_BREAKDOWN` to `requirement_set_id` when provided.
   - Distinct requirement counting guarantees duplicate mappings do not inflate the numerator.
   - Enforced zero-denominator safety returning 0.0% coverage when a requirement set is empty.
8. Snapshot and Repository Isolation:
   - Added cross-repository validation in `create_mapping`: rejects mapping requests where the target entity's snapshot belongs to a different repository than the requirement (HTTP 400).
   - Verified that historical snapshots retain their mappings undisturbed when newer snapshots or requirement sets are created.
9. Import Security & Parser Validation:
   - Enforced `MAX_REQUIREMENT_FILE_SIZE = 5 MB` limit; oversized documents return HTTP 413.
   - Graceful charset decoding handling UTF-8 and Latin-1 fallback.
   - Reject empty documents, missing titles, and duplicate requirement IDs in document batches.
10. Automated Testing & Verification:
   - Added 8 unit tests to `tests/unit/test_requirements.py` (total 24 unit tests).
   - Added 5 route tests to `tests/unit/test_api_routes.py` (total 53 unit tests).
   - Added `test_live_cross_repo_and_reimport_isolation` to `tests/integration/test_api_live_integration.py`.
   - Verified concurrent mapping creation under 4 simultaneous threads with live Neo4j constraint validation.
   - Test suite verified against live local Neo4j instance: **260 passed, 0 skipped, 0 failures, 0 warnings** in 5.51s.

---

### Entry 020 — Milestone 2.5 Requirement-to-Code Traceability Engine
Date: 09 November 2026  
Status: Completed  
Objective:
Build a deterministic, auditable requirement-to-code traceability module connecting software specification requirements to implementation code entities (classes, methods, functions, and modules) stored in the Neo4j knowledge graph. Implement forward traceability, reverse traceability with transitive caller propagation, multi-format ingestion (JSON, CSV, Markdown, text), human verification lifecycle (PROPOSED, VERIFIED, REJECTED), auditable coverage metrics, REST APIs under `/api/v1`, and full frontend integration.

Work Completed:
1. Neo4j Schema & Constraints Expansion:
   - Added `NodeLabel.REQUIREMENT = "Requirement"` to graph domain models.
   - Declared `RelationshipType.IMPLEMENTS = "IMPLEMENTS"` connecting `(:Requirement)-[:IMPLEMENTS]->(CodeEntity)`.
   - Added schema uniqueness constraints: `constraint_requirement_id` on `(r:Requirement).id` and `constraint_rel_implements_id` on `()-[r:IMPLEMENTS]-().id`.
   - Added lookup indexes: `index_requirement_repo` on `(r:Requirement).repository_id` and `index_requirement_set` on `(r:Requirement).requirement_set_id`. Schema statements increased from 18 to 22.
2. Domain Models (`src/requirements/models.py`):
   - Created immutable Pydantic models: `RequirementType`, `RequirementPriority`, `MappingStatus` (`PROPOSED`, `VERIFIED`, `REJECTED`), `MappingMethod` (`MANUAL`, `HEURISTIC`), `RequirementArtifact` (with SHA-256 `content_hash`), `RequirementMapping`, `RequirementTraceabilityItem`, `EntityTraceabilityItem`, and `TraceabilityCoverage`.
3. Multi-Format Parser (`src/requirements/parser.py`):
   - Implemented `RequirementParser.parse_document` with support for JSON arrays/envelopes, CSV rows, Markdown headings (`### REQ-001: Title [type] [priority]`) and bullet lists, and plain text.
   - Enforced tamper-evident SHA-256 digest calculation over requirement ID, title, and statement text.
   - Enforced duplicate requirement key detection across document artifacts with explicit `RequirementParseError`.
4. Traceability Engine & Cypher Queries (`src/requirements/queries.py` & `src/requirements/traceability_service.py`):
   - Implemented `import_requirements`: upserts `Requirement` nodes linked to `Repository` via `CONTAINS`.
   - Implemented `create_mapping`: enforces completed snapshot validation, target entity existence, duplicate mapping prevention, and **Heuristic Promotion Guard** (rejects creating heuristic links with `VERIFIED` status without human review).
   - Implemented `update_mapping`: promotes `PROPOSED` $\to$ `VERIFIED` or transitions to `REJECTED` with reviewer attribution (`verified_by`).
   - Implemented `delete_mapping`: permanently purges implementation links.
   - Implemented `get_forward_traceability`: discovers all implementing code entities in a snapshot with file coordinates and mapping provenance.
   - Implemented `get_reverse_traceability`: discovers directly implemented requirements and transitively affected requirements propagating through caller dependencies.
   - Implemented `get_coverage`: computes auditable coverage percentage:
     $$\text{Verified Coverage \%} = \left(\frac{\text{verified\_mapped\_requirements}}{\text{total\_requirements}}\right) \times 100.0$$
5. REST API Layer (`src/api/routes/requirements.py`):
   - `POST /api/v1/repositories/{repo_id}/requirements/import`: multipart file upload and JSON body support.
   - `GET /api/v1/repositories/{repo_id}/requirements`: requirement catalog with optional set filter.
   - `GET /api/v1/requirements/{req_id}`: single requirement lookup.
   - `GET /api/v1/requirements/{req_id}/traceability`: forward traceability discovery.
   - `POST /api/v1/requirements/{req_id}/mappings`: implementation mapping creation.
   - `PATCH /api/v1/mappings/{map_id}`: human verification status transition.
   - `DELETE /api/v1/mappings/{map_id}`: mapping removal.
   - `GET /api/v1/entities/{entity_id}/requirements`: reverse traceability lookup.
   - `GET /api/v1/snapshots/{snapshot_id}/traceability/coverage`: auditable coverage metrics.
6. Frontend Integration (`public/api.js`, `public/app.js`, `public/styles.css`, `public/index.html`):
   - Extended `window.GraphTraceAPI` with 9 requirement client methods.
   - Added Requirement Traceability view (`traceabilityPage`) with coverage progress bar, metric cards (Total, Verified, Proposed, Unmapped), requirements catalog table, and trace drilldown panel.
   - Added Node Inspector "Requirements" tab with direct implementation mappings, status transition buttons (Verify, Reject, Delete), and transitive dependency breadcrumbs.
   - Integrated HTML5 dialogs: `req-import-dialog` (drag-and-drop file upload / text paste) and `req-map-dialog` (interactive implementation linking).
7. Testing & Verification:
   - Added `tests/unit/test_requirements.py` (16 unit tests for domain models, parsers, and service).
   - Added 11 endpoint unit tests to `tests/unit/test_api_routes.py`.
   - Added `test_live_requirement_traceability_lifecycle` to `tests/integration/test_api_live_integration.py` against local Neo4j Community DBMS.
   - Total test suite expanded to **246 tests passing** (0 failures, 0 warnings).

---

### Entry 019 — Milestone 2.4 Final Query Validation & Empirical Performance Profiling
Date: 09 November 2026  
Status: Completed  
Objective:
Perform focused performance profiling and determinism verification of the impact-analysis Cypher query on local Neo4j Community Edition. Correct theoretical complexity claims, evaluate peak memory and execution cost via Neo4j PROFILE, introduce stable path tie-breaking for equal-length paths, and verify representative path stability under live database testing.

Work Completed & Findings:
1. Complexity Documentation Corrections:
   - Corrected inaccurate claims that the query exhibits strict $O(K)$ memory complexity.
   - Formally documented the five distinct architectural dimensions:
     1. *Maximum Returned Entities ($K \le \text{max\_entities}$, default 100)*: Bounded cardinality of final projected response.
     2. *Maximum Path Length ($D \le \text{max\_depth}$, default 3, clamped 1–10)*: Reverse traversal search horizon.
     3. *Candidate Path Exploration*: Scales with average vertex in-degree $b$ up to $O(b^D)$, expanding combinatorially in dense cross-linked networks.
     4. *Peak DBMS Query Memory*: Eager aggregation (`collect(path)`) temporarily materializes candidate paths in DBMS memory prior to the `Top` operator applying `LIMIT $max_entities`. Total query memory scales with candidate paths evaluated, not just $O(K)$.
     5. *Returned Response Size*: Strictly bounded to $O(K)$ distinct entities and $O(K)$ representative paths.
   - Replaced erroneous $O(1)$ index claims with precise B-tree uniqueness index search ($O(\log N)$) characteristics of `NodeUniqueIndexSeek`, contrasting with linear sequential $O(N)$ scans of `AllNodesScan`.
2. Stable Representative Path Selection:
   - Added stable tie-breakers to query ordering:
     `ORDER BY depth ASC, node_ids ASC, rel_ids ASC`
   - Guarantees that:
     - Minimum-depth paths are strictly prioritized.
     - Equal-depth candidate paths break ties deterministically using entity ID sequences (`node_ids`) followed by relationship ID sequences (`rel_ids`).
     - Identical synthetic graphs yield identical representative paths across repeated executions.
3. Empirical Neo4j PROFILE Measurements:
   - Built a benchmarking harness measuring 4 distinct graph topologies on local Neo4j:
     - **Small Graph** ($b=2$, depth 3, 14 entities): 303 total DB hits, 186 rows, 20.6 KB peak memory, 4 ms consumed time.
     - **Medium Graph** ($b=4$, depth 3, 84 entities): 1,863 total DB hits, 1,096 rows, 122.8 KB peak memory, 4 ms consumed time.
     - **High-Branching Graph** ($b=8$, depth 3, 584 entities, 100 returned): 11,255 total DB hits, 5,660 rows, 873.7 KB peak memory, 15 ms consumed time.
     - **Dense Diamond Graph** (5x5 cross-links, 155 paths, 15 entities): 2,642 total DB hits, 1,039 rows, 219.9 KB peak memory, 5 ms consumed time.
   - Confirmed that `collect(path)` aggregation incurs minimal overhead (<1 MB peak memory, <15 ms execution time) at default operating bounds ($D \le 3$, $K \le 100$).
   - Formally documented the remaining operational limitation: graphs with extreme hub nodes ($b > 10,000$) combined with high traversal depths ($D \ge 7$) could produce excessive path growth, confirming the necessity of the existing $D \le 10$ boundary constraint.
4. Testing & Verification:
   - Added live integration test `test_live_impact_representative_path_determinism_and_equal_length_tie_breaking` executing 5 repeated queries on an equal-length multi-route synthetic graph, verifying 100% path determinism.
   - Full test suite expanded from 217 to **218 passing tests** across 15 test files (0 failures, 0 warnings).

---

### Entry 018 — Milestone 2.4 Post-Implementation Correctness Audit
Date: 09 November 2026  
Status: Completed  
Objective:
Audit the completed deterministic change impact analysis engine to verify exact Cypher query structure, result deduplication, result limit application, complete path provenance, relationship certainty metadata, snapshot isolation, API behavior with path-like entity IDs, algorithm scalability, and frontend state synchronization.

Audit Findings & Hardening Implemented:
1. Actual Cypher Query Execution & Parameterization:
   - Evaluated actual query syntax against Neo4j Community DBMS. Clarified the distinction between parameterization and validated structural construction: Neo4j Cypher syntax requires literal integer bounds for variable-length relationship ranges (`*1..{safe_depth}`); range parameters cannot be passed via `$param`.
   - Traversal depth is strictly clamped [1, 10] via `clamp_depth()` and relationship types are allowlisted before query construction. All dynamic arguments (`$snapshot_id`, `$target_entity_id`, `$max_entities`, `$deterministic_only`) remain strictly parameterized.
   - Anchored target entity lookup via validated node label index seek (`MATCH (target:Function ...)`), eliminating full-table node scans and reducing lookup cost from $O(N)$ to $O(1)$.
2. Cypher-Side Distinct Deduplication & Result Limits:
   - Corrected query to aggregate and deduplicate directly inside Cypher:
     `WITH impacted, path, length(path) AS depth ORDER BY depth ASC`
     `WITH impacted, head(collect(path)) AS shortest_path, min(depth) AS min_depth`
     `ORDER BY min_depth ASC, coalesce(impacted.name, impacted.id) ASC, impacted.id ASC`
     `LIMIT $max_entities`
   - Guarantees that `LIMIT $max_entities` is applied on distinct impacted entities, preventing combinatorial path explosion from crowding out other impacted symbols before reaching Python.
3. Complete Path Provenance & Intermediate Entities:
   - Verified that `nodes(shortest_path)` and `relationships(shortest_path)` provide full step-by-step path provenance from dependent entity to target.
   - Added `intermediate_entities` to domain model `ImpactedEntity` and API schema `ImpactedEntityResponse` representing intermediate nodes traversed along multi-hop chains.
4. Relationship Certainty & Confidence Calibration:
   - Verified that default traversal remains deterministic-only (`include_heuristic=False`).
   - Grounded categorization in domain enums `relationship_nature` (`deterministic` vs `inferred`) and `resolution_status` (`deterministic` vs `ambiguous`).
   - Clarified that confidence (0.0 to 1.0) is an AST extraction certainty metric, not an empirical probability of software failure. Unresolved references without target entity IDs are never traversed.
5. Strict Snapshot Isolation:
   - Guarded target, impacted entity, all intermediate nodes (`all(n IN nodes(path) WHERE n.snapshot_id = $snapshot_id)`), and all relationships (`all(r IN rels WHERE r.snapshot_id = $snapshot_id)`) with snapshot matching.
   - Added live integration test `test_live_impact_multi_snapshot_isolation_and_diamond_path` with multiple snapshots confirming complete isolation.
6. API Robustness & Path-Like Entity IDs:
   - Verified that nested forward slashes in entity IDs (`func:snap1:src/core/utils/helper.py:FormatHandler.process`) route cleanly through `/{entity_id:path}/impact`.
   - Verified `include_heuristic=true` query parameter pass-through.
7. Frontend Correctness & State Resets:
   - Reset `selectedEntityImpact = null`, `activeImpactHighlight = null`, and `selectedEntityImpactError = null` in `fetchEntityInspectorData` whenever a new target node is selected.
   - Bound change listener on `#page-impact-target` to clear stale analysis results and highlights upon target switching.
   - Expanded target dropdown to display up to 500 repository entities.
8. Testing & Verification:
   - Added unit tests in `tests/unit/test_impact.py` for intermediate entities provenance, repeated paths with distinct entity limits, and query construction with target labels.
   - Added API route unit tests in `tests/unit/test_api_routes.py` for path-like entity IDs and heuristic query parameter.
   - Added live Neo4j integration test in `tests/integration/test_api_live_integration.py` for multi-snapshot isolation and multi-hop diamond paths.
   - Full test suite expanded from 211 to **217 passing tests** across 15 test files (0 failures, 0 warnings).

---

### Entry 017 — Milestone 2.4: Deterministic Change Impact Analysis Engine
Date: 09 November 2026  
Status: Completed  
Objective:
Implement a deterministic Change Impact Analysis engine using the existing software knowledge graph to identify code entities potentially affected when a function, method, class, or module is modified. Distinguish direct from indirect/transitive dependents, preserve evidentiary provenance, compute minimum impact depths, isolate heuristic links, and present results through the interactive web UI and HTML5 Canvas with representative path highlighting and persistent source code inspection. Strictly enforce ₹0 budget policy and avoid speculative LLM predictions.

Work Completed:
1. Impact Analysis Domain & Cypher Infrastructure (`src/impact/`):
   - Created `src/impact/models.py` defining immutable domain models (`ImpactCategory`, `ImpactFilter`, `ImpactEvidence`, `ImpactedEntity`, `ImpactAnalysisResult`).
   - Created `src/impact/queries.py` formulating secure, parameterized reverse dependency Cypher queries over semantic relationship allowlist (`CALLS`, `IMPORTS`, `EXTENDS`).
   - Created `src/impact/impact_analyzer.py` implementing `ImpactAnalyzer`:
     - Verifies target entity exists in a completed snapshot before querying.
     - Traverses incoming dependency edges from dependent components toward the target.
     - Deduplicates entities across multiple paths and assigns each entity its minimum discovered impact depth.
     - Reconstructs representative dependency paths with full edge provenance (files, lines, columns, extraction methods, confidence).
     - Categorizes dependents into Direct (depth 1), Transitive (depth $\ge 2$), and Heuristic potential impact.
     - Guarantees cycle safety and excludes self-impact.
2. Backend API Endpoint & Dependency Injection (`src/api/routes/entities.py`, `src/api/dependencies.py`):
   - Added `GET /api/v1/entities/{entity_id}/impact` endpoint accepting `snapshot_id`, `max_depth` (1–10), `max_entities` (1–1000), `relationship_types`, and `include_heuristic`.
   - Injected `ImpactAnalyzer` singleton through FastAPI dependency injection.
   - Enforced snapshot completion validation (returning 400 if snapshot is still staging or failed).
   - Added Pydantic response models (`ImpactAnalysisResponse`, `ImpactedEntityResponse`, `ImpactEvidenceResponse`) in `src/api/schemas/response.py`.
   - Fixed Starlette deprecation warning by updating `HTTP_422_UNPROCESSABLE_ENTITY` to `HTTP_422_UNPROCESSABLE_CONTENT`.
3. Frontend Integration (`public/api.js`, `public/app.js`, `public/styles.css`):
   - Added `getEntityImpact(entityId, params)` to `window.GraphTraceAPI` in `public/api.js`.
   - Added interactive "Impact" tab to the Node Inspector displaying:
     - Clear disclaimer notice (*"Potentially affected components if this entity is modified"*).
     - Metric badges for Direct, Transitive, and Heuristic impact.
     - Categorized cards for directly and transitively affected entities.
     - Representative dependency path breadcrumbs.
     - Collapsible evidentiary provenance (source files, line spans, extraction methods).
     - "Highlight Path" button, "Inspect Node" button, and "View Source" button connecting to persistent `SourceStore`.
   - Enhanced `impactPage()` with full configuration controls (target dropdown, depth selector, heuristic toggle) and live result cards.
   - Integrated Canvas graph visualization:
     - Dims unrelated nodes/edges when an impact path is highlighted.
     - Accents changed target node with crimson/orange ring, impacted node with amber ring, and intermediate path nodes with cyan rings.
     - Accents path edges with vibrant orange stroke (`#f97316`) and increased line width.
     - Added "Clear Path Highlighting" action.
4. Testing & Quality Verification:
   - Authored 16 unit tests in `tests/unit/test_impact.py` covering filters, query syntax, direct dependencies, multi-hop transitive paths, minimum depth assignment across multi-path diamonds, entity count limits, heuristic isolation, self-referencing cycle safety, and missing entity handling.
   - Authored 6 API route unit tests in `tests/unit/test_api_routes.py` covering successful impact responses, snapshot inference, 404 on missing entity, 400 on non-completed snapshot, 422 on invalid depth, and 400 on invalid relationship types.
   - Authored live Neo4j integration test (`test_live_change_impact_analysis`) in `tests/integration/test_api_live_integration.py` proving live multi-file repository impact calculation across functions, classes, and inheritance.
   - Full test suite expanded from 188 to **211 passing tests** across 15 test files (0 failures, 0 warnings).

Files Created:
- `src/impact/__init__.py`: Impact module exports.
- `src/impact/models.py`: Domain models for impact analysis.
- `src/impact/queries.py`: Cypher builders for reverse dependency traversal.
- `src/impact/impact_analyzer.py`: Deterministic impact analysis service.
- `tests/unit/test_impact.py`: Unit test suite for change impact analysis.

Files Modified:
- `src/api/dependencies.py`: Added `get_impact_analyzer` dependency provider.
- `src/api/main.py`: Updated 422 status code to eliminate deprecation warning.
- `src/api/routes/entities.py`: Added `GET /api/v1/entities/{entity_id}/impact` route.
- `src/api/schemas/response.py`: Added response DTOs for impact analysis.
- `public/api.js`: Added `getEntityImpact` API client method.
- `public/app.js`: Added Impact Inspector tab, canvas path highlighting, and dynamic Impact Page.
- `public/styles.css`: Added CSS rules for impact cards, breadcrumbs, badges, and evidence details.
- `tests/unit/test_api_routes.py`: Added 6 unit tests for impact endpoints.
- `tests/integration/test_api_live_integration.py`: Added live Neo4j change impact test.
- `README.md`, `ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `MODULE_GUIDE.md`, `DEVELOPMENT_GUIDE.md`: Updated architecture and API documentation.

---

### Entry 016 — Milestone 2.3 Closure Audit: Snapshot Lifecycle Invariant, Startup Reconciliation, and Source Response Limits
Date: 09 November 2026  
Status: Completed  
Objective:
Audit the completed persistent source storage and code viewer implementation (base commit `d94ca06`), verifying snapshot lifecycle guarantees, crash recovery/reconciliation mechanisms, response size limits with explicit truncation metadata, restart persistence, snapshot isolation, and security controls.

Work Completed:
1. Snapshot Lifecycle Invariant & Race Condition Elimination (`src/graph/graph_writer.py`, `src/services/pipeline_service.py`):
   - Refactored `persist_snapshot()` with a `mark_completed: bool = True` parameter and added public `complete_snapshot()` and `fail_snapshot()` methods.
   - Enforced strict staged persistence order in `PipelineService`: Neo4j nodes and edges are written leaving the snapshot in `status = 'staging'`. Persistent source storage is committed and verified (`source_store.has_snapshot()`) before `graph_writer.complete_snapshot()` transitions the Neo4j snapshot to `completed`.
   - Prevented race conditions where API readers or traversals could observe a completed graph snapshot before its source files were promoted and verified.
   - On error, compensating rollback invokes `source_store.discard_snapshot()` and transitions the Neo4j snapshot to `failed`.
2. Startup Reconciliation & Crash Recovery (`src/services/source_store.py`, `src/api/main.py`):
   - Implemented `SourceStore.reconcile_on_startup(reader, writer)` invoked within the FastAPI lifespan startup context manager.
   - Automatically detects and purges abandoned `.staging_<snapshot_id>` directories left behind by abnormal termination (e.g. `SIGKILL`, crash, power loss).
   - Removes orphaned permanent snapshot storage directories for snapshots marked `failed` in Neo4j.
   - Detects Neo4j snapshots marked `completed` whose physical files are missing or corrupted on disk, safely updating their status to `failed` to prevent phantom responses.
3. Source Response-Size Limits & Truncation Metadata (`src/services/source_store.py`, `src/api/routes/snapshots.py`, `src/api/schemas/response.py`):
   - Added `max_lines` query parameter (default 500, clamped between 1 and 1000).
   - Enforced a hard response size ceiling of 256 KB (`MAX_RESPONSE_BYTES = 262_144`).
   - Extended `SourceSliceResult` and `SourceCodeResponse` with explicit truncation metadata: `is_truncated: bool`, `target_truncated: bool`, and `truncation_reason: Optional[str]`.
   - Guaranteed that truncated responses preserve whole line boundaries without broken UTF-8 byte sequences.
4. Frontend Truncation Awareness (`public/app.js`, `public/styles.css`):
   - Added a `.source-truncation-banner` alerting developers when a source slice has been truncated due to exceeding the line or byte limit, showing actual slice lines vs target span.
5. Persistent Source Retrieval & Isolation Across Backend Restarts:
   - Added live integration test (`test_live_source_persistence_across_app_restarts_and_snapshot_isolation` in `tests/integration/test_api_live_integration.py`).
   - Verified that new API instances can retrieve persistent source code without re-uploading, and that distinct snapshots retain total file isolation even when sharing identical filenames.
6. Test Suite Expansion & Quality Verification:
   - Authored 5 new unit tests in `tests/unit/test_source_store.py` (`TestSourceStoreLimitsAndReconciliation`) covering line truncation, byte truncation, staging cleanup, orphaned directory removal, and missing source reconciliation.
   - Full test suite expanded from 182 to **188 passing tests** across 14 test modules (0 failures, 0 warnings).

Files Modified:
- `src/graph/graph_writer.py`: Added staged snapshot completion controls (`mark_completed`, `complete_snapshot`, `fail_snapshot`).
- `src/services/pipeline_service.py`: Staged persistence with source verification before Neo4j completion.
- `src/services/source_store.py`: Startup reconciliation, response size caps, line truncation, and truncation metadata.
- `src/api/main.py`: Connected startup reconciliation to app lifespan.
- `src/api/routes/snapshots.py`: Added `max_lines` parameter and truncation metadata passing.
- `src/api/schemas/response.py`: Updated `SourceCodeResponse` with truncation fields.
- `public/app.js`: Rendered `.source-truncation-banner`.
- `public/styles.css`: Added styles for source truncation notification banner.
- `tests/unit/test_source_store.py`: Added 5 new tests for truncation and reconciliation.
- `tests/integration/test_api_live_integration.py`: Added restart persistence and snapshot isolation test.
- `ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `MODULE_GUIDE.md`, `DEVELOPMENT_GUIDE.md`, `CHANGELOG.md`: Updated architecture and API documentation with accurate staged persistence terminology.

---

### Entry 015 — Milestone 2.3: Persistent Source Storage & Code Viewer
Date: 09 November 2026  
Status: Completed  
Objective:
Implement persistent source-code storage and actual source-code retrieval for GraphTrace AI. Enable a developer to select any function, method, or class in the knowledge graph and inspect its original source code with contextual line-by-line syntax highlighting inside the frontend inspector, even after upload archives and temporary extraction directories are permanently removed. Maintain strictly local-first execution under the ₹0 zero-cost policy.

Work Completed:
1. Persistent Source Code Storage Service (`src/services/source_store.py`):
   - Implemented `SourceStore` managing permanently isolated snapshot storage under `data/snapshots/<snapshot_id>/src/` accompanied by `manifest.json`.
   - Built atomic staging and commitment lifecycle: unpacked repository files are staged into `.staging_<snapshot_id>`, verified against manifest SHA-256 digests, and atomically promoted to permanent storage upon successful Neo4j graph commitment.
   - Enforced compensating cleanup (`discard_snapshot`): removes staging or partially persisted snapshot storage if parsing or graph persistence fails.
   - Hardened security: strictly rejects directory traversal attacks (`..`), absolute escapes, and symbolic links via POSIX checks and `is_relative_to()`.
   - Built tamper detection: dynamically verifies stored file digests against `manifest.json` on retrieval, raising `SourceIntegrityError` if files were altered on disk.
   - Implemented bounded slicing: `get_source_slice()` retrieves target entity line spans with configurable contextual lines (clamped 0–50), returning structured line items with `line_number`, `content`, and `is_target` highlight flags.
2. Ingestion & Pipeline Orchestration Integration (`src/services/pipeline_service.py`):
   - Integrated `SourceStore` into `PipelineService.execute_pipeline()`.
   - Updated extraction to use isolated temporary directories (`tempfile.mkdtemp()`) cleaned up immediately via `finally` blocks.
   - Preserved snapshot lifecycle invariant: a snapshot is queryable as completed only when Neo4j metadata and persistent source storage on disk are both committed and consistent.
3. Backend REST Endpoint (`GET /api/v1/snapshots/{snapshot_id}/source`):
   - Implemented route in `src/api/routes/snapshots.py` with dependency-injected `SourceStore` and `GraphReader`.
   - Validates completed snapshot existence, storage availability, entity existence, and source file path association.
   - Returns typed `SourceCodeResponse` containing slice coordinates, target boundaries, total file lines, line items, SHA-256 digest, and character encoding.
   - Maps errors to standard HTTP status codes: 404 (snapshot/entity/file not found), 400 (security traversal / invalid path), 409 (integrity mismatch), 500 (internal store error).
4. Centralized REST Client Extension (`public/api.js`):
   - Added `getSnapshotEntitySource(snapshotId, entityId, contextLines = 10)` to `window.GraphTraceAPI`.
5. Frontend Entity Inspector Code Viewer (`public/app.js`, `public/styles.css`):
   - Replaced static coordinate metadata placeholder in the Code tab with a responsive, scrollable code viewer.
   - Implemented safe DOM rendering: lines and line numbers are constructed via `document.createElement()` and `textContent`, eliminating XSS vulnerabilities and raw `innerHTML` evaluation.
   - Target lines within declared entity bounds (`is_target: true`) are highlighted with accent borders and tinted backgrounds (`.line-target-highlight`).
   - Added loading spinner during retrieval and informative error states if source code is unavailable.
   - Implemented automatic scroll centering onto the first target line upon code load.
   - Ensured stale display prevention: selection of another node immediately clears previous source lines.
6. Testing & Quality Verification:
   - Authored 10 comprehensive unit tests in `tests/unit/test_source_store.py` covering staging, atomic promotion, rollback discard, contextual slicing, boundary clamping, symlink rejection, path traversal rejection, and SHA-256 tamper detection.
   - Authored 5 new API route tests in `tests/unit/test_api_routes.py` verifying status codes, schema validation, entity validation, and error mappings.
   - Authored live end-to-end integration test in `tests/integration/test_api_live_integration.py` proving ZIP upload -> Neo4j persistence -> SourceStore commit -> live code slice retrieval matching uploaded source.
   - Extended `tests/integration/test_frontend_integration.py` to verify API client export and end-to-end workflow slice retrieval.
   - Verified 100% test pass rate across the full suite: **182 passed out of 182 tests** (0 warnings).

Files Created:
- `src/services/source_store.py`: Persistent source storage service.
- `tests/unit/test_source_store.py`: Unit test suite for `SourceStore`.

Files Modified:
- `.gitignore`: Ignored `data/` and `.graphtrace/`.
- `src/api/dependencies.py`: Added `get_source_store` dependency singleton.
- `src/api/routes/snapshots.py`: Added `GET /api/v1/snapshots/{snapshot_id}/source` endpoint.
- `src/api/schemas/response.py` & `src/api/schemas/__init__.py`: Added `SourceLineResponse` and `SourceCodeResponse`.
- `src/services/pipeline_service.py`: Integrated `SourceStore` staging, commit, and cleanup into pipeline execution.
- `public/api.js`: Added `getSnapshotEntitySource` to `GraphTraceAPI`.
- `public/app.js`: Added code viewer rendering, target highlighting, safe DOM manipulation, and stale code clearing.
- `public/styles.css`: Added styling for source viewer card, code lines, line numbers, and target highlighting.
- `tests/unit/test_api_routes.py`: Added 5 route tests for source retrieval.
- `tests/integration/test_api_live_integration.py`: Added live integration test for source retrieval.
- `tests/integration/test_frontend_integration.py`: Extended asset serving and API workflow tests.
- `README.md`, `ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `MODULE_GUIDE.md`, `DEVELOPMENT_GUIDE.md`, `CHANGELOG.md`: Updated documentation.

---

### Entry 014 — Milestone 2.2: Post-Implementation Quality & Factuality Audit
Date: 09 November 2026  
Status: Completed  
Objective:
Perform a comprehensive audit of Milestone 2.2 implementation, source code, test suite, and technical documentation. Ensure 100% technical fidelity across graph algorithms, rendering technology, test counts, source inspection limits, test relationship support, and data separation.

Work Completed:
1. Test Count Accuracy & Breakdown Reconciled:
   - Investigated the 166 vs. 184 discrepancy: confirmed that exactly 166 tests exist and pass across 13 test files (43 integration tests, 123 unit tests). Disproved hallucinated file names from prior report table.
   - Diagnosed upstream `StarletteDeprecationWarning` (regarding `httpx` in `starlette.testclient`) under Python 3.14; configured targeted filter in `pytest.ini`, bringing the test suite to **166 passed, 0 failures, 0 warnings**.
2. Cycle Detection Implementation Verified & Documented:
   - Confirmed the cycle detection engine (`src/traversal/cycle_detector.py`) uses **Neo4j Cypher bounded variable-length cyclic path matching** (`MATCH path = (start)-[rels:{type}*1..max_depth]->(start)`) with Python-side canonical rotation deduplication (`canonical_nodes = tuple(node_ids[min_idx:] + node_ids[:min_idx])`).
   - Removed inaccurate references to "Tarjan's algorithm" from `public/app.js`, `DEVELOPMENT_GUIDE.md`, and project logs.
3. Path Finding Implementation Verified & Documented:
   - Confirmed path finding (`src/traversal/path_finder.py`) delegates to **Neo4j Cypher bounded path pattern matching** (`MATCH path = (src)-[rels*1..depth]->(tgt)`) ordered by `length(path) ASC LIMIT $limit`.
   - Corrected documentation to clarify that the engine returns all directed paths up to the limit ordered by shortest hop length first, rather than a custom in-memory Python BFS queue.
4. Graph API Bounds & Dangling Relationship Prevention:
   - Verified that `GET /api/v1/snapshots/{snapshot_id}/graph` enforces `node_limit` (1-1000) and `edge_limit` (1-2000) at the Cypher query level via `WITH s, n LIMIT $node_limit`.
   - Confirmed that dangling edges are strictly prevented via `WHERE r.snapshot_id = s.id AND src IN nodes AND tgt IN nodes`, ensuring relationships only reference nodes included in the bounded response.
   - Updated `API_DOCUMENTATION.md` to accurately document `node_limit` and `edge_limit` query parameters.
5. Visualization Terminology Clarified:
   - Confirmed `public/app.js` renders using an **HTML5 2D Canvas context (`getContext('2d')`)** with mathematical perspective projection matrix calculation (`820 / (820 + depth)`).
   - Reconciled technical documentation across `ARCHITECTURE.md`, `MODULE_GUIDE.md`, `DEVELOPMENT_GUIDE.md`, and `CHANGELOG.md` to describe the 3D mode as a zero-dependency pseudo-3D perspective projection, eliminating inaccurate claims of WebGL or Three.js usage.
6. Test Relationship Support Clarified:
   - Verified that `TESTS` relationships are not extracted by `PythonAstParser` or supported in `RelationshipType`/Neo4j schema.
   - Updated the UI Tests tab (`testsPage()` and node inspector) to honestly communicate that test suite parsing and `TESTS` edges are planned for future milestones, preventing fabricated verification claims.
7. Source-Code Inspection Limitations Clarified:
   - Verified that the Entity Inspector Code tab inspects AST-extracted symbol metadata, coordinates (`start_line`, `end_line`), and docstrings from Neo4j, rather than streaming raw source code from disk archives.
   - Updated UI descriptions to communicate this limitation accurately.
8. Frontend Integration Testing Scope Clarified:
   - Clarified that `tests/integration/test_frontend_integration.py` consists of HTTP static asset serving tests and API-level workflow sequence emulation using Starlette `TestClient`.
   - Renamed test class to `TestFrontendAPIWorkflowEmulation` and documented that headless browser automation (Playwright/Selenium) is not utilized.
9. Demo and Live Data Separation Hardened:
   - Corrected `isLiveMode()` in `public/app.js` to evaluate `backendAvailable && Boolean(activeSnapshotId)`. Empty snapshots now render an explicit empty state on canvas rather than silently reverting to sample project nodes.
10. Centralized Application Versioning:
   - Created `src/__init__.py` defining `__version__ = "0.7.0"`.
   - Replaced hardcoded version strings across `src/api/main.py`, `src/api/routes/health.py`, `public/index.html`, and documentation.

Files Modified:
- `pytest.ini`: Added warning filter for Starlette testclient deprecation.
- `src/__init__.py`: Centralized `__version__ = "0.7.0"`.
- `src/api/main.py`: Imported central `__version__`.
- `src/api/routes/health.py`: Imported central `__version__`.
- `public/index.html`: Updated footer version string.
- `public/app.js`: Corrected live mode condition, cycle detection labels, test tab roadmap notice, code tab coordinates explanation, and empty snapshot handling.
- `tests/integration/test_frontend_integration.py`: Clarified test scope and renamed emulation test class.
- `API_DOCUMENTATION.md`: Corrected graph query parameter names (`node_limit`, `edge_limit`).
- `ARCHITECTURE.md`: Clarified pseudo-3D perspective projection on 2D canvas.
- `MODULE_GUIDE.md`: Clarified pseudo-3D canvas rendering.
- `DEVELOPMENT_GUIDE.md`: Replaced Tarjan reference with Cypher cycle detection description.
- `CHANGELOG.md`: Updated visualization description.
- `PROJECT_DEVELOPMENT_LOG.md`: Added Entry 014.

---

### Entry 013 — Milestone 2.2: Frontend and Backend Integration
Date: 09 November 2026  
Status: Completed  
Objective:
Connect the existing GraphTrace AI frontend (`public/`) to the completed FastAPI backend (`127.0.0.1:8000`) and Neo4j Community Edition. Enable a developer to upload a real Python repository, process it through the extraction and persistence pipeline, explore the resulting knowledge graph in 2D and 3D canvas modes, inspect individual code entities, and analyze call paths and dependency cycles using actual Neo4j data with ₹0 cost.

Work Completed:
1. Static Asset Serving & Route Coexistence:
   - Configured FastAPI `src/api/main.py` to serve frontend static files directly from `public/` at `/` using Starlette `StaticFiles(directory=..., html=True)`.
   - Preserved routing precedence: `/api/v1` routers and Swagger docs (`/docs`, `/openapi.json`) are mounted strictly prior to static file mounting, avoiding route collision or endpoint shadowing.
2. Bounded Snapshot Graph Backend Endpoint:
   - Implemented `GET_SNAPSHOT_GRAPH` Cypher query in `src/graph/queries.py` extracting nodes and evidentiary relationships within a completed snapshot, using `coalesce(n.name, n.path, n.id)` to guarantee non-null node names across all node types (including `SourceFile`).
   - Extended `src/graph/graph_reader.py` with `get_snapshot_graph(snapshot_id, limit=200)` returning `SnapshotGraphData`.
   - Created Pydantic DTO models `GraphNodeResponse`, `GraphEdgeResponse`, and `SnapshotGraphResponse` in `src/api/schemas/response.py`.
   - Implemented `GET /api/v1/snapshots/{snapshot_id}/graph` route in `src/api/routes/snapshots.py`.
3. Centralized REST Client (`public/api.js`):
   - Implemented `window.GraphTraceAPI` as a zero-dependency vanilla JS REST client communicating with `http://127.0.0.1:8000/api/v1`.
   - Encapsulates 14 endpoints: `getHealth()`, `uploadRepository()`, `getRepositories()`, `getSnapshots()`, `getSnapshotMetrics()`, `getSnapshotGraph()`, `getEntities()`, `getEntity()`, `getEntityDependencies()`, `getEntityCallers()`, `getEntityCallees()`, `getEntityHierarchy()`, `findPath()`, and `detectCycles()`.
   - Provides resilient error handling, status decoding, and non-blocking JSON parsing.
4. Interactive Application Controller & Canvas Visualizer (`public/app.js`):
   - Replaced static sample data reliance with live backend synchronization, preserving sample data purely as an offline fallback when backend or Neo4j is offline.
   - Connected Repository Upload dialog with drag-and-drop, file picker, progress spinner, and automatic active snapshot reload.
   - Connected Repository Selector modal allowing seamless switching between stored repositories and snapshots.
   - Wired live node selection to inspector panel displaying exact AST source coordinates, qualified names, and incoming/outgoing relationships from Neo4j.
   - Updated Canvas graph rendering: executes an automated 2D force-directed layout simulation on live graph nodes, supporting both 2D force map and pseudo-3D mathematical perspective projection modes.
   - Added interactive Traversal controls: connected "Detect Cycles" button executing Cypher bounded cycle detection (1-5 hops) with canonical rotation deduplication and "Trace Path Between Entities" finding shortest directed paths.
   - Enforced honest UX labeling: clearly marked AI Reasoning dialog as "Milestone 3 Preview" (deterministic AST symbol lookup currently active) and dynamic test execution as "Scheduled for future milestones".
5. Testing & Verification:
   - Authored unit tests `test_get_snapshot_graph_success` and `test_get_snapshot_graph_not_found` in `tests/unit/test_api_routes.py`.
   - Authored live integration test `test_live_snapshot_graph` in `tests/integration/test_api_live_integration.py`.
   - Authored 8 frontend integration tests in `tests/integration/test_frontend_integration.py` verifying HTML/CSS/JS static serving, API route coexistence, and sequential REST API workflow emulation.
   - Verified 100% test pass rate across the full suite: **166 passed out of 166 tests** (0 warnings).

Technical Decisions:
- Zero-Dependency Client: Used standard `fetch` API and native Promises in `public/api.js` without bundling external HTTP libraries (Axios) to maintain zero build steps and ₹0 footprint.
- Robust Node Fallbacks in Graph Cypher: Wrapped node name and file path selectors with `coalesce` in Cypher queries to handle `SourceFile` nodes that store `path` instead of `name`.
- Dual 2D/3D Force Simulation: Calculated dynamic force-directed coordinates on live nodes upon snapshot switch, seamlessly scaling between 2D canvas and 3D perspective projection.
- Honest Architectural UX: Rather than faking LLM responses, the frontend explicitly identifies deterministic AST/graph lookup and communicates the roadmap for M3 GraphRAG.

Files Created / Modified:
- `src/graph/queries.py`: Added `GET_SNAPSHOT_GRAPH` Cypher query.
- `src/graph/models.py`: Added `GraphEdgeItem` and `SnapshotGraphData` models.
- `src/graph/graph_reader.py`: Implemented `get_snapshot_graph()`.
- `src/api/schemas/response.py`: Added `GraphNodeResponse`, `GraphEdgeResponse`, `SnapshotGraphResponse`.
- `src/api/schemas/__init__.py`: Exported new graph response schemas.
- `src/api/routes/snapshots.py`: Added `GET /api/v1/snapshots/{snapshot_id}/graph`.
- `src/api/main.py`: Mounted static files from `public/` at `/` with `html=True`.
- `public/api.js`: Created centralized REST API client.
- `public/app.js`: Integrated live backend synchronization, modals, and canvas renderer.
- `public/styles.css`: Added styles for upload dropzones, status badges, and spinners.
- `public/index.html`: Added dialog elements and loaded `/api.js`.
- `tests/unit/test_api_routes.py`: Added snapshot graph unit tests.
- `tests/integration/test_api_live_integration.py`: Added live snapshot graph test.
- `tests/integration/test_frontend_integration.py`: Created frontend integration test suite.
- `API_DOCUMENTATION.md`: Documented graph endpoint and static asset serving.
- `ARCHITECTURE.md`: Documented frontend integration layer.
- `MODULE_GUIDE.md`: Updated Module 4 specifications.
- `DEVELOPMENT_GUIDE.md`: Added full-stack local workflow guide.
- `CHANGELOG.md`: Logged Milestone 2.2 release.

Next Milestone:
M3.1 — Grounded AI Reasoning & GraphRAG Assistant.

---

### Entry 012 — Milestone 2.1: FastAPI Application & Backend API Layer
Date: 09 November 2026  
Status: Completed  
Objective:
Build a production-oriented local FastAPI REST API layer (`127.0.0.1:8000`) exposing GraphTrace AI capabilities. Coordinate end-to-end repository ingestion, Tree-sitter parsing, snapshot-wide entity resolution, Neo4j graph persistence, and multi-hop dependency intelligence through validated REST endpoints with strict zero-cost and security policies.

Work Completed:
1. Application Lifecycle & Configuration:
   - Configured `src/api/main.py` with modern async `lifespan(app: FastAPI)` context manager verifying Neo4j connectivity at startup and gracefully shutting down connection pools.
   - Bounded host binding to `127.0.0.1:8000` to prevent unintended external exposure.
   - Enforced CORS policy restricting access strictly to local origins (`http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:8000`, `http://127.0.0.1:8000`) with explicit HTTP methods and credentials enabled.
   - Implemented request logging middleware capturing method, path, status code, and latency in milliseconds.
   - Centralized exception handlers mapping `GraphConnectionError` (503), `GraphQueryError` (500), `PathSecurityError` (400), `ZipExtractionError` (400), `ValueError` (400), `RequestValidationError` (422), and `HTTPException` into structured `ErrorResponse` payloads with zero credential leakage.
2. Ingestion Pipeline Orchestration:
   - Implemented `PipelineService` (`src/services/pipeline_service.py`): Top-level coordinator linking archive unpacking (`IngestionService`), AST extraction (`ParsingOrchestrator`), symbol resolution (`RelationshipBuilder`), batch UNWIND persistence (`GraphWriter`), and status transitions (`SnapshotStatus.COMPLETED` or `FAILED`).
3. Dependency Injection Architecture:
   - Implemented `src/api/dependencies.py` managing application singletons and request-scoped injection for `Neo4jDriverFactory`, `Neo4jRepository`, `GraphReader`, `TraversalService`, and `PipelineService`.
4. REST API Route Implementation:
   - Implemented modular routers in `src/api/routes/`:
     - `GET /api/v1/health`: System health and Neo4j connectivity readiness probe.
     - `POST /api/v1/repositories/upload`: ZIP upload and end-to-end pipeline execution returning `PipelineUploadResponse`.
     - `GET /api/v1/repositories`: List registered repositories and snapshot counts.
     - `GET /api/v1/repositories/{repository_id}/snapshots`: List snapshot history for a repository.
     - `GET /api/v1/snapshots/{snapshot_id}/metrics`: Grouped node and relationship counts.
     - `GET /api/v1/snapshots/{snapshot_id}/entities`: Paginated entity query with label, substring search, and file path filters.
     - `GET /api/v1/entities/{entity_id}`: Granular code symbol metadata lookup.
     - `GET /api/v1/entities/{entity_id}/dependencies`: Multi-hop incoming, outgoing, or bidirectional traversal.
     - `GET /api/v1/entities/{entity_id}/callers`: Direct incoming callers.
     - `GET /api/v1/entities/{entity_id}/callees`: Direct outgoing callees.
     - `GET /api/v1/entities/{entity_id}/hierarchy`: Superclass and subclass inheritance tree.
     - `GET /api/v1/traversal/path`: Directed connective path discovery between two entities.
     - `GET /api/v1/traversal/cycles`: Closed dependency cycle detection.
5. Testing & Verification:
   - Authored 22 unit tests in `tests/unit/test_api_routes.py` covering all routes, dependency overrides, schema validation, and exception handling.
   - Authored 9 end-to-end integration tests in `tests/integration/test_api_live_integration.py` against running local Neo4j Community Edition validating ZIP upload, snapshot indexing, entity search, callers, callees, multi-hop dependencies, hierarchy exploration, and cycle detection.
   - Verified 100% pass rate across entire test suite: 155 passed in 2.10s.

Technical Decisions:
- Fast & Type-Safe DTOs: Used Pydantic v2 schemas (`frozen=True` on responses, strict bounds on query filters).
- Path Parameter Flexibility: Configured `{entity_id:path}` and `{repository_id:path}` in Starlette/FastAPI routes to support colon- and slash-delimited URI identifiers (`func:snap1:file.py:name`) without routing truncation.
- Resilient Health Check: Degraded database status reports gracefully with 200 OK diagnostic status rather than crashing health monitoring infrastructure.
- Zero-Cost Stack: Added FastAPI, Uvicorn, Python-Multipart, and HTTPX (all BSD/MIT open-source) with zero paid services.

Files Created / Modified:
- `requirements.txt`: Added fastapi, uvicorn, python-multipart, httpx.
- `src/graph/queries.py`: Added repository and entity search queries.
- `src/graph/models.py`: Added RepositoryInfo and snapshot_id fields.
- `src/graph/graph_reader.py`: Added repository listing, entity lookup, and paginated search.
- `src/services/pipeline_service.py`: Implemented end-to-end pipeline coordinator.
- `src/api/main.py`: FastAPI app entrypoint, lifespan, CORS, and error handlers.
- `src/api/dependencies.py`: Dependency injection providers.
- `src/api/schemas/request.py`: Pydantic request filter models.
- `src/api/schemas/response.py`: Pydantic response DTOs.
- `src/api/routes/health.py`: Health check endpoint.
- `src/api/routes/repositories.py`: Repository upload and listing endpoints.
- `src/api/routes/snapshots.py`: Snapshot metrics and entity search endpoints.
- `src/api/routes/entities.py`: Entity detail, callers, callees, dependencies, and hierarchy endpoints.
- `src/api/routes/traversal.py`: Path finding and cycle detection endpoints.
- `src/api/routes/__init__.py`: API v1 router aggregator.
- `src/api/__init__.py`: Application exports.
- `tests/unit/test_api_routes.py`: 22 API unit tests.
- `tests/integration/test_api_live_integration.py`: 9 live Neo4j API integration tests.
- `API_DOCUMENTATION.md`: Updated with complete v1 REST API specifications.
- `ARCHITECTURE.md`: Documented API layer and pipeline orchestration.
- `MODULE_GUIDE.md`: Documented Module 5 (Application API layer).
- `DEVELOPMENT_GUIDE.md`: Added instructions for running Uvicorn and testing REST endpoints.
- `CHANGELOG.md`: Logged Milestone 2.1 release.

Next Milestone:
M2.2 — Interactive Frontend Knowledge Graph Explorer & Visualizer.

### Entry 011 — Milestone 1 (Task 5): Graph Traversal & Dependency Intelligence Engine
Date: 09 November 2026  
Status: Completed  
Objective:
Build a deterministic Graph Traversal & Dependency Intelligence Engine capable of exploring real software relationships stored in Neo4j Community Edition without APOC or paid extensions. Provide incoming/outgoing dependency analysis, multi-hop path finding, cycle detection, class inheritance exploration, and strict evidentiary provenance.

Work Completed:
1. Traversal Domain Architecture:
   - Created `src/traversal/models.py` defining immutable DTOs: `TraversalDirection`, `TraversalFilter`, `TraversedEntity`, `TraversedEdge`, `DependencyGraphResult`, `EntityPath`, `PathResult`, `DependencyCycle`, `CycleDetectionResult`, `ClassHierarchyNode`, `ClassHierarchyResult`.
   - Created `src/traversal/queries.py` generating parameterized Cypher with snapshot isolation (`MATCH (s:Snapshot {status: 'completed'})`), strict relationship allowlists, clamped depth bounds ($1 \le \text{depth} \le 10$), limit bounding ($1 \le \text{limit} \le 1000$), and deterministic filtering (`NOT $deterministic_only OR r.relationship_nature = 'deterministic'`).
   - Created `src/traversal/mappers.py` providing type-safe projection from raw Cypher records into evidentiary models.
2. Traversal Domain Services:
   - Implemented `DependencyService` (`src/traversal/dependency_service.py`): 1-hop and multi-hop incoming, outgoing, and bidirectional dependency analysis.
   - Implemented `PathFinder` (`src/traversal/path_finder.py`): Connective path search between two entities, ordered by hop length ascending.
   - Implemented `CycleDetector` (`src/traversal/cycle_detector.py`): Closed dependency loop discovery (self-loops, mutual recursion, multi-node loops) with canonical rotation deduplication to eliminate duplicate representations.
   - Implemented `HierarchyService` (`src/traversal/hierarchy_service.py`): Traversal of object-oriented class hierarchies (`EXTENDS`), extracting direct parents, ancestors, direct children, and descendants.
   - Implemented `TraversalService` (`src/traversal/traversal_service.py`): Unified coordinator facade.
3. Testing & Verification:
   - Authored 14 unit tests in `tests/unit/test_traversal.py` covering model immutability, filter bounds, allowlist validation, query generation, evidentiary mappers, and mocked service dispatch.
   - Authored 18 live integration tests in `tests/integration/test_traversal_live_integration.py` against running local Neo4j Community Edition covering all 18 mandatory verification scenarios:
     1. One-hop incoming dependencies
     2. One-hop outgoing dependencies
     3. Multi-hop traversal
     4. Maximum-depth enforcement
     5. Path finding
     6. Multiple possible paths (diamond topology)
     7. Self-referencing functions (1-node cycle)
     8. Two-node cycles (mutual recursion)
     9. Multi-node cycles (A -> B -> C -> A)
     10. Inheritance traversal (ancestors & descendants)
     11. Snapshot isolation
     12. Failed snapshot exclusion
     13. Heuristic relationship exclusion
     14. Same-line call-site evidence preservation
     15. Missing entities handling
     16. Maximum result count limiting
     17. Relationship-type filtering
     18. Empty graphs handling
   - Full automated test suite expanded from 92 to 124 passing tests (100% pass rate, 0 warnings) in 1.58s.
4. Documentation:
   - Updated `ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `MODULE_GUIDE.md`, `DEVELOPMENT_GUIDE.md`, and `CHANGELOG.md`.

---

### Entry 010 — Neo4j Final Correction Pass & Constraint Verification
Date: 09 November 2026  
Status: Completed  
Objective:
Execute a targeted correction pass verifying Neo4j Community Edition relationship constraint support, validating concurrent endpoint-bound persistence, reconciling ISO/IEC 39075:2024 GQL and Cypher terminology, clarifying ADR 0003 licensing nuances, auditing secret history, and reconciling test suite counts.

Corrections & Verifications Completed:
1. Neo4j Community Relationship Uniqueness Constraint Verification:
   - Verified installed engine version: **Neo4j Community Edition 2026.10.2**.
   - Verified that relationship property uniqueness constraints (`CREATE CONSTRAINT ... FOR ()-[r:TYPE]-() REQUIRE r.id IS UNIQUE`) **are fully supported** and enforced in Community Edition 2026.10.2.
   - Audited existing database state: 26 existing relationship records, 0 duplicate IDs found.
   - Updated `src/graph/schema.py` to add 6 named relationship uniqueness constraints:
     `constraint_rel_calls_id`, `constraint_rel_imports_id`, `constraint_rel_extends_id`, `constraint_rel_defines_id`, `constraint_rel_contains_id`, and `constraint_rel_contains_method_id`.
   - Added live integration test `test_live_relationship_uniqueness_constraint_rejects_duplicates` verifying that duplicate relationship IDs are rejected at the database level with `GraphConstraintError`.
2. Concurrent Persistence & Endpoint Binding Verification:
   - Verified that relationship UNWIND Cypher explicitly binds endpoints via `MATCH (src {id: ...})` and `MATCH (tgt {id: ...})` before executing `MERGE (src)-[r:TYPE {id: ...}]->(tgt)`.
   - Tested repeated and concurrent persistence against live Neo4j with 3 simultaneous worker threads (`test_live_repeated_and_concurrent_persistence_idempotency`). Verified that the official driver catches transient write deadlocks and retries with backoff, resulting in 100% completion and identical graph states.
   - Formally documented the separation between database-level and application-level guarantees in `DATABASE_SCHEMA.md`.
3. Cypher vs. ISO GQL Standard Terminology Alignment:
   - Updated `DATABASE_SCHEMA.md` to state accurately:
     - GQL: International standard **ISO/IEC 39075:2024 Information technology — Database languages — GQL**.
     - Cypher: Neo4j's graph query language, featuring substantial syntactic and semantic alignment with GQL.
     - Avoided overstating compatibility or equating the two distinct specifications.
4. ADR 0003 Licensing Clarification:
   - Updated `decisions/0003-neo4j-community-license-and-process-boundary.md` distinguishing Neo4j Community (GPL-3.0), driver (Apache-2.0), and application code (unfinalized project license; not claimed as MIT).
   - Nuanced the network process boundary analysis, acknowledging that network isolation is an architectural separation rather than an absolute legal guarantee.
   - Formally documented bundling/distribution implications (GraphTrace AI does not redistribute Neo4j binaries).
5. Git Secret History Audit & Cleanup:
   - Checked repository Git commit history; confirmed that commit `7955d97` introduced the default fallback password and commit `74cff65` removed it.
   - Cleaned leftover lines from `DEVELOPMENT_GUIDE.md` and log prose.
   - Confirmed zero credentials exist in committed files. Recommended rotation and `git-filter-repo` history sanitization prior to public repository sharing.
6. Test Count Reconciliation:
   - Total Collected Tests: **92** (85 unit tests, 7 live integration tests).
   - Passed: **92**, Failed: **0**, Skipped: **0**, Warnings: **0**. Total execution time: 1.78s.

---

### Entry 009 — Quality Gate Audit & Hardening: Neo4j Knowledge Graph Persistence Engine
Date: 09 November 2026  
Status: Completed  
Objective:
Perform focused security, reliability, and correctness audit of the Neo4j Knowledge Graph Persistence Engine (M1 Task 4). Ensure absolute credential protection, collision-free relationship identity, rigorous snapshot consistency, academic documentation precision, licensing compliance, and complete regression test coverage.

Audit Findings & Hardening Implemented:
1. Credential Security:
   - Removed hardcoded default fallback password from `src/integrations/neo4j/config.py`.
   - Password is now strictly required via `NEO4J_PASSWORD` environment variable or `.env` file (`Optional[str]` defaulting to `None`).
   - Implemented `sanitize_uri()` to strip credentials (`user:pass@`) from URIs in all logs and exception messages.
   - Verified that `.env` and all `.env.*` variants are git-ignored in `.gitignore`.
   - Created `.env.example` with placeholders only.
2. Relationship Identity & Same-Line Call Disambiguation:
   - Extended `ExtractedCallSite`, `ExtractedRelationship`, `EvidenceRelationship`, and `CallerNode` to capture `start_column` and `end_column`.
   - Incorporated `start_column` into `relationship_id` (`rel:<snap>:calls:<file>:<caller>:<line>:<col>:<expr>`), eliminating collisions for multiple identical calls on the same line (`f() + f()`), nested identical calls (`f(f(x))`), and multiple calls across lines.
   - Batch UNWIND Cypher queries persist `start_column` and `end_column` on all edges and in unresolved references.
3. MERGE & Idempotency Precision:
   - Documented in `DATABASE_SCHEMA.md` that Neo4j Community Edition only enforces unique constraints on *node* properties (`(n:Label).id`).
   - Clarified that relationship uniqueness is an *application-level* guarantee enforced via deterministic relationship IDs, UNWIND batches, and single-writer snapshot serial execution.
4. Snapshot Consistency & Isolation:
   - Guarded `GraphReader` Cypher queries with `MATCH (s:Snapshot {id: $snapshot_id, status: 'completed'})` so incomplete (`staging`, `processing`) or `failed` snapshots expose zero graph nodes/relationships.
   - Updated `MERGE_SNAPSHOT` query to clear previous `error_message` upon retry (`s.error_message = null`).
5. Academic Documentation Corrections:
   - Updated `DATABASE_SCHEMA.md` (Sections 4.5 and 5) with precise computer science terminology:
     - Clarified Index-Free Adjacency (IFA) complexity ($O(k)$ where $k$ is vertex degree, vs. relational index lookups $O(\log N)$ per hop).
     - Documented MERGE concurrency semantics, read-committed transaction isolation, batch write memory bounds, and ISO/IEC 39075:2024 GQL standardization history.
6. Licensing Compliance:
   - Documented Neo4j Community Edition's GPL-3.0 license in `decisions/0003-neo4j-community-license-and-process-boundary.md`.
   - Verified that communicating over TCP via the Bolt protocol using the Apache-2.0 `neo4j` Python driver creates a distinct network process boundary that does not infect the application code.
   - Updated ADR 0002 (Section 5) reflecting this architecture exception.
7. Testing & Verification:
   - Added unit tests in `tests/unit/test_graph_persistence.py` for URI sanitization, credential masking, same-line call resolution, nested call resolution, multiline call disambiguation, batch column payload preservation, and snapshot uncompleted masking.
   - Added live integration tests in `tests/integration/test_neo4j_live_integration.py` against running local Neo4j:
     - `test_live_same_line_and_nested_calls_preserve_identity`: Verifies 4 distinct call sites and edges for `double(1) + double(2)` and `double(double(3))`.
     - `test_live_failed_snapshot_hidden_and_retry_lifecycle`: Verifies failed snapshot entities remain invisible, prior snapshot remains intact, retry clears error message, and completes snapshot cleanly.
   - Updated modern Cypher scoped subquery syntax (`CALL (s) { ... }`) eliminating DBMS deprecation warnings.
   - Full test suite: 90/90 tests passing (100% pass rate, 0 warnings).

---

### Entry 008 — Milestone 1 (Task 4): Neo4j Knowledge Graph Persistence Engine
Date: 09 November 2026  
Status: Completed  
Objective:
Persist the in-memory ResolvedSnapshotGraph into a locally running Neo4j Community Edition database using the official Python driver. Ensure batch UNWIND execution, idempotent MERGE queries, strict individual call-site preservation, snapshot lifecycle staging, and zero-cost local execution.

Work Completed:
- Verified Zero-Cost compliance: Neo4j Community Edition (GPL-3.0) and official `neo4j` Python driver (Apache-2.0, version 6.4.1) pinned in `requirements.txt`. ₹0 development expenditure maintained.
- Configured and installed local Neo4j Community instance via Homebrew (`brew install neo4j`) with OpenJDK 21, running on `bolt://localhost:7687`.
- Built integration layer `src/integrations/neo4j/`:
  - `config.py`: `Neo4jConfig` with environment variable loading, connection timeout/pool tuning, and password masking in `__repr__`.
  - `driver.py`: `Neo4jDriverFactory` managing lazy driver initialization, session creation, and health verification (`verify_connectivity`).
  - `repository.py`: `Neo4jRepository` abstracting managed read/write transactions and error translation (`GraphQueryError`, `GraphConstraintError`).
- Built graph domain and schema layer `src/graph/`:
  - `models.py`: Data models for `SnapshotStatus` (`STAGING`, `PROCESSING`, `COMPLETED`, `FAILED`), `NodeLabel`, `PersistenceResult`, `GraphSnapshotInfo`, `EvidenceRelationship`, `CallerNode`, `DependencyEdge`, `GraphMetrics`.
  - `schema.py`: Strict allowlists (`ALLOWLIST_NODE_LABELS`, `ALLOWLIST_RELATIONSHIP_TYPES`) preventing Cypher injection, and `SchemaInitializer` creating 7 uniqueness constraints and 5 lookup indexes in Neo4j.
  - `queries.py`: Parameterized Cypher templates for snapshot staging, completion, and batch UNWIND node/relationship merging.
  - `graph_writer.py`: `GraphWriter` orchestrating the snapshot persistence lifecycle:
    1. STAGING status for Repository and Snapshot nodes.
    2. Batch UNWIND creation for `SourceFile`, `Class`, `Function`, and `Method` nodes.
    3. Batch UNWIND creation for relationships (`CONTAINS`, `DEFINES`, `CONTAINS_METHOD`, `IMPORTS`, `EXTENDS`, `CALLS`). Preserves individual call-site evidence by using `relationship_id` on the edge.
    4. Auditing unresolved references on `s.unresolved_references_json` without creating phantom target nodes.
    5. Count validation and COMPLETED transition (or FAILED on error, leaving prior completed snapshots intact).
  - `graph_reader.py`: `GraphReader` implementing graph exploration: `list_snapshots`, `get_snapshot`, `get_classes_and_functions`, `find_outgoing_dependencies`, `find_incoming_callers`, `get_relationship_evidence`, `count_nodes_and_relationships`.
- Testing:
  - Authored 19 unit tests in `tests/unit/test_graph_persistence.py` verifying config security, driver lifecycle, schema allowlists, transaction errors, batch UNWIND, and mock persistence lifecycle.
  - Authored 3 live integration tests in `tests/integration/test_neo4j_live_integration.py` executing against the live local Neo4j database: testing real schema constraints, multi-file end-to-end ingestion, multiple call-site preservation, idempotent repeated writes, and multi-snapshot version isolation with scoped cleanup.
  - Created `pytest.ini` configuring test paths and custom markers.
  - Full test suite: 80/80 tests passing in 0.88s (100% pass rate, 0 warnings).

---

### Entry 007 — Milestone 1 (Task 3): Snapshot-wide Entity Resolution & Relationship Builder
Date: 09 November 2026  
Status: Completed  
Objective:
Build a repository-wide entity resolution engine that converts extracted software entities and syntactic call sites from Task 2 into structured, evidence-backed software relationships across the complete repository snapshot without re-parsing files.

Work Completed:
- Created domain models in `src/resolution/models.py`:
  - `RelationshipType` enum: `CONTAINS`, `DEFINES`, `CONTAINS_METHOD`, `IMPORTS`, `EXTENDS`, `CALLS`.
  - `ResolutionStatus` enum: `DETERMINISTIC`, `AMBIGUOUS_MULTI_TARGET`, `UNRESOLVED_DYNAMIC`, `UNRESOLVED_EXTERNAL`.
  - `RelationshipNature` enum: `DETERMINISTIC`, `HEURISTIC`.
  - `ExtractedRelationship` and `ResolvedSnapshotGraph` Pydantic models with full provenance tracking (source/target entity IDs, symbol keys, source file, 1-indexed lines, extraction method, confidence, metadata).
- Implemented `SymbolIndex` in `src/resolution/symbol_index.py`:
  - Rapid $O(1)$ lookups for modules, classes, functions, and methods.
  - Per-file symbol tables indexing local definitions and imported symbols.
  - Global symbol maps (`class_by_qualname`, `func_by_qualname`, `file_by_module_path`).
- Implemented `ModuleResolver` in `src/resolution/module_resolver.py`:
  - Python module dotted path calculation from repository relative paths (supporting single-file modules and package directories with `__init__.py`).
  - Strict relative import resolution (`.` and `..` levels) preserving package boundary semantics.
  - Local vs. external module discrimination.
- Implemented `ImportResolver` in `src/resolution/import_resolver.py`:
  - Resolved `import module`, `import module as alias`, `from module import symbol`, and `from module import symbol as alias`.
  - Emitted evidence-backed `IMPORTS` relationships between source files and target modules/symbols.
- Implemented `InheritanceResolver` in `src/resolution/inheritance_resolver.py`:
  - Resolved base class references across local file declarations, imported symbols, and external libraries.
  - Emitted `EXTENDS` relationships capturing full class hierarchy trees.
- Implemented `CallResolver` in `src/resolution/call_resolver.py`:
  - Conservative call resolution algorithm:
    1. Caller parameter shadowing guard (avoids false-positive resolution when parameters shadow function names).
    2. `self.method()` and `cls.method()` resolution across local methods and inherited class hierarchies.
    3. Direct local and imported function calls.
    4. Constructor instantiation calls (`ClassName()`).
    5. Aliased imports and module attribute calls (`module.func()`).
  - Unresolved or dynamically dispatched calls categorized explicitly as `UNRESOLVED_DYNAMIC` or `UNRESOLVED_EXTERNAL`.
- Implemented `RelationshipBuilder` in `src/resolution/relationship_builder.py`:
  - Orchestrated structural relationships (`CONTAINS`, `DEFINES`, `CONTAINS_METHOD`) and semantic code relationships (`IMPORTS`, `EXTENDS`, `CALLS`).
  - Produced `ResolvedSnapshotGraph` with summary metrics.
- Authored 9 integration tests in `tests/unit/test_relationship_builder.py` validating cross-file calls, aliasing, relative imports, class inheritance, self/cls dispatch, circular imports, external calls, and structural integrity.

Testing & Results:
- Full test suite: 58/58 tests passing in 0.23s with 0 warnings.
- Zero-cost budget verified (₹0 cost, 0 paid APIs, 0 cloud expenses).

---

### Entry 006 — Quality Audit & Hardening: Tree-sitter Python Parser
Date: 09 November 2026  
Status: Completed  
Objective:
Perform focused quality audit and hardening of the Tree-sitter Python parser: fix method-nested function misclassification, enforce accurate inclusive line spans, add stable logical symbol keys alongside snapshot entity IDs, support PEP 263 source encodings, prevent local call resolution on shadowed parameters, and resolve pytest warnings.

Audit Findings & Refactorings:
1. Method-Nested Functions Misclassification (High): Inner functions defined inside class methods were incorrectly classified as class methods. Refactored `PythonAstVisitor` to track immediate parent scope; functions inside methods are now correctly extracted as `ExtractedFunction` with `is_nested=True` and qualified name `<Class>.<method>.<locals>.<fn>`.
2. Nested Classes Inside Functions: Functions declaring local classes now produce qualified names like `<func>.<locals>.<Class>`.
3. Inclusive Line Coordinate Accuracy: Calculated line spans so that nodes ending at column 0 of a newline correctly map to the previous row's inclusive 1-based line number.
4. Stable Logical Symbol Keys vs Snapshot IDs: Added `symbol_key` (`class:<file>:<qualname>`, `func:<file>:<qualname>`) to enable cross-snapshot node matching while preserving snapshot-specific `entity_id`.
5. PEP 263 Source Encodings: Added `tokenize.detect_encoding` normalization in `PythonAstParser` to support non-UTF-8 encodings (e.g. ISO-8859-1 / Latin-1) without character corruption.
6. Local Call Resolution on Shadowed Parameters: Prevented call site target resolution when a parameter in the caller's scope shadows the target function name.
7. CST vs AST Terminology: Clarified across docstrings that Tree-sitter outputs a Concrete Syntax Tree (CST) while our visitor extracts an Abstract Syntax Tree (AST) domain representation.
8. Pytest Warning Resolution: Caught expected `zipfile.ZipFile` duplicate name warning via `pytest.warns(UserWarning)` in test fixture.

Testing & Results:
- Expanded test suite from 44 to 49 unit and integration tests (+5 new regression tests).
- 49/49 tests passing in 0.23s with 0 warnings.

---

### Entry 005 — Milestone 1 (Task 2): Tree-sitter Python AST Intelligence Parser
Date: 09 November 2026  
Status: Completed  
Objective:
Build a Python AST extraction engine using Tree-sitter and integrate it with the Repository Ingestion Engine. Extract classes, functions, methods, imports, and syntactic call sites with exact 1-indexed coordinates and deterministic entity identifiers without executing code.

Work Completed:
- Performed Zero-Cost audit and verified MIT licenses for `tree-sitter` (0.26.0) and `tree-sitter-python` (0.25.0) on Python 3.14 on macOS Apple Silicon. Recorded in `requirements.txt`.
- Created domain models in `src/parsers/models.py`: `ExtractedClass`, `ExtractedFunction`, `ExtractedMethod`, `ExtractedImport`, `ExtractedCallSite`, `ParsingError`, `ParsedFileResult`, and `RepositoryExtractionResult` with immutable tuples.
- Implemented `LanguageParser` interface and `ParsingOrchestrator` in `src/parsers/base.py`, consuming `SnapshotManifest` as the input boundary.
- Implemented `PythonAttributeExtractor` in `src/parsers/python/extractors.py` extracting docstrings, decorators, parameters, return type annotations, method types (`instance`, `classmethod`, `staticmethod`, `property`), and call types (`direct`, `attribute`, `constructor`, `nested`).
- Implemented `PythonAstVisitor` in `src/parsers/python/visitors.py` traversing Tree-sitter CSTs, maintaining lexical scope stacks, converting 0-based row coordinates to 1-based line spans, generating deterministic entity IDs, and performing local syntactic call target resolution.
- Implemented `PythonAstParser` in `src/parsers/python/parser.py` supporting empty files, syntax error recovery, and unicode sources.
- Authored 13 new unit and integration tests across `tests/unit/test_python_parser.py` and `tests/unit/test_parsing_orchestrator.py`.
- Verified test suite: 44/44 passing tests in 0.26s.

Files Created:
- src/parsers/__init__.py
- src/parsers/models.py
- src/parsers/base.py
- src/parsers/python/__init__.py
- src/parsers/python/extractors.py
- src/parsers/python/visitors.py
- src/parsers/python/parser.py
- tests/unit/test_python_parser.py
- tests/unit/test_parsing_orchestrator.py

Technical Decisions:
- Tree-sitter: Selected for fast, incremental, non-executing concrete syntax tree parsing with built-in error node recovery.
- Deterministic Entity IDs: Composite keys (`type:snapshot:file:qualname`) independent of line numbers so line shifts don't invalidate identity.
- Syntactic call sites: Recorded without inventing full call graphs; local calls are tagged `resolved_local` if matching symbols in file scope, otherwise `unresolved`.

Testing:
- 44 automated unit tests covering classes, inheritance, static/class/property methods, async functions, nested functions, decorators, parameters, return annotations, imports/aliases, call sites, unicode, and snapshot manifest integration.

Pending for M1:
- Task 3: Neo4j schema initialization and batch persistence.
- Task 4: Traceability and traversal query service.

---

### Entry 004 — Security & Reliability Audit: Repository Ingestion Engine
Date: 09 November 2026  
Status: Completed  
Objective:
Perform a comprehensive security and reliability audit of the Repository Ingestion Engine, address vulnerabilities, enforce path security, prevent duplicate/collision attacks, guarantee snapshot reproducibility, and enforce model immutability.

Audit Findings & Vulnerabilities Identified:
1. PathSanitizer Sanitization Flaw (High): Stripped leading slashes and drive letters instead of rejecting absolute, Windows drive, or UNC paths.
2. Silent File Overwrites via Duplicate Archive Entries (High): ZIP extractor allowed duplicate entries or normalized path collisions to overwrite files.
3. Unsafe Symbolic Links (High): Symlinks in ZIP entries or repository directories could potentially reference locations escaping the extraction root.
4. Header-Spoofed File Size Limits (Medium): Single file size was validated only against ZIP headers; malicious archives could spoof headers and stream large files.
5. Non-Deterministic Manifest Fingerprinting (Medium): SnapshotManifest lacked an overall content hash independent of timestamps and host filesystem paths.
6. Mutable Pydantic Collections (Low): Model collections used mutable `List[T]`, allowing unintended in-place mutation.

Changes Implemented:
- `src/infrastructure/security.py`: Hardened `PathSanitizer` to strictly reject absolute paths (`/`), Windows drive paths (`C:`), UNC network shares (`\\`), and directory traversal. Documented secret detection heuristic limitations.
- `src/services/zip_extractor.py`: Added duplicate entry detection, normalized-path collision detection, symlink rejection via POSIX mode bits (`stat.S_ISLNK`), and streaming byte checks guarding against header-spoofed individual and cumulative file sizes.
- `src/services/ingestion.py`: Added unsafe symlink pruning for directory walks and file evaluation (`is_relative_to(root_path)`). Deterministically sorted manifest entries and computed canonical `content_hash`.
- `src/domain/models.py`: Converted all collections in `IngestionConfig` and `SnapshotManifest` to immutable `Tuple[T, ...]`. Added `content_hash` field to `SnapshotManifest`.

Testing & Results:
- Expanded test suite from 19 to 31 tests (+12 new security tests).
- Added regression tests for UNC shares, Windows drives, POSIX absolute paths, duplicate archive entries, normalized-path collisions, ZIP symlinks, streaming file size enforcement, cumulative size violations, directory/file symlink pruning, model immutability, and content hash reproducibility.
- Full test suite execution: 31 passed in 0.14s (100% pass rate).

---

### Entry 003 — Milestone 1 (Task 1): Repository Ingestion Engine & Snapshot Manifest
Date: 09 November 2026  
Status: Completed  
Objective:
Implement secure repository ingestion for ZIP archives and directories, noise filtering, secret and binary detection, streaming SHA-256 calculation, and Pydantic snapshot manifests under local storage.

Work Completed:
- Implemented `IngestionConfig`, `FileEntry`, `SnapshotManifest`, `FileStatus`, and `FileClassification` domain models in `src/domain/models.py`.
- Implemented `BinaryDetector` (null bytes & extensions), `SecretDetector` (credentials, private keys, tokens), and `PathSanitizer` (zip-slip prevention) in `src/infrastructure/security.py`.
- Implemented `SecureZipExtractor` in `src/services/zip_extractor.py` with streaming extraction, archive size limits, max file count checks, compression ratio zip-bomb guards, and traversal containment.
- Implemented `IngestionService` in `src/services/ingestion.py` supporting both ZIP archive extraction and internal directory walking, noise pruning (`.git`, `node_modules`, `.venv`, `.DS_Store`), file classification, and streaming SHA-256 hashing.
- Authored 19 comprehensive unit tests covering security, extraction guards, and ingestion across `tests/unit/`.
- Verified test suite: 19/19 passing tests in 0.39s.

Files Created:
- src/domain/models.py
- src/infrastructure/config.py
- src/infrastructure/security.py
- src/services/zip_extractor.py
- src/services/ingestion.py
- requirements.txt
- tests/conftest.py
- tests/unit/test_security.py
- tests/unit/test_zip_extractor.py
- tests/unit/test_ingestion.py

Technical Decisions:
- Clean Architecture separation: domain models are independent of storage or framework logic.
- Streaming file I/O: chunks of 64KB used for extraction and SHA-256 calculation to avoid loading entire repositories into memory.
- Pre-filtering noise directories: in-place pruning in `os.walk` avoids descending into deep vendor trees (`node_modules`, `.git`).

Testing:
- 19 automated unit tests verifying safe extraction, path traversal blocking, zip-bomb rejection, secret detection, binary filtering, and manifest generation.

Pending for M1:
- Task 2: Tree-sitter AST parsing for Python symbols and line coordinates.
- Task 3: Neo4j schema initialization and batch persistence.
- Task 4: Traceability and traversal query service.

---

### Entry 002 — Zero-Cost Development Policy & Governance
Date: 09 November 2026  
Status: Completed  
Objective:
Formulate and enforce the mandatory ₹0 Zero-Cost Development Policy across the entire technology stack.

Work Completed:
- Codified Zero-Cost Policy in `decisions/0002-zero-cost-development-policy.md` (ADR 0002).
- Established local-first infrastructure stack: Python, FastAPI, Neo4j Community (local/Docker), Ollama (local open-weight LLMs).
- Created `CHANGELOG.md` following Keep a Changelog standards.
- Updated `ARCHITECTURE.md`, `DEVELOPMENT_GUIDE.md`, and `README.md` to reflect local-first zero-cost constraints.
- Established strict dependency and licensing audit criteria before introducing new packages.

Technical Decisions:
- Knowledge Graph: Local Neo4j Community Edition (free) over managed paid cloud databases.
- AI Reasoning: Local Ollama runtime (free, open-weights) with pluggable provider interface over proprietary paid APIs.

Testing:
- Policy documentation and dependency guidelines validated against approved zero-cost stack.

---

### Entry 001 — Project Initialization
Date: 09 November 2026  
Status: Completed  
Objective:
Establish the project development environment and engineering standards.

Work Completed:
- Extracted existing Hatchable frontend source (`public/`).
- Initialized Git repository on `main`.
- Created project architecture documentation.
- Defined Modular Monolith architecture.
- Created Neo4j schema documentation.
- Established coding standards.

Files Created:
- ARCHITECTURE.md
- DATABASE_SCHEMA.md
- MODULE_GUIDE.md
- DEVELOPMENT_GUIDE.md
- decisions/0001-engineering-standards-and-architecture.md

Technical Decisions:
Selected Modular Monolith with Clean Architecture.

Reason:
Provides separation of concerns without unnecessary microservice complexity.

Testing:
Git repository initialization verified.

Pending:
- Implement repository ingestion and noise filtering.
- Integrate Tree-sitter for Python AST parsing.
- Establish local Neo4j connection and batch persistence.
- Connect local Ollama instance for grounded explanations.

Next Milestone:
M1 — Repository Intelligence.
