# Changelog

All notable changes to the GraphTrace AI project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added
- **Milestone 4.1.1 (Java AST Extraction & Deterministic Identity)**:
  - `requirements.txt`: Added pinned dependency `tree-sitter-java==0.23.5` alongside `tree-sitter==0.26.0`.
  - `src/parsers/models.py`:
    - Extended common domain models with backward-compatible defaults for Python AST parser:
      - `ExtractedClass`: Added `declaration_kind` (`class`, `interface`, `enum`, `record`), `modifiers`, `type_parameters`, `implemented_interfaces`, `annotations`, `fields`, and `record_components`.
      - `ExtractedMethod`: Added `is_constructor`, `canonical_parameters`, `declared_parameters`, `type_parameters`, `modifiers`, `annotations`, `throws_declarations`, and `is_synthetic`.
      - `ExtractedImport`: Added `is_static` and `is_wildcard`.
      - `ExtractedCallSite`: Added `method_name`, `receiver_expression`, and `argument_count`.
      - Introduced immutable structured value objects: `AnnotationLiteralValue`, `AnnotationArrayValue`, `ExtractedAnnotation`, `ExtractedField`, `ExtractedRecordComponent`, and `DeclaredParameter`.
  - `src/parsers/java/identity.py`:
    - Implemented deterministic entity ID and logical symbol key generation adhering to JLS §§4.6, 8.4.1, 8.4.2.
    - Implemented canonical parameter erasure: leftmost generic bounds resolution (`<T extends Number>` -> `Number`, unbounded `<T>` -> `Object`), varargs conversion to array (`T...` -> `T[]` with `is_varargs=True`), and return type exclusion from method identities.
    - Added deterministic collision disambiguation (`#index`) for duplicate erased signatures in malformed source code.
  - `src/parsers/java/ast_parser.py`:
    - Implemented `JavaAstParser` implementing `LanguageParser` interface for `.java` source files.
    - Implemented recursive CST traversal extracting compilation-unit package declarations, single/wildcard/static imports, classes, interfaces, enums, records, nested classes, explicit methods/constructors, fields, record components, annotations with complex arguments, and syntactic call sites.
    - Enforced per-file error resilience with 1-based source coordinates and graceful syntax error reporting without halting repository processing.
  - `tests/unit/parsers/java/`:
    - Added 19 comprehensive unit tests across `test_java_identity.py` and `test_java_ast_parser.py` testing package imports, multiple top-level declarations, nested types, records/enums/interfaces, constructor overloads, varargs/array normalization, generics leftmost bounds, annotations (positional, named, array, nested, enum, class literal), call sites, and syntax error resilience.
    - All 353 unit and integration tests passing.

## [0.14.1] - 2026-11-11

### Security & Auditing
- **Milestone 3.3 Post-Implementation Audit**:
  - `src/llm/security.py`:
    - Hardened SSRF validation for generic OpenAI-compatible base URLs:
      - External non-loopback endpoints strictly require `https` (plain `http` permitted only for `127.0.0.1` and `localhost`).
      - Blocked IPv4 private subnets (RFC 1918), link-local, multicast, and cloud metadata IPs (`169.254.169.254`, `metadata.google.internal`).
      - Blocked IPv4-mapped IPv6 addresses (e.g. `::ffff:127.0.0.1`, `::ffff:169.254.169.254`, `::ffff:10.0.0.1`).
      - Blocked internal domain patterns (`.internal`, `.local`, `.corp`, `.onion`).
      - Added DNS pre-resolution checking all resolved IP addresses against private and metadata subnets to prevent DNS rebinding attacks.
      - Added `sanitize_error_text()` helper redacting Bearer tokens, API keys, and sensitive authorization headers from exception strings and client error responses.
  - `src/llm/credential_manager.py` & `src/llm/llm_service.py`:
    - Enforced atomic configuration update guarantees: invalid configuration submissions never corrupt or wipe existing active credentials in RAM.
    - Strictly rejected cross-provider key reuse: submitting `api_key: "KEEP_EXISTING"` when switching provider types raises `ValueError`.
    - Explicitly documented local single-user design in code docstrings and architecture documents (no multi-tenant claims).
  - `src/llm/base_provider.py` & `src/llm/providers/`:
    - Enforced `follow_redirects=False` on `httpx.Client` to prevent open-redirect SSRF bypasses.
    - Enforced 10 MB response payload size cap (`MAX_RESPONSE_BYTES`) to defend against memory exhaustion denial of service.
    - Added `list_models()` method across `BaseLLMProvider`, `OpenAIProvider`, `GeminiProvider`, `AnthropicProvider`, and `OpenAICompatibleProvider` for dynamic model discovery.
    - Standardized token usage extraction across all provider adapters into immutable `TokenUsage(prompt_tokens, completion_tokens, total_tokens)`.
    - Supported configurable `max_tokens` (default 4096).
  - `src/llm/response_validator.py`:
    - Prohibited citation manufacturing: completely removed fallback that attached `bundle.items[0].id` when the LLM returned unstructured output or omitted claims. Unsubstantiated claims are now strictly flagged as `UNSUPPORTED` with zero cited IDs.
    - Documented epistemic verification semantics: validator proves citation referential integrity (checking that cited IDs exist in the retrieved bundle) rather than semantic truth entailment.
    - Populates `token_usage`, `latency_ms`, and `source_excerpts_transmitted` on `GroundedResponse`.
  - `src/llm/prompt_builder.py`:
    - Added user data privacy consent via `include_source_excerpts: bool = True`: when disabled, raw source code lines are omitted and replaced with a structural metadata-only privacy notice.
  - `src/api/routes/llm.py`:
    - Added `GET /api/v1/llm/providers/models` for dynamic model discovery.
    - Sanitized all exception details returned to API clients using `sanitize_error_text()`.
  - `public/`:
    - `index.html` & `app.js`: Added manual model ID input toggle for all providers, dynamic model discovery button (`Discover 🔍`), data-sharing disclosure notice, source code transmission checkbox (`Transmit source code excerpts to LLM`), and token accounting / latency badges in explanation results.
    - `api.js`: Added `getLLMDiscoveredModels()` method.
  - `tests/unit/test_llm.py`:
    - Added 9 targeted audit verification tests covering atomic configuration preservation, cross-provider key reuse rejection, absence of citation manufacturing, SSRF with IPv4-mapped IPv6, DNS rebinding prevention, 10 MB response limits, multi-provider token usage extraction, privacy source slice exclusion, secret sanitization, and dynamic model listing (suite expanded from 22 to 31 tests).
    - Entire project test suite green with 363 passed tests across unit and live Neo4j integration suites.

## [0.14.0] - 2026-11-11

