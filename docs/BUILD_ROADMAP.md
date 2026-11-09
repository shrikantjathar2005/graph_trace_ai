# Recommended Build Roadmap

The goal is to prove the core differentiator with a reliable vertical slice before expanding the product surface.

## Phase 0 — Freeze the MVP contract
Choose a deliberately narrow first release:
- One supported language first (prefer the language used by the team's test repository).
- One repository ingestion method first (a repository ZIP upload is simpler than GitHub OAuth; GitHub integration can follow).
- A small set of node and relationship types.
- Two demonstrable questions: “Where is this requirement implemented?” and “What is directly connected to this symbol?”

Define exactly what counts as evidence and what the UI must show when a link is unknown.

## Phase 1 — Repository ingestion
- Accept a ZIP upload or a read-only GitHub repository connection.
- Record repository name, commit / snapshot identifier, default branch if known, and ingestion time.
- Enforce upload size and file-count limits.
- Ignore generated and high-noise directories such as dependency folders, build outputs, caches, and vendored code.
- Detect and avoid indexing secrets, credentials, private keys, and environment files.
- Keep a reproducible manifest of files included and excluded, with reasons.

## Phase 2 — Static analysis and artifact extraction
For the first supported language:
- Parse syntax into an AST rather than relying only on regular expressions.
- Extract files, packages/modules, classes, functions/methods, imports, calls, inheritance, interfaces, and relevant configuration.
- Extract test files, test cases, and assertion-to-symbol references where possible.
- Store source path, line span, symbol signature, snapshot identifier, parser version, and extraction status for every entity.
- Make parser failures visible; never silently claim full repository coverage.

Add requirement/document parsing as a separate adapter:
- Identify requirement IDs, titles, and descriptions from the supplied SRS or structured documents.
- Keep source document name and page/section location.
- Treat requirement-to-code links as candidate links until supported by explicit references or review.

## Phase 3 — Software Knowledge Graph
The project brief specifies Neo4j for the Knowledge Graph Engine. Keep that architectural decision explicit when selecting deployment infrastructure.

Suggested initial node types:
- Repository, Snapshot, SourceFile, Module, Class, Function, APIEndpoint
- Requirement, TestFile, TestCase, DocumentationSection, Configuration
- ArchitectureComponent

Suggested initial relationship types:
- CONTAINS, DEFINES, IMPORTS, CALLS, EXTENDS, IMPLEMENTS
- EXPOSES, CONFIGURES, TESTED_BY, DOCUMENTED_IN
- IMPLEMENTS_REQUIREMENT, DEPENDS_ON, CANDIDATE_TRACE

Every relationship should carry provenance, such as source path, line span or document section, snapshot ID, extraction method, and confidence / review status.

Do not store a naked edge without explaining why the edge exists. Distinguish deterministic links (e.g. a parsed call) from inferred links (e.g. semantic requirement matching).

## Phase 4 — First reliable product workflow
Build these flows in sequence:
1. Upload a small repository and show ingestion progress.
2. Show an indexed-file manifest and parser coverage summary.
3. Open a class/function node and show its exact source location.
4. Traverse its direct dependencies and callers.
5. Open a requirement and show candidate / verified implementation links.
6. Ask one question and return a graph-backed path with clickable evidence.

## Phase 5 — Traceability and impact analysis
- Build requirement → implementation → test → documentation traversal.
- Support direct impact first; label transitive impact separately.
- Show the traversal path and relationship types used.
- Explain missing links and incomplete parser coverage.
- Do not label graph reachability as a validated prediction. Report it as “potentially affected” until evaluated against real changes.
- Validate impact reports against a set of known code changes and expected affected components.

## Phase 6 — GraphRAG and explanation layer
- Retrieve relevant graph nodes and relationships first.
- Optionally combine vector retrieval for requirement/documentation chunks with graph traversal.
- Send only the selected evidence and source locations to the LLM.
- Require the LLM response to cite evidence IDs, file paths, and line ranges.
- Separate verified facts, inferred relationships, and unknowns in the response format.
- Make the answer usable without an LLM: graph exploration and deterministic relationship queries should still work.

## Phase 7 — Quality, security, and evaluation
Measure:
- File parsing coverage and failure rate.
- Symbol extraction precision on a manually reviewed sample.
- Relationship precision for deterministic edges.
- Requirement-to-code link precision / recall on labelled examples.
- Impact-analysis precision / recall on known changes.
- Evidence citation completeness.
- Answer faithfulness: whether each factual statement is supported by retrieved evidence.
- Latency and cost per repository snapshot.

Test with at least one small public sample repository and one team-owned repository. Do not use a private repository without explicit authorization. Never send repository secrets to an LLM.

## Suggested milestone acceptance criteria
A milestone is complete only when a user can:
- Ingest a repository snapshot.
- See what was successfully indexed and what failed.
- Search for a real class or method.
- Open an evidence-backed dependency path.
- Trace at least one real requirement to its implementation and test, with uncertainty clearly marked.
- Re-run ingestion on a changed snapshot and inspect what changed.

## Build discipline
Prefer one complete real workflow over many disconnected mock screens. Make graph data and evidence inspectable, keep parser limitations visible, and only expand the scope after measurable tests pass.
