# GraphTrace AI — Project Development Log

## Project Status

Current Milestone: M1 — Repository Intelligence  
Status: In Progress (Task 1 & Task 2 Complete)  
Budget Constraint: ₹0 (Zero-Cost Policy strictly enforced)  
Last Updated: 09 November 2026  

---

## Development History

### Entry 006 — Quality Audit & Hardening: Tree-sitter Python Parser
Date: 09 November 2026  
Status: Completed  
Objective:
Perform focused quality audit and hardening of the Tree-sitter Python parser: fix method-nested function misclassification, enforce accurate inclusive line spans, add stable logical symbol keys alongside snapshot entity IDs, support PEP 263 source encodings, prevent local call resolution on shadowed parameters, and resolve pytest warnings.

Audit Findings & Refactorings:
1. Method-Nested Functions Misclassification (High): Inner functions defined inside class methods were incorrectly classified as class methods. Refactored `PythonAstVisitor` to track immediate parent scope; functions inside methods are now correctly extracted as `ExtractedFunction` with `is_nested=True` and qualified name `<Class>.<method>.<locals>.<fn>`.
2. Nested Classes Inside Functions: Functions declaring local classes now produce qualified names like `<func>.<locals>.<Class>`.
3. Inclusive Line Coordinate Accuracy: Calculated line spans so that nodes ending at column 0 of a newline correctly map to the previous row's inclusive 1-based line number.
4. Stable Logical Symbol Keys vs Snapshot IDs: Added `symbol_key` (`class:<file>:<qualname>`, `func:<file>:<qualname>`) to enable cross-snapshot node matching while preserving snapshot-specific `entity_id`.
5. PEP 263 Source Encodings: Added `tokenize.detect_encoding` normalization in `PythonAstParser` to support non-UTF-8 encodings (e.g. ISO-8859-1 / Latin-1) without character corruption.
6. Local Call Resolution on Shadowed Parameters: Prevented call site target resolution when a parameter in the caller's scope shadows the target function name.
7. CST vs AST Terminology: Clarified across docstrings that Tree-sitter outputs a Concrete Syntax Tree (CST) while our visitor extracts an Abstract Syntax Tree (AST) domain representation.
8. Pytest Warning Resolution: Caught expected `zipfile.ZipFile` duplicate name warning via `pytest.warns(UserWarning)` in test fixture.

Testing & Results:
- Expanded test suite from 44 to 49 unit and integration tests (+5 new regression tests).
- 49/49 tests passing in 0.23s with 0 warnings.

---

### Entry 005 — Milestone 1 (Task 2): Tree-sitter Python AST Intelligence Parser
Date: 09 November 2026  
Status: Completed  
Objective:
Build a Python AST extraction engine using Tree-sitter and integrate it with the Repository Ingestion Engine. Extract classes, functions, methods, imports, and syntactic call sites with exact 1-indexed coordinates and deterministic entity identifiers without executing code.

Work Completed:
- Performed Zero-Cost audit and verified MIT licenses for `tree-sitter` (0.26.0) and `tree-sitter-python` (0.25.0) on Python 3.14 on macOS Apple Silicon. Recorded in `requirements.txt`.
- Created domain models in `src/parsers/models.py`: `ExtractedClass`, `ExtractedFunction`, `ExtractedMethod`, `ExtractedImport`, `ExtractedCallSite`, `ParsingError`, `ParsedFileResult`, and `RepositoryExtractionResult` with immutable tuples.
- Implemented `LanguageParser` interface and `ParsingOrchestrator` in `src/parsers/base.py`, consuming `SnapshotManifest` as the input boundary.
- Implemented `PythonAttributeExtractor` in `src/parsers/python/extractors.py` extracting docstrings, decorators, parameters, return type annotations, method types (`instance`, `classmethod`, `staticmethod`, `property`), and call types (`direct`, `attribute`, `constructor`, `nested`).
- Implemented `PythonAstVisitor` in `src/parsers/python/visitors.py` traversing Tree-sitter CSTs, maintaining lexical scope stacks, converting 0-based row coordinates to 1-based line spans, generating deterministic entity IDs, and performing local syntactic call target resolution.
- Implemented `PythonAstParser` in `src/parsers/python/parser.py` supporting empty files, syntax error recovery, and unicode sources.
- Authored 13 new unit and integration tests across `tests/unit/test_python_parser.py` and `tests/unit/test_parsing_orchestrator.py`.
- Verified test suite: 44/44 passing tests in 0.26s.

