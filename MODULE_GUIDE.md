# GraphTrace AI — Module Guide & Team Responsibilities

This guide explains the internal modules of GraphTrace AI, their specific responsibilities, and how they interact to achieve end-to-end traceability and software intelligence.

---

## 1. Module Overview & Data Flow

```
[Repository ZIP / Files]
         |
         v
+-----------------------------------------------------------+
| Member 1: Artifact Intelligence (src/parsers)             |
|   - CodeParser (Tree-sitter AST extraction)               |
|   - ReqParser (SRS requirement extractor)                 |
|   - TestParser (Test detection & test-to-code mapping)    |
|   - DocParser (Markdown/API documentation extractor)      |
+-----------------------------------------------------------+
         | (Normalized Domain DTOs: Nodes & Provenance Edges)
         v
+-----------------------------------------------------------+
| Member 2: Knowledge Graph Engine (src/graph)              |
|   - GraphSchema (Defines labels, constraints, types)      |
|   - EntityResolution (De-duplicates symbols across files) |
|   - GraphWriter (Batch inserts into Neo4j with provenance)|
|   - GraphQueryService (Traverses neighbors, paths, cycles)|
+-----------------------------------------------------------+
         | (Subgraphs & Path Queries)
         v
+-----------------------------------------------------------+
| Member 3: Intelligence & Reasoning (src/services/reason)  |
|   - TraceabilityEngine (Trace Requirement -> Code -> Test)|
|   - ChangeImpactEngine (Calculates blast radius & risk)   |
|   - GraphRAGRetrieval (Combines graph paths + context)    |
|   - LLMExplanation (Grounded prompt synthesis + citation) |
+-----------------------------------------------------------+
         | (Enriched Responses & Graph Payloads)
         v
+-----------------------------------------------------------+
| Member 4: Frontend & Visualization (public / UI)          |
|   - Knowledge Graph Explorer (Interactive 2D/3D graph)    |
|   - Traceability Matrix & Path Viewer                     |
|   - Blast Radius Impact Visualizer                        |
|   - Explainable AI Chat with Clickable Evidence Links     |
+-----------------------------------------------------------+
```

---

## 2. Module Specifications

### Module 1: Artifact Intelligence (`Member 1`)
* **Package**: `src/parsers` (`src/parsers/python/`, `src/parsers/java/`, `src/parsers/base.py`, `src/parsers/models.py`)
* **Key Components**:
  - `ParsingOrchestrator`: Routes indexed files from `SnapshotManifest` to language parsers without re-scanning disk.
  - `PythonAstParser`: Tree-sitter implementation extracting Python AST entities.
  - `PythonAstVisitor`: Recursively walks CSTs, maintains scope hierarchies, and extracts coordinates.
  - `PythonAttributeExtractor`: Heuristic extraction for docstrings, decorators, annotations, method types, and call types.
  - `JavaAstParser`: Tree-sitter implementation extracting Java AST entities (M4.1.1).
  - `identity.py` (`src/parsers/java/`): Deterministic entity ID generation and canonical erased signature normalizer complying with JLS §§4.6, 8.4.1, 8.4.2.
* **Responsibilities**:
  1. Parse source code without executing it using AST / Tree-sitter parsers (Python, Java).
  2. Identify classes, interfaces, enums, records, methods, constructors, functions, imports, calls, fields, record components, and annotations.
  3. Extract requirements from SRS documents (IDs, titles, descriptions).
  4. Detect test suites (pytest/unittest/jest) and map assertion targets.
  5. Parse markdown docs and associate sections with architectural modules.
* **Outputs**:
  - `RepositoryExtractionResult` / `ParsedFileResult`: Structured collections of `ExtractedClass`, `ExtractedFunction`, `ExtractedMethod`, `ExtractedImport`, and `ExtractedCallSite` with exact 1-indexed coordinates and deterministic IDs.

