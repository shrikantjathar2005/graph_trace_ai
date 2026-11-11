# GraphTrace AI — Architecture Documentation

## 1. System Overview
**GraphTrace AI** is an AI-powered Software Engineering Intelligence Platform designed to build and analyze a unified **Software Knowledge Graph** from multiple software artifacts (requirements documents, system architecture, source code, test suites, and documentation).

Unlike conventional code-search tools or basic RAG chatbots, GraphTrace AI treats the **Software Knowledge Graph as the persistent source of truth**. The Large Language Model (LLM) functions exclusively as an **explanation and reasoning layer** that articulates graph-retrieved evidence, rather than hallucinating facts about a repository.

```
+-----------------------------------------------------------------------------------+
|                        Presentation & Visualization Layer                         |
|     (Interactive Graph Explorer, Traceability Matrix, Change Impact View, Chat)   |
+-----------------------------------------------------------------------------------+
                                          |
                                     HTTP / JSON
                                          v
+-----------------------------------------------------------------------------------+
|                                     API Layer                                     |
|    - Repository Ingestion Endpoints                                               |
|    - Graph Query & Traversal Endpoints                                            |
|    - Traceability & Change Impact Endpoints                                       |
|    - Explainable AI Assistant Endpoints                                           |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                                   Service Layer                                   |
|    - IngestionPipelineService (Coordinates unzipping, filtering, manifest)       |
|    - ParsingOrchestratorService (Coordinates multi-artifact extractors)           |
|    - GraphSyncService (Entity resolution, batch node/edge creation)               |
|    - TraceabilityService (Requirement -> Code -> Test traversal paths)           |
|    - ChangeImpactService (Upstream/downstream blast radius calculation)           |
|    - ReasoningService (GraphRAG context assembly & LLM prompt synthesis)          |
+-----------------------------------------------------------------------------------+
              |                                          |
              v                                          v
+-----------------------------+            +-----------------------------+
|        Parser Layer         |            |         Graph Layer         |
|  - CodeParser (Tree-sitter) |            |  - Node & Edge Definitions  |
|  - DocParser (Markdown/API) |            |  - Cypher Query Builders    |
|  - RequirementParser (SRS)  |            |  - Graph Traversal Engine   |
|  - TestParser (Unit tests)  |            |  - Subgraph Extractors      |
+-----------------------------+            +-----------------------------+
              |                                          |
              v                                          v
+-----------------------------------------------------------------------------------+
|                                 Integration Layer                                 |
|    - Neo4jClient (Graph database driver, connection pooling, transactions — Neo4j Community) |
|    - LLMClient (Local Ollama adapter: qwen2.5-coder, llama3.2; zero-cost local execution)    |
|    - VectorStoreClient (Optional local embeddings for semantic text search)                  |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                               Infrastructure Layer                                |
|    - Settings / Environment Configuration                                         |
|    - Structured Logging & Audit Trails                                            |
|    - File Storage & Snapshot Directory Manager                                    |
|    - Provenance & Evidence Verification Helpers                                   |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                                   Domain Layer                                    |
|    - Core Entities: Artifact, Node, Edge, Provenance, RepositorySnapshot           |
|    - Value Objects: LineSpan, ExtractionConfidence, RelationshipType              |
|    - Business Rules: Provenance integrity, determinism guarantees                 |
+-----------------------------------------------------------------------------------+
```

---

## 2. Layer Responsibilities & Boundaries

### 2.1 API Layer (`src/api`)
- Production-grade local REST API built with FastAPI mounted under `/api/v1`.
- **Application Orchestration**:
  - `PipelineService` (`src/services/pipeline_service.py`): Coordinates the complete transformation pipeline (ZIP Upload -> Secure Extraction -> Sanitized Manifest -> Tree-sitter AST Parsing -> Symbol Resolution -> Batch UNWIND Persistence -> Snapshot Completion).
- **Lifespan Management**:
  - Implements async `lifespan(app: FastAPI)` context manager verifying Neo4j connectivity at startup and gracefully terminating connection pools upon server shutdown.
- **Dependency Injection**:
  - `src/api/dependencies.py` provides request-scoped inversion of control for `Neo4jDriverFactory`, `Neo4jRepository`, `GraphReader`, `TraversalService`, and `PipelineService`.
- **Centralized Error Handling**:
  - Maps domain and infrastructure exceptions (`GraphConnectionError`, `GraphQueryError`, `PathSecurityError`, `ZipExtractionError`, `ValueError`, `RequestValidationError`, `HTTPException`) to uniform JSON payloads without leaking credentials or internal stack traces.
