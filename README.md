# GraphTrace AI — Software Engineering Intelligence Platform

GraphTrace AI is an AI-powered Software Engineering Intelligence Platform developed as a final-year engineering capstone project. It constructs and queries a unified **Software Knowledge Graph** from multiple software artifacts: requirements, system architecture, source code, test suites, and documentation.

Unlike black-box LLM code tools, GraphTrace AI enforces **deterministic provenance**—every relationship in the graph preserves its source coordinates, line numbers, extraction methodology, and verification state. The LLM acts exclusively as an explainability and reasoning layer over retrieved graph evidence.

---

## 📚 Project Documentation

The project strictly adheres to Clean Architecture, Modular Monolith principles, and academic explainability standards:

* 🏗️ **[Architecture Guide](ARCHITECTURE.md)**: System architecture, Clean Architecture layers, component responsibilities, and data flows.
* 📡 **[API Documentation](API_DOCUMENTATION.md)**: Endpoints, request schemas, parameters, and response structures.
* 🗄️ **[Database & Graph Schema](DATABASE_SCHEMA.md)**: Neo4j node labels, relationship types, constraints, and provenance metadata rules.
* 🧩 **[Module Guide & Team Roles](MODULE_GUIDE.md)**: Breakdown of Member 1 (Artifact Intelligence), Member 2 (Knowledge Graph Engine), Member 3 (Reasoning & Intelligence Engine), and Member 4 (Frontend & Visualization).
* 🛠️ **[Development Guide](DEVELOPMENT_GUIDE.md)**: Local environment setup, coding & docstring standards, testing, and debugging.
* 📝 **[Project Development Log](PROJECT_DEVELOPMENT_LOG.md)**: Chronological milestones, implementation records, and academic progress tracking.
* 📋 **[Changelog](CHANGELOG.md)**: Releases, features, and fixes based on Keep a Changelog.
* 🏛️ **[Architecture Decisions (ADRs)](decisions/)**: Formal records of technical choices, including [ADR 0001: Standards & Clean Architecture](decisions/0001-engineering-standards-and-architecture.md) and [ADR 0002: Zero-Cost Policy](decisions/0002-zero-cost-development-policy.md).
* 📖 **[Project Documentation](docs/)**: Background documents including [Project Overview](docs/PROJECT_OVERVIEW.md), [Current State](docs/CURRENT_STATE.md), and [Build Roadmap](docs/BUILD_ROADMAP.md).
* 📄 **[Academic Submissions](Documentation/)**: Project synopses, base papers, technical papers, and individual member breakdown PDFs.

---

## ⚡ Quick Start

### 1. Start Neo4j Database
Run Neo4j 5.x Community locally or using Docker (100% free, ₹0 cost):
```bash
# Via Docker
docker run -d \
  --name graphtrace-neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/your_password \
  neo4j:5-community

# Or via Homebrew on macOS
brew services start neo4j
```

### 2. Configure Environment & Run Full-Stack Application
The FastAPI backend serves both the `/api/v1` REST APIs and the interactive frontend UI directly at `http://127.0.0.1:8000/`:
```bash
# Setup virtual environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Configure database credentials (or copy .env.example to .env)
export NEO4J_PASSWORD="your_password"

# Run automated tests (354 tests across unit and live Neo4j integration)
pytest -v

# Launch the integrated application
uvicorn src.api.main:app --reload --port 8000
```
Open `http://127.0.0.1:8000/` in your browser:
* **Interactive UI**: Upload any Python repository archive (`.zip`), inspect the parsed AST knowledge graph, trace call paths, detect circular dependencies, analyze deterministic change impact (direct vs transitive dependents with dependency path highlighting on canvas), explore the **Requirement-to-Code Traceability Matrix** with verified coverage metrics, perform human verification on implementation links, explore **Test Intelligence & Test-to-Code Traceability** (pytest & unittest static AST detection with 5-way role classification, persistent test source code slices, verified test-mapping coverage, unmapped production code gap analysis, transitively associated upstream callers, and requirement-to-test matrices), inspect structured evidence bundles in the dedicated **Evidence Explorer** (7-panel factual breakdown across Target, Requirements, Dependencies & Callers, Change Impact, Testing, Source Evidence, and Prioritized Items, with distinct epistemic certainty visualization, truncation and missing evidence alerts, and direct graph/source navigation), and generate **Grounded AI Explanations with Citation Verification** using Bring Your Own API Key (BYOK) multi-provider LLM integration (Milestone 3.3).
* **REST API & Swagger Docs**: Accessible at `http://127.0.0.1:8000/docs`.

### 3. Bring Your Own API Key (BYOK) Multi-Provider LLM Integration (Milestone 3.3)
GraphTrace AI supports user-configured API keys across four major provider categories:
1. **OpenAI**: `gpt-4o`, `gpt-4o-mini`, `gpt-4-turbo`
2. **Google Gemini**: `gemini-1.5-flash`, `gemini-1.5-pro`, `gemini-2.0-flash`
3. **Anthropic Claude**: `claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`, `claude-3-opus-20240229`
4. **Generic OpenAI-Compatible Endpoints**: Custom base URLs (Groq, Together AI, Mistral, local vLLM/LM Studio) with SSRF protection.

* **Zero-Cost Policy & Privacy**: GraphTrace AI never bills you for inference. All API keys are held strictly in volatile backend process RAM (`CredentialManager`) with write-only masking (e.g. `sk-...1234`). Keys are never saved to disk, Neo4j, or logged.
* **Citation Verification**: Every generated factual statement is independently cross-checked against the retrieved `EvidenceBundle`. Claims are categorized as `grounded`, `partially_grounded`, `flagged`, or `unsupported`, and citation pills (`#ev-1`) allow one-click jumping to the exact evidence item card.


---

## 🛡️ Core Engineering & Academic Standards

1. **Zero-Cost Budget Policy (₹0)**: Built exclusively with open-source software, local execution, and free tiers. No paid APIs, cloud subscriptions, or auto-billing.
2. **Modular Monolith**: Separated into `api`, `domain`, `services`, `parsers`, `graph`, `integrations`, and `infrastructure`.
3. **Explainability**: No edge without evidence. Inferred relationships are tagged with confidence and never presented as verified facts.
4. **Comprehensive Docstrings**: Every important class and function documents what it does, why it exists, inputs, outputs, side-effects, and errors.
5. **Defensible Simplicity**: No premature microservices or unneeded complexity.
6. **Academic Viva Preparedness**: Every milestone includes an academic explainability report and a simplified execution flow suitable for project guides.