### Module 2: Knowledge Graph & Entity Resolution Engine (`Member 2`)
* **Package**: `src/resolution`, `src/graph`, `src/traversal`, `src/integrations/neo4j`
* **Key Components**:
  - `SymbolIndex`: Multi-index over extracted AST entities (classes, functions, methods, modules) for snapshot-wide $O(1)$ lookup.
  - `ModuleResolver`: Computes canonical dotted paths and resolves relative imports (`.` and `..`).
  - `ImportResolver`: Resolves imported symbols and aliases to target modules and entities (`IMPORTS` relationships).
  - `InheritanceResolver`: Resolves class inheritance hierarchies across files (`EXTENDS` relationships).
  - `CallResolver`: Evaluates syntactic call sites, handles `self.method()`, inherited methods, constructors, direct calls, and parameter shadowing (`CALLS` relationships).
  - `RelationshipBuilder`: Top-level orchestrator generating structural and semantic graph relationships into `ResolvedSnapshotGraph`.
  - `Neo4jDriverFactory`: Manages official Neo4j Python driver lifecycle and connectivity health checks.
  - `Neo4jRepository`: Database access abstraction executing parameterized Cypher transactions with error mapping.
  - `SchemaInitializer`: Enforces strict schema constraints and lookup indexes idempotently in Neo4j Community Edition.
  - `GraphWriter`: Batch UNWIND persistence engine enforcing snapshot staging lifecycle and individual call-site preservation.
  - `GraphReader`: Read-only snapshot inspection engine.
  - `TraversalService`: Dedicated graph traversal coordinator (`src/traversal`).
  - `DependencyService`: 1-hop and multi-hop incoming/outgoing dependency analysis.
  - `PathFinder`: Connective path search between software symbols.
  - `CycleDetector`: Closed cycle detection and canonical deduplication.
  - `HierarchyService`: Superclass and subclass inheritance tree analysis.
* **Responsibilities**:
  1. Resolve imported symbols and cross-file call sites to their defining source entity and canonical symbol key.
  2. Synthesize structural containment edges (`CONTAINS`, `DEFINES`, `CONTAINS_METHOD`).
  3. Maintain Neo4j database connection pool and execute parameterized Cypher.
  4. Implement graph schema, uniqueness constraints, and spatial/text indexes.
  5. Batch insert nodes and relationships using UNWIND while validating that every edge has provenance attributes and preserves individual call sites.
  6. Provide fast traversal APIs for snapshots, incoming callers, outgoing dependencies, and metrics.
* **Outputs**:
  - `ResolvedSnapshotGraph`: Complete set of extracted nodes and evidence-backed relationships with resolution status, confidence, and line coordinates.
  - `PersistenceResult`: Verified summary of persisted nodes, edges, duration, and completion status in Neo4j.

