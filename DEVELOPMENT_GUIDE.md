# GraphTrace AI — Development & Engineering Guide

This guide describes local development, testing, coding standards, and debugging procedures for GraphTrace AI.

---

## 1. Prerequisites & Environment Setup

* **Python**: Python 3.14.2 (Tested & verified in test suites on macOS Apple Silicon). Intended target support: Python 3.11–3.14. (Note: Alternative runtimes such as PyPy are untested and not officially supported).
* **Neo4j**: Neo4j 5.x Community Edition (Local or Docker container, free open-source)
* **Ollama**: Local AI runner for open-weight models (`llama3.2`, `qwen2.5-coder`)
* **Node.js**: (Optional for frontend tooling if using Next.js, or serve `public/` directly)

### Zero-Cost Budget Policy
Development budget is strictly **₹0**. All tooling must be open source or free tier. Under no circumstances should paid cloud APIs or subscription services be introduced.

### Local Virtual Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Local Neo4j Community Edition (Homebrew or Docker)

**Via Homebrew (macOS native, ₹0 cost):**
```bash
brew install neo4j
neo4j start
# Set password on first run:
neo4j-admin dbms set-initial-password <your_password>
# Verify connection
cypher-shell -a bolt://localhost:7687 -u neo4j -p <your_password> "RETURN 1 AS online;"
```

**Via Docker (alternative containerized):**
```bash
docker run -d \
  --name graphtrace-neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/<your_password> \
  neo4j:5-community
```

### Environment Configuration
The application reads standard environment variables (or a local `.env` file copied from `.env.example`):
* `NEO4J_URI`: Bolt address (default: `bolt://localhost:7687`)
* `NEO4J_USER`: Database username (default: `neo4j`)
* `NEO4J_PASSWORD`: Database password (required from environment or `.env`; never hardcoded)
* `NEO4J_DATABASE`: Target database (default: `neo4j`)

```bash
cp .env.example .env
# Edit .env and set NEO4J_PASSWORD=<your_password>
```

### Local AI via Ollama (Free & Open Source)
```bash
# Install Ollama (https://ollama.com) and pull an open model
ollama pull qwen2.5-coder:7b
# or lightweight for resource-constrained laptops:
ollama pull llama3.2:3b
```

---

## 2. Directory Structure

```
GRAPH_TRACE_AI/
|-- API_DOCUMENTATION.md           # API endpoint specifications
|-- ARCHITECTURE.md                # System architecture & layers
|-- DATABASE_SCHEMA.md             # Neo4j labels, edges, and provenance
|-- DEVELOPMENT_GUIDE.md           # This development manual
|-- MODULE_GUIDE.md                # Component interactions & team roles
|-- README.md                      # Overview & quickstart
|-- decisions/                     # Architecture Decision Records (ADRs)
|   `-- 0001-engineering-standards-and-architecture.md
|-- docs/                          # Project documentation & background
|-- Documentation/                 # Academic PDFs (Synopsis, Member roles, Papers)
|-- data/                          # Persistent local storage (gitignored)
|   `-- snapshots/                 # Snapshot-isolated source code & manifests
|-- public/                        # Frontend UI (HTML, CSS, JS)
|-- src/                           # Backend application source code
|   |-- api/                       # HTTP routes & schemas (FastAPI)
|   |-- domain/                    # Core domain entities & business rules
|   |-- services/                  # Application orchestrators & use cases
|   |   |-- source_store.py        # Persistent source storage & bounded slice retrieval
|   |   |-- pipeline_service.py    # End-to-end repository ingestion & persistence pipeline
|   |   `-- zip_extractor.py       # Secure ZIP extraction & bomb defense
|   |-- parsers/                   # Artifact extractors (Code AST, SRS, Tests, Docs)
|   |   |-- base.py                # LanguageParser interface & ParsingOrchestrator
|   |   |-- models.py              # Extracted AST entity models (Class, Function, Method, Import, CallSite)
|   |   `-- python/                # Python Tree-sitter extractor & visitor
|   |-- graph/                     # Knowledge graph builder & queries
|   |-- integrations/              # Neo4j driver, LLM client adapters
|   `-- infrastructure/           # Config, logging, file management
`-- tests/                         # Test suites
    |-- unit/                      # Individual module & parser tests
    |-- integration/               # Pipeline & graph persistence tests
    `-- fixtures/                  # Controlled sample repository fixtures
```

---

## 3. Mandatory Coding Standards

### Docstrings (Rule 2)
Every important class and public function must have a docstring documenting:
1. **What**: The purpose and behavior of the component.
2. **Why**: The architectural reason it exists.
3. **Inputs**: Expected parameters with types.
4. **Returns**: Return value and structure with types.
5. **Side Effects**: DB writes, file mutations, network calls.
6. **Exceptions**: Possible errors or exceptions raised.

#### Example Docstring Format:
```python
def extract_symbols(self, file_path: Path, source_code: str) -> ExtractedFileArtifact:
    """
    Parses a Python source file using Tree-sitter to extract classes, functions, and imports.

    Why:
        Provides the deterministic structural code entities needed by the Knowledge Graph Engine
        to populate :Class and :Function nodes with exact source coordinate provenance.

    Args:
        file_path (Path): Relative path of the file within the repository snapshot.
        source_code (str): Raw string content of the source file.

    Returns:
        ExtractedFileArtifact: Structured container with lists of extracted symbols and imports.

    Side Effects:
        None (pure parsing function).

    Raises:
        ParserSyntaxError: If the source code cannot be tokenized or contains fatal syntax errors.
    """
```

### Inline Comments
Comments must explain **WHY** a decision was made (e.g. handling recursion limits, resolving ambiguous imports), not just repeat what the code obviously does.

### Type Hints
All function signatures and class attributes must use strict Python type hints (`from typing import Optional, List, Dict`).

---

## 4. Running the Application & Tests

### Starting the Local FastAPI Backend Server
```bash
# Ensure virtual environment is active and local Neo4j is running
source .venv/bin/activate
neo4j start

