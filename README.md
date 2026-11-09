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

### 1. Run the Frontend Preview
The current frontend is vanilla HTML, CSS, and browser JavaScript.
```bash
# Serve the public directory
python3 -m http.server 8000 --directory public
```
Open `http://localhost:8000` in your browser.

### 2. Backend Setup
The backend follows a Python Modular Monolith architecture:
```bash
# Setup virtual environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run the API server
uvicorn src.api.main:app --reload --port 8000
```

### 3. Graph Database (Neo4j)
Run Neo4j 5.x Community locally or using Docker (100% free):
```bash
docker run -d \
  --name graphtrace-neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/graphtrace_password \
  neo4j:5-community
```

### 4. Local AI Reasoning (Ollama)
Run local open-weight models via Ollama (100% free, ₹0 API charges):
```bash
# Pull recommended code explanation model
ollama pull qwen2.5-coder:7b
# Or lightweight model for lower-spec machines:
ollama pull llama3.2:3b
```

---

## 🛡️ Core Engineering & Academic Standards

1. **Zero-Cost Budget Policy (₹0)**: Built exclusively with open-source software, local execution, and free tiers. No paid APIs, cloud subscriptions, or auto-billing.
2. **Modular Monolith**: Separated into `api`, `domain`, `services`, `parsers`, `graph`, `integrations`, and `infrastructure`.
3. **Explainability**: No edge without evidence. Inferred relationships are tagged with confidence and never presented as verified facts.
4. **Comprehensive Docstrings**: Every important class and function documents what it does, why it exists, inputs, outputs, side-effects, and errors.
5. **Defensible Simplicity**: No premature microservices or unneeded complexity.
6. **Academic Viva Preparedness**: Every milestone includes an academic explainability report and a simplified execution flow suitable for project guides.