### Module 3: Intelligence & Reasoning Engine (`Member 3`)
* **Package**: `src/llm`, `src/evidence`, `src/requirements`, `src/impact`, `src/traversal`, `src/testing`, `src/services/reasoning`
* **Key Components**:
  - `LLMService` (`src/llm/llm_service.py`): Orchestrates Bring Your Own API Key (BYOK) multi-provider LLM integration (Milestone 3.3). Coordinates credential management, dynamic model discovery (`list_provider_models`), connection testing, evidence retrieval, prompt generation, provider execution, request latency tracking, and citation validation.
  - `CredentialManager` (`src/llm/credential_manager.py`): In-memory volatile credential store for local single-user deployment. Enforces zero disk/database/browser storage persistence, write-only key masking (`sk-...1234`), atomic update semantics (failures preserve valid configurations), and strict rejection of cross-provider key reuse when `KEEP_EXISTING` is submitted.
  - `BaseLLMProvider` & Provider Adapters (`src/llm/providers/`): Normalized adapters for OpenAI (`OpenAIProvider`), Google Gemini (`GeminiProvider`), Anthropic Claude (`AnthropicProvider`), and Generic OpenAI-Compatible (`OpenAICompatibleProvider`). Enforces `follow_redirects=False`, 10 MB payload limits, and standard token usage parsing (`TokenUsage`).
  - `SecuritySSRFValidator` (`src/llm/security.py`): Validates user-supplied base URLs to defend against SSRF. Enforces HTTPS for non-loopback endpoints, blocks RFC 1918 private subnets, IPv4-mapped IPv6, internal domains (`.internal`, `.local`), and cloud metadata (`169.254.169.254`, `metadata.google.internal`), with DNS resolution pre-checks against private IPs to prevent DNS rebinding. Sanitizes credentials from error logs and response messages (`sanitize_error_text`).
  - `PromptBuilder` (`src/llm/prompt_builder.py`): Generates bounded, injection-resistant prompts from authoritative `EvidenceBundle` instances with strict system instructions and evidence item delimiters. Respects developer privacy consent via `include_source_excerpts` toggle (metadata-only mode).
  - `ResponseValidator` (`src/llm/response_validator.py`): Independently verifies citation referential integrity (checking every cited evidence ID against the retrieved bundle without manufacturing fallback citations), tagging claims (`grounded`, `partially_grounded`, `flagged`, `unsupported`) and noting that grounding verifies citation existence rather than semantic truth entailment.
  - `EvidenceRetriever` (`src/evidence/evidence_retriever.py`): Coordinates multi-source graph retrieval across `GraphReader`, `TraceabilityService`, `ImpactAnalyzer`, `TestIntelligenceService`, and `SourceStore`, producing immutable `EvidenceBundle` instances with 13-member semantic taxonomy for downstream LLM explainability. Enforces Cypher query-level retrieval bounds (`LIMIT $limit`), separates evidence certainty from verification status, and implements dependency-aware truncation ensuring retained relationship endpoints and intermediate path entities are strictly preserved in `code_entities`.
  - `EvidenceRanker` (`src/evidence/evidence_ranker.py`): Enforces an auditable, monotonic 11-tier priority ranking (`rank = 1..N`) for diverse evidence types using deterministic 4-element tie-breaking `(tier, sub_tier, primary_tie_breaker, item.id)`. Reflects architectural directness, verification provenance, and graph proximity without claiming semantic relevance or probability of correctness, prioritizing target entity, direct verified requirements, direct verified tests, and deterministic AST relationships before transitive or heuristic elements, with configurable truncation caps.
  - `EvidenceValidator` (`src/evidence/evidence_validator.py`): Performs invariant verification on evidence bundles, verifying target entity existence, snapshot consistency, source slice bounds, cryptographic 64-character SHA-256 integrity, relationship endpoint integrity, intermediate path entity completeness, exclusion of rejected links, and explicit accounting of missing evidence dimensions.
  - `TestIntelligenceService` (`src/testing/test_intelligence_service.py`): Coordinates deterministic static AST test discovery, test-to-code mapping persistence (`(TestEntity)-[:TESTS]->(CodeEntity)`), persistent test source code slice inspection via `SourceStore`, human verification lifecycle (`PROPOSED`, `VERIFIED`, `REJECTED`), mandatory reviewer attribution enforcement, auditable verified test-mapping coverage calculation, unmapped production code discovery, and dual requirement-to-test matrix synthesis.
  - `TestDetector` (`src/testing/test_detector.py`): Pure static AST detector identifying pytest (`test_*` functions/methods, `Test*` classes, decorators, imports) and unittest (`TestCase` inheritance, `test_*` methods) conventions. Enforces 5-way classification (`TestEntityRole`: `TEST_CASE`, `FIXTURE`, `SETUP_TEARDOWN`, `TEST_HELPER`, `ORDINARY_CODE`), strictly excluding `@pytest.fixture` and unittest lifecycle hooks (`setUp`, `tearDown`, etc.) from being counted as runnable tests.
  - `TestMapper` (`src/testing/test_mapper.py`): Resolves direct AST call sites from test functions to target production entities in the knowledge graph, generating deterministic mapping IDs (`map_test:...`), filtering test-to-test helper calls and calls to fixtures, and persisting mappings via Cypher `CREATE` with unique constraint enforcement (`constraint_rel_tests_id`).
  - `TraceabilityService` (`src/requirements/traceability_service.py`): Coordinates requirement-to-code traceability relationships `(:Requirement)-[:IMPLEMENTS]->(CodeEntity)`, forward traceability, reverse traceability (direct and transitive via dependency callers), human verification lifecycle (`PROPOSED`, `VERIFIED`, `REJECTED`), and auditable coverage metrics. Enforces cross-repository/set isolation, deterministic mapping identity, duplicate mapping prevention backed by Neo4j unique constraints, conflict rejection on conflicting re-imports, human verification attribution requirements, and prevents automatic promotion of heuristic links without human sign-off.
  - `RequirementParser` (`src/requirements/parser.py`): Ingests specification requirements across JSON arrays/envelopes, CSV rows, Markdown structured headings and bullet lists, and plain text. Enforces document provenance preservation (format, filename, coordinates), 5 MB file size limits, duplicate ID detection, and computes tamper-evident SHA-256 digests.
  - `ImpactAnalyzer` (`src/impact/impact_analyzer.py`): Computes deterministic change impact analysis by traversing incoming semantic relationships (`CALLS`, `IMPORTS`, `EXTENDS`). Categorizes blast radius into Direct (depth 1), Transitive (depth $\ge 2$), and Heuristic impact with minimum discovered depths, ordered `intermediate_entities`, and stable representative paths (tie-broken by stable entity and relationship IDs). Implements Cypher-side distinct entity grouping, $O(\log N)$ anchor index seeking, and strict snapshot isolation. Annotates impacted entities with associated test coverage status.
  - `TraversalService` (`src/traversal/traversal_service.py`): Coordinates multi-hop dependency analysis, cycle detection, path finding, and class inheritance hierarchies.
