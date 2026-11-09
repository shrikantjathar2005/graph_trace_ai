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

### Module 2: Knowledge Graph Engine (`Member 2`)
* **Package**: `src/graph`, `src/integrations/neo4j`
* **Responsibilities**:
  1. Maintain Neo4j database connection pool and execute parameterized Cypher.
  2. Implement graph schema, uniqueness constraints, and spatial/text indexes.
  3. Batch insert nodes and relationships while validating that every edge has provenance attributes.
  4. Entity resolution: resolve imported symbols to their defining source file and class.
  5. Provide fast traversal APIs for 1-hop, k-hop, shortest paths, and cycles.

### Module 3: Intelligence & Reasoning Engine (`Member 3`)
* **Package**: `src/services/reasoning`, `src/services/traceability`, `src/services/impact`
* **Responsibilities**:
  1. Traceability: construct deterministic and inferred chains (`Requirement` -> `Architecture` -> `Class/Method` -> `TestCase` -> `Doc`).
  2. Change Impact: given a modified symbol, perform directional graph traversal to discover upstream callers, downstream dependencies, and impacted tests.
  3. GraphRAG: assemble retrieved subgraphs into grounded prompts for the LLM.
  4. Enforce citation rules: ensure LLM answers cite specific files and lines extracted from graph nodes.

### Module 4: Frontend & Visualization (`Member 4`)
* **Package**: `public/` (and subsequent React/Next.js frontend)
* **Responsibilities**:
  1. Render interactive nodes and edges with intuitive coloring by artifact type.
  2. Provide interactive pan/zoom, filtering by label, and node search.
  3. Display clickable provenance inspector: selecting an edge shows the source file, line span, and confidence.
  4. Provide clean project management (ZIP upload, status bar, error reports).

---

## 3. Communication Contracts Between Modules

1. **Parser to Graph Engine**:
   - Parsers yield Pydantic domain models (`ExtractedNode`, `ExtractedEdge`).
   - The Graph Engine consumes these models and generates idempotent `MERGE` Cypher queries.

2. **Graph Engine to Reasoning Engine**:
   - The Reasoning Engine requests subgraphs via domain query interfaces (e.g. `get_upstream_callers(node_id, max_depth)`), never raw string queries.

3. **Backend to Frontend**:
   - APIs return standard GeoJSON/Cytoscape/D3 compatible JSON with explicit node positions, types, and edge provenance metadata.
