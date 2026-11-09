# Prompt for the Next Development Session

You are continuing an existing final-year project named **GraphTrace AI**. Do not start from a blank product or replace the current design without a concrete reason.

First read:
- `README.md`
- `docs/PROJECT_OVERVIEW.md`
- `docs/OBJECTIVES_AND_GAP_ANALYSIS.md`
- `docs/CURRENT_STATE.md`
- `docs/BUILD_ROADMAP.md`
- `docs/HATCHABLE_HANDOFF.md`

The existing `public/index.html`, `public/styles.css`, and `public/app.js` are the current website source. Preserve the restrained, minimal developer-tool design, graph-centric visual language, responsive layout, and light/dark themes.

## Your task
Plan and implement the first real end-to-end GraphTrace AI workflow. Do not add more fake data or mock buttons and do not claim a feature works unless it is connected to a real backend and tested.

## Product principles
1. The Software Knowledge Graph is the persistent source of structured project knowledge.
2. The LLM is optional and is used to explain retrieved graph evidence, not invent repository facts.
3. Every claim about a repository must be traceable to source files, line spans, document sections, or test evidence.
4. Distinguish deterministic relationships from inferred/candidate relationships.
5. Show parser coverage, unsupported files, missing evidence, and uncertainty honestly.

## Start with a technical design
Before coding, propose:
- the first supported language and why;
- repository ingestion approach;
- parser and extraction strategy;
- graph database schema / node labels / edge types;
- provenance/evidence schema;
- API endpoints and access controls;
- a minimal test plan;
- the exact MVP acceptance criteria.

Respect the architecture in the project brief: Neo4j is the specified Knowledge Graph Engine. If you recommend changing that, justify the tradeoff and explicitly call it an architecture decision.

## Implement a narrow vertical slice
A good first slice is:
1. Accept one repository ZIP.
2. Inspect and list included/excluded files.
3. Parse one language into classes, functions, imports, calls, and tests.
4. Persist extracted nodes and typed relationships in the graph.
5. Let a user search for a real class or function.
6. Display its source location and direct incoming/outgoing relationships.
7. Answer “What calls this method?” using graph traversal and show the evidence path.

Keep the current UI styling, but replace only the relevant sample data and disconnected interactions as each real backend capability becomes available.

## Quality bar
- Add unit tests for parsing and graph relationship extraction.
- Add integration tests for ingestion → graph persistence → query.
- Use a small fixture repository with expected nodes/edges.
- Validate line numbers and source snippets.
- Handle parse failures and empty repositories.
- Never expose secrets in logs, graph nodes, prompts, or browser responses.
- Do not represent graph reachability as proven runtime impact.
- Do not use generated sample results in acceptance tests.

Return a clear summary of changed files, how to run the tests, what is truly working, and what remains incomplete.