# Run FastAPI development server with auto-reload (bound strictly to local interface)
uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```
Once started, the following interfaces are available locally:
* **Interactive API Documentation (Swagger UI)**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
* **Alternative API Documentation (ReDoc)**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
* **Health Check**: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)

### Running Tests & Quality Verification

```bash
# Run complete test suite (unit + integration)
pytest -v

# Run API unit tests specifically
pytest tests/unit/test_api_routes.py -v

# Run live Neo4j integration tests (requires running local Neo4j)
pytest tests/integration/test_api_live_integration.py -v

# Run tests with coverage report
pytest --cov=src --cov-report=term-missing
```

---

## 5. Academic Explainability Reporting (Rule 9)

Whenever completing a significant milestone or feature, submit a report answering:
1. What was implemented?
2. Why was it necessary?
3. Which files were created or modified?
4. What is each file responsible for?
5. How does the functionality work internally?
6. How do the modules interact?
7. What technical decisions were made and why?
8. What alternatives were considered?
9. How was the implementation tested?
10. What are the current limitations?
*Include a simple execution flow that a student can explain to a project guide.*

---

## 6. Zero-Cost Policy & Dependency Licensing Audit

To uphold the mandatory **₹0 development budget constraint**:

1. **Approved Stack**:
   - Backend: Python, FastAPI, Pydantic, Uvicorn.
   - Code Parsing: Tree-sitter and open-source grammars.
   - Graph DB: Neo4j Community Edition (Local/Docker).
   - AI Reasoning: Ollama running local open models (e.g. `llama3.2`, `qwen2.5-coder`).
   - Testing: Pytest, unittest, curl.
2. **Dependency Audit Checklist**:
   - Verify license is permissible open source (MIT, Apache 2.0, BSD). Note: check each Tree-sitter grammar independently.
   - Confirm library contains no paid gateway, token metering, or cloud lock-in.
   - Prefer stable, well-maintained libraries with minimal transitive dependencies.
3. **Billing Safety**:
   - Never introduce paid cloud APIs or auto-billing services.
   - Repository data stays local: no source code or AST tokens are transmitted to paid external AI endpoints.

---

## 7. Ingestion Security & Reliability Standards

The Ingestion Engine implements mandatory defense-in-depth controls:
* **Separated Archive Safety vs Accepted File Limits**:
  - `max_archive_entries` ($100,000$ default, `gt=0`): Safeguards against archive decompression bombs with massive raw entry counts, including directory markers and noise files. Must be $\ge \text{max\_accepted\_files}$.
  - `max_accepted_files` ($5,000$ default, `gt=0`): Governs eligible source and project files retained for extraction, AST parsing, and knowledge graph persistence. Authoritative over legacy alias when both are supplied.
  - `max_file_count` ($5,000$ default, `gt=0`): Synchronized legacy alias for `max_accepted_files`.
* **Central Directory Preflight Inspection**:
  - Validates End-of-Central-Directory (EOCD and ZIP64 EOCD) headers and scans 46-byte directory record headers with fast seeks *before* calling `zipfile.ZipFile`.
  - Aborts immediately if declared or actual entry counts exceed `max_archive_entries`, preventing heap allocation of millions of `ZipInfo` objects.
* **Streaming Extraction & Noise Directory Pruning**:
  - Excluded directories (`.git`, `node_modules`, `.venv`, `venv`, `target`, `build`, `dist`, `caches`, `generated`, `bin`, `obj`, etc.) and OS desktop junk files (`.DS_Store`, `Thumbs.db`) are identified and skipped *during streaming archive iteration*.
  - Meaningful repository artifacts (dependency lockfiles `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `poetry.lock` and project configuration files `.gitignore`, `.gitattributes`, `.editorconfig`, `.pylintrc`) are **preserved by default**.
  - Ignored entries do **not** consume the accepted-file budget and are **never decompressed or written to disk**, bounding memory and disk usage.
* **Path Traversal & Zip Slip**: Rejects absolute paths (`/`), Windows drive letters (`C:`), UNC network shares (`\\`), and directory traversal sequences (`..`).
* **Decompression Bombs**: Enforces strict compression ratio limits ($< 100:1$), individual file size caps ($10\text{ MB}$), and cumulative extracted size caps ($250\text{ MB}$) actively checked during chunked stream decompression.
* **Collision Defense**: Rejects duplicate archive entries and normalized destination path collisions before disk writes occur.
* **Symbolic Link Defense**: Rejects symbolic links in ZIP entries (`stat.S_ISLNK`) and prunes directory/file symlinks that resolve outside the repository root.
* **Structured Upload Error Diagnostics**: When archive extraction limits are exceeded, `ZipExtractionError` yields structured metadata: `raw_entry_count`, `accepted_file_count`, `max_archive_entries`, `max_accepted_files`, `ignored_by_reason`, and actionable remediation recommendations without leaking server filesystem paths.
* **Deterministic Reproducibility**: Computes canonical `content_hash` over sorted entries, strictly excluding variable metadata (timestamps, snapshot IDs, host absolute paths).
* **Domain Immutability**: All collections in `SnapshotManifest` and `IngestionConfig` use frozen tuples (`Tuple[T, ...]`) preventing in-place mutations.

### Authoritative Ingestion Limits Specification