- **CORS & Network Security**:
  - Explicitly restricts CORS to local origin ports (`3000`, `5173`, `8000`), rejecting wildcards when credentials are enabled.
  - Binds strictly to `127.0.0.1` locally, preventing external network exposure.

### 2.2 Domain Layer (`src/domain`)
- Defines core entities: `Artifact`, `SourceFile`, `CodeSymbol`, `Requirement`, `TestCase`, `GraphNode`, `GraphEdge`, and `ProvenanceMetadata`.
- Contains zero dependencies on external frameworks or database drivers.
- Enforces strict invariants: every relationship must carry provenance (source file, line span, snapshot ID, extraction method).

### 2.3 Service Layer (`src/services`)
- Implements use cases and business workflows.
- Coordinates between parsers, graph storage, and reasoning components.
- Examples:
  - `IngestionService`: Unpacks repositories, filters out noise (e.g. `node_modules`, `venv`, secrets), generates file manifests.
  - `SourceStore`: Retains original repository source code in isolated, persistent snapshot storage (`data/snapshots/<snapshot_id>/src/`) with SHA-256 integrity verification, staged persistence with compensating rollback lifecycle, symlink rejection, path traversal protection, startup reconciliation (cleaning abandoned staging dirs and flagging missing artifacts), and coordinate-bounded slice retrieval with configurable context lines, maximum line limits, and response byte caps.
  - `PipelineService`: Orchestrates the end-to-end repository ingestion, parsing, resolution, graph persistence, and persistent source storage workflow using staged persistence with compensating rollback: Neo4j graph data is written in `STAGING` mode, persistent source files are committed and verified on disk, and only then is the Neo4j snapshot marked `COMPLETED` and made visible to graph readers. On failure, compensating rollback cleans uncommitted directories and transitions the snapshot to `FAILED`.
  - `TraceabilityService`: Finds complete paths connecting a requirement to implementing classes, calling functions, and validating unit tests.
  - `ImpactAnalyzer`: Evaluates the potential blast radius of modifying a code symbol by traversing reverse dependency graphs in Neo4j (`CALLS`, `IMPORTS`, `EXTENDS`), isolating direct from transitive and heuristic impact.

### 2.4 Parser Layer (`src/parsers`)
- Implements Tree-sitter and AST-based parsers to extract code symbols (modules, classes, methods, imports, function calls, inheritance).
- `LanguageParser` interface and `ParsingOrchestrator` consume `SnapshotManifest` records directly without re-scanning disk.
- Generates stable, deterministic entity identifiers (`class:<snap>:<file>:<qualname>`, `func:<snap>:<file>:<qualname>`, `method:<snap>:<file>:<class>:<name>`) independent of volatile line numbers.
- Converts Tree-sitter 0-based row coordinates into 1-based source line numbers for academic verification.
- Maps all extracted items into normalized domain models with exact line spans.

### 2.5 Entity Resolution & Relationship Layer (`src/resolution`)
- Bridges the Parser Layer and the Graph Layer without coupling them.
- Consumes `RepositoryExtractionResult` from parsers and builds an in-memory `SymbolIndex` covering modules, classes, functions, methods, and imports across the entire repository snapshot.
- Performs deterministic cross-file symbol and import resolution:
  - `ModuleResolver`: Handles canonical module dotted paths and relative directory traversals (`.` and `..`).
  - `ImportResolver`: Resolves import statements and aliases to target modules and entities.
  - `InheritanceResolver`: Resolves class inheritance hierarchies across files and third-party packages (`EXTENDS`).
  - `CallResolver`: Evaluates syntactic call sites, resolves `self.method()`, inherited methods, direct function calls, and constructors; guards strictly against parameter shadowing and marks unresolved calls as `UNRESOLVED_DYNAMIC` or `UNRESOLVED_EXTERNAL`.
  - `RelationshipBuilder`: Synthesizes structural relationships (`CONTAINS`, `DEFINES`, `CONTAINS_METHOD`) and semantic code relationships (`IMPORTS`, `EXTENDS`, `CALLS`) into a unified `ResolvedSnapshotGraph`.

### 2.6 Graph Layer (`src/graph`)
- Translates normalized domain models into graph structures.
- Generates parameterized Cypher queries for Neo4j.
- Manages schema initialization, node uniqueness constraints, and relationship property constraints.
- Batch persists snapshots via `GraphWriter` and provides snapshot-level read operations via `GraphReader`.
- Never leaks raw Cypher into higher layers.