### Added
- **Milestone 3.3: Bring Your Own API Key (BYOK) Multi-Provider LLM Integration**:
  - `src/llm/`:
    - `models.py`: Immutable data models for `ProviderType`, `ProviderConfig`, `ProviderStatus`, `ModelPreset`, `ProviderCatalogItem`, `ConfigureProviderRequest`, `TestProviderRequest`, `TestProviderResponse`, `LLMExplainRequest`, `GroundedClaim`, `GroundedResponse`, and `GroundingStatus`.
    - `exceptions.py`: Domain exception hierarchy (`LLMError`, `ProviderNotConfiguredError`, `ProviderAuthenticationError`, `ProviderRateLimitError`, `ProviderTimeoutError`, `ProviderResponseError`, `CitationValidationError`, `SecuritySSRFError`).
    - `credential_manager.py`: Thread-safe, volatile in-memory credential storage. Full API keys are never persisted to disk, SQLite, or Neo4j, never returned in public responses, and masked (`sk-...1234`).
    - `security.py`: Server-Side Request Forgery (SSRF) validation for custom base URLs, blocking cloud metadata endpoints (`169.254.169.254`, `metadata.google.internal`) and private subnets while permitting local loopback (`127.0.0.1`, `localhost`).
    - `base_provider.py`: Abstract interface `BaseLLMProvider` defining `generate()` and `test_connection()` with normalized HTTP error handling.
    - `providers/`:
      - `openai.py`: Adapter for OpenAI Chat Completions API with JSON mode.
      - `gemini.py`: Adapter for Google Gemini Generative Language API (v1beta).
      - `anthropic.py`: Adapter for Anthropic Claude Messages API with markdown JSON extraction fallback.
      - `openai_compatible.py`: Adapter for generic OpenAI-compatible endpoints with SSRF verification.
      - `common.py`: Safe JSON extraction and markdown code fence cleaning.
    - `provider_registry.py`: Provider catalog and factory resolving provider instances from active configuration.
    - `prompt_builder.py`: Constructs bounded, injection-resistant prompts from authoritative `EvidenceBundle` instances with strict system grounding rules.
    - `response_validator.py`: Independent citation validator verifying cited evidence IDs against bundle items, classifying claims (`grounded`, `partially_grounded`, `flagged`, `unsupported`).
    - `llm_service.py`: Central service facade coordinating credential management, evidence retrieval, prompt construction, model execution, and citation validation.
  - `src/api/routes/llm.py`:
    - `GET /api/v1/llm/providers`: Returns catalog of supported providers and model presets.
    - `GET /api/v1/llm/providers/status`: Returns current active configuration status with masked key.
    - `POST /api/v1/llm/providers/configure`: Stores provider credentials in process memory.
    - `DELETE /api/v1/llm/providers/configure`: Clears provider credentials from memory.
    - `POST /api/v1/llm/providers/test`: Lightweight connectivity ping test.
    - `POST /api/v1/llm/explain`: Evidence-grounded explanation generation with citation verification.
  - `public/`:
    - `api.js`: Added client methods for LLM provider configuration, status, testing, clearing, and explanation generation.
    - `index.html`: Added AI Provider Settings modal (`#ai-settings-dialog`) and topbar `✳ AI Settings` button.
    - `styles.css`: Added styles for citation pills (`.citation-pill`), grounded claim cards (`.grounded-claim-card`), status badges (`.grounding-badge`), and highlight animation (`.evidence-item-highlight`).
    - `app.js`: Added "✳ Ask AI (BYOK)" tab in Evidence Explorer, wired one-click citation navigation jumping to evidence item cards with flash highlighting, and integrated BYOK status into Assistant view.
  - `tests/unit/test_llm.py`:
    - 22 comprehensive unit tests covering credential masking, in-memory lifecycle, SSRF protection, provider adapters (mocked network), prompt construction, citation integrity, and API routes.

## [0.13.0] - 2026-11-11

### Added
- **Milestone 3.2: Evidence Explorer User Interface**:
  - `public/index.html`:
    - Added dedicated `Evidence explorer` sidebar link (`data-view="evidence"`) under `TRACE`.
  - `public/styles.css`:
    - Added styling for Evidence Explorer layout, metrics bar, alert banners, subnav tabs, item cards, target grid, and persistent source excerpts.
    - Designed distinct certainty badges: `.certainty-deterministic`, `.certainty-human-verified`, `.certainty-heuristic`, and `.certainty-unresolved`.
  - `public/app.js`:
    - Implemented `evidencePage()` full workspace view with 7 structured evidence sections:
      - Section A: Target Component (coordinates, symbol key, repository, snapshot).
      - Section B: Requirements (direct verified, proposed, transitive associations with dependency path visualization).
      - Section C: Dependencies & Callers (outgoing calls/imports and incoming callers with line coordinates).
      - Section D: Change Impact (direct and transitive blast radius with representative path display).
      - Section E: Testing (direct verified tests with framework badges, proposed tests, transitive tests, coverage gap warnings).
      - Section F: Source Evidence (persistent source slices, line numbers, truncation indicators, and 64-char SHA-256 digests).
      - Section G: Prioritized Evidence Items (complete 11-tier monotonic ranking with rank pills `#1` to `#N`).
    - Added "Evidence" tab and "🔍 Evidence Explorer" button to the Node Inspector (`inspector(n)` and `inspectorContent(n)`).
    - Implemented `loadEvidenceBundle(entityId, options)` orchestrating `POST /api/v1/evidence/retrieve`.
    - Implemented API state rendering: loading, successful, empty, truncated, backend unavailable, snapshot mismatch, and validation failure.
    - Immediate reset of stale evidence upon snapshot switch or target component change.
    - Direct navigation to Knowledge Graph nodes (`data-select-node`) and source code slices (`data-view-source-id`).
  - `tests/integration/test_frontend_integration.py`:
    - Added tests for `index.html` Evidence explorer button, `styles.css` certainty badges, `api.js` `retrieveEvidence` export, and `app.js` Evidence Explorer functions.
    - Added end-to-end evidence retrieval workflow test simulating Evidence Explorer API interactions against live Neo4j.

## [0.12.1] - 2026-11-10

### Fixed & Enhanced
- **Milestone 3.1: Post-Implementation Correctness Audit**:
  - `src/evidence/models.py`:
    - Reconciled evidence taxonomy documentation and docstrings: confirmed all **13 discrete members** in `EvidenceType` (`TARGET_ENTITY`, `DIRECT_DEPENDENCY`, `CALLER`, `RELATED_CLASS`, `REQUIREMENT_VERIFIED`, `REQUIREMENT_PROPOSED`, `REQUIREMENT_TRANSITIVE`, `TEST_DIRECT_VERIFIED`, `TEST_DIRECT_PROPOSED`, `TEST_TRANSITIVE`, `IMPACT_DIRECT`, `IMPACT_TRANSITIVE`, `SOURCE_EXCERPT`).
    - Added `include_heuristic: bool` field to `EvidenceBundle` to capture requested evidence certainty bounds.
  - `src/evidence/evidence_retriever.py`:
    - Implemented **dependency-aware truncation**: post-ranking synchronization filters `requirements`, `tests`, `dependency_relationships`, and `source_excerpts` to match retained ranked items; builds `retained_code_entities` ensuring that endpoints of all retained relationships and intermediate entities on all retained paths are strictly preserved in `bundle.code_entities`.
    - Applied Cypher query-level bounds: `limit=request.max_evidence_items` passed to `find_outgoing_dependencies` and `find_incoming_callers`.
    - Tagged unresolved references with `EvidenceCertainty.UNRESOLVED` and excluded them from traversable dependencies.
    - Resolved and stored intermediate path entities for change impact and requirements into `code_entities_map` with role `"intermediate"`.
  - `src/evidence/evidence_ranker.py`:
    - Hardened deterministic tie-breaking: `_get_tier` returns a 4-element strictly unique tuple `(tier, sub_tier, primary_tie_breaker, item.id)`, guaranteeing 100% deterministic, repeatable ordering independent of database iteration order.
    - Documented that ranking reflects architectural directness, verification provenance, and graph proximity without claiming semantic relevance or probability of correctness.
    - Updated `truncation_reasons` to report exact item and tier counts.
  - `src/evidence/evidence_validator.py`:
    - Enforced 64-character hexadecimal format for source excerpt SHA-256 integrity digests.
    - Enforced relationship endpoint existence in `code_entities` and validated intermediate path entity presence.
  - `src/graph/models.py` & `src/graph/queries.py` & `src/graph/graph_reader.py`:
    - Added `relationship_nature` and `resolution_status` fields to `CallerNode` and `DependencyEdge`.
    - Updated `FIND_OUTGOING_DEPENDENCIES` and `FIND_INCOMING_CALLERS` to project `coalesce(r.relationship_nature, 'deterministic')` and `coalesce(r.resolution_status, 'deterministic')`, accepting optional `limit: Optional[int] = None`.
  - `src/api/schemas/`:
    - Re-exported `EvidenceRetrievalRequest` in `src/api/schemas/request.py` and `EvidenceBundle` in `src/api/schemas/response.py`.
  - `public/api.js`:
    - Documented client API method `window.GraphTraceAPI.retrieveEvidence(payload)` and clarified that the dedicated visual UI explorer view is scheduled for Milestone 3.2.
  - `tests/`:
    - Expanded unit test suite `tests/unit/test_evidence.py` to 17 tests (added taxonomy count, ranking stability, dependency-aware truncation, reader limit passing, heuristic handling, SHA-256 hex validation, and validator invariant tests).
    - Expanded live integration test suite `tests/integration/test_evidence_live_integration.py` to 5 tests (added live truncation integrity and live heuristic flag verification).
    - Total test suite expanded to **332 passing tests** (263 unit tests + 69 integration tests, 0 failures, 0 skipped, 0 warnings).