| Scope | Parameter | Authoritative Value | Primary Source | Enforcement Location |
|---|---|---|---|---|
| **Compressed Upload Bytes** | `max_archive_size_bytes` | **100 MB** ($104,857,600$ bytes) | `IngestionConfig` | Bounded streaming copy in `upload_repository_archive` and pre-extraction stat |
| **Cumulative Extracted Size** | `max_extracted_size_bytes` | **250 MB** ($262,144,000$ bytes) | `IngestionConfig` | Active byte accounting in `SecureZipExtractor` stream chunks |
| **Individual Extracted File** | `max_single_file_size_bytes` | **10 MB** ($10,485,760$ bytes) | `IngestionConfig` | Checked per uncompressed member stream in `SecureZipExtractor` |
| **Raw Archive Entries** | `max_archive_entries` | **100,000** entries | `IngestionConfig` | Fast Central Directory preflight seek check before `ZipFile` initialization |
| **Accepted Code Files** | `max_accepted_files` | **5,000** files | `IngestionConfig` | Bounded counter for eligible files after noise directory pruning |
| **Legacy File Count Alias** | `max_file_count` | **5,000** files | `IngestionConfig` | Bidirectional alias synchronized with `max_accepted_files` |
| **Compression Ratio Guard** | `max_compression_ratio` | **100.0:1** | `IngestionConfig` | Ratio of decompressed to compressed bytes during streaming |
| **Stream Chunk Size** | `stream_chunk_size` | **64 KB** ($65,536$ bytes) | `IngestionConfig` | I/O buffer size across file copies and chunked decompression |
| **Graph Traversal / Impact Depth** | `max_depth` | **1 to 10 hops** (default 3) | Cypher filters | Clamped via `clamp_depth(max_depth)` in query generators |

### Python Compatibility & CPython zipfile Internal APIs

- **Verified Environment**: CPython **3.14.2** on macOS Apple Silicon (Darwin arm64). All 389 automated unit and live integration tests run against this environment.
- **Intended Target Range**: Python 3.11, 3.12, 3.13, 3.14.
- **Private API Reliance**: GraphTrace AI's preflight scanner references CPython internal `zipfile` structures (`_EndRecData`, `_handle_prepended_data`, and `_ECD_*` / `_CD_*` offsets) to scan ZIP directory headers with raw seeks without inflating entries into memory.
- **Fallback Guarantee**: In environments where `_handle_prepended_data` is unavailable, `concat = endrec[zipfile._ECD_LOCATION] - cd_size - raw_cd_offset` is executed.
- **Cross-Version / Alternative Runtimes**: PyPy and non-CPython runtimes have **not** been tested and must not be claimed as supported without dedicated test coverage.

---

## 8. Graph Traversal & Dependency Intelligence Usage

The Traversal Engine (`src/traversal`) provides high-level APIs for dependency analysis over completed repository snapshots:

```python
from src.integrations.neo4j.config import get_neo4j_config
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository
from src.traversal import TraversalService, TraversalFilter, TraversalDirection

config = get_neo4j_config()
factory = Neo4jDriverFactory(config)
repo = Neo4jRepository(factory)
traversal = TraversalService(repo)

# 1. Multi-hop Outgoing Dependencies (bounded depth, deterministic only)
filter_opts = TraversalFilter(
    snapshot_id="snap_123456",
    relationship_types=("CALLS", "IMPORTS"),
    direction=TraversalDirection.OUTGOING,
    max_depth=3,
    limit=100,
    include_heuristic=False,  # Strict deterministic provenance
)
result = traversal.traverse("func:snap_123456:app.py:main", filter_opts)
print(f"Discovered {result.total_entities} dependencies across {result.total_edges} edges.")

# 2. Path Finding Between Two Entities
paths = traversal.find_paths("func:snap_123456:app.py:main", "func:snap_123456:db.py:query", filter_opts)
if paths.shortest_path_length is not None:
    print(f"Shortest path: {paths.shortest_path_length} hops.")

# 3. Closed Dependency Cycle Detection
cycles = traversal.detect_cycles("snap_123456", relationship_type="CALLS", max_depth=5)
print(f"Detected {cycles.total_cycles} cyclic call loops.")

# 4. Class Inheritance Hierarchy
hierarchy = traversal.get_class_hierarchy("class:snap_123456:models.py:UserModel", "snap_123456", max_depth=5)
print(f"Ancestors: {[a.class_name for a in hierarchy.ancestors]}")
print(f"Descendants: {[d.class_name for d in hierarchy.descendants]}")
```

---

## 9. Full-Stack Local Application & Web UI (Milestone 2.2)

To run the full stack locally with interactive web UI and live Neo4j:

```bash
# 1. Start local Neo4j Community instance
neo4j start

# 2. Start FastAPI application (serves both /api/v1/ and frontend at http://127.0.0.1:8000/)
uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000/` in any modern web browser:
1. **Status Pill**: Shows `CONNECTED (V0.2.0)` if Neo4j is responsive, or `LOCAL DEMO MODE` if Neo4j is offline.
2. **Upload Repository**: Click "Upload ZIP", select a Python repo archive (`.zip`), and watch the Ingestion -> AST Parsing -> Resolution -> Neo4j Persistence pipeline execute.
3. **Explore Knowledge Graph**: Pan/zoom, switch between 2D Force Layout and pseudo-3D perspective space, and click any node to inspect source coordinates, incoming callers, and outgoing dependencies.
4. **Detect Cycles**: Click "Detect Cycles" to run Cypher bounded cycle detection (1-5 hops) with canonical rotation deduplication over `CALLS` or `IMPORTS`.
5. **Trace Paths**: Click "Trace Path Between Entities" to compute the shortest evidentiary path between two symbols.

---

## 10. Persistent Source Storage & Code Inspection (Milestone 2.3)

GraphTrace AI stores uploaded repository source files in permanent local storage (`data/snapshots/<snapshot_id>/src/`) with cryptographically verified manifests (`manifest.json`).

### Snapshot Lifecycle & Compensating Rollback
Dual-state consistency between the local filesystem and Neo4j is guaranteed via staged persistence:
1. **Extraction & Manifesting**: The repository archive is safely uncompressed into an isolated temporary directory. Files are hashed (SHA-256) and cataloged.
2. **Staging**: Unpacked source files are staged into `data/snapshots/.staging_<snapshot_id>`.
3. **Graph Persistence**: Neo4j nodes and edges are persisted using parameterized batch `UNWIND` queries while the snapshot node remains in `staging` state (`status = 'staging'`).
4. **Promotion & Verification**: `SourceStore` promotes the staging directory to `data/snapshots/<snapshot_id>` and explicitly verifies directory and manifest presence.
5. **Completion Transition**: Only after source artifacts are verified on disk does `GraphWriter` update the Neo4j snapshot status to `completed`, exposing it to graph readers and REST clients.
6. **Compensating Rollback**: If an error occurs at any stage, `SourceStore.discard_snapshot()` purges the staging/permanent files and `GraphWriter.fail_snapshot()` transitions the Neo4j snapshot to `failed`.

