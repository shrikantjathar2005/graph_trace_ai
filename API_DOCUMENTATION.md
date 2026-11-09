# GraphTrace AI — API Documentation

This document describes the REST API endpoints provided by the GraphTrace AI backend.

All endpoints adhere to standard HTTP status codes and return responses in standard JSON format.

Base URL: `http://localhost:8000/api/v1`

---

## 1. Health & System Status

### `GET /health`
Returns system status, database connection state, and active snapshot information.

**Response:** `200 OK`
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "neo4j_connected": true,
  "timestamp": "2026-11-09T12:00:00Z"
}
```

---

## 2. Ingestion & Project Management (`Member 1 & 2`)

### `POST /projects/ingest`
Uploads a repository ZIP file for static analysis and Knowledge Graph population.

* **Content-Type**: `multipart/form-data`
* **Parameters**:
  - `file`: ZIP archive of the source code and artifacts
  - `project_name`: Name identifier for the project

**Response:** `202 Accepted`
```json
{
  "project_id": "proj_123",
  "snapshot_id": "snapshot_proj_123_20261109",
  "status": "processing",
  "message": "Repository uploaded. Ingestion and AST parsing queued."
}
```

### `GET /projects/{project_id}/manifest`
Retrieves the file manifest of the latest snapshot, detailing indexed files, skipped files, and unsupported formats.

**Response:** `200 OK`
```json
{
  "snapshot_id": "snapshot_proj_123_20261109",
  "total_files": 42,
  "indexed_files": 38,
  "skipped_files": [
    {"path": "package-lock.json", "reason": "Ignored dependency lockfile"},
    {"path": ".env", "reason": "Security rule: credential/env file ignored"}
  ]
}
```

---

## 3. Knowledge Graph Exploration (`Member 2`)

### `GET /graph/nodes`
Searches for nodes in the Knowledge Graph by label, name, or source path.

* **Query Parameters**:
  - `snapshot_id` *(required)*
  - `label` *(optional, e.g. `Class`, `Function`, `Requirement`)*
  - `query` *(optional search string)*

**Response:** `200 OK`
```json
{
  "nodes": [
    {
      "id": "func:snapshot1:auth/jwt.py:TokenManager:verify_token",
      "label": "Function",
      "name": "verify_token",
      "source_file": "auth/jwt.py",
      "start_line": 45,
      "end_line": 62
    }
  ]
}
```

### `GET /graph/neighbors/{node_id}`
Returns all incoming and outgoing relationships for a specific node, including line coordinates and provenance.

**Response:** `200 OK`
```json
{
  "node_id": "func:snapshot1:auth/jwt.py:TokenManager:verify_token",
  "outgoing_edges": [
    {
      "type": "CALLS",
      "target_id": "func:snapshot1:auth/crypto.py:decode_jwt",
      "provenance": {
        "source_file": "auth/jwt.py",
        "start_line": 52,
        "end_line": 52,
        "extraction_method": "tree_sitter_ast",
        "nature": "deterministic",
        "confidence": 1.0
      }
    }
  ],
  "incoming_edges": [
    {
      "type": "TESTED_BY",
      "source_id": "test:snapshot1:tests/test_auth.py:test_verify_token_valid",
      "provenance": {
        "source_file": "tests/test_auth.py",
        "start_line": 15,
        "end_line": 28,
        "extraction_method": "ast_assertion_analysis",
        "nature": "deterministic",
        "confidence": 0.95
      }
    }
  ]
}
```

---

## 4. Traceability & Reasoning (`Member 3`)

### `GET /traceability/requirement/{req_id}`
Traces a requirement node through to its implementing classes/functions, validating tests, and linked documentation.

**Response:** `200 OK`
```json
{
  "requirement_id": "req:snapshot1:REQ-AUTH-01",
  "title": "JWT Authentication Support",
  "trace_path": [
    {
      "step": 1,
      "relationship": "IMPLEMENTS_REQUIREMENT",
      "nature": "inferred",
      "confidence": 0.88,
      "entity": {
        "id": "class:snapshot1:auth/jwt.py:TokenManager",
        "type": "Class",
        "file": "auth/jwt.py",
        "start_line": 12,
        "end_line": 85
      }
    },
    {
      "step": 2,
      "relationship": "TESTED_BY",
      "nature": "deterministic",
      "confidence": 1.0,
      "entity": {
        "id": "test:snapshot1:tests/test_auth.py:test_token_flow",
        "type": "TestCase",
        "file": "tests/test_auth.py",
        "start_line": 10,
        "end_line": 35
      }
    }
  ]
}
```

### `POST /impact-analysis`
Calculates potential upstream and downstream impact when modifying a specified symbol or file.

* **Request Body**:
```json
{
  "snapshot_id": "snapshot_proj_123_20261109",
  "target_node_id": "func:snapshot1:auth/jwt.py:TokenManager:verify_token",
  "depth": 3
}
```

**Response:** `200 OK`
```json
{
  "target": "verify_token",
  "risk_score": "MEDIUM",
  "affected_nodes_count": 4,
  "affected_callers": [
    {"id": "func:snapshot1:api/routes.py:login_endpoint", "file": "api/routes.py", "line": 40}
  ],
  "affected_tests": [
    {"id": "test:snapshot1:tests/test_auth.py:test_verify_token_valid", "file": "tests/test_auth.py"}
  ],
  "graph_traversal_path": "verify_token <- [CALLS] - login_endpoint"
}
```

### `POST /assistant/ask`
Asks an explainable question to the GraphTrace AI reasoning engine. Context is retrieved via GraphRAG, with strict citation of line numbers and nodes.

* **Request Body**:
```json
{
  "snapshot_id": "snapshot_proj_123_20261109",
  "question": "Where is token verification handled and what calls it?"
}
```

**Response:** `200 OK`
```json
{
  "answer": "Token verification is handled by `verify_token` in `auth/jwt.py` (lines 45-62). It is called by `login_endpoint` in `api/routes.py` (line 40) and tested in `tests/test_auth.py` (lines 15-28).",
  "citations": [
    {
      "node_id": "func:snapshot1:auth/jwt.py:TokenManager:verify_token",
      "source_file": "auth/jwt.py",
      "start_line": 45,
      "end_line": 62
    }
  ],
  "subgraph_nodes": ["func:snapshot1:auth/jwt.py:TokenManager:verify_token", "func:snapshot1:api/routes.py:login_endpoint"]
}
```