## [0.12.0] - 2026-11-10

### Added
- **Milestone 3.1: Deterministic Evidence Retrieval Engine**:
  - `src/evidence/`:
    - `models.py`: Immutable frozen domain models defining `EvidenceType` (10 classifications), `EvidenceCertainty` (`deterministic`, `human_verified`, `heuristic`), and `EvidenceVerificationStatus` (`verified`, `proposed`, `rejected`, `not_applicable`). Structured DTOs for `CodeEntityEvidence`, `RequirementEvidence`, `TestEvidence` (annotated with `__test__ = False`), `SourceExcerptEvidence`, `DependencyRelationshipEvidence`, `EvidenceItem`, `EvidenceStatistics`, `EvidenceRetrievalRequest`, `EvidenceValidationIssue`, and `EvidenceBundle`. Domain exceptions `EvidenceError`, `EvidenceTargetNotFoundError`, `EvidenceSnapshotNotCompletedError`, `EvidenceValidationError`.
    - `evidence_ranker.py`: Implemented deterministic priority ranking ordering gathered evidence into a monotonic 11-tier hierarchy (`rank = 1..N`) with configurable `max_evidence_items` truncation limits and reasons tracking.
    - `evidence_validator.py`: Pre-flight and post-assembly invariant verification: enforces target entity existence, snapshot ID consistency across all items, relationship endpoint integrity, source slice coordinate bounds, SHA-256 cryptographic digest verification, complete omission of rejected mappings, and explicit missing evidence dimension reporting.
    - `evidence_retriever.py`: Multi-source orchestrator coordinating `GraphReader` (target entity, direct dependencies, callers), `TraceabilityService` (reverse requirements), `ImpactAnalyzer` (change impact blast radius), `TestIntelligenceService` (direct and transitive tests), and `SourceStore` (persistent source code excerpts).
  - `src/api/routes/evidence.py` & `src/api/dependencies.py`:
    - Added `POST /api/v1/evidence/retrieve` endpoint accepting `EvidenceRetrievalRequest` and returning fully validated `EvidenceBundle`.
    - Added `get_evidence_retriever` dependency provider.
    - Centralized HTTP status code mapping (404 for missing target or snapshot, 400 for incomplete snapshot or validation failure, 422 for boundary violations).
  - `public/api.js`:
    - Added `retrieveEvidence(payload)` method to `window.GraphTraceAPI` (33 total API endpoints).
  - `tests/`:
    - Added unit test suite `tests/unit/test_evidence.py` (9 tests) covering full bundle assembly, target not found, snapshot missing/incomplete, heuristic exclusion, rejected link filtering, ranking hierarchy, truncation limits, and validator snapshot mismatch.
    - Added API route tests in `tests/unit/test_api_routes.py` (6 tests).
    - Added live Neo4j end-to-end integration test in `tests/integration/test_evidence_live_integration.py` (3 tests) validating complete multi-source evidence assembly against live Neo4j Community instance.
    - Total test suite expanded to **322 passing tests** (263 unit tests + 59 live Neo4j integration tests, all passing, 0 failures, 0 warnings).

### Added
- **Milestone 2.6: Post-Implementation Correctness Audit**:
  - `src/testing/models.py`: Added `TestEntityRole` 5-way classification enum (`TEST_CASE`, `FIXTURE`, `SETUP_TEARDOWN`, `TEST_HELPER`, `ORDINARY_CODE`).
  - `src/testing/test_detector.py`: Added `classify_function` and `classify_method` routines; explicitly excluded `@pytest.fixture` functions and unittest lifecycle hooks (`setUp`, `tearDown`, `setUpClass`, `tearDownClass`) from being returned as runnable test artifacts. Added support for parameterized test recognition.
  - `src/testing/test_mapper.py`: Excluded test-to-test helper calls and calls to fixtures from creating `TESTS` mappings to production code.
  - `src/graph/queries.py`: Multi-label query safety pattern using `coalesce(head([lbl IN labels(n) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(n)[0]) AS type` and `$entity_type IN labels(n)` across all snapshot entity queries, guaranteeing primary AST structural types are preserved when nodes have `:TestCase`.
  - `src/testing/queries.py` & `src/testing/test_intelligence_service.py`:
    - Concurrency-safe relationship creation using Cypher `CREATE` on `constraint_rel_tests_id` returning `DuplicateTestMappingError` (HTTP 409).
    - Validation guards: `HeuristicPromotionError` (HTTP 400), `VerificationAttributionError` (HTTP 400), and `CrossRepositoryMappingError` (HTTP 400).
    - Scoped requirement-test traceability and coverage queries to completed snapshots `(s:Snapshot {id: $snapshot_id, status: 'completed'})` with verified link requirements.
    - Excluded rejected test mappings from indirect test results (`r.status <> 'rejected'`).
  - `public/app.js`: Cleared test state on snapshot switch and updated metrics banner to state exact formula and eligibility rules. Renamed indirect test associations in Node Inspector to "Transitively Associated Tests (Upstream Callers)" with explicit static reachability disclaimer.
  - `tests/`: Added unit tests for path-like test entity IDs with slashes, incomplete snapshot rejection (HTTP 400), `/source` endpoint non-shadowing, attribution and policy enforcement, parameterized helper exclusion, and `__init__` constructor rejection. Full test suite now at **304 passing tests** (248 unit + 56 live Neo4j integration).

## [0.11.0] - 2026-11-10

### Added
- **Milestone 2.6: Test Intelligence and Test-to-Code Traceability Engine**:
  - `src/testing/`:
    - `models.py`: Immutable frozen domain models (`TestFramework`, `TestDiscoveryMethod`, `TestMappingStatus`, `TestMappingMethod`, `TestArtifact`, `TestToCodeMapping`, `TestCoverageMetrics`, `TestTraceabilityItem`, `ForwardTestTraceabilityItem`, `UnmappedCodeEntity`, `RequirementTestTraceabilityItem`, `ImpactedTestItem`). Explicitly marked with `__test__ = False`.
    - `test_detector.py`: Pure static detector for pytest and unittest conventions with utility helper exclusions. Zero execution of uploaded code.
    - `test_mapper.py`: Analyzes direct AST call expressions originating within test functions to resolve production targets, generating deterministic mapping IDs (`map_test:...`) and filtering unresolved calls and test-to-test helper calls.
    - `queries.py`: Cypher queries for batch test tagging, mapping persistence, listing, single test lookup, mapping retrieval, review status transitions, deletion, coverage metrics calculation, unmapped discovery, requirement-test chaining, and impact test annotations.
    - `test_intelligence_service.py`: Orchestrates test discovery, graph persistence, listing, persistent test source slice retrieval via `SourceStore`, manual mapping, review lifecycle (`PROPOSED`, `VERIFIED`, `REJECTED`), coverage calculation, and impact test lookup.
  - `src/resolution/models.py`, `src/graph/models.py`, `src/graph/schema.py`:
    - Added `RelationshipType.TESTS = "TESTS"` and `NodeLabel.TEST_CASE = "TestCase"`.
    - Added database constraints `constraint_rel_tests_id` on `()-[r:TESTS]-() REQUIRE r.id IS UNIQUE` and `constraint_testcase_id` on `(t:TestCase) REQUIRE t.id IS UNIQUE`. Total schema statements increased from 22 to 24.
  - `src/services/pipeline_service.py`:
    - Automatically discovers and persists tests and mappings during snapshot ingestion following graph persistence and source store commitment.
  - `src/api/routes/testing.py` & `src/api/routes/entities.py`:
    - Added 10 REST endpoints under `/api/v1` for test listing, coverage metrics, unmapped code entities, requirement-test matrix, entity tests, test details, test source slice inspection, test mapping creation, status update, and deletion.
    - Annotated `/entities/{id}/impact` with associated test coverage (`associated_tests`, `has_verified_test`, `test_status_summary`).
  - `public/`:
    - Added 9 API client methods to `public/api.js`.
    - Added badge styling, split layout, test filters, subnav to `public/styles.css`.
    - Implemented Test Intelligence Explorer view (`testsPage`), auditable metrics bar, framework filters (pytest, unittest), persistent test source code slice viewer, exercised entities table, unmapped production code tab, requirement-to-test matrix tab, and Node Inspector "Tests" tab with verification controls in `public/app.js`.
  - `tests/`:
    - Added 13 unit tests in `tests/unit/test_testing.py`.
    - Added 11 route tests in `tests/unit/test_api_routes.py`.
    - Added 6 live integration tests in `tests/integration/test_testing_live_integration.py`.
    - Total test suite expanded to **291 tests** (235 unit tests + 56 live Neo4j integration tests, all passing, 0 failures, 0 warnings).

