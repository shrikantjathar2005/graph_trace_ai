# ADR 0002: Zero-Cost Development Policy and Local-First Infrastructure

## Status
Accepted

## Context
GraphTrace AI is a final-year engineering capstone project with a strict development budget of **₹0**. The project must operate sustainably without incurring any recurring subscriptions, pay-as-you-go API consumption bills, cloud hosting expenses, or third-party service fees.

Furthermore, students and academic project teams must be able to deploy, test, run, and demonstrate the entire system locally on standard development hardware without requiring cloud accounts or credit cards.

## Decision
We enforce a mandatory **Zero-Cost Development Policy** across all modules and future milestones:

1. **Approved Technology Stack**:
   - **Frontend**: Vanilla HTML5, CSS3, JavaScript (ES6+), hosted on Hatchable Free tier.
   - **Backend**: Python 3.11+, FastAPI, Pydantic v2, Uvicorn (local execution).
   - **Code & Artifact Parsing**: Tree-sitter and open-source language grammars (MIT/Apache 2.0).
   - **Knowledge Graph Database**: Neo4j Community Edition running locally (Docker or native binary). Neo4j AuraDB Free tier used only if shared remote access is strictly required.
   - **AI / LLM Reasoning**: Local open-weight models executed via **Ollama** (e.g. `llama3.2`, `qwen2.5-coder`, `mistral`).
   - **Testing**: `pytest`, Python `unittest`, `curl`, Postman Free tier.
   - **Version Control & CI**: Git, GitHub Free tier.
   - **Documentation**: Markdown, GitHub Flavored Markdown, Mermaid diagrams.

2. **Strict Prohibitions**:
   - No paid cloud APIs (e.g., paid OpenAI, Anthropic, or proprietary APIs with active credit cards).
   - No cloud VM or server deployments that incur costs.
   - No paid database hosting or managed services requiring credit cards.
   - No auto-billing or pay-as-you-go infrastructure.

3. **Local-First Architecture**:
   - All components must function fully in an offline or local-network environment.
   - The Knowledge Graph must run on local Neo4j Community Edition.
   - The reasoning engine must interface with local Ollama instances via standard REST calls (`http://localhost:11434`).
   - The LLM interface must remain pluggable and decoupled via an abstract `LLMProvider` interface to preserve architectural scalability without vendor lock-in.

4. **Resource Management**:
   - The backend must stream/chunk large files instead of loading entire repositories into memory.
   - Open-source models selected for Ollama must match standard developer laptops (e.g., 3B-7B parameter quantized models like `llama3.2:3b` or `qwen2.5-coder:7b`).

5. **Dependency & Licensing Audit**:
   - Every library added must be free and open source (preferring MIT, Apache 2.0, BSD).
   - Database server infrastructure operating under copyleft licenses (e.g. Neo4j Community Edition under GPL-3.0) is permitted only across strict network/protocol boundaries as documented in [ADR 0003](0003-neo4j-community-license-and-process-boundary.md).
   - No dependency that acts as a paid gateway or introduces silent trial periods may be included.

## Consequences
- **Positive**:
  - Exactly ₹0 development expenditure.
  - Complete operational reproducibility for examiners and evaluators on their own laptops.
  - No risk of surprise cloud billing or service deprecation.
  - Complete data privacy: repository source code is never transmitted to external third-party cloud LLMs.
- **Trade-offs**:
  - LLM inference throughput depends on the host machine's local hardware (CPU/GPU/Apple Silicon RAM).
  - Model selection is limited to models that run on local developer hardware.
