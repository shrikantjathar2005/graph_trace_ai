# Changelog

All notable changes to the GraphTrace AI project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Planned
- **Milestone 1 (M1) — Repository Intelligence**:
  - Ingestion engine with noise filtering (ignoring `.git`, `node_modules`, `.venv`, secrets).
  - Snapshot manifest generation (`SnapshotManifest`).
  - Tree-sitter AST parser for Python source files.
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
