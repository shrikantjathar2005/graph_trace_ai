# Objectives and Gap Analysis

This document preserves the scope and positioning described in the supplied GraphTrace AI objectives / gap-analysis document.

## Objectives
- Build a Software Knowledge Graph by integrating requirements, source code, tests, architecture, and documentation.
- Provide end-to-end traceability between software artifacts.
- Enable GraphRAG-based semantic search for accurate project understanding.
- Perform change impact analysis by identifying affected components before code changes.
- Reduce AI hallucinations by grounding responses in a Knowledge Graph instead of relying only on LLMs.
- Generate explainable AI responses with graph-backed reasoning and visualization.

## Existing gaps and proposed GraphTrace AI response

| Existing gap | GraphTrace AI solution described in the project document |
|---|---|
| AI tools understand code but not relationships between requirements, tests, architecture, and documentation. | Create a unified Software Knowledge Graph connecting software artifacts. |
| Traditional RAG retrieves text but lacks structured reasoning. | Use Knowledge Graph + GraphRAG for relationship-aware retrieval and reasoning. |
| Change impact analysis is manual and error-prone. | Identify affected files, APIs, tests, and documents through graph traversal. |
| Developers spend significant time understanding unfamiliar codebases. | Provide dependency analysis, traceability, and architecture visualization for onboarding. |
| LLMs may hallucinate due to limited project context. | Ground answers in the Knowledge Graph to improve consistency and explainability. |

## Graphify comparison as stated in the source document

The supplied gap-analysis document compares Graphify (described there as a Claude Code repository tool) with GraphTrace AI:

| Feature | Graphify column in supplied document | GraphTrace AI column in supplied document |
|---|---|---|
| Code Knowledge Graph | Builds a repository knowledge graph | Builds a Software Knowledge Graph |
| Source Code Analysis | Tree-sitter AST parsing | Static code analysis |
| Documentation Analysis | README, PDFs, docs | README, SRS, API docs, architecture docs |
| Requirement-to-Code Traceability | Not a primary focus | Core feature linking SRS to implementation |
| Test Coverage Mapping | Limited | Links requirements → code → tests |
| Change Impact Analysis | Basic graph traversal | Identifies affected classes, APIs, tests, and documentation |
| Explainable AI | Shows graph paths | Natural-language explanations with graph-backed evidence |
| Architecture Understanding | Repository structure | Automatic architecture extraction and visualization |
| Software Lifecycle Coverage | Mainly repository understanding | Requirements, architecture, code, tests, and documentation in one graph |

The source document positions requirement-to-code traceability, test mapping, impact analysis, and broader software-lifecycle coverage as the main differentiation areas.

**Validation note:** this table records the project's supplied research framing. It is not an independently verified current feature benchmark. Before using it in a formal report or presentation, re-check both products against current documentation and actual demonstrations.