### 2.7 Graph Traversal & Dependency Intelligence Engine (`src/traversal`)
- Dedicated domain traversal engine exploring software dependencies stored in Neo4j.
- Subservices:
  - `DependencyService`: 1-hop and multi-hop incoming/outgoing dependency analysis with depth labeling and visited entity tracking.
  - `PathFinder`: Discovers direct, alternate, and multi-hop paths connecting arbitrary entities (e.g. diamond topologies) ordered by shortest path first.
  - `CycleDetector`: Identifies closed cyclic dependency loops (self-loops, mutual recursion, multi-node loops) with canonical deduplication.
  - `HierarchyService`: Traverses class inheritance trees (`EXTENDS`), identifying direct parents, ancestors, direct children, and descendants.
  - `TraversalService`: High-level coordinator facade exposing unified traversal APIs.
- Enforces strict safety boundaries: bounded variable-length paths ($1 \le \text{depth} \le 10$), limit enforcement, snapshot isolation (`status = 'completed'`), and deterministic filtering by default.

### 2.8 Deterministic Change Impact Analysis Engine (`src/impact`)
- Evaluates the potential blast radius of modifying a software component (function, method, class, or module) across a completed snapshot.
- Traverses incoming dependency relationships (`(dependent)-[:CALLS|IMPORTS|EXTENDS]->(target)`):
  - `CALLS`: Callers depending on an altered function or method.
  - `EXTENDS`: Subclasses depending on an altered base class.
  - `IMPORTS`: Modules/files depending on an imported symbol.
- Categorizes impact into:
  - **Direct Impact**: Dependents with immediate 1-hop connections ($\text{depth} = 1$).
  - **Transitive Impact**: Dependents linked through intermediate entities ($\text{depth} \ge 2$).
  - **Heuristic Potential Impact**: Dependents whose dependency chain traverses inferred/ambiguous edges.
- Algorithmic and Execution Characteristics:
  - **Complexity Distinction**:
    - *Maximum Returned Entities ($K \le \text{max\_entities}$, default 100)*: Strictly bounds the size of the final response transferred to the client.
    - *Maximum Path Length ($D \le \text{max\_depth}$, default 3, clamped 1–10)*: Bounds the traversal search horizon.
    - *Candidate Path Exploration ($O(b^D)$)*: Traversal work scales with the average in-degree (branching factor $b$) and depth $D$. Dense diamond topologies generate combinatorial candidate paths before aggregation.
    - *Peak DBMS Memory*: Eager aggregation (`collect(path)`) temporarily materializes candidate paths in DBMS memory prior to the `Top` operator applying `LIMIT $max_entities`. Total query memory scales with candidate paths explored rather than $O(K)$.
  - **Stable Representative Path Selection**: Candidate paths are ordered by `depth ASC, node_ids ASC, rel_ids ASC`. Minimum depth is strictly prioritized, and equal-length paths break ties deterministically using stable entity and relationship identifiers.
  - **Index-Backed Target Anchoring**: Target lookup is anchored via schema uniqueness constraints (`NodeUniqueIndexSeek`), utilizing an $O(\log N)$ B-tree index traversal rather than a sequential $O(N)$ `AllNodesScan` across all database nodes.
  - **Intermediate Provenance**: Reconstructs the complete ordered path, providing `intermediate_entities` and ordered evidentiary relationships with line coordinates.
  - **Complete Snapshot Isolation**: Enforces matching snapshot ID across target, impacted entities, intermediate nodes, and traversed relationships.
  - **Potential Blast Radius**: Communicates statically discovered *potential* dependents rather than predicting guaranteed runtime failure.

### 2.9 Requirement-to-Code Traceability Engine (`src/requirements`)
- Connects software specification requirements to implementation code entities (classes, methods, functions, modules) in the knowledge graph.
- **Requirement Identity & Scoping**:
  - `id`: Globally unique database node ID namespaced as `req:{repository_id}:{requirement_set_id}:{requirement_id}`.
  - `external_id`: Externally supplied specification identifier (e.g., `REQ-001`, `AUTH-02`).
  - Scoped by both repository and requirement set, preventing accidental collisions between independent software projects and enabling versioned revisions within the same repository.
- **Document Provenance Preservation**:
  - Persists and surfaces `document_name`, `document_format` (`json`, `csv`, `markdown`, `text`), `requirement_set_id`, `location` (line number, heading text, table row, or paragraph index), and import timestamp (`created_at`).
  - Cryptographic tamper detection via deterministic SHA-256 digest (`content_hash`) computed over requirement identifier, title, and statement text.