### Startup Reconciliation
If the backend process is terminated abruptly (e.g., `SIGKILL` or power failure) mid-pipeline:
- Abandoned staging directories (`.staging_*`) are automatically detected and purged on server startup (`SourceStore.reconcile_on_startup`).
- Orphaned permanent storage directories corresponding to non-completed Neo4j snapshots are cleaned.
- Any Neo4j snapshot marked `completed` that lacks its underlying persistent source files is reconciled and flagged as `failed`.

### Safe Bounded Slicing & UI Viewer
- **Slicing**: Retrieves target symbol spans with configurable context lines ($0 \le \text{context} \le 50$) and maximum line count ($1 \le \text{max\_lines} \le 1000$, default 500).
- **Byte Capping**: Payloads exceeding 256 KB are automatically truncated at line boundaries with explicit `is_truncated` and `truncation_reason` metadata.
- **Frontend Security**: Rendered entirely through DOM `textContent` (zero `innerHTML`), eliminating cross-site scripting (XSS) risks.

---

## 11. Deterministic Change Impact Analysis (Milestone 2.4)

GraphTrace AI provides a deterministic change impact analysis engine (`src/impact`) to help developers reason about potential blast radius before modifying code symbols.

### Traversal Direction & Semantic Principles
Impact analysis traverses **incoming** dependency relationships from dependent entities toward the target changed component:
* **CALLS** (`(caller)-[:CALLS]->(callee)`): If `callee` is modified, callers relying on its arguments, return types, or behavior may be affected.
* **EXTENDS** (`(subclass)-[:EXTENDS]->(base_class)`): If `base_class` is modified, subclasses inheriting its attributes and methods may be affected.
* **IMPORTS** (`(importer)-[:IMPORTS]->(imported_symbol)`): If `imported_symbol` is modified, modules importing it may be affected.

Structural relationships (`CONTAINS`, `DEFINES`, `CONTAINS_METHOD`) are intentionally excluded from impact traversal.

### Impact Categorization & Depth
* **Directly Affected ($\text{depth} = 1$)**: Entities with an immediate incoming relationship to the changed component.
* **Indirectly Affected ($\text{depth} \ge 2$)**: Entities depending transitively through intermediate components.
* **Heuristic Potential**: Entities whose representative dependency path traverses at least one inferred or ambiguous edge.
* **Minimum Depth Guarantee**: When multiple paths connect an entity to the target, the shortest path is assigned as its minimum impact depth.
* **Cypher Deduplication & Provenance**: The Cypher query performs grouping on `impacted` and collects `head(collect(path))` with deterministic tie-breaking (`ORDER BY depth ASC, node_ids ASC, rel_ids ASC`), applying `LIMIT $max_entities` to distinct entities rather than raw path records. Intermediate entity IDs are extracted and retained in `intermediate_entities`. Target entity lookup is anchored via unique index seek (`:Function`, `:Class`, etc., $O(\log N)$ tree lookup vs $O(N)$ full table scan). Total exploration memory depends on candidate paths expanded ($O(b^D)$) before grouping, while final payload size is strictly bounded to $O(K)$.

### Academic Distinction: Potential Impact vs. Guaranteed Breakage
Change impact analysis identifies components *potentially* affected by modifications. It does not claim guaranteed runtime breakage because:
1. An internal implementation fix may preserve external signature contracts.
2. A caller may invoke an unaffected branch of a polymorphic method.
3. Downstream error handling may catch contract variations.

Accordingly, the engine presents findings as *"Potentially affected components"* rather than speculative risk scores.

### Python SDK Usage Example

```python
from src.integrations.neo4j.config import get_neo4j_config
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository
from src.impact import ImpactAnalyzer, ImpactFilter

config = get_neo4j_config()
factory = Neo4jDriverFactory(config)
repo = Neo4jRepository(factory)
analyzer = ImpactAnalyzer(repo)

filter_opts = ImpactFilter(
    snapshot_id="snap_123456",
    max_depth=3,
    max_entities=100,
    relationship_types=("CALLS", "IMPORTS", "EXTENDS"),
    include_heuristic=False,
)

result = analyzer.analyze_impact("func:snap_123456:auth.py:verify_token", filter_opts)
print(f"Target: {result.target_name} ({result.target_type})")
print(f"Total Impacted: {result.total_impacted} (Direct: {result.direct_impact_count}, Transitive: {result.transitive_impact_count})")
for ent in result.all_entities:
    print(f" - [{ent.category.value.upper()}] {ent.name} (depth {ent.depth}) via {ent.traversed_relationship_types}")
```

---

## 12. Requirement-to-Code Traceability (Milestone 2.5)

GraphTrace AI provides an auditable, deterministic Requirement-to-Code Traceability Engine (`src/requirements`) that links specification requirements to code implementation entities in Neo4j.

### Semantic Model & Edge Direction
Implementation links follow the directed semantic pattern:
`(:Requirement)-[:IMPLEMENTS {id, status, mapping_method, evidence, verification_notes, created_at, updated_at, verified_at, verified_by, confidence}]->(CodeEntity)`

* Meaning: The software requirement is implemented by this code entity (class, method, function, or module).
* Globally unique Requirement ID: `req:<repository_id>:<requirement_set_id>:<requirement_id>`. Scoping requirements by both repository and requirement set prevents cross-project ID collisions and allows safe versioning of requirements across specifications.
* Deterministic Mapping ID: `map:<clean_req_node_id>:<clean_entity_id>:<snapshot_id>` ensuring strict business-level uniqueness per requirement, entity, and snapshot backed by Neo4j's `constraint_rel_implements_id` constraint.
* Cross-Repository Isolation: Mapping requests are validated to ensure the target entity's snapshot belongs to the requirement's repository. Cross-repository linkages are rejected.

