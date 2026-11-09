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
* **Package**: `src/parsers` (`src/parsers/python/`, `src/parsers/base.py`, `src/parsers/models.py`)
* **Key Components**:
  - `ParsingOrchestrator`: Routes indexed files from `SnapshotManifest` to language parsers without re-scanning disk.
  - `PythonAstParser`: Tree-sitter implementation extracting Python AST entities.
  - `PythonAstVisitor`: Recursively walks CSTs, maintains scope hierarchies, and extracts coordinates.
  - `PythonAttributeExtractor`: Heuristic extraction for docstrings, decorators, annotations, method types, and call types.
* **Responsibilities**:
  1. Parse source code without executing it using AST / Tree-sitter parsers.
  2. Identify classes, interfaces, methods, functions, imports, calls, and inheritance.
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
* **Package**: `src/requirements`, `src/impact`, `src/traversal`, `src/services/reasoning`
* **Key Components**:
  - `TraceabilityService` (`src/requirements/traceability_service.py`): Coordinates requirement-to-code traceability relationships `(:Requirement)-[:IMPLEMENTS]->(CodeEntity)`, forward traceability, reverse traceability (direct and transitive via dependency callers), human verification lifecycle (`PROPOSED`, `VERIFIED`, `REJECTED`), and auditable coverage metrics. Enforces cross-repository/set isolation, deterministic mapping identity, duplicate mapping prevention backed by Neo4j unique constraints, conflict rejection on conflicting re-imports, human verification attribution requirements, and prevents automatic promotion of heuristic links without human sign-off.
  - `RequirementParser` (`src/requirements/parser.py`): Ingests specification requirements across JSON arrays/envelopes, CSV rows, Markdown structured headings and bullet lists, and plain text. Enforces document provenance preservation (format, filename, coordinates), 5 MB file size limits, duplicate ID detection, and computes tamper-evident SHA-256 digests.
  - `ImpactAnalyzer` (`src/impact/impact_analyzer.py`): Computes deterministic change impact analysis by traversing incoming semantic relationships (`CALLS`, `IMPORTS`, `EXTENDS`). Categorizes blast radius into Direct (depth 1), Transitive (depth $\ge 2$), and Heuristic impact with minimum discovered depths, ordered `intermediate_entities`, and stable representative paths (tie-broken by stable entity and relationship IDs). Implements Cypher-side distinct entity grouping, $O(\log N)$ anchor index seeking, and strict snapshot isolation.
  - `TraversalService` (`src/traversal/traversal_service.py`): Coordinates multi-hop dependency analysis, cycle detection, path finding, and class inheritance hierarchies.
* **Responsibilities**:
  1. Traceability: construct deterministic and inferred chains (`Requirement` -> `Class/Method/Function` -> `TestCase` -> `Doc`).
  2. Change Impact: given a modified symbol, perform reverse graph traversal to discover directly and transitively affected components without guessing numerical risk.
  3. GraphRAG: assemble retrieved subgraphs into grounded prompts for the LLM.
  4. Enforce citation rules: ensure LLM answers cite specific files and lines extracted from graph nodes.

### Module 4: Frontend & Visualization (`Member 4`)
* **Package**: `public/` (`public/index.html`, `public/styles.css`, `public/api.js`, `public/app.js`)
* **Key Components**:
  - `GraphTraceAPI` (`public/api.js`): Zero-dependency API client communicating with FastAPI endpoints (`/api/v1/...`) including requirement importation, mapping creation, status updates, forward/reverse traceability, and coverage metrics.
  - `GraphTraceApp` (`public/app.js`): Interactive application controller managing views, snapshot switching, live status indicators, modal dialogs, HTML5 2D Canvas graph rendering (2D force simulation and pseudo-3D mathematical perspective projection), persistent source code viewer with line highlighting, interactive change impact analysis with dependency path highlighting, and the Requirement-to-Code Traceability Matrix.
* **Responsibilities**:
  1. Render interactive nodes and edges with intuitive coloring by artifact type (Class, Function, Method, SourceFile).
  2. Provide interactive pan/zoom, filtering by label/relationship type, and node search.
  3. Display clickable provenance inspector: selecting an entity shows the source coordinates, incoming callers, outgoing callees, dependencies, change impact analysis, and linked requirements.
  4. Provide clean project management (ZIP upload modal with drag-and-drop, repository snapshot switcher, live backend health status bar).
  5. Provide honest UX communication, distinguishing deterministic AST/Neo4j graph intelligence from upcoming Milestone 3 features (GraphRAG and dynamic test execution).
  6. Provide persistent original source code inspection with line numbers, symbol coordinate highlighting, and contextual lines in the Node Inspector Code tab using safe DOM manipulation.
  7. Render deterministic change impact analysis with direct and indirect affected lists, representative path highlighting on the graph canvas, and quick transitions to source code inspection.
  8. Render the Requirement Traceability view (`traceabilityPage`) with auditable coverage bar, metric pills (Total, Verified, Proposed, Unmapped), requirements catalog table, trace drilldown panel, and modal controls for importing specs and creating implementation links.

### Module 5: Application API & Pipeline Orchestration Layer (`Full Stack Backend`)
* **Package**: `src/api` (`main.py`, `dependencies.py`, `routes/`, `schemas/`), `src/services/pipeline_service.py`, `src/services/source_store.py`
* **Key Components**:
  - `FastAPI Application` (`src/api/main.py`): App instance with lifespan context manager, CORS middleware, centralized exception handling, and request logging.
  - `PipelineService` (`src/services/pipeline_service.py`): Top-level coordinator automating ZIP upload -> secure ingestion -> Tree-sitter AST extraction -> symbol resolution -> staged Neo4j UNWIND persistence -> persistent source store commit & verification -> Neo4j snapshot status completion transition with compensating rollback on errors.
  - `SourceStore` (`src/services/source_store.py`): Isolated persistent snapshot storage service retaining source files in `data/snapshots/<snapshot_id>/src/` with SHA-256 verification, coordinate-bounded slicing, truncation guards (line limits & byte caps), and startup reconciliation.
  - `Dependencies` (`src/api/dependencies.py`): Dependency injection providers for connection pooling, repository access, source storage, impact analyzer, and traceability service.
  - `API Routers` (`src/api/routes/`): Modular REST route handlers (`health`, `repositories`, `snapshots`, `entities`, `traversal`, `requirements`).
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