- **Semantic Edge Direction**: `(:Requirement)-[:IMPLEMENTS {id, status, mapping_method, evidence, verification_notes, created_at, updated_at, verified_at, verified_by, confidence}]->(CodeEntity)`.
- **Re-import & Versioning Invariants**:
  - *Idempotent Re-import*: Importing identical requirement content (matching SHA-256) into the same requirement set succeeds idempotently without modifying historical records.
  - *Conflict Rejection*: Importing a requirement with the same ID but conflicting content into the same requirement set is rejected with `RequirementConflictError` (HTTP 409). Specification revisions must be imported under a distinct `requirement_set_id` to preserve historical evidence and snapshot mappings.
- **Mapping Uniqueness & Concurrency**:
  - Deterministic mapping ID: `map:{clean_req_node_id}:{clean_entity_id}:{snapshot_id}`.
  - Business-level uniqueness enforced via Neo4j constraint `constraint_rel_implements_id` (`r.id IS UNIQUE`).
  - Cypher `CREATE` semantics ensure concurrent or duplicate mapping attempts fail fast with `DuplicateMappingError` (HTTP 409) rather than silently overwriting or downgrading existing verification statuses.
  - *Cross-Repository Guard*: Reject mappings if the target entity's snapshot does not belong to the requirement's repository.
- **Human Verification Semantics**:
  - `PROPOSED`: Candidate implementation mapping pending review or generated via heuristic matching.
  - `VERIFIED`: Formally approved mapping validated with explicit reviewer attribution (`verified_by`).
  - `REJECTED`: Declared non-matching or obsolete mapping; excluded from verified coverage and active forward trace.
  - *Verifier Attribution*: Application currently operates without an authentication subsystem; `verified_by` records submitted human attribution rather than authenticated system identity. Transition to `VERIFIED` strictly mandates a non-empty `verified_by` value.
  - *Heuristic Promotion Guard*: Heuristic links (`mapping_method = 'heuristic'`) are strictly prohibited from entering `VERIFIED` state automatically; explicit human review and attribution are required.
- **Direct vs Transitive Traceability**:
  - *Direct Traceability*: Code entity directly implements requirement (`is_direct = True`, `transitive_distance = 0`, `path_via = ()`).
  - *Transitive Traceability*: Code entity affects requirement via upstream callers (`(entity)-[:CALLS|EXTENDS*1..D]->(dep)` where `(req)-[:IMPLEMENTS]->(dep)`), preserving the exact dependency path (`path_via`) and hop distance (`transitive_distance >= 1`).
  - Transitive linkages represent potential blast radius and do NOT inflate verified implementation coverage.
- **Auditable Coverage Metric**:
  $$\text{Verified Coverage \%} = \left(\frac{\text{verified\_mapped\_requirements}}{\text{total\_requirements}}\right) \times 100.0$$
  - Numerator counts distinct requirements in the selected requirement set having at least one `VERIFIED` mapping in the selected snapshot. Duplicate mappings to multiple symbols do not inflate the numerator.
  - Requirements with only `PROPOSED` or `REJECTED` mappings do not count toward verified coverage.
  - Zero-denominator safety returns 0.0% when a requirement set is empty.
- **Parser Security & Limits**:
  - Enforces `MAX_REQUIREMENT_FILE_SIZE = 5 MB`.
  - Graceful UTF-8 / Latin-1 charset decoding.
  - In-batch duplicate ID detection and empty document rejection.

### 2.10 Test Intelligence and Test-to-Code Traceability Engine (`src/testing`)
- Deterministic static AST test intelligence engine connecting test functions and methods to the production code entities they exercise without executing uploaded code.
- **Pure Static AST Test Detection (`TestDetector`)**:
  - Strictly static AST heuristic and convention analysis (zero dynamic execution of uploaded code, fixtures, or scripts).
  - 5-Way Classification Role (`TestEntityRole`):
    1. `TEST_CASE`: Runnable test functions/methods (`test_*` functions, `Test*` methods, `@pytest.mark.parametrize` tests).
    2. `FIXTURE`: Test fixture functions (`@pytest.fixture`), explicitly excluded from runnable test counts.
    3. `SETUP_TEARDOWN`: Unittest lifecycle hooks (`setUp`, `tearDown`, `setUpClass`, `tearDownClass`), excluded from runnable test counts.
    4. `TEST_HELPER`: Non-test helper functions inside test files (e.g. `mock_*`, `build_*`, `create_*`), excluded from runnable test counts.
    5. `ORDINARY_CODE`: Functions and methods inside non-test production files, regardless of imports.
  - Multi-label node model: Adds `:TestCase` label to existing `:Function` / `:Method` AST nodes, persisting framework metadata (`pytest`, `unittest`) and discovery method (`static_ast`).
  - Graph Query Resilience: Graph reader queries preserve the primary structural AST label via `coalesce(head([lbl IN labels(n) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(n)[0]) AS type` and `$entity_type IN labels(n)`, ensuring `:TestCase` multi-label addition never shadows or breaks AST entity inspection.
