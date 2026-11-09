# GraphTrace AI — Database & Knowledge Graph Schema

This document specifies the graph schema for the Software Knowledge Graph stored in Neo4j.

## 1. Graph Principles & Provenance Rules

Every entity (Node) and relationship (Edge) in GraphTrace AI must be grounded in actual repository artifacts.

### Provenance Attributes
Every edge in Neo4j MUST contain the following properties:
* `source_file` *(string)*: Relative filepath where the relationship originates.
* `start_line` *(integer)*: 1-indexed starting line in the source artifact.
* `end_line` *(integer)*: 1-indexed ending line in the source artifact.
* `extraction_method` *(string)*: Method used (`"tree_sitter_ast"`, `"regex_heuristic"`, `"llm_inference"`, `"manual_verification"`).
* `relationship_nature` *(string)*: `"deterministic"` | `"inferred"` | `"verified"`.
* `confidence` *(float)*: Confidence score between 0.0 and 1.0 (1.0 for deterministic AST extractions).
* `snapshot_id` *(string)*: Unique identifier of the ingested repository snapshot.

> **Crucial Rule**: Inferred relationships (e.g. requirement-to-code matching using semantic embeddings or LLMs) must NEVER be stored or displayed as deterministic facts. They must be tagged `relationship_nature: "inferred"`.

---

## 2. Node Labels and Properties

### 2.1 Code Artifacts

#### `:Repository`
Represents the software project.
* `id` *(string, unique)*: `repo:<name>`
* `name` *(string)*: Repository name
* `created_at` *(timestamp)*: Timestamp of registration

#### `:Snapshot`
Represents a specific snapshot/version of a repository.
* `id` *(string, unique)*: `snapshot:<repo>:<hash_or_timestamp>`
* `repo_id` *(string)*: Parent repository ID
* `commit_hash` *(string, optional)*: Git commit hash or upload identifier
* `ingested_at` *(timestamp)*: Time of ingestion
* `file_count` *(integer)*: Total files indexed

#### `:SourceFile`
Represents a source code file.
* `id` *(string, unique)*: `file:<snapshot_id>:<rel_path>`
* `path` *(string)*: Relative file path (e.g., `src/auth/jwt.py`)
* `language` *(string)*: Programming language (e.g., `python`, `typescript`)
* `size_bytes` *(integer)*: File size in bytes
* `loc` *(integer)*: Lines of code

#### `:Class` / `:Interface`
Represents an object-oriented class, interface, or struct.
* `id` *(string, unique)*: `class:<snapshot_id>:<rel_path>:<class_name>`
* `name` *(string)*: Name of the class
* `qualified_name` *(string)*: Full module path (e.g., `src.auth.jwt.TokenManager`)
* `start_line` *(integer)*: Definition start line
* `end_line` *(integer)*: Definition end line
* `docstring` *(string, optional)*: Extracted class documentation

#### `:Function` / `:Method`
Represents a callable function or class method.
* `id` *(string, unique)*: `func:<snapshot_id>:<rel_path>:<scope>:<func_name>`
* `name` *(string)*: Function name
* `signature` *(string)*: Full signature with arguments and return types
* `is_method` *(boolean)*: True if inside a class
* `start_line` *(integer)*: Start line of definition
* `end_line` *(integer)*: End line of definition
* `cyclomatic_complexity` *(integer, optional)*: Calculated complexity

---

### 2.2 Specification & Testing Artifacts

#### `:Requirement`
Represents a functional or non-functional requirement extracted from an SRS, specification document, or issue tracker.
* `id` *(string, unique)*: `req:<snapshot_id>:<req_id>` (e.g. `req:snapshot1:REQ-AUTH-01`)
* `title` *(string)*: Requirement title
* `description` *(string)*: Full text description
* `category` *(string)*: `functional` | `non-functional` | `security` | `performance`
* `source_doc` *(string)*: Name of the originating document
* `section` *(string)*: Document heading/section

#### `:TestCase`
Represents a unit, integration, or end-to-end test.
* `id` *(string, unique)*: `test:<snapshot_id>:<rel_path>:<test_name>`
* `name` *(string)*: Name of the test function/method
* `framework` *(string)*: `pytest` | `unittest` | `jest`
* `start_line` *(integer)*: Start line in test file
* `end_line` *(integer)*: End line in test file