### Multi-Format Specification Ingestion & Provenance Preservation
The parser (`RequirementParser`) extracts structured requirements from:
1. **JSON**: Array of objects or dictionary envelope with `requirements` key.
2. **CSV**: Headers with `id`/`requirement_id`, `title`, `description`, `type`, `priority`.
3. **Markdown**: Document sections with headings (e.g., `### REQ-001: User Authentication [security] [high]`) or bold bullet points. Line numbers and heading strings are preserved.
4. **Plain Text**: Numbered or prefixed requirement paragraphs with paragraph and line number coordinates.

Every requirement calculates a deterministic SHA-256 `content_hash` over its ID, title, and statement, preventing silent tampering. Duplicate keys within the same document raise an explicit `RequirementParseError`. Uploads are guarded by a 5 MB file size limit (`MAX_REQUIREMENT_FILE_SIZE`).

### Re-import & Conflict Rejection Invariants
* **Idempotent Re-import**: Importing identical requirement content (same SHA-256 hash) into the same requirement set succeeds idempotently without altering historical creation timestamps or existing snapshot mappings.
* **Conflict Rejection**: Attempting to import an existing requirement ID with modified content into the same requirement set is rejected with `RequirementConflictError` (HTTP 409). Specification revisions must be imported under a distinct `requirement_set_id` to preserve historical evidence and snapshot mappings.

### Verification Lifecycle
Every implementation mapping transitions through a strict human-in-the-loop lifecycle:
* `PROPOSED`: Suggested candidate link (default for newly discovered or heuristic links).
* `VERIFIED`: Formally confirmed by a human reviewer with submitted reviewer attribution (`verified_by`).
* `REJECTED`: Invalidated or non-matching link.

> [!IMPORTANT]
> **Heuristic Promotion Guard**: Heuristic mappings (`mapping_method = 'heuristic'`) are strictly prohibited from entering `VERIFIED` status automatically. Human verification is mandatory before an implementation link is considered verified.
>
> **Verifier Attribution**: The local system does not operate an authentication backend; `verified_by` stores submitted reviewer attribution rather than authenticated identities. Supplying a non-empty `verified_by` is mandatory when promoting a mapping to `VERIFIED`.

### Auditable Coverage Metrics
Traceability coverage measures the proportion of distinct requirements in the active set that have verified code implementations:
$$\text{Verified Coverage \%} = \left(\frac{\text{verified\_mapped\_requirements}}{\text{total\_requirements}}\right) \times 100.0$$

* `total_requirements`: Total distinct requirements in the repository's active requirement set.
* `verified_mapped_requirements`: Distinct requirements with at least 1 `VERIFIED` implementation mapping in the target snapshot. Duplicate mappings to multiple functions do not inflate the numerator.
* `proposed_mapped_requirements`: Requirements with only `PROPOSED` mappings (not counted in verified percentage).
* `unmapped_requirements`: Requirements with 0 implementation mappings.
* Transitive associations discovered via caller dependencies do NOT inflate verified implementation coverage.

### Python SDK Usage Example

```python
from src.integrations.neo4j.config import get_neo4j_config
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository
from src.requirements import TraceabilityService, MappingStatus, MappingMethod

config = get_neo4j_config()
factory = Neo4jDriverFactory(config)
repo = Neo4jRepository(factory)
service = TraceabilityService(repo)

# 1. Import requirements from Markdown specification
set_id, artifacts = service.import_requirements(
    repository_id="repo1",
    content="### REQ-001: Session Token Validation\nToken must be validated on every request.",
    filename="spec.md",
    format_hint="markdown",
)

# 2. Establish implementation mapping
mapping = service.create_mapping(
    requirement_id="REQ-001",
    entity_id="func:snap1:auth.py:verify_token",
    snapshot_id="snap1",
    status=MappingStatus.PROPOSED,
    mapping_method=MappingMethod.MANUAL,
    evidence="Implements token check per Section 3",
)

# 3. Human verification approval with attribution
verified = service.update_mapping(
    mapping_id=mapping.id,
    status=MappingStatus.VERIFIED,
    verified_by="lead_architect",
    evidence="Audited and approved against security spec",
)

# 4. Calculate coverage
cov = service.get_coverage("snap1")
print(f"Verified Coverage: {cov.verified_coverage_percentage}% ({cov.verified_mapped_requirements}/{cov.total_requirements})")
```

---

## 13. Test Intelligence & Test-to-Code Traceability (Milestone 2.6)

GraphTrace AI provides a deterministic, zero-execution Test Intelligence engine (`src/testing`) connecting test functions and methods to the production code entities they exercise in the knowledge graph.

### Pure Static AST Detection (`TestDetector`)
* **Zero Dynamic Execution**: Never imports, runs, or executes test suites, fixtures, or scripts. Analysis is strictly static CST/AST inspection.
* **5-Way Classification (`TestEntityRole`)**:
  - `TEST_CASE`: Runnable test functions/methods (`test_*` functions, `Test*` methods, parameterized tests).
  - `FIXTURE`: `@pytest.fixture` functions, classified and strictly excluded from runnable test artifacts.
  - `SETUP_TEARDOWN`: Unittest lifecycle fixtures (`setUp`, `tearDown`, `setUpClass`, `tearDownClass`), classified and strictly excluded from runnable test artifacts.
  - `TEST_HELPER`: Non-test helper functions (`helper_*`, `mock_*`, `build_*`) inside test files, excluded from runnable tests.
  - `ORDINARY_CODE`: Functions and methods inside non-test production files, regardless of test library imports.
