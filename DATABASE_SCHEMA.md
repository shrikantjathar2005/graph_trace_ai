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

## 4. Neo4j Constraints & Indexes

To ensure fast query performance and uniqueness guarantees:
```cypher
// Uniqueness constraints
CREATE CONSTRAINT unique_snapshot_id FOR (s:Snapshot) REQUIRE s.id IS UNIQUE;
CREATE CONSTRAINT unique_source_file FOR (f:SourceFile) REQUIRE f.id IS UNIQUE;
CREATE CONSTRAINT unique_class_id FOR (c:Class) REQUIRE c.id IS UNIQUE;
CREATE CONSTRAINT unique_function_id FOR (fn:Function) REQUIRE fn.id IS UNIQUE;
CREATE CONSTRAINT unique_requirement_id FOR (r:Requirement) REQUIRE r.id IS UNIQUE;
CREATE CONSTRAINT unique_testcase_id FOR (t:TestCase) REQUIRE t.id IS UNIQUE;

// Indexes for fast lookup
CREATE INDEX idx_function_name FOR (fn:Function) ON (fn.name);
CREATE INDEX idx_class_name FOR (c:Class) ON (c.name);
CREATE INDEX idx_req_title FOR (r:Requirement) ON (r.title);
```