* **Responsibilities**:
  1. Traceability: construct deterministic and inferred chains (`Requirement` -> `Class/Method/Function` -> `TestCase` -> `Doc`).
  2. Test Intelligence: identify test functions, map tested production entities, compute verified test-mapping coverage, and discover untested production components without executing code.
  3. Change Impact: given a modified symbol, perform reverse graph traversal to discover directly and transitively affected components with associated test coverage.
  4. Evidence Retrieval: assemble multi-dimensional, prioritized, verifiable `EvidenceBundle` instances connecting code, requirements, impact, tests, callers, and source slices without LLM hallucinations for downstream reasoning (Milestone 3.1).
  5. GraphRAG: assemble retrieved subgraphs into grounded prompts for the LLM.
  6. Enforce citation rules: ensure LLM answers cite specific files and lines extracted from graph nodes.

### Module 4: Frontend & Visualization (`Member 4`)
* **Package**: `public/` (`public/index.html`, `public/styles.css`, `public/api.js`, `public/app.js`)
* **Key Components**:
  - `GraphTraceAPI` (`public/api.js`): Zero-dependency API client communicating with 33 FastAPI endpoints (`/api/v1/...`) including evidence bundle retrieval (`retrieveEvidence`), requirement importation, mapping creation, status updates, test listing, test details, test source slice retrieval, test-to-code mapping, unmapped entities, and coverage metrics.
  - `GraphTraceApp` (`public/app.js`): Interactive application controller managing views, snapshot switching, live status indicators, modal dialogs, HTML5 2D Canvas graph rendering (2D force simulation and pseudo-3D mathematical perspective projection), persistent source code viewer with line highlighting, interactive change impact analysis with dependency path highlighting, Requirement-to-Code Traceability Matrix, and Test Intelligence Explorer.
