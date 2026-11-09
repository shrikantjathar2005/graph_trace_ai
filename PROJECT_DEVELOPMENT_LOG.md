# GraphTrace AI — Project Development Log

## Project Status

Current Milestone: M1 — Repository Intelligence  
Status: In Progress (Task 1 Complete)  
Budget Constraint: ₹0 (Zero-Cost Policy strictly enforced)  
Last Updated: 09 November 2026  

---

## Development History

### Entry 003 — Milestone 1 (Task 1): Repository Ingestion Engine & Snapshot Manifest
Date: 09 November 2026  
Status: Completed  
Objective:
Implement secure repository ingestion for ZIP archives and directories, noise filtering, secret and binary detection, streaming SHA-256 calculation, and Pydantic snapshot manifests under local storage.

Work Completed:
- Implemented `IngestionConfig`, `FileEntry`, `SnapshotManifest`, `FileStatus`, and `FileClassification` domain models in `src/domain/models.py`.
- Implemented `BinaryDetector` (null bytes & extensions), `SecretDetector` (credentials, private keys, tokens), and `PathSanitizer` (zip-slip prevention) in `src/infrastructure/security.py`.
- Implemented `SecureZipExtractor` in `src/services/zip_extractor.py` with streaming extraction, archive size limits, max file count checks, compression ratio zip-bomb guards, and traversal containment.
- Implemented `IngestionService` in `src/services/ingestion.py` supporting both ZIP archive extraction and internal directory walking, noise pruning (`.git`, `node_modules`, `.venv`, `.DS_Store`), file classification, and streaming SHA-256 hashing.
- Authored 19 comprehensive unit tests covering security, extraction guards, and ingestion across `tests/unit/`.
- Verified test suite: 19/19 passing tests in 0.39s.

Files Created:
- src/domain/models.py
- src/infrastructure/config.py
- src/infrastructure/security.py
- src/services/zip_extractor.py
- src/services/ingestion.py
- requirements.txt
- tests/conftest.py
- tests/unit/test_security.py
- tests/unit/test_zip_extractor.py
- tests/unit/test_ingestion.py

Technical Decisions:
- Clean Architecture separation: domain models are independent of storage or framework logic.
- Streaming file I/O: chunks of 64KB used for extraction and SHA-256 calculation to avoid loading entire repositories into memory.
- Pre-filtering noise directories: in-place pruning in `os.walk` avoids descending into deep vendor trees (`node_modules`, `.git`).

Testing:
- 19 automated unit tests verifying safe extraction, path traversal blocking, zip-bomb rejection, secret detection, binary filtering, and manifest generation.

Pending for M1:
- Task 2: Tree-sitter AST parsing for Python symbols and line coordinates.
- Task 3: Neo4j schema initialization and batch persistence.
- Task 4: Traceability and traversal query service.

---

### Entry 002 — Zero-Cost Development Policy & Governance
Date: 09 November 2026  
Status: Completed  
Objective:
Formulate and enforce the mandatory ₹0 Zero-Cost Development Policy across the entire technology stack.

Work Completed:
- Codified Zero-Cost Policy in `decisions/0002-zero-cost-development-policy.md` (ADR 0002).
- Established local-first infrastructure stack: Python, FastAPI, Neo4j Community (local/Docker), Ollama (local open-weight LLMs).
- Created `CHANGELOG.md` following Keep a Changelog standards.
- Updated `ARCHITECTURE.md`, `DEVELOPMENT_GUIDE.md`, and `README.md` to reflect local-first zero-cost constraints.
- Established strict dependency and licensing audit criteria before introducing new packages.

Technical Decisions:
- Knowledge Graph: Local Neo4j Community Edition (free) over managed paid cloud databases.
- AI Reasoning: Local Ollama runtime (free, open-weights) with pluggable provider interface over proprietary paid APIs.

Testing:
- Policy documentation and dependency guidelines validated against approved zero-cost stack.

---

### Entry 001 — Project Initialization
Date: 09 November 2026  
Status: Completed  
Objective:
Establish the project development environment and engineering standards.

Work Completed:
- Extracted existing Hatchable frontend source (`public/`).
- Initialized Git repository on `main`.
- Created project architecture documentation.
- Defined Modular Monolith architecture.
- Created Neo4j schema documentation.
- Established coding standards.

Files Created:
- ARCHITECTURE.md
- DATABASE_SCHEMA.md
- MODULE_GUIDE.md
- DEVELOPMENT_GUIDE.md
- decisions/0001-engineering-standards-and-architecture.md

Technical Decisions:
Selected Modular Monolith with Clean Architecture.

Reason:
Provides separation of concerns without unnecessary microservice complexity.

Testing:
Git repository initialization verified.

Pending:
- Implement repository ingestion and noise filtering.
- Integrate Tree-sitter for Python AST parsing.
- Establish local Neo4j connection and batch persistence.
- Connect local Ollama instance for grounded explanations.

Next Milestone:
M1 — Repository Intelligence.