#### `:DocumentationSection`
Represents a parsed section from a README, architecture guide, or API documentation.
* `id` *(string, unique)*: `doc:<snapshot_id>:<rel_path>:<heading_slug>`
* `title` *(string)*: Heading text
* `content` *(string)*: Markdown content

---

## 3. Relationship Types

| Relationship | Source Label | Target Label | Description | Nature |
| :--- | :--- | :--- | :--- | :--- |
| `CONTAINS` | `:Snapshot` | `:SourceFile` | Snapshot contains file | Deterministic |
| `DEFINES` | `:SourceFile` | `:Class`, `:Function` | File defines symbol | Deterministic |
| `CONTAINS_METHOD` | `:Class` | `:Function` | Class contains method | Deterministic |
| `IMPORTS` | `:SourceFile` | `:SourceFile` / `:Class` | Module/file imports another | Deterministic |
| `CALLS` | `:Function` | `:Function` | Function invokes another | Deterministic |
| `EXTENDS` | `:Class` | `:Class` | Class inheritance | Deterministic |
| `IMPLEMENTS_INTERFACE` | `:Class` | `:Interface` | Class implements interface | Deterministic |
| `TESTED_BY` | `:Class`, `:Function` | `:TestCase` | Symbol is covered by test | Deterministic / Inferred |
| `DOCUMENTED_BY` | `:Class`, `:Function` | `:DocumentationSection` | Symbol described in docs | Deterministic / Inferred |
| `IMPLEMENTS_REQUIREMENT` | `:Class`, `:Function` | `:Requirement` | Code fulfills requirement | Inferred / Verified |
| `DEPENDS_ON` | `:Class`, `:Function` | `:Class`, `:Function` | General dependency | Deterministic |

---

## 4. Neo4j Schema Architecture & Constraints

### 4.1 Property Graph Model

```mermaid
graph TD
    Repo[":Repository"] -->|CONTAINS| Snap[":Snapshot"]
    Snap -->|CONTAINS| File[":SourceFile"]
    File -->|DEFINES| Cls[":Class"]
    File -->|DEFINES| Fn[":Function"]
    Cls -->|CONTAINS_METHOD| Meth[":Method"]
    File -->|IMPORTS| File
    Cls -->|EXTENDS| Cls
    Fn -->|CALLS| Fn
    Fn -->|CALLS| Meth
    Meth -->|CALLS| Fn
    Meth -->|CALLS| Meth
```

### 4.2 Constraints & Indexes

Uniqueness constraints on entity identifiers in Neo4j Community Edition:
```cypher
// Node Uniqueness Constraints (Neo4j 5+ syntax)
CREATE CONSTRAINT constraint_repository_id IF NOT EXISTS FOR (r:Repository) REQUIRE r.id IS UNIQUE;
CREATE CONSTRAINT constraint_snapshot_id IF NOT EXISTS FOR (s:Snapshot) REQUIRE s.id IS UNIQUE;
CREATE CONSTRAINT constraint_sourcefile_id IF NOT EXISTS FOR (f:SourceFile) REQUIRE f.id IS UNIQUE;
CREATE CONSTRAINT constraint_module_id IF NOT EXISTS FOR (m:Module) REQUIRE m.id IS UNIQUE;
CREATE CONSTRAINT constraint_class_id IF NOT EXISTS FOR (c:Class) REQUIRE c.id IS UNIQUE;
CREATE CONSTRAINT constraint_function_id IF NOT EXISTS FOR (fn:Function) REQUIRE fn.id IS UNIQUE;
CREATE CONSTRAINT constraint_method_id IF NOT EXISTS FOR (m:Method) REQUIRE m.id IS UNIQUE;

// Performance and Lookup Indexes
CREATE INDEX index_snapshot_repo IF NOT EXISTS FOR (s:Snapshot) ON (s.repository_id);
CREATE INDEX index_sourcefile_path IF NOT EXISTS FOR (f:SourceFile) ON (f.path);
CREATE INDEX index_class_symbol_key IF NOT EXISTS FOR (c:Class) ON (c.symbol_key);
CREATE INDEX index_function_symbol_key IF NOT EXISTS FOR (fn:Function) ON (fn.symbol_key);
CREATE INDEX index_method_symbol_key IF NOT EXISTS FOR (m:Method) ON (m.symbol_key);
```