## [0.10.1] - 2026-11-10

### Fixed & Hardened
- **Milestone 2.5: Requirement-to-Code Traceability Post-Implementation Audit**:
  - `src/requirements/models.py`:
    - Updated requirement node identifier format to globally unique `req:{repository_id}:{requirement_set_id}:{requirement_id}` with dedicated `external_id` preventing collisions across independent repositories and requirement sets.
    - Added `document_format` (`json`, `csv`, `markdown`, `text`) to `RequirementArtifact` and `RequirementResponse`.
    - Added `updated_at` and `verification_notes` to `RequirementMapping` and `RequirementMappingResponse`.
  - `src/requirements/parser.py`:
    - Enforced `MAX_REQUIREMENT_FILE_SIZE = 5 MB` upload size limit.
    - Enriched location tracking: Markdown captures line numbers and heading text (`line {N} ({heading})`) or bullet coordinates; CSV captures row numbers; plain text captures line numbers and paragraph indices.
  - `src/requirements/traceability_service.py` & `src/requirements/queries.py`:
    - Implemented idempotent re-imports for identical requirement content.
    - Implemented `RequirementConflictError` (HTTP 409) preventing silent overwriting of requirements when importing conflicting descriptions into the same requirement set.
    - Replaced `MERGE ... ON MATCH SET` in mapping creation with Cypher `CREATE` backed by `constraint_rel_implements_id` uniqueness constraint, preventing concurrent status overwrites.
    - Added cross-repository mapping validation guard rejecting mappings between entities and requirements belonging to different repositories.
    - Mandated non-empty reviewer attribution (`verified_by`) when transitioning mappings to `VERIFIED`.
    - Scoped `TOTAL_MAPPINGS_BREAKDOWN` to `requirement_set_id` when provided.
  - `src/api/routes/requirements.py`:
    - Added HTTP 409 Conflict handling for `RequirementConflictError` and `DuplicateMappingError`.
    - Added HTTP 413 Content Too Large handling for documents exceeding 5 MB.
    - Added UTF-8 / Latin-1 charset decoding fallback.
  - `public/app.js`:
    - Added reviewer attribution prompt when promoting implementation mappings to `VERIFIED` in UI.
  - `tests/`:
    - Added 8 unit tests in `tests/unit/test_requirements.py`.
    - Added 5 route tests in `tests/unit/test_api_routes.py`.
    - Added `test_live_cross_repo_and_reimport_isolation` in `tests/integration/test_api_live_integration.py`.
    - Total test suite expanded to **260 collected tests** (217 unit tests passing, 0 failures, 0 warnings).

## [0.10.0] - 2026-11-09

### Added
- **Milestone 2.5: Requirement-to-Code Traceability Engine**:
  - `src/requirements/models.py`:
    - Domain models for requirement traceability: `RequirementArtifact`, `RequirementMapping`, `RequirementType`, `RequirementPriority`, `MappingStatus` (`PROPOSED`, `VERIFIED`, `REJECTED`), `MappingMethod` (`MANUAL`, `HEURISTIC`), `RequirementTraceabilityItem`, `EntityTraceabilityItem`, and `TraceabilityCoverage`. All models strictly immutable (`frozen=True`).
  - `src/requirements/parser.py`:
    - Multi-format requirement parser (`RequirementParser.parse_document`) supporting JSON arrays/envelopes, CSV documents, Markdown headings (`### REQ-001: Title [type] [priority]`) and bullet lists, and plain text.
    - Tamper-evident SHA-256 digest calculation (`content_hash`) over requirement key, title, and statement text.
    - Duplicate requirement ID detection across document artifacts with explicit `RequirementParseError`.
  - `src/requirements/queries.py`:
    - Optimized Cypher queries for requirement upsert, repository listing, forward traceability, reverse traceability (direct and transitive caller propagation), and auditable coverage metrics.
  - `src/requirements/traceability_service.py`:
    - Traceability service orchestrating requirement import, mapping creation, status transition, mapping deletion, forward/reverse traceability, and coverage metric computation.
    - Enforced **Heuristic Promotion Guard**: heuristic links (`mapping_method = 'heuristic'`) are strictly prohibited from entering `VERIFIED` status without explicit human verification.
    - Verified coverage formula: $\text{Verified Coverage \%} = (\text{verified\_mapped\_requirements} / \text{total\_requirements}) \times 100.0$.
  - `src/graph/models.py` & `src/graph/schema.py`:
    - Added `NodeLabel.REQUIREMENT = "Requirement"` and `RelationshipType.IMPLEMENTS = "IMPLEMENTS"`.
    - Added uniqueness constraints `constraint_requirement_id` on `(r:Requirement).id` and `constraint_rel_implements_id` on `()-[r:IMPLEMENTS]-().id`.
    - Added lookup indexes `index_requirement_repo` on `(r:Requirement).repository_id` and `index_requirement_set` on `(r:Requirement).requirement_set_id`. Schema statements increased to 22.
  - `src/api/routes/requirements.py`:
    - 9 REST API endpoints under `/api/v1`:
      - `POST /repositories/{repo_id}/requirements/import`: Multipart file upload and JSON body support.
      - `GET /repositories/{repo_id}/requirements`: List requirements with optional set filter.
      - `GET /requirements/{req_id}`: Single requirement detail lookup.
      - `GET /requirements/{req_id}/traceability`: Forward traceability discovery.
      - `POST /requirements/{req_id}/mappings`: Create implementation mapping.
      - `PATCH /mappings/{map_id}`: Human verification status update.
      - `DELETE /mappings/{map_id}`: Delete implementation mapping.
      - `GET /entities/{entity_id}/requirements`: Reverse traceability lookup (direct and transitive).
      - `GET /snapshots/{snapshot_id}/traceability/coverage`: Auditable coverage metrics.
  - `public/api.js` & `public/app.js` & `public/index.html` & `public/styles.css`:
    - Added Requirement Traceability Matrix view (`traceabilityPage`) with coverage progress bar, metric cards, requirement catalog table, trace drilldown panel, and refresh action.
    - Added Node Inspector "Requirements" tab with direct implementation links, status transition buttons (Verify, Reject, Delete), and transitive dependency breadcrumbs.
    - Added HTML5 dialogs: `req-import-dialog` and `req-map-dialog`.
  - `tests/unit/test_requirements.py`:
    - 16 comprehensive unit tests covering domain models, multi-format parsers (JSON, CSV, Markdown, Text), duplicate detection, and service operations.
  - `tests/unit/test_api_routes.py`:
    - 11 endpoint unit tests for all requirement traceability routes.
  - `tests/integration/test_api_live_integration.py`:
    - Added `test_live_requirement_traceability_lifecycle` verifying end-to-end import, proposed mapping, human verification, forward traceability, reverse traceability, coverage changes, and deletion on live Neo4j Community DBMS.
  - Full test suite expanded from 218 to **246 passing tests** across 16 test files (0 failures, 0 warnings).