Files Created:
- src/parsers/__init__.py
- src/parsers/models.py
- src/parsers/base.py
- src/parsers/python/__init__.py
- src/parsers/python/extractors.py
- src/parsers/python/visitors.py
- src/parsers/python/parser.py
- tests/unit/test_python_parser.py
- tests/unit/test_parsing_orchestrator.py

Technical Decisions:
- Tree-sitter: Selected for fast, incremental, non-executing concrete syntax tree parsing with built-in error node recovery.
- Deterministic Entity IDs: Composite keys (`type:snapshot:file:qualname`) independent of line numbers so line shifts don't invalidate identity.
- Syntactic call sites: Recorded without inventing full call graphs; local calls are tagged `resolved_local` if matching symbols in file scope, otherwise `unresolved`.

Testing:
- 44 automated unit tests covering classes, inheritance, static/class/property methods, async functions, nested functions, decorators, parameters, return annotations, imports/aliases, call sites, unicode, and snapshot manifest integration.

Pending for M1:
- Task 3: Neo4j schema initialization and batch persistence.
- Task 4: Traceability and traversal query service.

---

### Entry 004 — Security & Reliability Audit: Repository Ingestion Engine
Date: 09 November 2026  
Status: Completed  
Objective:
Perform a comprehensive security and reliability audit of the Repository Ingestion Engine, address vulnerabilities, enforce path security, prevent duplicate/collision attacks, guarantee snapshot reproducibility, and enforce model immutability.

Audit Findings & Vulnerabilities Identified:
1. PathSanitizer Sanitization Flaw (High): Stripped leading slashes and drive letters instead of rejecting absolute, Windows drive, or UNC paths.
2. Silent File Overwrites via Duplicate Archive Entries (High): ZIP extractor allowed duplicate entries or normalized path collisions to overwrite files.
3. Unsafe Symbolic Links (High): Symlinks in ZIP entries or repository directories could potentially reference locations escaping the extraction root.
4. Header-Spoofed File Size Limits (Medium): Single file size was validated only against ZIP headers; malicious archives could spoof headers and stream large files.
5. Non-Deterministic Manifest Fingerprinting (Medium): SnapshotManifest lacked an overall content hash independent of timestamps and host filesystem paths.
6. Mutable Pydantic Collections (Low): Model collections used mutable `List[T]`, allowing unintended in-place mutation.

Changes Implemented:
- `src/infrastructure/security.py`: Hardened `PathSanitizer` to strictly reject absolute paths (`/`), Windows drive paths (`C:`), UNC network shares (`\\`), and directory traversal. Documented secret detection heuristic limitations.
- `src/services/zip_extractor.py`: Added duplicate entry detection, normalized-path collision detection, symlink rejection via POSIX mode bits (`stat.S_ISLNK`), and streaming byte checks guarding against header-spoofed individual and cumulative file sizes.
- `src/services/ingestion.py`: Added unsafe symlink pruning for directory walks and file evaluation (`is_relative_to(root_path)`). Deterministically sorted manifest entries and computed canonical `content_hash`.
- `src/domain/models.py`: Converted all collections in `IngestionConfig` and `SnapshotManifest` to immutable `Tuple[T, ...]`. Added `content_hash` field to `SnapshotManifest`.

Testing & Results:
- Expanded test suite from 19 to 31 tests (+12 new security tests).
- Added regression tests for UNC shares, Windows drives, POSIX absolute paths, duplicate archive entries, normalized-path collisions, ZIP symlinks, streaming file size enforcement, cumulative size violations, directory/file symlink pruning, model immutability, and content hash reproducibility.
- Full test suite execution: 31 passed in 0.14s (100% pass rate).

---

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