* **Multi-Label Node Schema Resilience**:
  - Adds `:TestCase` label to existing `:Function` / `:Method` AST nodes.
  - Cypher reader queries preserve primary AST type via `coalesce(head([lbl IN labels(n) WHERE lbl IN ['Class', 'Function', 'Method', 'SourceFile', 'Module']]), labels(n)[0]) AS type` and `$entity_type IN labels(n)`.

### Semantic Mapping Model (`TestMapper`)
* Edge pattern: `(TestEntity)-[:TESTS {id, snapshot_id, status, mapping_method, confidence, evidence, created_at, updated_at, verified_by, verified_at}]->(CodeEntity)`
* Directly maps AST call expressions originating within test functions to resolved production entities.
* Excludes calls to fixtures, lifecycle hooks, and test-to-test helper calls.
* Deterministic mapping ID: `map_test:<clean_test_id>:<clean_target_id>:<snapshot_id>`.
* Concurrency Safety via Cypher `CREATE`: Backed by Neo4j's `constraint_rel_tests_id` (`r.id IS UNIQUE`). Duplicate mapping creations fail fast with `DuplicateTestMappingError` (HTTP 409).
* Unresolved call handling: Calls to standard library or external unindexed symbols (`target_id is None`) are safely filtered.

### Verification Lifecycle & Policy Enforcement
* `PROPOSED`: Statically discovered test mapping pending human audit.
* `VERIFIED`: Confirmed test mapping with submitted human reviewer attribution (`verified_by`).
* `REJECTED`: Declared non-matching test mapping; excluded from verified coverage.
* Policy Enforcements:
  - Mandatory Reviewer Attribution: Creating or updating a mapping to `VERIFIED` requires non-empty `verified_by`, raising `VerificationAttributionError` (HTTP 400).
  - Heuristic Promotion Guard: Attempting to create a heuristic mapping directly with `VERIFIED` status raises `HeuristicPromotionError` (HTTP 400).
  - Cross-Repository Boundary: Reject mappings between entities belonging to different repositories with `CrossRepositoryMappingError` (HTTP 400).

### Direct vs. Transitive Test Association
* Direct tests: Direct AST call targets (`(TestEntity)-[:TESTS]->(CodeEntity)`).
* Transitive tests: Associated upstream callers (`(TestEntity)-[:TESTS]->(Caller)-[:CALLS*1..K]->(CodeEntity)`).
* Terminology standard: Labeled as "Transitively Associated Tests (Upstream Callers)". The system explicitly reminds developers that static reachability does not guarantee runtime execution or dynamic coverage.

### Auditable Coverage Metrics
$$\text{Verified Test-Mapping Coverage \%} = \left(\frac{\text{code\_entities\_with\_verified\_tests}}{\text{total\_eligible\_code\_entities}}\right) \times 100.0$$

* `total_eligible_code_entities`: Total distinct production functions, methods, and classes in the completed snapshot (strictly excludes test files, fixtures, test helpers, modules, and non-completed snapshots).
* `code_entities_with_verified_tests`: Distinct eligible production entities with at least one `VERIFIED` direct incoming `TESTS` relationship. (Proposed mappings, rejected mappings, and transitive reachability are excluded).
* `unmapped_eligible_code_entities`: Count of eligible production entities with 0 verified test mappings ($\text{total\_eligible} - \text{verified\_entities}$).
* **Academic Terminology Policy**: Metrics are strictly reported as "Verified test-mapping coverage". GraphTrace AI never claims dynamic runtime execution, line, or branch coverage.

### Python SDK Usage Example

```python
from src.integrations.neo4j.config import get_neo4j_config
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository
from src.services.source_store import SourceStore
from src.testing import TestIntelligenceService, TestMappingStatus

config = get_neo4j_config()
factory = Neo4jDriverFactory(config)
repo = Neo4jRepository(factory)
source_store = SourceStore()
service = TestIntelligenceService(repo, source_store)

# 1. Discover and persist tests for a snapshot
persisted_tests, persisted_mappings = service.discover_and_persist_tests(
    snapshot_id="snap1",
    parsed_files=extraction_result.parsed_files,
    resolved_relationships=resolved_graph.relationships,
)

# 2. Retrieve verified test-mapping coverage
cov = service.get_coverage_metrics("snap1")
print(f"Verified Test Coverage: {cov.verified_coverage_percentage}% ({cov.verified_tested_code_entities}/{cov.total_eligible_code_entities})")

# 3. Inspect persistent source code for a test
slice_res = service.get_test_source("func:snap1:tests/test_auth.py:test_login:test_login", "snap1")
print(slice_res.source_code)

# 4. Review and approve test mapping
updated = service.update_mapping_status(
    mapping_id=persisted_mappings[0].id,
    status=TestMappingStatus.VERIFIED,
    verified_by="qa_architect",
    evidence="Direct assertion verified against auth function",
)
```

---

## 14. Deterministic Evidence Retrieval Engine (Milestone 3.1)

### 14.1 Purpose & Design Philosophy
Milestone 3.1 introduces the deterministic evidence-retrieval layer in `src/evidence/`. It aggregates facts across disparate graph dimensions—code entities, AST dependencies, callers, change impact blast radius, requirements, test cases, and persistent source excerpts—into an immutable, self-contained `EvidenceBundle`.

> [!IMPORTANT]
> **Zero LLM Rule for Milestone 3.1**: The evidence retrieval layer is strictly deterministic. No LLM calls, embeddings, or heuristic hallucinations are permitted. The resulting `EvidenceBundle` serves as the authoritative factual context for future local open-weight LLMs (Milestone 3.2+).