## [0.9.2] - 2026-11-09

### Fixed
- **Milestone 2.4 Final Query Validation & Empirical Performance Profiling**:
  - `src/impact/queries.py`:
    - Added stable tie-breakers to Cypher path ordering (`ORDER BY depth ASC, node_ids ASC, rel_ids ASC`), guaranteeing that equal-depth paths break ties deterministically across repeated executions.
    - Corrected complexity documentation: clarified that peak DBMS memory scales with candidate path expansion ($O(b^D)$) during eager aggregation (`collect(path)`) prior to `LIMIT $max_entities`, while the final response payload size is strictly $O(K)$.
    - Refined index-seek documentation: noted that `NodeUniqueIndexSeek` is a B-tree index search tree traversal ($O(\log N)$) rather than strict $O(1)$, contrasting with sequential full-table scans (`AllNodesScan`, $O(N)$).
  - `tests/integration/test_api_live_integration.py`:
    - Added `test_live_impact_representative_path_determinism_and_equal_length_tie_breaking` verifying 100% path determinism across 5 repeated requests on an equal-length multi-route synthetic graph.
  - Empirically profiled Cypher execution on local Neo4j Community across small ($b=2$), medium ($b=4$), high-branching ($b=8$), and dense diamond (155 paths) graphs, demonstrating sub-30 ms execution times and <1 MB peak memory.
  - Test suite expanded from 217 to **218 passing tests** across 15 test files (0 failures, 0 warnings).

## [0.9.1] - 2026-11-09

### Fixed
- **Milestone 2.4 Post-Implementation Correctness Audit**:
  - `src/impact/queries.py`:
    - Shifted result deduplication and shortest-path assignment directly into Cypher (`WITH impacted, head(collect(path)) AS shortest_path, min(depth) AS min_depth ... LIMIT $max_entities`), ensuring `$max_entities` limits distinct impacted entities rather than raw path records.
    - Anchored target lookup via validated node label index seek (`MATCH (target:Function ...)`), eliminating full-table scans.
    - Clarified parameterization vs. validated structural query construction: variable-length path range bounds (`*1..{safe_depth}`) are safe clamped integers (1–10) because Cypher grammar prohibits parameters in pattern ranges; all dynamic values remain strictly parameterized.
    - Enforced snapshot isolation across all intermediate nodes (`all(n IN nodes(path) WHERE n.snapshot_id = $snapshot_id)`) and edges (`all(r IN rels WHERE r.snapshot_id = $snapshot_id)`).
  - `src/impact/models.py` & `src/api/schemas/response.py`:
    - Added `intermediate_entities` to `ImpactedEntity` and `ImpactedEntityResponse` preserving ordered intermediate node IDs.
    - Clarified confidence (0.0–1.0) as an AST extraction certainty score, not a statistical probability of software failure.
  - `src/impact/impact_analyzer.py`:
    - Propagated `target_type` to query builder for index anchoring.
    - Extracted and populated `intermediate_entities` in returned models.
  - `public/app.js`:
    - Reset `selectedEntityImpact`, error, loading state, and active impact highlights in `fetchEntityInspectorData` when a new target entity is selected.
    - Bound change listener on `#page-impact-target` to immediately clear stale results when changing targets.
    - Expanded target dropdown to display up to 500 repository entities.
  - `tests/unit/test_impact.py`: Added 3 unit tests for intermediate entity provenance, repeated paths without consuming entity limits, and query construction with target labels (19 passed).
  - `tests/unit/test_api_routes.py`: Added 2 tests for path-like entity IDs and heuristic query parameter pass-through (37 passed).
  - `tests/integration/test_api_live_integration.py`: Added live integration test for multi-snapshot isolation and multi-hop diamond paths (14 passed).
  - Test suite expanded from 211 to **217 passing tests** across 15 test files (0 failures, 0 warnings).

## [0.9.0] - 2026-11-09

### Added
- **Milestone 2.4: Deterministic Change Impact Analysis Engine**:
  - `src/impact/models.py`: Immutable domain models (`ImpactCategory`, `ImpactFilter`, `ImpactEvidence`, `ImpactedEntity`, `ImpactAnalysisResult`) modeling reverse change impact propagation.
  - `src/impact/queries.py`: Cypher generation utilities (`build_impact_analysis_query`, `validate_impact_relationship_types`, `clamp_depth`, `clamp_entities`) implementing reverse incoming variable-length dependency matching `(impacted)-[rels*1..depth]->(target)` across semantic relationships (`CALLS`, `IMPORTS`, `EXTENDS`).
  - `src/impact/impact_analyzer.py`: `ImpactAnalyzer` orchestrating reverse graph traversal, cycle-aware self-impact exclusion, diamond path shortest-depth deduplication (`ORDER BY depth ASC`), and categorization (direct vs. transitive vs. heuristic).
  - `src/impact/__init__.py`: Public package exports for impact engine components.
  - `src/api/dependencies.py`: Added `get_impact_analyzer` dependency injection provider.
  - `src/api/schemas/response.py`: Added `ImpactEvidenceResponse`, `ImpactedEntityResponse`, and `ImpactAnalysisResponse` DTOs.
  - `src/api/routes/entities.py`: Added `GET /api/v1/entities/{entity_id}/impact` endpoint with query parameters `depth` (1–10, default 3), `max_entities` (1–500, default 50), `relationship_types`, and optional `snapshot_id`.
  - `src/api/main.py`: Replaced deprecated Starlette status code `HTTP_422_UNPROCESSABLE_ENTITY` with `HTTP_422_UNPROCESSABLE_CONTENT` in validation exception handler.
  - `public/api.js`: Added `getEntityImpact(entityId, params)` client method.
  - `public/app.js`:
    - Added dedicated **Impact Analysis View** (`view === 'impact'`) with dynamic target entity selector, depth slider, and filter controls.
    - Added **Impact Tab** and "⚡ Analyze Impact" quick-action button in the Node Inspector pane.
    - Integrated bidirectional interactive canvas path highlighting (`highlightImpactPath`) with visual cyan styling and step-by-step evidence callouts.
    - Added source-code inspection button connecting directly to persistent `SourceStore` code viewer from impact cards.
  - `public/styles.css`: Added UI styling for impact cards, depth badges, category headers, metrics bar, and evidence drawers.
  - `tests/unit/test_impact.py`: Added 16 unit tests for impact filters, reverse traversal queries, multi-hop propagation, diamond path deduplication, cycle suppression, and metadata provenance.
  - `tests/unit/test_api_routes.py`: Added 6 unit tests for the `/api/v1/entities/{entity_id}/impact` route.
  - `tests/integration/test_api_live_integration.py`: Added live integration test validating change impact analysis on a live Neo4j knowledge graph.
  - Test suite expanded from 188 to 211 passing tests (+23 tests, 0 failures, 0 warnings).

## [0.8.1] - 2026-11-09

