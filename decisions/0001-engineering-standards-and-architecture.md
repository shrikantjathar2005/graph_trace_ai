# ADR 0001: Adoption of Modular Monolith, Clean Architecture, and Academic Explainability Standards

## Status
Accepted

## Context
GraphTrace AI is an AI-powered Software Engineering Intelligence Platform developed as a final-year engineering capstone project. The project extracts, models, traverses, and explains software artifacts (requirements, architecture, code AST, tests, and documentation) using a Software Knowledge Graph (Neo4j) and an explainable retrieval layer (GraphRAG + LLM).

During academic evaluation, project guides and examiners require:
1. Clear defense of architectural boundaries and layer responsibilities.
2. Complete explainability and provenance for every extracted relationship (source file, line ranges, extraction method, deterministic vs. inferred confidence).
3. Repeatable testing and change management.
4. Extensible design (e.g., adding new programming language parsers or LLM providers without rewriting core graph logic).
5. Defensible technical choices without unnecessary microservice overhead.

## Decision
We adopt the **GraphTrace AI Engineering and Code Quality Standards** across all modules and future milestones:

1. **Modular Monolith & Clean Architecture**:
   - `api`: HTTP request handling, endpoint routing, validation, error responses.
   - `domain`: Core entities, domain models, value objects, business rules (framework-agnostic).
   - `services`: Application orchestrators, use case pipelines (ingestion pipeline, traceability pipeline, impact calculation).
   - `parsers`: Artifact intelligence extraction (Tree-sitter code AST, markdown/SRS parsers, test detectors).
   - `graph`: Knowledge graph schema, node/edge models, Cypher query builders, graph traversers.
   - `integrations`: Neo4j driver / client, LLM providers (Anthropic, Gemini, OpenAI, Ollama), vector store clients.
   - `infrastructure`: Configuration, logging, caching, file system managers, background task executors.

2. **Strict Explainability & Provenance**:
   - Every graph node and edge MUST record provenance metadata:
     - `source_file`: relative path to artifact
     - `start_line` / `end_line`: exact code or document coordinates
     - `extraction_method`: deterministic AST, heuristic pattern, semantic inference, or manual verification
     - `confidence`: confidence score or verification state
     - `snapshot_id`: repository snapshot identifier
   - Inferred relationships must NEVER be presented as verified facts.

3. **Mandatory Code Documentation**:
   - Every important class and public function must have docstrings specifying:
     1. What it does
     2. Why it exists
     3. Inputs / types
     4. Returns / types
     5. Side effects
     6. Exceptions / errors raised
   - Inline comments must explain *WHY*, not restate what the code does. Type hints are mandatory.

4. **Testing & Change Management**:
   - Unit tests, integration tests, API tests, and graph traversal tests are required.
   - Tests verify expected behaviors on fixture repositories with known nodes/edges.
   - All significant changes follow the 7-step change management workflow and produce the 10-point academic explainability report.

5. **Maintained Documentation Suite**:
   - `README.md`: Setup, introduction, and quickstart.
   - `ARCHITECTURE.md`: System architecture and component responsibilities.
   - `API_DOCUMENTATION.md`: REST API specifications.
   - `DATABASE_SCHEMA.md`: Knowledge graph node labels, edge types, and properties.
   - `MODULE_GUIDE.md`: Deep dive into module interactions (Member 1-4 responsibilities).
   - `DEVELOPMENT_GUIDE.md`: Developer setup, testing, and debugging instructions.
   - `decisions/`: Architecture Decision Records (ADRs).

## Consequences
- **Positive**: High maintainability, clean separation of concerns, complete academic defensibility during viva/evaluations, transparent provenance for all AI claims, zero microservice complexity.
- **Trade-offs**: Requires discipline to maintain docstrings, type annotations, provenance attributes, and synchronized documentation files with every PR/milestone.