### 14.2 Evidence Retrieval Service Python Usage
```python
from src.evidence.evidence_retriever import EvidenceRetriever
from src.evidence.models import EvidenceRetrievalRequest

retriever = EvidenceRetriever(
    repository=neo4j_repo,
    graph_reader=graph_reader,
    source_store=source_store,
    impact_analyzer=impact_analyzer,
    traceability_service=traceability_service,
    test_intelligence_service=test_intelligence_service,
)

req = EvidenceRetrievalRequest(
    target_entity_id="func:snap_123:auth.py:login",
    snapshot_id="snap_123",
    include_heuristic=False,          # Strictly deterministic provenance
    include_source_excerpts=True,    # Retrieve verified source code slice
    max_depth=3,                     # Bounded graph traversal (1-5)
    max_impacted_entities=50,        # Bounded blast radius
    max_evidence_items=100,          # Hard truncation protection
)

bundle = retriever.retrieve_evidence(req)
print(f"Target: {bundle.target_entity.name} in {bundle.target_entity.file_path}")
print(f"Requirements: {len(bundle.requirements)} mapped")
print(f"Tests: {len(bundle.tests)} identified")
print(f"Ranked Evidence Items: {len(bundle.items)}")
print(f"Retrieval Duration: {bundle.statistics.retrieval_duration_ms:.2f} ms")
```

### 14.3 Priority Ranking, Dependency-Aware Truncation & Validation
* **Semantic Taxonomy**: Gathered facts are strictly categorized across 13 `EvidenceType` values without conflating epistemic certainty (`EvidenceCertainty`), relationship resolution status (`deterministic`/`heuristic`/`unresolved`), and human verification status (`EvidenceVerificationStatus`).
* **`EvidenceRanker`**: Items are ordered by an 11-tier monotonic priority (`rank = 1..N`) with deterministic tie-breaking via `(tier, sub_tier, primary_tie_breaker, item.id)`. Ranking reflects architectural directness, verification provenance, and graph proximity without claiming semantic relevance or probability of correctness.
* **Dependency-Aware Truncation**: When `max_evidence_items` truncates the collection, post-ranking synchronization ensures that:
  - All retained relationships in `dependency_relationships` have both `source_id` and `target_id` retained in `code_entities`.
  - All intermediate path entities for retained change impact or requirement items are retained in `code_entities`.
  - Sub-collections (`requirements`, `tests`, `dependency_relationships`) remain synchronized with retained items.
* **`EvidenceValidator`**: Enforces strict snapshot isolation, verifies relationship endpoints against known entities, validates intermediate path entities, validates source slice bounds against file limits, verifies 64-character SHA-256 digests, ensures rejected mappings are completely omitted, and quantifies missing dimensions in `bundle.missing_evidence`.

### 14.4 REST Endpoint Usage
```bash
curl -X POST http://127.0.0.1:8000/api/v1/evidence/retrieve \
  -H "Content-Type: application/json" \
  -d '{
    "target_entity_id": "func:snap_123:auth.py:login",
    "snapshot_id": "snap_123",
    "max_depth": 3,
    "include_heuristic": false
  }'
```

### 14.5 Evidence Explorer User Interface (Milestone 3.2)
- Accessible through the dedicated `Evidence explorer` sidebar link (`data-view="evidence"`) and the Node Inspector "Evidence" tab.
- **7 Structured Evidence Panels**:
  1. **Target**: Entity name, type, qualified symbol key, file path, source coordinates, repository, snapshot, and docstring.
  2. **Requirements**: Direct verified mappings, direct proposed mappings, and transitive requirement associations with distance and intermediate path display.
  3. **Dependencies & Callers**: Outgoing calls/imports and incoming callers with line numbers, relationship types, and certainty badges.
  4. **Change Impact**: Direct dependents (depth 1), transitive dependents (depth $\ge 2$), and representative dependency paths.
  5. **Testing**: Direct verified test mappings, proposed test mappings, transitively associated tests, and coverage gap alerts.
  6. **Source Evidence**: Persistent source slices, line numbers, truncation flags, and 64-character SHA-256 cryptographic digests.
  7. **Evidence Details / All Items**: Prioritized ranking (`#1` to `#N`) with distinct certainty badges and human review status.
- **Certainty vs. Verification**: Distinct badges clearly distinguish Deterministic AST extraction, Human Verification, Heuristic inference, and Unresolved symbols.
- **Truncation & Validation Alerts**: Prominently displays truncation indicators (`is_truncated`, `truncation_reasons`), invariant warnings, and explicit missing evidence dimensions.
- **Interactive Navigation**: Every evidence item allows one-click navigation to select the node in the Knowledge Graph or open its persistent source code slice in the code inspector.

---

## 15. Bring Your Own API Key (BYOK) Multi-Provider LLM Integration (Milestone 3.3)

GraphTrace AI allows developers to connect their own API keys and select their preferred language model provider. The LLM functions strictly as an explanation layer over deterministic `EvidenceBundle` instances.

### 15.1 Supported Providers & Model Presets
* **OpenAI**: `gpt-4o` (recommended default), `gpt-4o-mini`, `o3-mini`, `gpt-4-turbo`, plus arbitrary custom model IDs entered manually.
* **Google Gemini**: `gemini-2.0-flash` (recommended default), `gemini-1.5-flash`, `gemini-1.5-pro`, plus arbitrary custom model IDs entered manually.
* **Anthropic Claude**: `claude-3-5-sonnet-20241022` (recommended default), `claude-3-5-haiku-20241022`, `claude-3-opus-20240229`, plus arbitrary custom model IDs entered manually.
* **Generic OpenAI-Compatible Endpoints**: Custom base URLs (Groq, Together AI, Mistral, local vLLM/LM Studio) with strict SSRF defense. Custom model identifiers are fully supported.
* **Dynamic Model Discovery**: Providers supporting model listing can be queried dynamically via `GET /api/v1/llm/providers/models` or the "Discover 🔍" UI button.

