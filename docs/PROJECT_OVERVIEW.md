# GraphTrace AI — Project Overview

## Product definition
GraphTrace AI is an AI-powered Software Engineering Intelligence Platform intended to help developers understand, analyze, and maintain software projects by creating a **Software Knowledge Graph** from multiple software artifacts such as requirements, source code, architecture, tests, and documentation.

Instead of analyzing only source code, it aims to build a unified graph connecting project components and enabling end-to-end traceability across the software development lifecycle.

## Four major layers

1. **Artifact Intelligence Layer**
   - Extracts structured information from SRS, README, source code, architecture, tests, and documentation.

2. **Knowledge Graph Engine**
   - Converts extracted information into a unified Neo4j knowledge graph by creating entities and relationships between software artifacts.

3. **Intelligence Engine**
   - Uses GraphRAG and graph reasoning for semantic search, dependency analysis, traceability, and change impact analysis.

4. **Explainability & Visualization Layer**
   - Provides an interactive dashboard, chat interface, knowledge graph visualization, architecture diagrams, dependency graphs, and explainable AI-generated responses.

## Key features in the project brief
- Requirement-to-code traceability
- Automatic architecture understanding
- Static code and dependency analysis
- Test coverage mapping
- Documentation analysis
- Knowledge Graph generation
- GraphRAG-based semantic search
- Change impact analysis
- Explainable AI responses with visual graph traversal

## Expected outcome
Developers should be able to understand unfamiliar codebases faster, identify dependencies, trace requirements to implementation, inspect the possible impact of changes, and maintain synchronized documentation.

## Core architectural principle
**The Knowledge Graph is the project's persistent source of structured knowledge; the LLM is an explanation layer.** The model should retrieve project context and evidence from the graph, then explain it in natural language. The system should not rely on an LLM's pretrained knowledge as proof about a repository.

## Example workflow from the brief
1. A developer supplies a repository and relevant artifacts such as SRS, README, backend/frontend code, tests, API docs, and architecture docs.
2. The system extracts requirements, architecture relationships, code symbols and dependencies, test links, and documentation links.
3. It stores nodes and typed relationships in the Software Knowledge Graph.
4. A developer asks a question such as “Where is user authentication implemented?”
5. The system traverses the graph and returns an explanation with linked requirements, classes, services, tests, and documents.
6. For a proposed requirement change, graph traversal identifies related implementation and supporting artifacts for review.

The brief's example names (such as `LoginController`, `AuthService`, `JWTService`, `LoginTest`, and `Authentication.md`) are illustrative entities, not evidence that a real repository has been processed.