- **Semantic Edge Direction & Mapping Invariants (`TestMapper`)**:
  - `(TestEntity)-[:TESTS {id, snapshot_id, status, mapping_method, confidence, evidence, created_at, updated_at, verified_by, verified_at}]->(CodeEntity)`.
  - Maps direct AST call sites originating from test functions to production targets resolved in the knowledge graph.
  - Excludes calls to fixtures, test lifecycle methods, or test-to-test helper calls from creating `TESTS` edges to production code.
  - Generates deterministic mapping IDs: `map_test:{clean_test_id}:{clean_target_id}:{snapshot_id}`.
  - Concurrency Safety via Cypher `CREATE`: Uses Cypher `CREATE` rather than `MERGE`, ensuring concurrent duplicate mapping insertions trigger the database constraint `constraint_rel_tests_id` (`r.id IS UNIQUE`) and fail fast with `DuplicateTestMappingError` (HTTP 409).
- **Human Verification Semantics & Policy Enforcement**:
  - `PROPOSED`: Statically discovered test mapping pending human review.
  - `VERIFIED`: Formally approved test-to-code mapping validated with explicit reviewer attribution (`verified_by`).
  - `REJECTED`: Declared non-exercising or obsolete test mapping; excluded from verified coverage and active forward trace.
  - Mandatory Reviewer Attribution: Transition to or creation of `VERIFIED` mappings strictly requires non-empty `verified_by`, failing with `VerificationAttributionError` (HTTP 400).
  - Heuristic Promotion Guard: Attempting to create a heuristic mapping directly with `VERIFIED` status is rejected with `HeuristicPromotionError` (HTTP 400) to require human validation.
  - Cross-Repository Boundary: Attempting to map entities across different repositories fails with `CrossRepositoryMappingError` (HTTP 400).
- **Direct vs. Transitive Test Association**:
  - Direct tests: Direct AST call targets (`(t)-[:TESTS]->(c)`).
  - Transitively associated tests: Discovered via upstream callers in the dependency graph (`(t)-[:TESTS]->(caller)-[:CALLS*1..K]->(c)`).
  - Honest UX terminology: Labeled as "Transitively Associated Tests (Upstream Callers)" with an explicit static disclaimer that static reachability does not guarantee runtime execution or dynamic coverage.
- **Persistent Test Source Slices (`SourceStore` Integration)**:
  - Retrieves exact test function implementation slices directly from disk-backed `SourceStore` with line coordinates, total lines, truncation protection, and SHA-256 integrity digests.
- **Auditable Verified Test-Mapping Coverage**:
  $$\text{Verified Test-Mapping Coverage \%} = \left(\frac{\text{verified\_tested\_code\_entities}}{\text{total\_eligible\_code\_entities}}\right) \times 100.0$$
  - Denominator (`total_eligible_code_entities`): Count of distinct production functions, methods, and classes in the snapshot excluding test files and test utilities.
  - Numerator (`verified_tested_code_entities`): Count of distinct eligible production entities with at least one `VERIFIED` incoming `TESTS` relationship.
  - Academic & professional terminology standard: Strictly titled "Verified test-mapping coverage" — never claimed as dynamic runtime execution, line, or branch coverage.
- **Unmapped Production Code Gap Analysis**:
  - Cypher-powered query discovering eligible production components that lack any verified test relationship.
- **Dual Requirement-to-Test Traceability Matrix**:
  - Evaluates the complete evidence chain: `(:Requirement)-[:IMPLEMENTS]->(:CodeEntity)<-[:TESTS]-(:TestEntity)`, exposing which requirements have code implementations backed by verified tests versus untested implementations.
- **Change Impact Analysis Integration**:
  - Integrates with Milestone 2.4 change impact analysis: annotates impacted entities in reverse dependency trees with associated test coverage (`associated_tests`, `has_verified_test`, and `test_status_summary`).

### 2.11 Deterministic Evidence Retrieval Engine (`src/evidence`)
- **Core Purpose**:
  - Serves as the authoritative, deterministic evidence-gathering layer bridging the software knowledge graph and future local LLM reasoning (Milestone 3.2+).
  - Collects, cross-references, validates, ranks, and serializes all relevant graph facts into an immutable, self-contained `EvidenceBundle`.
  - Strictly deterministic and verifiable: enforces zero LLM hallucinations by gathering only actual graph facts, AST relationships, human-verified requirement links, test associations, and persistent source excerpts.