### 15.2 Credential Security, Isolation & Single-User Semantics
* **Single-User Architecture**: GraphTrace AI is designed as a local single-user developer tool running on `127.0.0.1`. It does not claim multi-tenant isolation.
* **Zero Persistence**: API keys are stored in volatile process memory (`CredentialManager`) only. They are never written to disk, SQLite, browser storage, or Neo4j, and are never logged.
* **Write-Only Masking**: All status endpoints and UI displays return masked representations (e.g. `sk-...1234`).
* **Atomic Configuration & Key Isolation**: Invalid configuration updates leave previous valid configurations intact. Submitting `api_key: "KEEP_EXISTING"` when switching provider types is strictly rejected to prevent cross-provider key reuse.
* **Purge on Restart or Request**: Application restart or `DELETE /api/v1/llm/providers/configure` clears keys immediately.
* **Secret Sanitization**: All error strings and exception messages are scrubbed through `sanitize_error_text()` to redact API keys and bearer tokens.
* **SSRF Protection**: Custom base URLs are validated to prevent Server-Side Request Forgery:
  - External non-loopback endpoints strictly require `https` (plain `http` is permitted only for loopback `127.0.0.1` and `localhost`).
  - RFC 1918 private subnets, IPv4-mapped IPv6 addresses (`::ffff:...`), link-local, multicast, and cloud metadata (`169.254.169.254`, `metadata.google.internal`) are rejected.
  - DNS resolution pre-checks verify that hostnames resolving to private IPs are blocked (DNS rebinding prevention).
  - HTTP client redirects are disabled (`follow_redirects=False`) to avoid open-redirect bypasses.
  - Upstream response bodies are capped at 10 MB (`MAX_RESPONSE_BYTES`) to prevent memory exhaustion attacks.

### 15.3 Citation Verification & Epistemic Grounding
* Every generated response includes a structured array of claims with `cited_evidence_ids`.
* `ResponseValidator` independently validates all citations against the retrieved bundle.
* **Strict Prohibition of Citation Manufacturing**: If an LLM omits claims or citations, the system never invents or attaches a fallback evidence ID; ungrounded assertions are flagged as `unsupported` with zero citations.
* **Epistemic Semantics**: The validator verifies citation referential integrity (checking that every cited ID is an authentic item in the retrieved bundle). It does not verify natural-language semantic entailment or propositional truth.
* Claims are categorized into:
  - `grounded`: All cited evidence IDs exist in the bundle.
  - `partially_grounded`: Some citations exist, but unrecognized IDs were cited.
  - `flagged`: All cited evidence IDs are non-existent (hallucinations).
  - `unsupported`: No citations provided by model for the claim.
* Interactive citation navigation: Clicking `#ev-1` in the UI scrolls to and highlights the corresponding evidence card.

### 15.4 Repository Data Privacy & Usage Accounting
* **Data-Sharing Consent**: Generating an explanation sends component evidence to the configured third-party provider over HTTPS. UI notices disclose this before transmission.
* **Privacy Mode (`include_source_excerpts`)**: Developers can uncheck "Transmit source code excerpts to LLM" (or pass `"include_source_excerpts": false`) to transmit structural graph metadata only, keeping raw source code on the local machine.
* **Token Usage & Latency**: Every response reports `token_usage` (`prompt_tokens`, `completion_tokens`, `total_tokens`) and request `latency_ms`.

### 15.5 Manual Smoke-Test Procedure (Zero Automated Charges)
1. **Configure Provider**:
   ```bash
   curl -X POST http://127.0.0.1:8000/api/v1/llm/providers/configure \
     -H "Content-Type: application/json" \
     -d '{
       "provider_type": "openai",
       "api_key": "your-openai-api-key",
       "model": "gpt-4o"
     }'
   ```
2. **Test Connectivity**:
   ```bash
   curl -X POST http://127.0.0.1:8000/api/v1/llm/providers/test
   ```
3. **Discover Models (Optional)**:
   ```bash
   curl -X GET http://127.0.0.1:8000/api/v1/llm/providers/models
   ```
4. **Generate Grounded Explanation**:
   ```bash
   curl -X POST http://127.0.0.1:8000/api/v1/llm/explain \
     -H "Content-Type: application/json" \
     -d '{
       "target_entity_id": "func:snap_1:auth.py:login",
       "question": "How does authentication work?",
       "include_source_excerpts": true
     }'
   ```
5. **Clear Credentials**:
   ```bash
   curl -X DELETE http://127.0.0.1:8000/api/v1/llm/providers/configure
   ```

---

## 16. Java AST Parser & Identity (Milestone 4.1.1)

### 16.1 Supported Capabilities
* **Grammar & Engine**: Tree-sitter Java (`tree-sitter==0.26.0`, `tree-sitter-java==0.23.5`).
* **Entity Extraction**:
  - Class declarations: `class`, `interface`, `enum`, `record`.
  - Nested, inner, and multiple top-level declarations.
  - Method and constructor declarations.
  - Record components (distinguished from explicit fields; compiler accessors are not synthesized with fake coordinates).
  - Explicit fields with type annotations, modifiers, annotations, and initializers.
  - Annotations: simple name, verbatim source, positional arguments, named key-value arguments, array initializers, nested annotations, enum constants, and class literals.
  - Syntactic call sites: unqualified calls, receiver attribute calls, constructor creations (marked `unresolved`).
* **Deterministic Identity Grammar (JLS §§4.6, 8.4.1, 8.4.2)**:
  - Class: `class:<snap>:<file>:<fully_qualified_name>`
  - Method: `method:<snap>:<file>:<qualname>:<member_name>(<canonical_param_signatures>)[#disambig]`
  - Constructor: `method:<snap>:<file>:<qualname>:<simple_class_name>(<canonical_param_signatures>)[#disambig]`
  - Parameter Normalization:
    - Varargs `T...` canonicalized to `T[]` with `is_varargs=True` preserved in metadata.
    - Generic erasure: type arguments stripped (`List<String>` -> `List`).
    - Type variables: leftmost bound used (`T extends Number` -> `Number`, unbounded `T` -> `Object`).
    - Duplicate malformed signatures disambiguated with deterministic `#index` suffix and syntax diagnostics.
* **Scope & Boundaries**:
  - M4.1.1 is strictly limited to **syntax extraction**.
  - Semantic cross-file resolution (`CALLS` target linking, import target resolution, Spring stereotype classification, endpoint synthesis) is reserved for subsequent milestones (M4.1.2, M4.1.3).