* **Responsibilities**:
  1. Render interactive nodes and edges with intuitive coloring by artifact type (Class, Function, Method, SourceFile, TestCase).
  2. Provide interactive pan/zoom, filtering by label/relationship type, and node search.
  3. Display clickable provenance inspector: selecting an entity shows source coordinates, callers/callees, dependencies, change impact analysis, linked requirements, and associated test suites.
  4. Provide clean project management (ZIP upload modal with drag-and-drop, repository snapshot switcher, live backend health status bar).
  5. Provide honest UX communication, distinguishing deterministic AST/Neo4j graph intelligence from upcoming Milestone 3 features (GraphRAG).
  6. Provide persistent original source code inspection with line numbers, symbol coordinate highlighting, and contextual lines in the Node Inspector Code tab using safe DOM manipulation.
  7. Render deterministic change impact analysis with direct and indirect affected lists, representative path highlighting on the graph canvas, and quick transitions to source code inspection.
  8. Render the Requirement Traceability view (`traceabilityPage`) with auditable coverage bar, metric pills, catalog table, trace drilldown panel, and modal controls.
  9. Render the Test Intelligence Explorer (`testsPage`) with auditable metrics bar (Discovered Tests, Verified Mappings, Eligible Entities, Verified Test-Mapping Coverage %), framework filters (pytest, unittest), two-column test catalog and persistent test source slice inspector with exercised entities table, unmapped production code gap analysis tab, requirement-to-test matrix, and Node Inspector "Tests" tab with verification controls.
  10. Render the dedicated **Evidence Explorer** (`evidencePage`) and Node Inspector "Evidence" tab with 7-panel factual breakdown across Target Entity, Requirements, Dependencies & Callers, Change Impact Blast Radius, Testing, Source Evidence, and All Prioritized Items with distinct epistemic certainty visualization (Deterministic, Human Verified, Heuristic, Unresolved), prominent truncation alerts and missing evidence banners, and bidirectional graph/source navigation (Milestone 3.2).

### Module 5: Application API & Pipeline Orchestration Layer (`Full Stack Backend`)
* **Package**: `src/api` (`main.py`, `dependencies.py`, `routes/`, `schemas/`), `src/services/pipeline_service.py`, `src/services/source_store.py`, `src/testing/`
* **Key Components**:
  - `FastAPI Application` (`src/api/main.py`): App instance with lifespan context manager, CORS middleware, centralized exception handling, and request logging.
  - `PipelineService` (`src/services/pipeline_service.py`): Top-level coordinator automating ZIP upload -> secure ingestion -> Tree-sitter AST extraction -> symbol resolution -> staged Neo4j UNWIND persistence -> persistent source store commit & verification -> test intelligence discovery and persistence -> Neo4j snapshot status completion transition with compensating rollback on errors.
  - `SourceStore` (`src/services/source_store.py`): Isolated persistent snapshot storage service retaining source files in `data/snapshots/<snapshot_id>/src/` with SHA-256 verification, coordinate-bounded slicing, truncation guards (line limits & byte caps), and startup reconciliation.
  - `Dependencies` (`src/api/dependencies.py`): Dependency injection providers for connection pooling, repository access, source storage, impact analyzer, traceability service, and test intelligence service.
  - `API Routers` (`src/api/routes/`): Modular REST route handlers (`health`, `repositories`, `snapshots`, `entities`, `traversal`, `requirements`, `testing`).
  - `DTO Schemas` (`src/api/schemas/`): Request parameter models and frozen Pydantic response DTOs.
* **Responsibilities**:
  1. Expose all GraphTrace AI capabilities through validated REST endpoints under `/api/v1`.
  2. Orchestrate repository uploads end-to-end without coupling HTTP layer to persistence logic.
  3. Enforce strict parameter validation and prevent security boundary bypasses.
  4. Ensure zero credential leakage across logs and error payloads.

---

## 3. Communication Contracts Between Modules

1. **Parser to Graph Engine**:
   - Parsers yield Pydantic domain models (`ExtractedNode`, `ExtractedEdge`).
   - The Graph Engine consumes these models and generates idempotent `MERGE` Cypher queries.

2. **Graph Engine to Reasoning Engine**:
   - The Reasoning Engine requests subgraphs via domain query interfaces (e.g. `get_upstream_callers(node_id, max_depth)`), never raw string queries.

3. **Backend to Frontend**:
   - APIs return standard GeoJSON/Cytoscape/D3 compatible JSON with explicit node positions, types, and edge provenance metadata.
