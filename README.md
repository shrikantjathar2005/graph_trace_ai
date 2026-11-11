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

# Run automated tests (363 tests across unit and live Neo4j integration)
pytest -v

# Launch the integrated application
uvicorn src.api.main:app --reload --port 8000
```
Open `http://127.0.0.1:8000/` in your browser:
* **Interactive UI**: Upload any Python repository archive (`.zip`), inspect the parsed AST knowledge graph, trace call paths, detect circular dependencies, analyze deterministic change impact (direct vs transitive dependents with dependency path highlighting on canvas), explore the **Requirement-to-Code Traceability Matrix** with verified coverage metrics, perform human verification on implementation links, explore **Test Intelligence & Test-to-Code Traceability** (pytest & unittest static AST detection with 5-way role classification, persistent test source code slices, verified test-mapping coverage, unmapped production code gap analysis, transitively associated upstream callers, and requirement-to-test matrices), inspect structured evidence bundles in the dedicated **Evidence Explorer** (7-panel factual breakdown across Target, Requirements, Dependencies & Callers, Change Impact, Testing, Source Evidence, and Prioritized Items, with distinct epistemic certainty visualization, truncation and missing evidence alerts, and direct graph/source navigation), and generate **Grounded AI Explanations with Citation Verification** using Bring Your Own API Key (BYOK) multi-provider LLM integration (Milestone 3.3).
* **REST API & Swagger Docs**: Accessible at `http://127.0.0.1:8000/docs`.

### 3. Bring Your Own API Key (BYOK) Multi-Provider LLM Integration (Milestone 3.3)
GraphTrace AI supports user-configured API keys across four major provider categories:
1. **OpenAI**: `gpt-4o` (recommended default), `gpt-4o-mini`, `o3-mini`, `gpt-4-turbo`, plus manual custom model ID entry.
2. **Google Gemini**: `gemini-2.0-flash` (recommended default), `gemini-1.5-flash`, `gemini-1.5-pro`, plus manual custom model ID entry.
3. **Anthropic Claude**: `claude-3-5-sonnet-20241022` (recommended default), `claude-3-5-haiku-20241022`, `claude-3-opus-20240229`, plus manual custom model ID entry.
4. **Generic OpenAI-Compatible Endpoints**: Custom base URLs (Groq, Together AI, Mistral, local vLLM/LM Studio) with strict SSRF defense.

* **Local Single-User Architecture & Process-RAM-Only Credential Isolation**: GraphTrace AI runs as a local single-user developer tool. API keys are held exclusively in volatile process memory (`CredentialManager`) with write-only masking (e.g. `sk-...1234`). Keys are never saved to disk, Neo4j, or browser storage, and error messages are sanitized to scrub secrets. Invalid configuration updates leave previous valid configurations intact.
* **SSRF & Network Defense**: Generic endpoints enforce strict validation: external endpoints strictly require `https` (plain `http` only permitted for local loopback), RFC 1918 / reserved / multicast / cloud metadata addresses (including IPv4-mapped IPv6) are blocked, hostnames resolving to private IPs are rejected via DNS pre-checks, redirects are disabled (`follow_redirects=False`), and responses are capped at 10 MB.
* **Citation Referential Integrity**: Every claim produced by the LLM is verified against the authoritative `EvidenceBundle`. Claims are categorized as `grounded`, `partially_grounded`, `flagged`, or `unsupported`. The system strictly prohibits citation manufacturing (ungrounded claims are tagged unsupported). Grounding proves referential integrity against retrieved facts rather than natural-language semantic entailment.
* **Repository Data-Sharing Privacy**: Developers have explicit control over transmitting raw source code excerpts to external third-party models via the `include_source_excerpts` toggle (metadata-only mode excludes raw source lines).
* **Usage Accounting**: Token usage (`prompt_tokens`, `completion_tokens`, `total_tokens`) and request latency (`latency_ms`) are parsed and displayed for every explanation.
* **Manual Live Smoke-Test Procedure**:
  1. Open AI Settings dialog in UI or call `POST /api/v1/llm/providers/configure` with your API key.
  2. Click "Test Connection" to perform a lightweight ping verifying key validity and model access.
  3. Optionally click "Discover 🔍" to query `/api/v1/llm/providers/models` for available provider models.
  4. In Evidence Explorer, select an entity and click "Generate Explanation ↗" to verify grounded explanation synthesis with citation pills.


---

## 🛡️ Core Engineering & Academic Standards

1. **Zero-Cost Budget Policy (₹0)**: Built exclusively with open-source software, local execution, and free tiers. No paid APIs, cloud subscriptions, or auto-billing.
2. **Modular Monolith**: Separated into `api`, `domain`, `services`, `parsers`, `graph`, `integrations`, and `infrastructure`.
3. **Explainability**: No edge without evidence. Inferred relationships are tagged with confidence and never presented as verified facts.
4. **Comprehensive Docstrings**: Every important class and function documents what it does, why it exists, inputs, outputs, side-effects, and errors.
5. **Defensible Simplicity**: No premature microservices or unneeded complexity.
6. **Academic Viva Preparedness**: Every milestone includes an academic explainability report and a simplified execution flow suitable for project guides.
