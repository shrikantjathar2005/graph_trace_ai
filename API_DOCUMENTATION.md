# GraphTrace AI — REST API Documentation (v1)

This document provides complete, production-grade documentation for the GraphTrace AI REST API exposed by the local FastAPI application layer.

* **Base URL**: `http://127.0.0.1:8000/api/v1`
* **Interactive Documentation (Swagger UI)**: `http://127.0.0.1:8000/docs`
* **Alternative Documentation (ReDoc)**: `http://127.0.0.1:8000/redoc`
* **OpenAPI Specification**: `http://127.0.0.1:8000/openapi.json`
* **Standard Response Format**: UTF-8 JSON (`application/json`)
* **Security & CORS**: Restricted to explicit localhost/127.0.0.1 development ports (`3000`, `5173`, `8000`).

---

## 1. System Health

### `GET /api/v1/health`
Verifies application process health, configuration, and Neo4j database connectivity.

* **Headers**: None
* **Query Parameters**: None
* **Status Codes**:
  - `200 OK`: Operational status returned (`status: "healthy"` or `"degraded"` if database is unreachable).

#### Example Response
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "neo4j_connected": true,
  "neo4j_version": "Neo4j/2026.10.2",
  "database": "neo4j",
  "timestamp": "2026-11-09T10:15:30.123456+00:00"
}
```

---

## 2. Repository Ingestion & Snapshot Management

### `GET /api/v1/repositories/config`
Retrieves authoritative active ingestion limits, storage budgets, and exclusion rules directly from the backend `IngestionConfig`:

* **Content-Type**: `application/json`
* **Status Codes**:
  - `200 OK`: Active configuration returned.

#### Example Response
```json
{
  "max_archive_size_bytes": 104857600,
  "max_archive_size_mb": 100.0,
  "max_extracted_size_bytes": 262144000,
  "max_extracted_size_mb": 250.0,
  "max_single_file_size_bytes": 10485760,
  "max_single_file_size_mb": 10.0,
  "max_archive_entries": 100000,
  "max_accepted_files": 5000,
  "max_compression_ratio": 100.0,
  "stream_chunk_size": 65536,
  "ignored_directories": [
    ".git", ".svn", ".hg", ".bzr",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".coverage", "htmlcov",
    "node_modules", ".npm", ".yarn",
    ".venv", "venv", "env", "ENV", ".env",
    ".gradle", ".m2", "target", "build", "dist", "out",
    ".idea", ".vscode", ".tox", "caches", ".cache",
    "generated", ".generated", "bin", "obj", "binaries"
  ],
  "ignored_file_names": [
    ".DS_Store", "Thumbs.db"
  ]
}
```

---

### `POST /api/v1/repositories/upload`
Uploads a repository ZIP archive and coordinates the end-to-end processing pipeline:
1. Secure sandbox archive extraction & zip bomb validation
2. File classification & secret detection
3. Snapshot manifest creation
4. Tree-sitter AST symbol and call site extraction
5. Snapshot-wide entity resolution and relationship building
6. Neo4j batch persistence with transactional UNWIND

* **Content-Type**: `multipart/form-data`
* **Form Fields**:
  - `file` *(UploadFile, required)*: Local repository ZIP archive.
  - `repository_name` *(string, optional)*: Custom repository name override (defaults to archive filename stem).
* **Status Codes**:
  - `201 Created`: Ingestion, parsing, resolution, and persistence succeeded.
  - `400 Bad Request`: Invalid file format (non-ZIP), path traversal, safety limit violation (`max_archive_entries` or `max_accepted_files`), or unsafe links. Returns structured diagnostic metrics and recommendations.
  - `500 Internal Server Error`: Pipeline orchestration error.

#### Example Error Response (Archive Limit Exceeded - 400 Bad Request)
```json
{
  "error": "ZipExtractionError",
  "detail": "ZIP contains 5001 files, exceeding limit of 5000.",
  "code": "ZIP_EXTRACTION_ERROR",
  "raw_entry_count": 13358,
  "accepted_file_count": 5001,
  "max_archive_entries": 100000,
  "max_accepted_files": 5000,
  "ignored_by_reason": {
    "ignored directory '.git'": 8357
  },
  "recommendation": "Exclude generated or dependency directories (e.g. node_modules, .git, .venv, target, build, dist) before archiving."
}
```

#### Example Response
```json
{
  "status": "completed",
  "repository_id": "repo:my_service",
  "snapshot_id": "snap_9a8b7c6d5e4f",
  "repository_name": "my_service",
  "content_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "total_files_scanned": 15,
  "nodes_created": 42,
  "relationships_created": 68,
  "duration_ms": 342.15,
  "message": "Repository successfully ingested, parsed, and persisted to knowledge graph.",
  "error_message": null
}
```

---

### `GET /api/v1/repositories`
Lists all indexed repositories registered in the knowledge graph.

* **Query Parameters**: None
* **Status Codes**: `200 OK`

#### Example Response
```json
[
  {
    "repository_id": "repo:my_service",
    "name": "my_service",
    "created_at": "2026-11-09T08:30:00.000000+00:00",
    "snapshot_count": 2
  }
]
```

---

### `GET /api/v1/repositories/{repository_id}/snapshots`
Lists all ingested snapshots for a designated repository.

* **Path Parameters**:
  - `repository_id` *(string, required)*: Repository identifier (e.g. `repo:my_service`).
* **Status Codes**: `200 OK`

#### Example Response
```json
[
  {
    "snapshot_id": "snap_9a8b7c6d5e4f",
    "repository_id": "repo:my_service",
    "repository_name": "my_service",
    "content_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "status": "completed",
    "created_at": "2026-11-09T08:30:00.000000+00:00",
    "node_count": 42,
    "relationship_count": 68,
    "error_message": null
  }
]
```

---

## 3. Snapshot Metrics & Entity Inspection

### `GET /api/v1/snapshots/{snapshot_id}/metrics`
Returns aggregate node and relationship distributions for a completed snapshot.

* **Path Parameters**:
  - `snapshot_id` *(string, required)*: Snapshot identifier.
* **Status Codes**:
  - `200 OK`: Metrics returned.
  - `404 Not Found`: Snapshot does not exist.

#### Example Response
```json
{
  "snapshot_id": "snap_9a8b7c6d5e4f",
  "node_counts": {
    "SourceFile": 15,
    "Class": 6,
    "Function": 12,
    "Method": 9
  },
  "relationship_counts": {
    "CONTAINS": 15,
    "DEFINES": 18,
    "CONTAINS_METHOD": 9,
    "CALLS": 16,
    "IMPORTS": 8,
    "EXTENDS": 2
  },
  "total_nodes": 42,
  "total_relationships": 68
}
```

---

### `GET /api/v1/snapshots/{snapshot_id}/graph`
Returns a bounded, visualizer-ready subgraph containing nodes and evidentiary relationships for graph exploration canvases.

* **Path Parameters**:
  - `snapshot_id` *(string, required)*: Snapshot identifier.
* **Query Parameters**:
  - `node_limit` *(integer, optional, default: 500, min: 1, max: 1000)*: Maximum entity nodes to return in the bounded view.
  - `edge_limit` *(integer, optional, default: 1000, min: 1, max: 2000)*: Maximum interconnecting relationships to return.
* **Status Codes**:
  - `200 OK`: Subgraph nodes and relationships returned.
  - `404 Not Found`: Snapshot does not exist.

#### Example Response
```json
{
  "snapshot_id": "snap_9a8b7c6d5e4f",
  "total_nodes": 2,
  "total_edges": 1,
  "nodes": [
    {
      "id": "func:snap_9a8b7c6d5e4f:service/auth.py:login",
      "name": "login",
      "qualified_name": "service.auth.login",
      "type": "Function",
      "file_path": "service/auth.py",
      "start_line": 15,
      "end_line": 25,
      "symbol_key": "service.auth:login",
      "snapshot_id": "snap_9a8b7c6d5e4f",
      "docstring": "Authenticates user."
    },
    {
      "id": "func:snap_9a8b7c6d5e4f:domain/auth.py:authenticate",
      "name": "authenticate",
      "qualified_name": "domain.auth.authenticate",
      "type": "Function",
      "file_path": "domain/auth.py",
      "start_line": 30,
      "end_line": 45,
      "symbol_key": "domain.auth:authenticate",
      "snapshot_id": "snap_9a8b7c6d5e4f",
      "docstring": "Validates credentials."
    }
  ],
  "edges": [
    {
      "id": "call:snap_9a8b7c6d5e4f:service/auth.py:18:4",
      "source_id": "func:snap_9a8b7c6d5e4f:service/auth.py:login",
      "target_id": "func:snap_9a8b7c6d5e4f:domain/auth.py:authenticate",
      "type": "CALLS",
      "source_file": "service/auth.py",
      "start_line": 18,
      "end_line": 18,
      "start_column": 4,
      "end_column": 26,
      "relationship_nature": "deterministic",
      "confidence": 1.0
    }
  ]
}
```

---

### `GET /api/v1/snapshots/{snapshot_id}/entities`
Queries, filters, and paginates code entities defined within a snapshot.

* **Path Parameters**:
  - `snapshot_id` *(string, required)*: Snapshot identifier.
* **Query Parameters**:
  - `entity_type` *(string, optional)*: Filter by label (`Class`, `Function`, `Method`, `SourceFile`).
  - `query` *(string, optional)*: Case-insensitive substring match on `name` or `qualified_name`.
  - `file_path` *(string, optional)*: Filter entities by source file path substring.
  - `skip` *(int, default 0)*: Number of matching records to skip.
  - `limit` *(int, default 50, max 200)*: Maximum records to return.
* **Status Codes**:
  - `200 OK`: Paginated list returned.
  - `404 Not Found`: Snapshot does not exist.

#### Example Response
```json
{
  "total": 1,
  "skip": 0,
  "limit": 50,
  "items": [
    {
      "id": "func:snap_9a8b7c6d5e4f:src/auth.py:verify_token",
      "name": "verify_token",
      "qualified_name": "src.auth.verify_token",
      "type": "Function",
      "file_path": "src/auth.py",
      "start_line": 20,
      "end_line": 35,
      "symbol_key": "func:src/auth.py:verify_token",
      "snapshot_id": "snap_9a8b7c6d5e4f",
      "docstring": "Verify JWT signature and expiry."
    }
  ]
}
```

---

### `GET /api/v1/snapshots/{snapshot_id}/source`
Retrieves original verified source code slice with surrounding context lines and target coordinate highlighting for a designated entity in a completed snapshot. Enforces maximum line limits (clamped 1–1000) and response size limits (256 KB) with explicit truncation metadata.

* **Path Parameters**:
  - `snapshot_id` *(string, required)*: Snapshot identifier.
* **Query Parameters**:
  - `entity_id` *(string, required)*: Target snapshot-qualified entity ID (e.g. `func:snap_123:src/auth.py:verify_token`).
  - `context_lines` *(int, default 10, min 0, max 50)*: Number of context lines before and after declared symbol boundaries.
  - `max_lines` *(int, default 500, min 1, max 1000)*: Maximum number of slice lines to return before triggering bounded truncation.
* **Status Codes**:
  - `200 OK`: Source slice returned with line items, line numbers, highlight flags, integrity hash, and truncation status.
  - `400 Bad Request`: Directory traversal detected, invalid bounds, or entity lacks file coordinates.
  - `404 Not Found`: Completed snapshot, entity, or source artifact not found.
  - `409 Conflict`: Source file integrity check failed (SHA-256 mismatch against snapshot manifest).

#### Example Response
```json
{
  "snapshot_id": "snap_9a8b7c6d5e4f",
  "entity_id": "func:snap_9a8b7c6d5e4f:src/auth.py:verify_token",
  "entity_name": "verify_token",
  "entity_type": "Function",
  "file_path": "src/auth.py",
  "start_line": 15,
  "end_line": 40,
  "slice_start_line": 15,
  "slice_end_line": 40,
  "target_start_line": 20,
  "target_end_line": 35,
  "total_lines": 120,
  "content": "    # Validate incoming token\n    def verify_token(token: str) -> bool:\n        return True\n",
  "lines": [
    {
      "line_number": 19,
      "content": "    # Validate incoming token",
      "is_target": false
    },
    {
      "line_number": 20,
      "content": "    def verify_token(token: str) -> bool:",
      "is_target": true
    },
    {
      "line_number": 21,
      "content": "        return True",
      "is_target": true
    }
  ],
  "source_hash": "a1b2c3d4e5f678901234567890abcdef1234567890abcdef1234567890abcdef",
  "sha256_hash": "a1b2c3d4e5f678901234567890abcdef1234567890abcdef1234567890abcdef",
  "encoding": "utf-8",
  "is_truncated": false,
  "target_truncated": false,
  "truncation_reason": null
}
```

---

### `GET /api/v1/entities/{entity_id}`
Retrieves detailed metadata, file coordinates, and qualified name for an individual entity.

* **Path Parameters**:
  - `entity_id` *(string, required, path-encoded)*: Unique snapshot-qualified entity ID.
* **Status Codes**:
  - `200 OK`: Entity details returned.
  - `404 Not Found`: Entity not found.

#### Example Response
```json
{
  "id": "func:snap_9a8b7c6d5e4f:src/auth.py:verify_token",
  "name": "verify_token",
  "qualified_name": "src.auth.verify_token",
  "type": "Function",
  "file_path": "src/auth.py",
  "start_line": 20,
  "end_line": 35,
  "symbol_key": "func:src/auth.py:verify_token",
  "snapshot_id": "snap_9a8b7c6d5e4f",
  "docstring": "Verify JWT signature and expiry."
}
```

---

## 4. Dependency Traversal & Intelligence

### `GET /api/v1/entities/{entity_id}/dependencies`
Performs multi-hop graph traversal starting from an entity, exploring outgoing, incoming, or bidirectional dependencies up to a bounded depth.

* **Path Parameters**:
  - `entity_id` *(string, required)*: Root entity identifier.
* **Query Parameters**:
  - `snapshot_id` *(string, optional)*: Snapshot ID (inferred from entity if omitted).
  - `direction` *(string, default "outgoing")*: `"outgoing"`, `"incoming"`, or `"both"`.
  - `max_depth` *(int, default 1, min 1, max 10)*: Maximum hop depth.
  - `relationship_types` *(list of strings, optional)*: Allowed edge types (`CALLS`, `IMPORTS`, `EXTENDS`).
  - `include_heuristic` *(bool, default false)*: Whether to include heuristic edges.
  - `limit` *(int, default 100, max 1000)*: Result bounding limit.
* **Status Codes**: `200 OK`, `400 Bad Request`, `404 Not Found`.

#### Example Response
```json
{
  "root_entity_id": "func:snap1:service.py:main",
  "snapshot_id": "snap1",
  "direction": "outgoing",
  "max_depth_reached": 2,
  "total_entities": 2,
  "total_edges": 2,
  "entities": [
    {
      "id": "func:snap1:service.py:helper",
      "name": "helper",
      "label": "Function",
      "file_path": "service.py",
      "start_line": 15,
      "end_line": 20,
      "symbol_key": "func:service.py:helper",
      "depth": 1
    }
  ],
  "edges": [
    {
      "relationship_id": "rel:snap1:calls:service.py:main:12:8:helper",
      "source_id": "func:snap1:service.py:main",
      "target_id": "func:snap1:service.py:helper",
      "relationship_type": "CALLS",
      "depth": 1,
      "evidence": {
        "relationship_id": "rel:snap1:calls:service.py:main:12:8:helper",
        "source_entity_id": "func:snap1:service.py:main",
        "target_entity_id": "func:snap1:service.py:helper",
        "relationship_type": "CALLS",
        "source_file": "service.py",
        "start_line": 12,
        "end_line": 12,
        "start_column": 8,
        "end_column": 14,
        "extraction_method": "static_symbol_resolution",
        "resolution_status": "deterministic",
        "relationship_nature": "deterministic",
        "confidence": 1.0,
        "snapshot_id": "snap1",
        "metadata": {}
      }
    }
  ]
}
```

---

### `GET /api/v1/entities/{entity_id}/callers`
Retrieves direct incoming callers that invoke the target function or method.

* **Path Parameters**:
  - `entity_id` *(string, required)*: Target function/method ID.
* **Query Parameters**:
  - `snapshot_id` *(string, optional)*: Target snapshot ID.
* **Status Codes**: `200 OK`, `404 Not Found`.

#### Example Response
```json
[
  {
    "caller_id": "func:snap1:handler.py:handle_request",
    "caller_name": "handle_request",
    "caller_type": "Function",
    "caller_file": "handler.py",
    "caller_start_line": 5,
    "call_site_line": 12,
    "call_site_column": 8,
    "relationship_id": "rel:snap1:calls:handler.py:handle_request:12:8:target",
    "confidence": 1.0
  }
]
```

---

### `GET /api/v1/entities/{entity_id}/callees`
Retrieves direct outgoing callees and symbols referenced by the target entity.

* **Path Parameters**:
  - `entity_id` *(string, required)*: Caller entity ID.
* **Query Parameters**:
  - `snapshot_id` *(string, optional)*: Target snapshot ID.
* **Status Codes**: `200 OK`, `404 Not Found`.

#### Example Response
```json
[
  {
    "target_id": "func:snap1:utils.py:format_data",
    "target_name": "format_data",
    "target_type": "Function",
    "relationship_type": "CALLS",
    "target_file": "utils.py",
    "target_start_line": 2,
    "relationship_id": "rel:snap1:calls:handler.py:main:14:4:format_data"
  }
]
```

---

### `GET /api/v1/entities/{entity_id}/hierarchy`
Retrieves superclass and subclass inheritance trees for a class entity.

* **Path Parameters**:
  - `entity_id` *(string, required)*: Class entity ID.
* **Query Parameters**:
  - `snapshot_id` *(string, optional)*: Target snapshot ID.
  - `max_depth` *(int, default 5, max 10)*: Inheritance tree depth.
  - `limit` *(int, default 100)*: Result limit.
* **Status Codes**: `200 OK`, `404 Not Found`.

#### Example Response
```json
{
  "class_id": "class:snap1:models.py:AdminUser",
  "class_name": "AdminUser",
  "snapshot_id": "snap1",
  "direct_parents": [
    {
      "class_id": "class:snap1:models.py:User",
      "class_name": "User",
      "file_path": "models.py",
      "start_line": 1,
      "distance": 1
    }
  ],
  "ancestors": [
    {
      "class_id": "class:snap1:models.py:User",
      "class_name": "User",
      "file_path": "models.py",
      "start_line": 1,
      "distance": 1
    }
  ],
  "direct_children": [],
  "descendants": [],
  "edges": [
    {
      "relationship_id": "rel:snap1:extends:models.py:AdminUser:User",
      "source_id": "class:snap1:models.py:AdminUser",
      "target_id": "class:snap1:models.py:User",
      "relationship_type": "EXTENDS",
      "depth": 1,
      "evidence": {
        "relationship_id": "rel:snap1:extends:models.py:AdminUser:User",
        "source_entity_id": "class:snap1:models.py:AdminUser",
        "target_entity_id": "class:snap1:models.py:User",
        "relationship_type": "EXTENDS",
        "source_file": "models.py",
        "start_line": 10,
        "end_line": 10,
        "extraction_method": "tree_sitter_ast",
        "resolution_status": "resolved",
        "relationship_nature": "deterministic",
        "confidence": 1.0,
        "snapshot_id": "snap1",
        "metadata": {}
      }
    }
  ]
}
```

---

### `GET /api/v1/entities/{entity_id}/impact`
Performs deterministic change impact analysis to identify components potentially affected when modifying the target function, method, class, or module. Traverses reverse incoming dependency relationships (`CALLS`, `IMPORTS`, `EXTENDS`).

> **Deterministic Potential Blast Radius vs Guaranteed Breakage**:
> Results represent *potentially affected components* discovered through statically resolved knowledge graph links. The engine does NOT predict guaranteed runtime breakage or speculative probabilities of failure. Confidence values (0.0 to 1.0) reflect AST extraction certainty (e.g. 1.0 for verified static definitions).

> **Cypher Construction & Execution Characteristics**:
> - **Range Bounds & Parameterization**: Range bounds in variable-length relationship patterns (`*1..{safe_depth}`) are structural Cypher literals clamped strictly to [1, 10] via `clamp_depth()` because Cypher grammar prohibits parameterizing range bounds. All dynamic entity IDs, snapshot IDs, limits (`$max_entities`), and filtering flags (`$deterministic_only`) are strictly parameterized.
> - **Distinct Entity Deduplication**: Deduplication is performed inside Cypher by grouping on `impacted` and selecting the shortest representative path (`head(collect(path))`), ensuring `LIMIT $max_entities` applies to distinct impacted entities, never raw path records.
> - **Stable Tie-Breaking**: Equal-length paths break ties deterministically by ordering `depth ASC, node_ids ASC, rel_ids ASC`, guaranteeing identical representative paths across repeated runs.
> - **Complexity & Memory Profile**: Returned payload size is strictly bounded to $O(K)$ distinct entities ($K \le \text{max\_entities}$). However, candidate path exploration scales with branching factor $b$ and depth $D$ up to $O(b^D)$. Peak DBMS memory is determined by eager aggregation of candidate paths prior to `LIMIT $max_entities`. Target lookup uses B-tree index seek (`NodeUniqueIndexSeek`, $O(\log N)$) rather than full-table `AllNodesScan` ($O(N)$).

* **Path Parameters**:
  - `entity_id` *(string, required, path-encoded)*: Unique snapshot-qualified target entity ID. Supports nested forward slashes (e.g. `func:snap1:pkg/sub/module.py:run`).
* **Query Parameters**:
  - `snapshot_id` *(string, optional)*: Snapshot ID (inferred from entity metadata if omitted).
  - `max_depth` *(int, default 3, min 1, max 10)*: Maximum reverse path length.
  - `max_entities` *(int, default 100, min 1, max 1000)*: Maximum unique impacted entities to return.
  - `relationship_types` *(list/comma-separated, default `CALLS,IMPORTS,EXTENDS`)*: Allowed dependency types.
  - `include_heuristic` *(bool, default false)*: Whether to include inferred/heuristic relationships.
* **Status Codes**:
  - `200 OK`: Impact analysis results with direct, transitive, and heuristic entities, minimum depth, intermediate entities, and representative paths.
  - `400 Bad Request`: Disallowed relationship type or snapshot is not in `completed` state.
  - `404 Not Found`: Target entity or snapshot not found.
  - `422 Unprocessable Content`: `max_depth` or `max_entities` out of valid bounds.

#### Example Response
```json
{
  "target_entity_id": "func:snap_1:auth.py:verify_token",
  "target_name": "verify_token",
  "target_type": "Function",
  "target_file_path": "auth.py",
  "target_start_line": 15,
  "target_end_line": 30,
  "snapshot_id": "snap_1",
  "max_depth_requested": 3,
  "max_depth_reached": 2,
  "total_impacted": 2,
  "direct_impact_count": 1,
  "transitive_impact_count": 1,
  "heuristic_impact_count": 0,
  "direct_entities": [
    {
      "entity_id": "func:snap_1:routes.py:login",
      "name": "login",
      "type": "Function",
      "qualified_name": "login",
      "file_path": "routes.py",
      "start_line": 40,
      "end_line": 65,
      "depth": 1,
      "category": "direct",
      "traversed_relationship_types": ["CALLS"],
      "has_heuristic_edge": false,
      "relationship_nature": "deterministic",
      "resolution_status": "deterministic",
      "representative_path": [
        "func:snap_1:routes.py:login",
        "func:snap_1:auth.py:verify_token"
      ],
      "intermediate_entities": [],
      "evidence": [
        {
          "relationship_id": "rel_call_1",
          "relationship_type": "CALLS",
          "source_entity_id": "func:snap_1:routes.py:login",
          "target_entity_id": "func:snap_1:auth.py:verify_token",
          "source_file": "routes.py",
          "start_line": 48,
          "end_line": 48,
          "start_column": 12,
          "end_column": 30,
          "extraction_method": "tree_sitter_ast",
          "resolution_status": "deterministic",
          "relationship_nature": "deterministic",
          "confidence": 1.0,
          "snapshot_id": "snap_1"
        }
      ]
    }
  ],
  "transitive_entities": [
    {
      "entity_id": "func:snap_1:app.py:main",
      "name": "main",
      "type": "Function",
      "qualified_name": "main",
      "file_path": "app.py",
      "start_line": 10,
      "end_line": 35,
      "depth": 2,
      "category": "transitive",
      "traversed_relationship_types": ["CALLS"],
      "has_heuristic_edge": false,
      "relationship_nature": "deterministic",
      "resolution_status": "deterministic",
      "representative_path": [
        "func:snap_1:app.py:main",
        "func:snap_1:routes.py:login",
        "func:snap_1:auth.py:verify_token"
      ],
      "intermediate_entities": [
        "func:snap_1:routes.py:login"
      ],
      "evidence": [
        {
          "relationship_id": "rel_call_2",
          "relationship_type": "CALLS",
          "source_entity_id": "func:snap_1:app.py:main",
          "target_entity_id": "func:snap_1:routes.py:login",
          "source_file": "app.py",
          "start_line": 20,
          "end_line": 20,
          "confidence": 1.0,
          "snapshot_id": "snap_1"
        },
        {
          "relationship_id": "rel_call_1",
          "relationship_type": "CALLS",
          "source_entity_id": "func:snap_1:routes.py:login",
          "target_entity_id": "func:snap_1:auth.py:verify_token",
          "source_file": "routes.py",
          "start_line": 48,
          "end_line": 48,
          "confidence": 1.0,
          "snapshot_id": "snap_1"
        }
      ]
    }
  ],
  "heuristic_entities": [],
  "all_entities": [
    {
      "entity_id": "func:snap_1:routes.py:login",
      "name": "login",
      "type": "Function",
      "depth": 1,
      "category": "direct"
    },
    {
      "entity_id": "func:snap_1:app.py:main",
      "name": "main",
      "type": "Function",
      "depth": 2,
      "category": "transitive"
    }
  ],
  "edges": [
    {
      "relationship_id": "rel_call_1",
      "relationship_type": "CALLS",
      "source_entity_id": "func:snap_1:routes.py:login",
      "target_entity_id": "func:snap_1:auth.py:verify_token",
      "source_file": "routes.py",
      "start_line": 48,
      "end_line": 48,
      "confidence": 1.0,
      "snapshot_id": "snap_1"
    },
    {
      "relationship_id": "rel_call_2",
      "relationship_type": "CALLS",
      "source_entity_id": "func:snap_1:app.py:main",
      "target_entity_id": "func:snap_1:routes.py:login",
      "source_file": "app.py",
      "start_line": 20,
      "end_line": 20,
      "confidence": 1.0,
      "snapshot_id": "snap_1"
    }
  ]
}
```

---

### `GET /api/v1/traversal/path`
Finds directed dependency paths connecting two entities within depth constraints.

* **Query Parameters**:
  - `start_entity_id` *(string, required)*: Source entity ID.
  - `target_entity_id` *(string, required)*: Destination entity ID.
  - `snapshot_id` *(string, required)*: Target snapshot ID.
  - `relationship_types` *(list of strings, optional)*: Allowed edge types (defaults to `['CALLS']`).
  - `max_depth` *(int, default 5, max 10)*: Maximum path length.
  - `limit` *(int, default 10, max 100)*: Maximum paths to return.
* **Status Codes**: `200 OK`, `400 Bad Request`, `500 Internal Server Error`.

#### Example Response
```json
{
  "start_entity_id": "func:snap1:a.py:src",
  "target_entity_id": "func:snap1:c.py:dst",
  "snapshot_id": "snap1",
  "total_paths_found": 1,
  "shortest_path_length": 2,
  "paths": [
    {
      "start_entity_id": "func:snap1:a.py:src",
      "target_entity_id": "func:snap1:c.py:dst",
      "length": 2,
      "nodes": [
        {"id": "func:snap1:a.py:src", "name": "src", "label": "Function", "depth": 0},
        {"id": "func:snap1:b.py:mid", "name": "mid", "label": "Function", "depth": 1},
        {"id": "func:snap1:c.py:dst", "name": "dst", "label": "Function", "depth": 2}
      ],
      "edges": []
    }
  ]
}
```

---

### `GET /api/v1/traversal/cycles`
Detects cyclic dependency loops (recursion, circular imports, circular inheritance) in canonical form.

* **Query Parameters**:
  - `snapshot_id` *(string, required)*: Target snapshot ID.
  - `relationship_type` *(string, default "CALLS")*: Edge type (`CALLS`, `IMPORTS`, `EXTENDS`).
  - `max_depth` *(int, default 5, max 10)*: Maximum cycle length.
  - `limit` *(int, default 100)*: Maximum cycles to return.
* **Status Codes**: `200 OK`, `400 Bad Request`.

#### Example Response
```json
{
  "snapshot_id": "snap1",
  "relationship_type": "CALLS",
  "total_cycles": 1,
  "has_cycles": true,
  "cycles": [
    {
      "cycle_id": "cycle:func:snap1:a.py:f1->func:snap1:a.py:f2",
      "length": 2,
      "relationship_type": "CALLS",
      "entity_ids": [
        "func:snap1:a.py:f1",
        "func:snap1:a.py:f2",
        "func:snap1:a.py:f1"
      ],
      "edges": []
    }
  ]
}
```

---

## 5. Requirement-to-Code Traceability (Milestone 2.5)

### 5.1 Import Requirements Artifact
* **Endpoint**: `POST /api/v1/repositories/{repository_id}/requirements/import`
* **Status**: `201 Created`
* **Content-Type**: `multipart/form-data` or `application/json`
* **Size Limit**: Maximum 5 MB (`MAX_REQUIREMENT_FILE_SIZE`). Payloads exceeding 5 MB return `413 Content Too Large`.
* **Description**: Ingests, parses, hashes (SHA-256), and stores requirements in Neo4j from JSON, CSV, Markdown, or plain text formats. Re-importing identical content is idempotent; attempting to overwrite a requirement in the same set with conflicting content returns `409 Conflict`.
* **Payload (JSON)**:
```json
{
  "content": "[{\"id\": \"REQ-001\", \"title\": \"Token Auth\", \"description\": \"Authenticate with JWT.\", \"type\": \"security\", \"priority\": \"high\"}]",
  "format": "json",
  "requirement_set_id": "v1.0_release"
}
```
* **Response `201`**:
```json
[
  {
    "id": "req:repo1:v1.0_release:REQ-001",
    "requirement_id": "REQ-001",
    "external_id": "REQ-001",
    "repository_id": "repo1",
    "requirement_set_id": "v1.0_release",
    "title": "Token Auth",
    "description": "Authenticate with JWT.",
    "requirement_type": "security",
    "priority": "high",
    "document_name": "payload.json",
    "document_format": "json",
    "location": "item #1",
    "content_hash": "a4f892c...",
    "created_at": "2026-11-09T18:00:00Z"
  }
]
```
* **Error Status Codes**:
  - `400 Bad Request`: Empty content, malformed syntax, or duplicate requirement key in document.
  - `409 Conflict`: Requirement already exists in the designated requirement set with different content hash.
  - `413 Content Too Large`: Document content exceeds 5 MB.

### 5.2 List Repository Requirements
* **Endpoint**: `GET /api/v1/repositories/{repository_id}/requirements`
* **Query Parameters**:
  * `requirement_set_id` *(optional string)*: Filter by specific specification revision.
* **Response `200`**: Array of `RequirementResponse` objects.

### 5.3 Get Requirement by Identifier
* **Endpoint**: `GET /api/v1/requirements/{requirement_id}`
* **Response `200`**: Detailed requirement artifact with SHA-256 content digest and document provenance. Accepts internal node ID or external requirement key.

### 5.4 Forward Traceability (Requirement to Code)
* **Endpoint**: `GET /api/v1/requirements/{requirement_id}/traceability`
* **Query Parameters**:
  * `snapshot_id` *(string, required)*: Target repository snapshot ID.
* **Response `200`**:
```json
{
  "requirement": { "id": "req:repo1:v1.0_release:REQ-001", "requirement_id": "REQ-001", "external_id": "REQ-001", "..." : "..." },
  "snapshot_id": "snap_123",
  "total_implementations": 1,
  "implementations": [
    {
      "mapping": {
        "id": "map:req_repo1_v1_0_release_REQ-001:func_123:snap_123",
        "status": "verified",
        "mapping_method": "manual",
        "evidence": "Verified by engineering lead",
        "verification_notes": "Meets security acceptance criteria",
        "created_at": "2026-11-09T18:00:00Z",
        "updated_at": "2026-11-09T18:30:00Z",
        "verified_at": "2026-11-09T18:30:00Z",
        "verified_by": "lead_dev"
      },
      "entity_id": "func:snap_123:auth.py:verify_token",
      "entity_name": "verify_token",
      "entity_type": "Function",
      "file_path": "src/auth.py",
      "start_line": 45,
      "end_line": 78
    }
  ]
}
```

### 5.5 Create Implementation Mapping
* **Endpoint**: `POST /api/v1/requirements/{requirement_id}/mappings`
* **Status**: `201 Created`
* **Description**: Links a requirement to a target code entity. Rejects cross-repository mappings, duplicate mappings across (Requirement, Entity, Snapshot), and automatic verification of heuristic mappings.
* **Payload**:
```json
{
  "entity_id": "func:snap_123:auth.py:verify_token",
  "snapshot_id": "snap_123",
  "mapping_method": "manual",
  "status": "proposed",
  "confidence": 1.0,
  "evidence": "Implements token validation routine"
}
```
* **Response `201`**: `RequirementMappingResponse`.
* **Error Status Codes**:
  - `400 Bad Request`: Cross-repository mapping rejected, or attempting to directly create heuristic mapping as `verified`.
  - `404 Not Found`: Target entity not found in snapshot or requirement missing.
  - `409 Conflict`: Mapping already exists between this requirement and entity in this snapshot.

### 5.6 Update Mapping Verification Status
* **Endpoint**: `PATCH /api/v1/mappings/{mapping_id}`
* **Status**: `200 OK`
* **Description**: Promote to VERIFIED, reject to REJECTED, or return to PROPOSED. When transitioning to VERIFIED, `verified_by` reviewer attribution is mandatory.
* **Payload**:
```json
{
  "status": "verified",
  "verified_by": "lead_engineer",
  "evidence": "Reviewed against security acceptance criteria"
}
```
* **Response `200`**: `RequirementMappingResponse`.

### 5.7 Delete Implementation Mapping
* **Endpoint**: `DELETE /api/v1/mappings/{mapping_id}`
* **Status**: `200 OK`
* **Response `200`**:
```json
{
  "deleted": true,
  "mapping_id": "map:req_repo1_v1_0_release_REQ-001:func_123:snap_123"
}
```

### 5.8 Reverse Traceability (Code to Requirements)
* **Endpoint**: `GET /api/v1/entities/{entity_id}/requirements`
* **Query Parameters**:
  * `snapshot_id` *(string, required)*: Target repository snapshot ID.
  * `include_transitive` *(boolean, default true)*: Traverse dependency callers to discover transitively affected requirements.
  * `max_transitive_depth` *(integer, default 3, clamped 1-5)*: Traversal depth limit for dependency callers.
* **Response `200`**:
```json
{
  "entity_id": "func:snap_123:auth.py:verify_token",
  "snapshot_id": "snap_123",
  "total_requirements": 2,
  "direct_requirements_count": 1,
  "transitive_requirements_count": 1,
  "requirements": [
    {
      "requirement": { "requirement_id": "REQ-001", "external_id": "REQ-001", "title": "Token Auth", "..." : "..." },
      "mapping_status": "verified",
      "mapping_method": "manual",
      "is_direct": true,
      "transitive_distance": 0,
      "path_via": []
    },
    {
      "requirement": { "requirement_id": "REQ-005", "external_id": "REQ-005", "title": "Audit Logging", "..." : "..." },
      "mapping_status": "verified",
      "mapping_method": "manual",
      "is_direct": false,
      "transitive_distance": 2,
      "path_via": ["func:snap_123:api.py:login_endpoint"]
    }
  ]
}
```

### 5.9 Traceability Coverage Metrics
* **Endpoint**: `GET /api/v1/snapshots/{snapshot_id}/traceability/coverage`
* **Query Parameters**:
  * `requirement_set_id` *(optional string)*: Scope metrics to a specific requirement set.
* **Formula**:
  $$\text{verified\_coverage\_percentage} = \left(\frac{\text{distinct verified requirements in set}}{\text{total distinct requirements in set}}\right) \times 100.0$$
* **Response `200`**:
```json
{
  "snapshot_id": "snap_123",
  "repository_id": "repo1",
  "total_requirements": 10,
  "verified_mapped_requirements": 8,
  "proposed_mapped_requirements": 1,
  "unmapped_requirements": 1,
  "total_mappings": 9,
  "verified_mappings": 8,
  "proposed_mappings": 1,
  "rejected_mappings": 0,
  "verified_coverage_percentage": 80.0
}
```

---

## 6. Test Intelligence & Traceability Endpoints

### 6.1 List Snapshot Discovered Tests
* **Endpoint**: `GET /api/v1/snapshots/{snapshot_id}/tests`
* **Query Parameters**:
  * `framework` *(optional string)*: Filter by framework (`pytest`, `unittest`, or omit for all).
  * `limit` *(integer, default 100, max 500)*: Maximum number of tests to return.
  * `offset` *(integer, default 0)*: Pagination offset.
* **Response `200`**:
```json
[
  {
    "id": "func:snap_1:tests/test_auth.py:test_login:test_login",
    "name": "test_login",
    "qualified_name": "tests.test_auth.test_login",
    "file_path": "tests/test_auth.py",
    "start_line": 15,
    "end_line": 25,
    "framework": "pytest",
    "discovery_method": "static_ast",
    "class_name": null,
    "snapshot_id": "snap_1"
  }
]
```

### 6.2 Get Verified Test-Mapping Coverage Metrics
* **Endpoint**: `GET /api/v1/snapshots/{snapshot_id}/testing/coverage`
* **Coverage Formula & Eligibility Rules**:
  $$\text{verified\_test\_mapping\_coverage\_percentage} = \left(\frac{\text{code\_entities\_with\_verified\_tests}}{\text{total\_eligible\_code\_entities}}\right) \times 100.0$$
  - **Denominator Eligibility (`total_eligible_code_entities`)**:
    - **Eligible Labels**: Distinct nodes labeled `:Function`, `:Method`, or `:Class`.
    - **Exclusions**:
      - Test artifacts: Any node labeled `:TestCase` is strictly excluded.
      - Test files: Any entity whose file path matches test directories/files (`tests/`, `test/`, `test_*.py`, `*_test.py`, `conftest.py`) is strictly excluded.
      - Organizational entities: `:Module` and `:SourceFile` container nodes are excluded.
      - Fixtures and test helpers: Excluded by test file path pattern and `:TestCase` taxonomy.
    - **Uniqueness**: Each eligible code entity is counted exactly once (`count(n)`).
    - **Snapshot Isolation**: Scoped strictly to `(s:Snapshot {id: $snapshot_id, status: 'completed'})`. Incomplete snapshots are rejected with HTTP 400.
  - **Numerator Criteria (`code_entities_with_verified_tests`)**:
    - Distinct eligible code entities with at least one `VERIFIED` direct incoming `TESTS` relationship (`(t)-[:TESTS {status: 'verified'}]->(c)`).
    - **Exclusions**:
      - `PROPOSED` mappings are strictly excluded.
      - `REJECTED` mappings are strictly excluded.
      - Transitive static reachability (`(t)-[:TESTS]->()-[:CALLS*]->(c)`) does NOT count as a verified direct test mapping.
    - **Uniqueness**: Each verified code entity is counted exactly once (`count(DISTINCT c)`), regardless of how many tests exercise it.
  - **Unmapped Gap Entities (`unmapped_eligible_code_entities`)**:
    - Disjoint partition: $\text{unmapped} = \text{total\_eligible} - \text{verified\_entities}$.
* **Response `200`**:
```json
{
  "snapshot_id": "snap_1",
  "repository_id": "repo_1",
  "discovered_tests_count": 12,
  "proposed_mappings_count": 4,
  "verified_mappings_count": 18,
  "rejected_mappings_count": 0,
  "total_eligible_code_entities": 25,
  "code_entities_with_verified_tests": 18,
  "code_entities_with_proposed_tests": 4,
  "unmapped_eligible_code_entities": 7,
  "total_requirements": 5,
  "requirements_with_verified_tests": 4,
  "verified_test_mapping_coverage_percentage": 72.0,
  "explanation": "Verified test-mapping coverage: 72.0% (18/25 eligible production entities verified)."
}
```

### 6.3 Get Unmapped Production Code Entities
* **Endpoint**: `GET /api/v1/snapshots/{snapshot_id}/testing/unmapped`
* **Query Parameters**:
  * `limit` *(integer, default 50)*: Maximum records.
  * `offset` *(integer, default 0)*: Pagination offset.
* **Response `200`**:
```json
[
  {
    "id": "func:snap_1:src/utils.py:format_date:format_date",
    "name": "format_date",
    "type": "Function",
    "qualified_name": "src.utils.format_date",
    "file_path": "src/utils.py",
    "start_line": 30,
    "end_line": 42,
    "snapshot_id": "snap_1"
  }
]
```

### 6.4 Get Unified Requirement-to-Test Traceability Matrix
* **Endpoint**: `GET /api/v1/snapshots/{snapshot_id}/testing/requirements`
* **Response `200`**:
```json
[
  {
    "requirement": {
      "requirement_id": "REQ-001",
      "title": "User Authentication",
      "priority": "HIGH"
    },
    "implementing_entities": [
      {
        "entity_id": "func:snap_1:src/auth.py:login:login",
        "entity_name": "login",
        "entity_type": "Function",
        "mapping_status": "verified",
        "associated_tests": [
          {
            "id": "func:snap_1:tests/test_auth.py:test_login:test_login",
            "name": "test_login",
            "framework": "pytest",
            "mapping_status": "verified"
          }
        ]
      }
    ]
  }
]
```

### 6.5 Get Tests Associated with a Code Entity
* **Endpoint**: `GET /api/v1/entities/{entity_id:path}/tests`
* **Path Parameters**:
  * `entity_id` *(string path)*: Target code entity ID (supports full IDs with slashes).
* **Query Parameters**:
  * `snapshot_id` *(optional string)*: Target snapshot ID (inferred from entity ID prefix if omitted).
  * `max_depth` *(integer, default 3)*: Transitive search depth for upstream callers.
* **Response `200`**:
```json
{
  "entity_id": "func:snap_1:src/auth.py:login:login",
  "snapshot_id": "snap_1",
  "total_tests": 1,
  "direct_tests_count": 1,
  "indirect_tests_count": 0,
  "tests": [
    {
      "test_entity": {
        "id": "func:snap_1:tests/test_auth.py:test_login:test_login",
        "test_name": "test_login",
        "framework": "pytest",
        "file_path": "tests/test_auth.py",
        "start_line": 15,
        "end_line": 25,
        "snapshot_id": "snap_1",
        "discovery_method": "static_ast"
      },
      "mapping": {
        "id": "map_test:test_login:login:snap_1",
        "test_entity_id": "func:snap_1:tests/test_auth.py:test_login:test_login",
        "code_entity_id": "func:snap_1:src/auth.py:login:login",
        "snapshot_id": "snap_1",
        "status": "verified",
        "mapping_method": "direct_call",
        "evidence": "direct_call"
      },
      "is_direct": true
    }
  ]
}
```
*Note on Terminology*: Indirect tests represent **Transitively Associated Tests (Upstream Callers)** discovered along static dependency paths. In adherence to honest software engineering standards, static reachability is never claimed as dynamic runtime coverage.

### 6.6 Get Single Test Detail & Exercised Targets
* **Endpoint**: `GET /api/v1/tests/{test_entity_id:path}`
* **Query Parameters**:
  * `snapshot_id` *(string, required)*: Snapshot ID.
* **Response `200`**:
```json
{
  "test": {
    "id": "func:snap_1:tests/test_auth.py:test_login:test_login",
    "test_name": "test_login",
    "framework": "pytest",
    "file_path": "tests/test_auth.py",
    "start_line": 15,
    "end_line": 25,
    "snapshot_id": "snap_1",
    "discovery_method": "static_ast"
  },
  "mappings": [
    {
      "test_entity": { ... },
      "mapping": { ... },
      "code_entity_id": "func:snap_1:src/auth.py:login:login",
      "code_entity_name": "login",
      "code_entity_type": "Function",
      "code_entity_file": "src/auth.py",
      "code_entity_start_line": 10,
      "code_entity_end_line": 28,
      "is_direct": true
    }
  ]
}
```

### 6.7 Get Persistent Test Source Code Slice
* **Endpoint**: `GET /api/v1/tests/{test_entity_id:path}/source`
* **Query Parameters**:
  * `snapshot_id` *(string, required)*: Snapshot ID.
  * `context_lines` *(integer, default 5)*: Context lines.
  * `max_lines` *(integer, default 300)*: Truncation limit.
* **Response `200`**: Returns `SourceSliceResult` with line numbers, code content, SHA-256 digest, and `entity_type: "TestCase"`.

### 6.8 Create Test-to-Code Mapping
* **Endpoint**: `POST /api/v1/tests/{test_entity_id:path}/mappings`
* **Request Body**:
```json
{
  "code_entity_id": "func:snap_1:src/auth.py:login:login",
  "snapshot_id": "snap_1",
  "status": "proposed",
  "mapping_method": "manual",
  "confidence": 1.0,
  "evidence": "Manual review of assertion",
  "verified_by": null
}
```
* **Response `201`**: Test-to-code mapping object.
* **Error Responses**:
  * `400 Bad Request`:
    - `VerificationAttributionError`: Mandatory `verified_by` reviewer attribution missing when creating a mapping with `status="verified"`.
    - `HeuristicPromotionError`: Attempting to create a heuristic mapping directly with `status="verified"` without human sign-off.
    - `CrossRepositoryMappingError`: Test and code entity belong to different repositories.
  * `404 Not Found`: Code entity or test entity not found in snapshot.
  * `409 Conflict`: `DuplicateTestMappingError`: Relationship mapping between test and code entity already exists.

### 6.9 Update Test Mapping Review Status
* **Endpoint**: `PATCH /api/v1/test-mappings/{mapping_id}`
* **Request Body**:
```json
{
  "status": "verified",
  "verified_by": "qa_lead",
  "verification_notes": "Audited assertion matches target"
}
```
* **Response `200`**: Updated test mapping object.
* **Error Responses**:
  * `400 Bad Request`: Missing `verified_by` reviewer attribution when updating status to `verified`.
  * `404 Not Found`: Test mapping does not exist.

### 6.10 Delete Test Mapping
* **Endpoint**: `DELETE /api/v1/test-mappings/{mapping_id}`
* **Response `200`**: `{"success": true, "message": "Test mapping deleted"}`.

---

## 7. Deterministic Evidence Retrieval Endpoints (Milestone 3.1)

### 7.1 Retrieve Deterministic Evidence Bundle
Retrieves an immutable, verified, multi-dimensional `EvidenceBundle` connecting code symbols, requirements, dependencies, callers, change impact blast radius, test associations, and persistent source excerpts.

* **Endpoint**: `POST /api/v1/evidence/retrieve`
* **Content-Type**: `application/json`
* **Request Body** (`EvidenceRetrievalRequest`):
  - `target_entity_id` *(string, required)*: Snapshot-qualified entity ID (e.g. `func:snap1:auth.py:login`).
  - `snapshot_id` *(string, optional)*: Target completed snapshot ID (inferred from target entity ID if omitted).
  - `repository_id` *(string, optional)*: Associated repository ID (verified if supplied).
  - `max_depth` *(int, default 3, min 1, max 5)*: Maximum dependency and impact search depth.
  - `max_impacted_entities` *(int, default 50, min 1, max 100)*: Maximum impacted entities to explore.
  - `max_evidence_items` *(int, default 100, min 1, max 300)*: Hard truncation cap for total returned evidence items.
  - `include_heuristic` *(bool, default false)*: Whether to include heuristic/inferred relationships (default strictly deterministic).
  - `include_source_excerpts` *(bool, default true)*: Whether to retrieve persistent original source code excerpts.
  - `max_source_lines_per_excerpt` *(int, default 100, min 10, max 200)*: Window line limit for source excerpt slicing.
* **Status Codes**:
  - `200 OK`: Structured `EvidenceBundle` returned.
  - `400 Bad Request`: Snapshot is not completed, or validation failed.
  - `404 Not Found`: Target entity or snapshot does not exist.
  - `422 Unprocessable Content`: Request parameters violated validation bounds.
  - `500 Internal Server Error`: Unexpected retrieval error.

#### Semantic Evidence Taxonomy (`EvidenceType`)
Classifies gathered facts into **13 discrete evidence types**:
1. `target_entity`: The focal code component being analyzed.
2. `direct_dependency`: Outgoing AST calls, imports, or extensions.
3. `caller`: Incoming direct callers invoking the target.
4. `related_class`: Class containment or class hierarchy context.
5. `requirement_verified`: Direct human-verified requirement implementation link.
6. `requirement_proposed`: Direct proposed requirement implementation link.
7. `requirement_transitive`: Transitively associated requirement via dependency hops.
8. `test_direct_verified`: Direct human-verified test exercising the target.
9. `test_direct_proposed`: Direct static test calling the target (pending verification).
10. `test_transitive`: Test transitively associated via upstream callers.
11. `impact_direct`: Direct dependent entity in change blast radius (depth 1).
12. `impact_transitive`: Transitive dependent entity in change blast radius (depth $\ge 2$).
13. `source_excerpt`: Cryptographically verified persistent source code excerpt.

#### Monotonic 11-Tier Ranking Hierarchy
All gathered evidence items are deterministically sorted by `EvidenceRanker` using stable 4-element tie-breaking `(tier, sub_tier, primary_tie_breaker, item.id)`. Ranking reflects architectural directness, verification provenance, and graph proximity without claiming semantic relevance or probability of correctness:
1. **Tier 1 (`target_entity`)**: Target entity declaration and coordinates.
2. **Tier 2 (`requirement_verified`)**: Direct human-verified software requirements.
3. **Tier 3 (`test_direct_verified`)**: Direct human-verified test cases.
4. **Tier 4 (`direct_dependency`)**: Direct AST outgoing calls, imports, and inheritance.
5. **Tier 5 (`caller`)**: Direct AST incoming callers.
6. **Tier 6 (`impact_direct`)**: Direct change impact blast radius (depth 1).
7. **Tier 7 (`requirement_proposed`, `test_direct_proposed`)**: Proposed requirement and test links pending review.
8. **Tier 8 (`impact_transitive`)**: Transitive change impact blast radius (depth $\ge 2$).
9. **Tier 9 (`test_transitive`, `requirement_transitive`)**: Transitively associated tests (upstream callers) and requirements.
10. **Tier 10 (`source_excerpt`)**: Cryptographically verified persistent source code excerpts.
11. **Tier 11 (Heuristic / Inferred)**: Inferred mappings (omitted by default unless `include_heuristic=True`).

#### Dependency-Aware Truncation & Integrity Invariants
- Whenever total items exceed `max_evidence_items`, post-ranking synchronization ensures:
  - Every relationship retained in `dependency_relationships` has both `source_id` and `target_id` present in `code_entities`.
  - Every retained impact path has all its intermediate entities present in `code_entities`.
  - Sub-collections (`requirements`, `tests`, `dependency_relationships`, `source_excerpts`) contain only items that survived ranking truncation.
  - The returned bundle explicitly indicates `is_truncated: true` and includes detailed `truncation_reasons`.

#### Frontend Client & Evidence Explorer Integration
- `public/api.js` provides `window.GraphTraceAPI.retrieveEvidence(payload)` for executing evidence retrieval calls from the browser.
- The dedicated **Evidence Explorer** view (`public/app.js` -> `evidencePage()`) and Node Inspector "Evidence" tab render the returned bundle into 7 inspectable panels with distinct certainty badges, truncation indicators, and bidirectional graph/source navigation (Milestone 3.2).

#### Example Request
```json
{
  "target_entity_id": "func:snap1:auth_service.py:authenticate_user",
  "snapshot_id": "snap1",
  "include_heuristic": false,
  "include_source_excerpts": true,
  "max_depth": 3,
  "max_evidence_items": 50
}
```

#### Example Response
```json
{
  "request_id": "ev_req_78a1bc490f23",
  "repository_id": "repo:auth_service",
  "snapshot_id": "snap1",
  "target_entity_id": "func:snap1:auth_service.py:authenticate_user",
  "target_entity": {
    "entity_id": "func:snap1:auth_service.py:authenticate_user",
    "name": "authenticate_user",
    "entity_type": "Function",
    "file_path": "auth_service.py",
    "start_line": 5,
    "end_line": 15,
    "role": "target"
  },
  "requirements": [
    {
      "requirement_id": "req:repo:auth_service:reqset_1:REQ-AUTH-01",
      "external_id": "REQ-AUTH-01",
      "title": "Secure User Authentication",
      "priority": "high",
      "status": "approved",
      "is_direct": true,
      "distance": 0,
      "mapping_status": "verified",
      "mapping_method": "manual"
    }
  ],
  "code_entities": [
    {
      "entity_id": "func:snap1:auth_service.py:authenticate_user",
      "name": "authenticate_user",
      "entity_type": "Function",
      "file_path": "auth_service.py",
      "start_line": 5,
      "end_line": 15,
      "role": "target"
    },
    {
      "entity_id": "func:snap1:auth_service.py:hash_password",
      "name": "hash_password",
      "entity_type": "Function",
      "file_path": "auth_service.py",
      "start_line": 1,
      "end_line": 3,
      "role": "callee"
    }
  ],
  "dependency_relationships": [
    {
      "id": "rel_auth_hash",
      "source_id": "func:snap1:auth_service.py:authenticate_user",
      "target_id": "func:snap1:auth_service.py:hash_password",
      "relationship_type": "CALLS",
      "certainty": "deterministic",
      "confidence": 1.0,
      "call_line": 7
    }
  ],
  "impact_summary": {
    "total_impacted": 1,
    "direct_impacted_count": 1,
    "transitive_impacted_count": 0,
    "max_depth_reached": 1
  },
  "tests": [
    {
      "test_entity_id": "func:snap1:tests/test_auth.py:test_login_success",
      "test_name": "test_login_success",
      "framework": "pytest",
      "file_path": "tests/test_auth.py",
      "start_line": 10,
      "end_line": 20,
      "mapping_status": "verified",
      "mapping_method": "direct_call",
      "is_direct": true
    }
  ],
  "source_excerpts": [
    {
      "entity_id": "func:snap1:auth_service.py:authenticate_user",
      "file_path": "auth_service.py",
      "start_line": 2,
      "end_line": 18,
      "target_start_line": 5,
      "target_end_line": 15,
      "total_file_lines": 35,
      "content": "def authenticate_user(username: str, pwd: str) -> bool:\n    hashed = hash_password(pwd)\n    return username == 'admin' and hashed == 'hash_secret'\n",
      "source_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      "is_truncated": false,
      "encoding": "utf-8"
    }
  ],
  "items": [
    {
      "id": "ev:target:func:snap1:auth_service.py:authenticate_user",
      "evidence_type": "target_entity",
      "source_entity_id": "func:snap1:auth_service.py:authenticate_user",
      "file_path": "auth_service.py",
      "start_line": 5,
      "end_line": 15,
      "verification_status": "not_applicable",
      "certainty": "deterministic",
      "confidence": 1.0,
      "explanation": "Target Function 'authenticate_user' defined in auth_service.py:5-15.",
      "rank": 1
    }
  ],
  "statistics": {
    "total_items": 5,
    "deterministic_count": 4,
    "human_verified_count": 1,
    "heuristic_count": 0,
    "requirements_count": 1,
    "tests_count": 1,
    "dependencies_count": 1,
    "impacted_count": 1,
    "source_excerpts_count": 1,
    "total_source_lines": 17,
    "retrieval_duration_ms": 1.45
  },
  "warnings": [],
  "missing_evidence": [],
  "is_truncated": false,
  "truncation_reasons": [],
  "created_at": "2026-11-10T15:00:00Z"
}
```

---

## 8. Bring Your Own API Key (BYOK) Multi-Provider LLM Integration (`/api/v1/llm`)

Enables users to connect their own LLM providers (OpenAI, Google Gemini, Anthropic Claude, or Generic OpenAI-compatible endpoints) to generate natural language explanations grounded in deterministic evidence bundles with citation validation.

### 8.1 List Supported Providers & Model Presets
* **Method & Endpoint**: `GET /api/v1/llm/providers`
* **Summary**: Returns metadata, docs links, and recommended default models for all supported LLM providers.
* **Status Codes**: `200 OK`

### 8.2 Get Provider Configuration Status
* **Method & Endpoint**: `GET /api/v1/llm/providers/status`
* **Summary**: Returns active provider configuration status. API keys are strictly write-only and returned only as masked previews (`sk-...1234`).
* **Status Codes**: `200 OK`

### 8.3 Discover Available Models from Provider
* **Method & Endpoint**: `GET /api/v1/llm/providers/models`
* **Summary**: Queries the provider's `/models` endpoint to dynamically list accessible model IDs.
* **Query Parameters**:
  - `provider_type` (string, optional): Provider identifier (defaults to active configured provider).
  - `base_url` (string, optional): Base URL for generic OpenAI-compatible providers.
* **Status Codes**:
  - `200 OK`: List of discovered models (`[{"id": "gpt-4o", "display_name": "GPT-4o", "description": "..."}]`).
  - `400 Bad Request`: Provider not configured or invalid parameters.
  - `502 Bad Gateway`: Upstream provider returned an error.

### 8.4 Configure Provider Credentials
* **Method & Endpoint**: `POST /api/v1/llm/providers/configure`
* **Summary**: Stores provider type, API key, model, and optional base URL in volatile process memory only. Never written to disk or Neo4j. Enforces atomic updates (invalid input preserves existing valid configuration) and rejects cross-provider key reuse when `KEEP_EXISTING` is used.
* **Request Body**:
```json
{
  "provider_type": "openai",
  "api_key": "sk-proj-...",
  "model": "gpt-4o",
  "base_url": null,
  "timeout_seconds": 30.0
}
```
* **Status Codes**:
  - `200 OK`: Provider successfully configured in RAM.
  - `400 Bad Request`: Disallowed SSRF URL, missing base URL for generic provider, cross-provider key reuse attempt, or invalid parameter.

### 8.5 Clear Provider Credentials
* **Method & Endpoint**: `DELETE /api/v1/llm/providers/configure`
* **Summary**: Purges active provider credentials and resets memory state.
* **Status Codes**: `200 OK`

### 8.6 Test Provider Connectivity
* **Method & Endpoint**: `POST /api/v1/llm/providers/test`
* **Summary**: Sends a lightweight ping request using active or supplied credentials. Note: This executes an external API request on the user's account.
* **Status Codes**:
  - `200 OK`: Test result with latency in ms.
  - `400 Bad Request`: Provider not configured or invalid test parameters.

### 8.7 Generate Grounded Entity Explanation
* **Method & Endpoint**: `POST /api/v1/llm/explain`
* **Summary**: Retrieves the deterministic `EvidenceBundle` for the target entity, builds a bounded prompt, queries the configured LLM, and verifies citation referential integrity (ensuring cited IDs exist in the bundle without manufacturing fallback citations).
* **Request Body**:
```json
{
  "target_entity_id": "func:snap_1:auth_service.py:authenticate_user",
  "snapshot_id": "snap_1",
  "question": "How does this function authenticate requests and what tests verify it?",
  "max_depth": 3,
  "max_evidence_items": 60,
  "include_heuristic": false,
  "include_source_excerpts": true,
  "max_output_tokens": 4096
}
```
* **Response Schema**:
```json
{
  "target_entity_id": "func:snap_1:auth_service.py:authenticate_user",
  "snapshot_id": "snap_1",
  "repository_id": "repo_1",
  "retrieval_request_id": "req-evidence-001",
  "question": "How does this function authenticate requests and what tests verify it?",
  "summary": "The authenticate_user function verifies JWT bearer tokens against user credentials.",
  "claims": [
    {
      "claim_text": "Implements REQ-AUTH-001 with verified human review.",
      "cited_evidence_ids": ["ev-2"],
      "grounding_status": "grounded",
      "validation_notes": []
    },
    {
      "claim_text": "Exercised directly by unit test test_authenticate_valid_token.",
      "cited_evidence_ids": ["ev-3"],
      "grounding_status": "grounded",
      "validation_notes": []
    }
  ],
  "unsupported_notes": null,
  "model_used": "openai:gpt-4o",
  "provider_used": "openai",
  "total_citations": 2,
  "grounded_claims_count": 2,
  "flagged_claims_count": 0,
  "token_usage": {
    "prompt_tokens": 420,
    "completion_tokens": 115,
    "total_tokens": 535
  },
  "latency_ms": 1120.4,
  "source_excerpts_transmitted": true,
  "created_at": "2026-11-10T15:00:00Z"
}
```
* **Status Codes**:
  - `200 OK`: Grounded explanation generated and citations verified.
  - `400 Bad Request`: No provider configured or snapshot not completed.
  - `401 Unauthorized`: Provider rejected API key.
  - `404 Not Found`: Target entity or snapshot does not exist.
  - `429 Too Many Requests`: Provider rate limit exceeded.
  - `502 Bad Gateway`: Provider returned malformed output.
  - `504 Gateway Timeout`: Provider request timed out.

---

## 9. Centralized Error Responses

All error responses return a uniform schema with no credential leakage:

```json
{
  "error": "ErrorClass",
  "detail": "Explanatory human-readable message",
  "code": "ERROR_CODE_STRING",
  "raw_entry_count": 13358,
  "accepted_file_count": 5001,
  "max_archive_entries": 100000,
  "max_accepted_files": 5000,
  "ignored_by_reason": {
    "ignored directory '.git'": 8357
  },
  "recommendation": "Exclude generated or dependency directories (e.g. node_modules, .git, .venv, target, build, dist) before archiving."
}
```
*(Diagnostic fields `raw_entry_count`, `accepted_file_count`, `max_archive_entries`, `max_accepted_files`, `ignored_by_reason`, and `recommendation` are populated when extraction or archive safety limits are violated).*

### Standard Error Codes
| Code | HTTP Status | Description |
| :--- | :---: | :--- |
| `HTTP_400` | 400 | Malformed query or client request. |
| `INVALID_ARGUMENT` | 400 | Parameter boundary violation or unallowed relationship type. |
| `PATH_SECURITY_VIOLATION` | 400 | Archive entry attempted directory traversal or absolute path escape. |
| `ZIP_EXTRACTION_ERROR` | 400 | Archive extraction violated size limits or contained unsafe links. |
| `HTTP_404` | 404 | Target snapshot or entity was not found. |
| `REQUEST_VALIDATION_ERROR`| 422 | Request body or query parameter failed Pydantic schema validation. |
| `DATABASE_UNAVAILABLE` | 503 | Neo4j service is unreachable or disconnected. |
| `DATABASE_QUERY_ERROR` | 500 | Cypher transaction or query execution failed. |
| `INTERNAL_SERVER_ERROR` | 500 | Unexpected internal application failure. |

---

## 10. Frontend Static Asset Serving

The FastAPI application mounts the `public/` directory at `/` with `html=True` as a fallback static mount, mounted strictly after the `/api/v1` routes and Swagger docs endpoints.

* `GET /`: Serves `public/index.html` (the GraphTrace AI UI).
* `GET /styles.css`: Serves CSS styles and theme definitions.
* `GET /api.js`: Serves the centralized zero-dependency vanilla JS client (`window.GraphTraceAPI`).
* `GET /app.js`: Serves the UI controller and canvas renderer (`window.GraphTraceApp`).