### Fixed
- **Milestone 2.3 Closure Audit: Snapshot Lifecycle Invariant, Startup Reconciliation, and Source Limits**:
  - `src/services/pipeline_service.py` & `src/graph/graph_writer.py`: Enforced snapshot completion ordering invariant. Neo4j snapshot completion (`completed`) is deferred until persistent source files are committed and verified on disk, eliminating race conditions for API readers and traversals.
  - Replaced all inaccurate distributed transaction claims with precise "staged persistence with compensating rollback" terminology.
  - `src/services/source_store.py`: Added `reconcile_on_startup()` to automatically clean abandoned `.staging_*` directories, remove orphaned directories for failed snapshots, and flag Neo4j completed snapshots missing on disk as failed.
  - Connected startup reconciliation to the FastAPI lifespan handler in `src/api/main.py`.
  - Added bounded response slicing: clamped `max_lines` (1–1000, default 500) and enforced a 256 KB response ceiling with explicit line-boundary truncation.
  - `src/api/schemas/response.py` & `src/api/routes/snapshots.py`: Added `is_truncated`, `target_truncated`, and `truncation_reason` to `SourceCodeResponse`.
  - `public/app.js` & `public/styles.css`: Added `.source-truncation-banner` alerting the user in the UI when lines or bytes are clamped.
  - `tests/integration/test_api_live_integration.py`: Added live test verifying source retrieval across app restarts and total cross-snapshot file isolation.
  - `tests/unit/test_source_store.py`: Added 5 unit tests for limits, byte capping, and startup reconciliation.
  - Test suite expanded from 182 to 188 passing tests (+6 tests, 0 warnings).

## [0.8.0] - 2026-11-09

### Added
- **Milestone 2.3: Persistent Source Storage & Code Viewer**:
  - `src/services/source_store.py`: Implemented `SourceStore` managing permanently retained source code under `data/snapshots/<snapshot_id>/src/` accompanied by `manifest.json`.
  - Built atomic staging (`.staging_<snapshot_id>`), commit promotion, and rollback discard (`discard_snapshot`).
  - Added cryptographic SHA-256 tamper detection dynamically verifying stored files against snapshot manifest on slice retrieval.
  - Implemented bounded contextual slicing (`get_source_slice`) clamping context lines (0–50) and returning structured line items with `is_target` highlight flags.
  - Hardened sandbox path security with strict symlink rejection and path traversal (`..`) prevention.
  - `src/services/pipeline_service.py`: Integrated `SourceStore` lifecycle into repository upload pipeline, ensuring a snapshot is only completed if both graph metadata and source artifacts are consistent.
  - `src/api/routes/snapshots.py`: Added `GET /api/v1/snapshots/{snapshot_id}/source` endpoint with dependency-injected `SourceStore`.
  - `src/api/schemas/response.py`: Added `SourceLineResponse` and `SourceCodeResponse` Pydantic DTOs.
  - `public/api.js`: Added `getSnapshotEntitySource(snapshotId, entityId, contextLines)` to `GraphTraceAPI`.
  - `public/app.js`: Replaced static metadata in Entity Inspector Code tab with an interactive, scrollable source viewer using safe DOM manipulation (`textContent`), target line highlighting, loading spinners, and error states.
  - `public/styles.css`: Added code viewer styling for lines, numbers, highlight borders, and metadata.
  - `tests/unit/test_source_store.py`: Added 10 unit tests for source store persistence, slicing, and security.
  - `tests/unit/test_api_routes.py`: Added 5 unit tests for source retrieval endpoint.
  - `tests/integration/test_api_live_integration.py`: Added live integration test for end-to-end source retrieval.
  - Test suite expanded from 166 to 182 passing tests (+16 tests, 0 warnings).

## [0.7.0] - 2026-11-09

### Added
- **Milestone 2.2: Frontend and Backend Integration**:
  - `src/api/routes/snapshots.py`: Added `GET /api/v1/snapshots/{snapshot_id}/graph` returning visualizer-ready bounded subgraphs containing nodes and evidence-backed edges with provenance coordinates.
  - `src/graph/queries.py`: Added `GET_SNAPSHOT_GRAPH` Cypher query with `coalesce(n.name, n.path, n.id)` fallback ensuring valid string names across all entity labels (including `SourceFile`).
  - `src/graph/graph_reader.py`: Added `get_snapshot_graph()` method fetching nodes and relationships with configurable limits.
  - `src/graph/models.py`: Added `GraphEdgeItem` and `SnapshotGraphData` graph DTOs.
  - `src/api/schemas/response.py`: Added `GraphNodeResponse`, `GraphEdgeResponse`, and `SnapshotGraphResponse` models.
  - `src/api/main.py`: Mounted static files from `public/` at `/` using Starlette `StaticFiles(directory=..., html=True)` after `/api/v1` routes to provide a single-command local development experience at `http://127.0.0.1:8000/`.
  - `public/api.js`: Created zero-dependency vanilla JS client (`window.GraphTraceAPI`) encapsulating all 14 REST API endpoints.
  - `public/app.js`: Connected frontend to live FastAPI endpoints:
    - Repository upload dialog with drag-and-drop, progress status, and automated active snapshot reload.
    - Repository and snapshot switcher modal with asynchronous snapshot list loading.
    - Live node inspector displaying exact AST source coordinates, qualified names, and incoming/outgoing relationships.
    - HTML5 2D Canvas visualizer rendering live nodes and edges with dynamic force-directed layout simulation in both 2D and pseudo-3D perspective modes.
    - Interactive cycle detection and connective path finding between software entities.
    - Honest architectural status indicators distinguishing live Neo4j data, deterministic AST queries, and planned Milestone 3 features.
  - `tests/integration/test_frontend_integration.py`: Authored 8 automated end-to-end integration tests verifying static asset serving, route coexistence, and full frontend UI workflows.
  - Test suite expanded to 166 passing tests (100% pass rate).

## [0.6.0] - 2026-11-09

### Added
- **Milestone 2.1: FastAPI Application & Backend API Layer**:
  - `src/api/main.py`: Production-grade local FastAPI application configured with async `lifespan` context manager, strict localhost CORS policy (`3000`, `5173`, `8000`), request latency logging middleware, and centralized exception handling with zero credential leakage.
  - `src/services/pipeline_service.py`: `PipelineService` coordinating end-to-end repository ingestion (ZIP archive extraction -> manifest auditing -> Tree-sitter AST parsing -> snapshot-wide symbol resolution -> batch Neo4j UNWIND persistence -> snapshot status transition).
  - `src/api/dependencies.py`: Request-scoped FastAPI dependency providers for `Neo4jDriverFactory`, `Neo4jRepository`, `GraphReader`, `TraversalService`, and `PipelineService`.
  - `src/api/schemas/request.py`: Pydantic request models (`EntityFilterParams`, `DependencyFilterParams`, `PathFindingParams`, `CycleDetectionParams`).
  - `src/api/schemas/response.py`: Immutable response DTOs (`HealthResponse`, `RepositoryResponse`, `SnapshotResponse`, `SnapshotMetricsResponse`, `EntityDetailResponse`, `PaginatedEntitiesResponse`, `CallerItemResponse`, `CalleeItemResponse`, `DependencyGraphResponse`, `PathFindingResponse`, `CycleDetectionResponse`, `ClassHierarchyResponse`, `PipelineUploadResponse`, `ErrorResponse`).
  - `src/api/routes/health.py`: `GET /api/v1/health` verifying application status and Neo4j connectivity readiness.
  - `src/api/routes/repositories.py`: `POST /api/v1/repositories/upload` (ZIP upload and end-to-end pipeline execution), `GET /api/v1/repositories`, and `GET /api/v1/repositories/{repository_id}/snapshots`.
  - `src/api/routes/snapshots.py`: `GET /api/v1/snapshots/{snapshot_id}/metrics` and `GET /api/v1/snapshots/{snapshot_id}/entities` (paginated, queryable by type, name, file).
  - `src/api/routes/entities.py`: `GET /api/v1/entities/{entity_id}` (detail), `GET /api/v1/entities/{entity_id}/dependencies` (multi-hop traversal), `GET /api/v1/entities/{entity_id}/callers`, `GET /api/v1/entities/{entity_id}/callees`, and `GET /api/v1/entities/{entity_id}/hierarchy`.
  - `src/api/routes/traversal.py`: `GET /api/v1/traversal/path` (directed path search) and `GET /api/v1/traversal/cycles` (cyclic dependency detection).
  - `src/api/routes/__init__.py`: API v1 router aggregator.
  - `tests/unit/test_api_routes.py`: 22 unit tests for routes, validation, dependency overrides, and exception handlers.
  - `tests/integration/test_api_live_integration.py`: 9 live integration tests against running Neo4j Community Edition covering upload, indexing, entity filtering, callers, callees, traversal, hierarchy, and cycle detection.
  - Automated test suite expanded to 155 passing tests (100% pass rate, 0 warnings).