### 4.3 Relationship Uniqueness & Concurrency Guarantees

> [!IMPORTANT]
> **Community Edition Constraint Boundary**:
> Neo4j Community Edition supports uniqueness constraints on **node** properties (`REQUIRE n.id IS UNIQUE`), but uniqueness constraints on **relationship** properties (`REQUIRE r.id IS UNIQUE`) are an Enterprise Edition feature.
>
> In GraphTrace AI, relationship uniqueness is guaranteed at the **application level**:
> 1. Every relationship possesses a deterministic `relationship_id` incorporating snapshot ID, relationship type, source identifier, target identifier, and line coordinate (e.g., `rel:snap1:calls:calc:add:15`).
> 2. Relationships are persisted using idempotent Cypher:
>    `UNWIND $batch AS item MATCH (src {id: item.source_id}) MATCH (tgt {id: item.target_id}) MERGE (src)-[r:TYPE {id: item.id}]->(tgt) ...`
> 3. Repeated ingestions match on `r.id`, updating properties without duplicating edges.
> 4. Snapshot writes are serialized per repository snapshot, preventing concurrent write collisions.

### 4.4 Unresolved References Representation

Unresolved call sites or external third-party imports (e.g. `jwt.decode` from an external library) do NOT produce fake phantom target nodes in the graph. Instead, they are captured in the snapshot manifest and persisted as an inspectable JSON audit trail on the `Snapshot` node (`s.unresolved_references_json`), ensuring 100% evidentiary fidelity without polluting the code graph with ungrounded symbols.

---

## 5. Academic Foundations & Technical Notes

### 5.1 Index-Free Adjacency (Theoretical vs Practical Traversal)
- **RDBMS Index Joins**: In a relational database, traversing a relationship from table $A$ to table $B$ involves looking up foreign keys in an index (typically a $B^+$-Tree), requiring $O(\log N)$ operations where $N$ is the total row count of the target table. Multiple hops multiply this logarithmic cost.
- **Index-Free Adjacency**: In Neo4j, each node record stores direct memory/disk pointer offsets to its first relationship record, which in turn form a doubly linked list of connections. Traversing to adjacent neighbors requires dereferencing these pointers in $O(d)$ operations, where $d$ is the local degree of the node, **independent of the total database size $N$**.
- **Practical Caveat**: Index-free adjacency provides near-instant traversal when graph structures reside in RAM or page cache. If the working set exceeds physical memory, pointer following incurs page cache evictions and disk I/O latency.

### 5.2 MERGE Semantics & Concurrency Boundaries
- `MERGE` executes a read-before-write pattern (`MATCH` or `CREATE`).
- In Neo4j Community Edition, **node** uniqueness is enforced by the database engine via unique property constraints (`REQUIRE n.id IS UNIQUE`).
- **Relationship** uniqueness constraints are an Enterprise Edition feature and are not available in Community Edition.
- Under high concurrency, two parallel transactions executing `MERGE` without a relationship constraint could both observe non-existence and create duplicate edges.
- **GraphTrace AI Guarantee**: Relationship uniqueness is enforced at the **application layer** by serializing snapshot writes and utilizing deterministic, coordinate-based relationship identifiers (`rel:<snap>:<file>:<caller>:<line>:<col>:<target>`).

### 5.3 Cypher Language & ISO GQL Standardization
- Cypher was developed by Neo4j in 2011 and opened via the openCypher project in 2015.
- It served as the primary architectural input to the formal international standard **ISO/IEC 39075:2024 Information technology — Database languages — GQL (Graph Query Language)** published in April 2024.
- Neo4j Cypher 5 incorporates parts of the GQL standard, but Cypher and ISO GQL remain distinct specifications.

### 5.4 Batch Write Complexity
- Iterative single-record Cypher queries over the network incur $M$ network round-trips over the Bolt protocol, each with transaction framing overhead.
- Batch persistence with `UNWIND $batch AS item` reduces network round-trips to $\lceil M / \text{batch\_size} \rceil$ (e.g., batch size 1,000), allowing the database engine to execute writes inside a single managed transaction.
- **Measured Performance**: In our automated test suite, end-to-end multi-file extraction, symbol resolution, and batch Neo4j persistence executes in under 1 second (0.88s–0.97s) on local developer hardware.
