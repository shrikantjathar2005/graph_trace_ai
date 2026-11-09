# Changelog

All notable changes to the GraphTrace AI project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Security & Reliability Hardening
- **Repository Ingestion Hardening**:
  - Rejection of absolute paths, Windows drive letters, and UNC shares in `PathSanitizer`.
  - Rejection of symbolic links in ZIP archives (`stat.S_ISLNK`) and unsafe directory/file symlinks during folder walks.
  - Prevention of duplicate archive entries and normalized-path collisions in `SecureZipExtractor`.
  - Active byte-level enforcement of single-file and cumulative extraction limits during streaming decompression.
  - Deterministic repository content fingerprinting via `content_hash` in `SnapshotManifest`.
  - Complete model immutability enforcing frozen `Tuple[T, ...]` collections across domain models.
  - Expanded automated test coverage from 19 to 31 unit tests with 100% pass rate.

### Added
- **M1 Task 1: Repository Ingestion Engine**:
  - `src/domain/models.py`: Pydantic models for `FileEntry`, `SnapshotManifest`, `FileClassification`, `FileStatus`, and `IngestionConfig`.
  - `src/infrastructure/security.py`: `BinaryDetector`, `SecretDetector` (credential and token pattern matching), and `PathSanitizer` (Zip-slip traversal protection).
  - `src/services/zip_extractor.py`: Streaming ZIP archive extraction with configurable size, compression ratio (zip bomb), and file count limits.
  - `src/services/ingestion.py`: `IngestionService` supporting ZIP and directory ingestion, noise pruning (`.git`, `node_modules`, `.venv`), file classification, line counting, and streaming SHA-256 calculation.
  - Comprehensive unit test suite (19 tests) across `tests/unit/` verifying path security, compression limits, secret detection, and manifest accuracy.

### Planned
- **Milestone 1 (M1) — Repository Intelligence**:
  - Tree-sitter AST parser for Python source files (symbols, methods, calls, imports, line spans).
  - Neo4j Knowledge Graph persistence with grounded provenance metadata.
  - Local Ollama reasoning client adapter.

---

## [0.1.0] - 2026-11-09

### Added
- Git repository initialization on branch `main`.
- Extracted and integrated Hatchable frontend preview files (`public/`).
- Formalized Modular Monolith & Clean Architecture in `ARCHITECTURE.md`.
- Specified Neo4j node labels, edge types, and provenance rules in `DATABASE_SCHEMA.md`.
- Outlined 4 team member responsibilities and data flows in `MODULE_GUIDE.md`.
- Created local development, testing, and 6-point docstring guide in `DEVELOPMENT_GUIDE.md`.
- Adopted [ADR 0001: Engineering Standards & Clean Architecture](decisions/0001-engineering-standards-and-architecture.md).
- Adopted [ADR 0002: Zero-Cost Development Policy & Local-First Infrastructure](decisions/0002-zero-cost-development-policy.md).
- Initialized `PROJECT_DEVELOPMENT_LOG.md` tracking Milestone M1 progress.