### Security & Reliability Hardening
- **Neo4j Persistence Final Correction Pass**:
  - Verified relationship property uniqueness constraints are supported in installed Neo4j Community Edition 2026.10.2; added 6 named relationship uniqueness constraints on `id` in `src/graph/schema.py` (`constraint_rel_calls_id`, `constraint_rel_imports_id`, `constraint_rel_extends_id`, `constraint_rel_defines_id`, `constraint_rel_contains_id`, `constraint_rel_contains_method_id`).
  - Added live integration test verifying duplicate relationship IDs are rejected by the database engine.
  - Verified relationship endpoint pre-binding before `MERGE` in `GraphWriter` and added live concurrent persistence integration test verifying driver deadlock retry and full idempotency.
  - Reconciled query language terminology: GQL refers to ISO/IEC 39075:2024; Cypher is Neo4j's graph query language with substantial GQL alignment.
  - Nuanced ADR 0003 licensing documentation across database (GPL-3.0), driver (Apache-2.0), application code (unfinalized project license), and bundling implications.
  - Audited Git secret history, scrubbed documentation references, and verified zero credentials in committed files.
  - Reconciled full test suite to 92 passing tests (85 unit, 7 live integration, 0 warnings).
- **Neo4j Persistence Quality Gate Hardening**:
  - Eliminated hardcoded database credentials in `src/integrations/neo4j/config.py`; password strictly required via environment variable (`NEO4J_PASSWORD`) or `.env`.
  - Added `sanitize_uri()` utility stripping credentials from URIs across all logs and exception messages.
  - Ignored `.env` variants in `.gitignore` and added `.env.example` with placeholders only.
  - Extended parser, resolution, and persistence models with `start_column` and `end_column` source coordinates.
  - Incorporated `start_column` into call-site `relationship_id` (`rel:<snap>:calls:<file>:<caller>:<line>:<col>:<expr>`), guaranteeing collision-free relationship identity for multiple calls on the same line, nested calls, and multiline invocations.
  - Guarded `GraphReader` Cypher queries to strictly match `s.status = 'completed'`, preventing partial, staging, or failed snapshot entities from leaking to consumers.
  - Cleared `error_message` on snapshot retry (`s.error_message = null`) in `MERGE_SNAPSHOT`.
  - Documented Neo4j Community Edition node vs. relationship constraint boundaries, concurrency guarantees, and Index-Free Adjacency complexity in `DATABASE_SCHEMA.md`.
  - Established GPL-3.0 network process boundary isolation via Bolt protocol and Apache-2.0 driver in `decisions/0003-neo4j-community-license-and-process-boundary.md`.
  - Adopted modern Cypher scoped subqueries (`CALL (s) { ... }`) eliminating DBMS deprecation warnings.
  - Added 10 unit and live integration tests expanding test suite from 80 to 90 passing tests (100% pass rate, 0 warnings).
- **Python AST Parser Quality Hardening**:
  - Accurate classification of nested functions inside class methods (`ExtractedFunction` with `is_nested=True` and `<locals>` qualified name).
  - Accurate scope qualification for nested classes inside functions (`<func>.<locals>.<Class>`).
  - Strict inclusive line range calculation mapping end points at column 0 to the preceding row.
  - Added `symbol_key` to `ExtractedClass`, `ExtractedFunction`, and `ExtractedMethod` for stable cross-snapshot identity.
  - Support for PEP 263 source encodings via `tokenize.detect_encoding` normalization.
  - Guarded local call site resolution against shadowed parameter names.
  - Resolved `zipfile` duplicate name pytest warning via `pytest.warns(UserWarning)`.
  - Expanded test suite from 44 to 49 unit and integration tests (100% pass rate, 0 warnings).
- **Repository Ingestion Hardening**:
  - Rejection of absolute paths, Windows drive letters, and UNC shares in `PathSanitizer`.
  - Rejection of symbolic links in ZIP archives (`stat.S_ISLNK`) and unsafe directory/file symlinks during folder walks.
  - Prevention of duplicate archive entries and normalized-path collisions in `SecureZipExtractor`.
  - Active byte-level enforcement of single-file and cumulative extraction limits during streaming decompression.
  - Deterministic repository content fingerprinting via `content_hash` in `SnapshotManifest`.
  - Complete model immutability enforcing frozen `Tuple[T, ...]` collections across domain models.
  - Expanded automated test coverage from 19 to 31 unit tests with 100% pass rate.

### Added
- **M1 Task 5: Graph Traversal & Dependency Intelligence Engine**:
  - `src/traversal/models.py`: Immutable models for `TraversalDirection`, `TraversalFilter`, `TraversedEntity`, `TraversedEdge`, `DependencyGraphResult`, `EntityPath`, `PathResult`, `DependencyCycle`, `CycleDetectionResult`, `ClassHierarchyNode`, `ClassHierarchyResult`.
  - `src/traversal/queries.py`: Secure parameterized Cypher query builders enforcing snapshot isolation (`status = 'completed'`), strict allowlists, clamped depth bounds ($1 \le \text{depth} \le 10$), limit constraints, and deterministic filtering.
  - `src/traversal/mappers.py`: Mappers converting raw Cypher dict records into type-safe models with full evidentiary provenance.
  - `src/traversal/dependency_service.py`: `DependencyService` providing 1-hop and multi-hop incoming, outgoing, and bidirectional dependency analysis.
  - `src/traversal/path_finder.py`: `PathFinder` discovering directed dependency paths between entities, ordered by hop length ascending.
  - `src/traversal/cycle_detector.py`: `CycleDetector` detecting recursive calls, mutual recursion, and multi-node closed loops with canonical rotation deduplication.
  - `src/traversal/hierarchy_service.py`: `HierarchyService` analyzing object-oriented inheritance trees via `EXTENDS` relationships.
  - `src/traversal/traversal_service.py`: `TraversalService` unified coordinator facade.
  - `tests/unit/test_traversal.py`: 14 unit tests covering filter boundaries, allowlists, Cypher generators, mappers, and mocked service dispatch.
  - `tests/integration/test_traversal_live_integration.py`: 18 live integration tests against local Neo4j covering 1-hop, multi-hop, path finding, diamond topology, self-loops, 2-node cycles, 3-node cycles, inheritance trees, snapshot isolation, failed snapshot exclusion, heuristic filtering, same-line coordinates preservation, missing entities, limits, and empty graphs.
  - Total automated test suite expanded to 124 passing tests (100% pass rate, 0 warnings).
- **M1 Task 4: Neo4j Knowledge Graph Persistence Engine**:
  - `src/integrations/neo4j/config.py`: Immutable `Neo4jConfig` with environment variable loading, connection pooling limits, and password masking.
  - `src/integrations/neo4j/driver.py`: `Neo4jDriverFactory` managing lazy driver lifecycle and connection verification (`verify_connectivity`).
  - `src/integrations/neo4j/repository.py`: `Neo4jRepository` providing transactional Cypher execution and error translation.
  - `src/graph/models.py`: Domain and DTO models for `SnapshotStatus`, `NodeLabel`, `PersistenceResult`, `GraphSnapshotInfo`, `EvidenceRelationship`, `CallerNode`, `DependencyEdge`, `GraphMetrics`.
  - `src/graph/schema.py`: Strict allowlists for dynamic labels and relationship types, with `SchemaInitializer` managing 7 uniqueness constraints and 5 lookup indexes in Neo4j Community Edition.
  - `src/graph/queries.py`: Parameterized Cypher templates for staging, batch UNWIND persistence, and traversal queries.
  - `src/graph/graph_writer.py`: `GraphWriter` orchestrating the STAGING -> NODES -> RELATIONSHIPS -> VALIDATE -> COMPLETED lifecycle, batch UNWIND insertion, individual call-site preservation using `relationship_id` on edges, and non-destructive unresolved references recording.
  - `src/graph/graph_reader.py`: `GraphReader` implementing graph exploration: `list_snapshots`, `get_snapshot`, `get_classes_and_functions`, `find_outgoing_dependencies`, `find_incoming_callers`, `get_relationship_evidence`, `count_nodes_and_relationships`.
  - `tests/unit/test_graph_persistence.py`: 19 unit tests covering driver lifecycle, schema security, UNWIND batching, transaction errors, and mock persistence lifecycle.
  - `tests/integration/test_neo4j_live_integration.py`: 3 integration tests verifying live Neo4j Community instance operations, real schema initialization, multi-file end-to-end ingestion, duplicate prevention, and multi-snapshot version isolation.
  - Full test suite expanded to 80 tests passing in 0.88s (100% pass rate, 0 warnings).