- **Evidence Taxonomy (`EvidenceType`)**:
  - 13 distinct, mutually exclusive semantic evidence types: `TARGET_ENTITY`, `DIRECT_DEPENDENCY`, `CALLER`, `RELATED_CLASS`, `REQUIREMENT_VERIFIED`, `REQUIREMENT_PROPOSED`, `REQUIREMENT_TRANSITIVE`, `TEST_DIRECT_VERIFIED`, `TEST_DIRECT_PROPOSED`, `TEST_TRANSITIVE`, `IMPACT_DIRECT`, `IMPACT_TRANSITIVE`, and `SOURCE_EXCERPT`.
  - Strict separation of concerns: separates evidence certainty (`EvidenceCertainty`), relationship resolution status (`deterministic`/`heuristic`/`unresolved`), human verification status (`EvidenceVerificationStatus`), and static test association from runtime execution.
- **Architectural Components**:
  - `EvidenceRetriever` (`src/evidence/evidence_retriever.py`): Orchestrates multi-source graph retrieval across `GraphReader`, `TraceabilityService`, `ImpactAnalyzer`, `TestIntelligenceService`, and `SourceStore`. Applies Cypher query-level bounds (`LIMIT $limit`) to prevent unbounded graph exploration. Implements dependency-aware truncation ensuring that whenever items are truncated by `max_evidence_items`, all retained relationships have valid endpoints in `code_entities`, all retained paths retain their intermediate entities in `code_entities`, and sub-collections (`requirements`, `tests`, `dependency_relationships`) remain synchronized with retained items.
  - `EvidenceRanker` (`src/evidence/evidence_ranker.py`): Ranks disparate evidence items into an auditable, monotonic 11-tier priority order (`rank = 1..N`) with deterministic tie-breaking based on `(tier, sub_tier, primary_tie_breaker, item.id)`. The ranking reflects architectural directness, verification provenance, and graph proximity without claiming semantic relevance or probability of correctness.
    - Tier 1: Target Entity (`target_entity`)
    - Tier 2: Direct Verified Requirements (`requirement_verified`)
    - Tier 3: Direct Verified Tests (`test_direct_verified`)
    - Tier 4: Direct Dependencies (`direct_dependency`)
    - Tier 5: Direct Callers (`caller`)
    - Tier 6: Direct Change Impact Blast Radius (`impact_direct`, depth 1)
    - Tier 7: Direct Proposed Requirements & Tests (`requirement_proposed`, `test_direct_proposed`)
    - Tier 8: Transitive Change Impact Blast Radius (`impact_transitive`, depth $\ge 2$)
    - Tier 9: Transitive Tests & Requirements (`test_transitive`, `requirement_transitive`)
    - Tier 10: Persistent Source Code Excerpts (`source_excerpt`)
    - Tier 11: Heuristic or Inferred Relationships (excluded by default, enabled via `include_heuristic=True`)
  - `EvidenceValidator` (`src/evidence/evidence_validator.py`): Performs pre-flight and post-assembly invariant verification:
    - Target entity existence and snapshot match.
    - Snapshot ID consistency across all evidence items (rejects cross-snapshot contamination).
    - Valid relationship endpoints and intermediate path entity completeness in `code_entities`.
    - Source excerpt coordinate bounds and cryptographic 64-character SHA-256 integrity verification.
    - Verification status consistency (guarantees `REJECTED` links are excluded from active evidence).
    - Missing evidence dimension reporting (explicitly records unmapped requirements, missing tests, or unretrieved source).
- **REST API Route & Frontend Client**:
  - `POST /api/v1/evidence/retrieve`: Accepts `EvidenceRetrievalRequest` and returns fully validated `EvidenceBundle`.
  - Frontend Client & Explorer: `public/api.js` exposes `window.GraphTraceAPI.retrieveEvidence(payload)`; dedicated **Evidence Explorer** view (`evidencePage`) and Node Inspector "Evidence" tab provide interactive inspection of the multi-source factual bundle (Milestone 3.2).

### 2.12 Bring Your Own API Key (BYOK) Multi-Provider LLM Integration (`src/llm`)
- **Core Purpose & Zero-Cost Policy**:
  - Implements a provider-independent LLM reasoning layer enabling users to configure their own API keys and choose their preferred language model (Milestone 3.3).
  - Enforces the Zero-Cost Policy (₹0): GraphTrace AI never pays for or bills users for external model inference; all API calls authenticate directly with the user's provided credentials.
  - Strict grounding constraint: The LLM receives strictly an `EvidenceBundle` retrieved via `EvidenceRetriever` and never accesses Neo4j or SourceStore directly.