- **M1 Task 3: Snapshot-wide Entity Resolution & Relationship Builder**:
  - `src/resolution/models.py`: Domain models `RelationshipType`, `ResolutionStatus`, `RelationshipNature`, `ExtractedRelationship`, and `ResolvedSnapshotGraph`.
  - `src/resolution/symbol_index.py`: In-memory multi-index (`SymbolIndex`) across files, classes, functions, methods, imports, and dotted module paths.
  - `src/resolution/module_resolver.py`: Canonical dotted module path resolution, relative import traversal (`.` and `..`), and local vs. external package discrimination.
  - `src/resolution/import_resolver.py`: Deterministic resolution of standard and aliased imports (`IMPORTS` relationships).
  - `src/resolution/inheritance_resolver.py`: Class hierarchy resolution for local, imported, and external base classes (`EXTENDS` relationships).
  - `src/resolution/call_resolver.py`: Conservative syntactic-to-semantic call graph builder resolving `self.method()`, inherited methods, direct functions, constructors, and module attribute calls, strictly guarding against shadowed parameters and marking unresolved calls as `UNRESOLVED_DYNAMIC` or `UNRESOLVED_EXTERNAL`.
  - `src/resolution/relationship_builder.py`: Top-level graph builder linking AST entities with structural edges (`CONTAINS`, `DEFINES`, `CONTAINS_METHOD`) and semantic edges (`IMPORTS`, `EXTENDS`, `CALLS`).
  - `tests/unit/test_relationship_builder.py`: 9 integration tests covering all resolution pathways and circular imports, bringing total test suite to 58 tests (100% passing).
- **M1 Task 2: Tree-sitter Python AST Intelligence Parser**:
  - `src/parsers/models.py`: Immutable domain models for `ExtractedClass`, `ExtractedFunction`, `ExtractedMethod`, `ExtractedImport`, `ExtractedCallSite`, `ParsedFileResult`, and `RepositoryExtractionResult`.
  - `src/parsers/base.py`: `LanguageParser` interface and `ParsingOrchestrator` consuming `SnapshotManifest` as input boundary.
  - `src/parsers/python/extractors.py`: Granular extraction for docstrings, decorators, parameters, return type hints, method types (`instance`, `staticmethod`, `classmethod`, `property`), and call types.
  - `src/parsers/python/visitors.py`: `PythonAstVisitor` tracking lexical scope hierarchies, converting 0-based row coordinates to 1-based line numbers, generating stable entity IDs, and performing local syntactic call resolution.
  - `src/parsers/python/parser.py`: `PythonAstParser` with empty file handling, syntax error resilience, and non-fatal error logging.
  - Comprehensive unit test suite across `tests/unit/test_python_parser.py` and `tests/unit/test_parsing_orchestrator.py` expanding test suite to 44 passing tests.
- **M1 Task 1: Repository Ingestion Engine**:
  - `src/domain/models.py`: Pydantic models for `FileEntry`, `SnapshotManifest`, `FileClassification`, `FileStatus`, and `IngestionConfig`.
  - `src/infrastructure/security.py`: `BinaryDetector`, `SecretDetector` (credential and token pattern matching), and `PathSanitizer` (Zip-slip traversal protection).
  - `src/services/zip_extractor.py`: Streaming ZIP archive extraction with configurable size, compression ratio (zip bomb), and file count limits.
  - `src/services/ingestion.py`: `IngestionService` supporting ZIP and directory ingestion, noise pruning (`.git`, `node_modules`, `.venv`), file classification, line counting, and streaming SHA-256 calculation.
  - Comprehensive unit test suite (19 tests) across `tests/unit/` verifying path security, compression limits, secret detection, and manifest accuracy.

### Planned
- **Milestone 1 (M1) — Repository Intelligence**:
  - Tree-sitter AST parser for Python source files (symbols, methods, calls, imports, line spans).
  - Neo4j Knowledge Graph persistence with grounded provenance metadata.
  - Local Ollama reasoning client adapter.

---

## [0.1.0] - 2026-11-09

### Added
- **M1 Task 5: Graph Traversal & Dependency Intelligence Engine**:
  - `src/traversal/models.py`: Immutable models for `TraversalDirection`, `TraversalFilter`, `TraversedEntity`, `TraversedEdge`, `DependencyGraphResult`, `EntityPath`, `PathResult`, `DependencyCycle`, `CycleDetectionResult`, `ClassHierarchyNode`, `ClassHierarchyResult`.
  - `src/traversal/queries.py`: Secure parameterized Cypher query builders enforcing snapshot isolation (`status = 'completed'`), strict allowlists, clamped depth bounds ($1 \le \text{depth} \le 10$), limit constraints, and deterministic filtering.
  - `src/traversal/mappers.py`: Mappers converting raw Cypher dict records into type-safe models with full evidentiary provenance.
  - `src/traversal/dependency_service.py`: `DependencyService` providing 1-hop and multi-hop incoming, outgoing, and bidirectional dependency analysis.
  - `src/traversal/path_finder.py`: `PathFinder` discovering directed dependency paths between entities, ordered by hop length ascending.
  - `src/traversal/cycle_detector.py`: `CycleDetector` detecting recursive calls, mutual recursion, and multi-node closed loops with canonical rotation deduplication.
  - `src/traversal/hierarchy_service.py`: `HierarchyService` analyzing object-oriented inheritance trees via `EXTENDS` relationships.
  - `src/traversal/traversal_service.py`: `TraversalService` unified coordinator facade.
  - `tests/unit/test_traversal.py`: 14 unit tests covering filter boundaries, allowlists, Cypher generators, mappers, and mocked service dispatch.
  - `tests/integration/test_traversal_live_integration.py`: 18 live integration tests against local Neo4j covering 1-hop, multi-hop, path finding, diamond topology, self-loops, 2-node cycles, 3-node cycles, inheritance trees, snapshot isolation, failed snapshot exclusion, heuristic filtering, same-line coordinates preservation, missing entities, limits, and empty graphs.
  - Total automated test suite expanded to 124 passing tests (100% pass rate, 0 warnings).
- Git repository initialization on branch `main`.
- Extracted and integrated Hatchable frontend preview files (`public/`).
- Formalized Modular Monolith & Clean Architecture in `ARCHITECTURE.md`.
- Specified Neo4j node labels, edge types, and provenance rules in `DATABASE_SCHEMA.md`.
- Outlined 4 team member responsibilities and data flows in `MODULE_GUIDE.md`.
- Created local development, testing, and 6-point docstring guide in `DEVELOPMENT_GUIDE.md`.
- Adopted [ADR 0001: Engineering Standards & Clean Architecture](decisions/0001-engineering-standards-and-architecture.md).
- Adopted [ADR 0002: Zero-Cost Development Policy & Local-First Infrastructure](decisions/0002-zero-cost-development-policy.md).
- Initialized `PROJECT_DEVELOPMENT_LOG.md` tracking Milestone M1 progress.