- **Local Single-User Architecture**:
  - Designed as a local, single-user developer tool running on `127.0.0.1:8000`.
  - Credentials and configurations reside strictly in volatile process RAM of the running server instance. Multi-user tenancy or multi-user isolation is not claimed; the service is intended for local execution and should not be exposed directly to untrusted public networks without an authenticating reverse proxy.
- **Supported Providers & Model Catalog**:
  - **OpenAI**: Chat Completions API (`gpt-4o` recommended default, `gpt-4o-mini`, `o3-mini`, `gpt-4-turbo`), plus arbitrary valid OpenAI model IDs.
  - **Google Gemini**: Generative Language API v1beta (`gemini-2.0-flash` recommended default, `gemini-1.5-flash`, `gemini-1.5-pro`), plus arbitrary Gemini model IDs.
  - **Anthropic Claude**: Messages API (`claude-3-5-sonnet-20241022` recommended default, `claude-3-5-haiku-20241022`, `claude-3-opus-20240229`), plus arbitrary Claude model IDs.
  - **Generic OpenAI-Compatible Endpoints**: Custom endpoints (Groq, Together AI, Mistral, vLLM, LM Studio) with strict SSRF validation and custom model identifiers.
- **Architectural Components**:
  - `CredentialManager` (`src/llm/credential_manager.py`): In-memory volatile credential store. API keys are held strictly in process memory and never written to disk, SQLite, browser storage, or Neo4j. Provides write-only masking (e.g. `sk-...1234`) across all public APIs and logs. Enforces atomic updates (invalid configuration attempts leave existing valid configuration intact) and rejects cross-provider key reuse when `KEEP_EXISTING` is passed for a different provider type.
  - `SecuritySSRFValidator` (`src/llm/security.py`): Validates user-supplied base URLs to defend against Server-Side Request Forgery. External endpoints strictly require `https` (plain `http` only permitted for local loopback). Blocks cloud metadata endpoints (`169.254.169.254`, `metadata.google.internal`), RFC 1918 private subnets, IPv4-mapped IPv6 ranges (`::ffff:...`), internal domains (`.internal`, `.local`, `.corp`, `.onion`), and performs DNS resolution checks against private IPs to prevent DNS rebinding. Disables HTTP client redirects (`follow_redirects=False`) and enforces a 10 MB response size cap (`MAX_RESPONSE_BYTES`). Sanitizes error logs and responses (`sanitize_error_text`) to scrub credentials.
  - `PromptBuilder` (`src/llm/prompt_builder.py`): Transforms `EvidenceBundle` into a bounded, injection-resistant prompt with strict system instructions and evidence delimiters. Supports user data privacy consent via `include_source_excerpts: bool`: when disabled by the developer, raw source code slices are omitted from prompts and replaced with a metadata-only privacy notice.
  - `BaseLLMProvider` & Provider Adapters (`src/llm/providers/`): Abstract interface and normalized adapters for OpenAI, Gemini, Claude, and OpenAI-Compatible endpoints, translating provider-specific error codes (401, 429, 502, 504). Captures token usage metadata (`prompt_tokens`, `completion_tokens`, `total_tokens`) into a normalized `TokenUsage` object.
  - `ResponseValidator` (`src/llm/response_validator.py`): Independently validates cited evidence IDs against the bundle. Enforces citation referential integrity (checking that every cited ID exists in the bundle) without manufacturing citations (if the model omits citations, claims are marked `UNSUPPORTED`). Clarifies epistemic semantics: grounding verifies citation existence, not semantic truth entailment.
  - `LLMService` (`src/llm/llm_service.py`): High-level orchestrator coordinating credential configuration, dynamic model discovery (`list_provider_models`), connection tests, evidence retrieval, prompt generation, provider invocation, request latency tracking (`latency_ms`), and citation validation.
- **REST API Routes (`/api/v1/llm`)**:
  - `GET /api/v1/llm/providers`: Catalog of supported providers and model presets.
  - `GET /api/v1/llm/providers/status`: Safe configuration status with masked key.
  - `GET /api/v1/llm/providers/models`: Dynamically query provider `/models` endpoint to list accessible model IDs.
  - `POST /api/v1/llm/providers/configure`: Set or update credentials in RAM with atomic commit guarantees.
  - `DELETE /api/v1/llm/providers/configure`: Clear credentials from memory.
  - `POST /api/v1/llm/providers/test`: Lightweight connectivity ping test.
  - `POST /api/v1/llm/explain`: Evidence-grounded explanation generation with citation referential integrity verification and source excerpt privacy consent toggle.

### 2.13 Integration Layer (`src/integrations`)
- Encapsulates third-party infrastructure:
  - Neo4j database connection pools and session management.
  - LLM providers using an abstract provider interface (easy swapping between Gemini, Anthropic, Ollama, etc.).
  - Vector store / embedding models for hybrid GraphRAG search.

### 2.13 Infrastructure Layer (`src/infrastructure`)
- Configuration management (`pydantic-settings`).
- Centralized structured logging.
- File system helpers, temporary snapshot storage, and security sanitization (detecting secrets/keys).

### 2.14 Presentation & Frontend Integration Layer (`public/`)
- Pure zero-cost vanilla HTML5, CSS3, and modern JavaScript (`public/index.html`, `public/styles.css`, `public/api.js`, `public/app.js`).
- Served directly by FastAPI via Starlette's `StaticFiles(directory=..., html=True)` mounted at `/` as a fallback following all `/api/v1` routes.
- **REST Client Module (`public/api.js`)**:
  - Implements `window.GraphTraceAPI` encapsulating 33 backend REST API endpoints with normalized error handling and credential protection.
- **Application Controller & Canvas Visualizer (`public/app.js`)**:
  - Implements `window.GraphTraceApp` orchestrating repository upload modal, repository/snapshot selector, active snapshot synchronization, and entity inspection.
  - Requirement Traceability Matrix view (`traceabilityPage`) displaying coverage progress bar, metric counters, requirement catalog table, trace drilldown panel, and modal controls.
  - Test Intelligence Explorer view (`testsPage`) displaying auditable test-mapping metrics bar, framework filters (pytest, unittest), two-column test catalog and source slice inspector with exercised entities table, unmapped production code gap analysis tab, and requirement-to-test traceability matrix.
  - Dedicated **Evidence Explorer** view (`evidencePage`) displaying factual evidence bundles across 7 organized panels (Target Entity, Requirements, Dependencies & Callers, Change Impact Blast Radius, Testing, Source Evidence, and All Prioritized Items) with distinct epistemic certainty visualization, truncation and missing evidence alerts, and bidirectional graph/source navigation (Milestone 3.2).
  - Node Inspector "Requirements", "Tests", and "Evidence" tabs displaying direct implementation mappings, associated tests with framework badges and verification controls, transitive dependency propagation, and quick evidence summaries with one-click launch into Evidence Explorer.
  - Interactive HTML5 2D Canvas rendering dual-mode 2D force-directed layout and pseudo-3D mathematical perspective projection without external 3D libraries (Three.js/WebGL).
  - Honest UX labeling: clearly distinguishes deterministic AST/Neo4j graph intelligence from upcoming Milestone 3 features (GraphRAG LLM synthesis).

---

## 3. Team Member Division of Responsibilities

| Role | Domain Focus | Primary Modules |
| :--- | :--- | :--- |
| **Member 1** | Artifact Intelligence | `src/parsers` (Code, SRS, Architecture, Tests, Documentation) |
| **Member 2** | Knowledge Graph Engine | `src/graph`, `src/integrations/neo4j` (Schema, Ingestion, Node/Edge creation, Entity Resolution) |
| **Member 3** | Intelligence & Reasoning | `src/evidence`, `src/impact`, `src/requirements`, `src/testing`, `src/traversal` (Evidence Retrieval, GraphRAG, LLM Grounding, Cypher Traversal) |
| **Member 4** | Frontend & Visualization | `public/`, UI Components, Graph Visualization, Interactive Traceability & Impact Views |

---

## 4. Key Architectural Guarantees

1. **Grounded Provenance**: An edge in the graph is never created without evidence. Inferred relationships are explicitly tagged as `inferred` with a confidence score and never portrayed as deterministic facts.
2. **Defensible Simplicity**: Implemented as a clean **Modular Monolith** in Python + FastAPI + Neo4j. No microservices or message broker overhead without an explicit technical need.
3. **Pluggable & Scalable**:
   - New languages are added by providing a new Tree-sitter parser adapter in `src/parsers/code/`.
   - New LLM backends are added by implementing the `LLMProvider` interface in `src/integrations/llm/`.
4. **Zero-Cost & Local-First (₹0 Budget)**:
   - System is 100% operational on local developer machines using open-source components (Neo4j Community, Ollama open models).
   - Zero external cloud subscriptions, pay-per-token API charges, or vendor lock-in. No credit card required.
5. **Staged Persistence with Compensating Rollback**:
   - Dual-state persistence across the local filesystem (`SourceStore`) and Neo4j is coordinated via staged transitions rather than distributed two-phase commit (2PC) transactions.
   - A snapshot becomes `COMPLETED` and visible to graph queries only after both graph entities and verified source files exist on disk.
   - Any interruption triggers automatic rollback and backend startup reconciliation to guarantee consistency.
