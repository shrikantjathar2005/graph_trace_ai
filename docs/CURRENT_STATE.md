# Current Website State and Limitations

## Snapshot
- Hatchable project: `GraphTrace AI`
- Project slug: `graphtrace-ai`
- Current deployed version at snapshot time: `v4`
- The project file manifest contained only:
  - `public/index.html`
  - `public/styles.css`
  - `public/app.js`
- No deployed API functions were listed.
- No project database tables were listed.
- No project environment variables were listed.

## Existing frontend surfaces
The landing page describes the product, shows an illustrative connected graph, and links into a sample workspace. The workspace navigation includes:
- Overview
- Knowledge graph
- Architecture
- Code tours
- Traceability
- Change impact
- Tests
- Documentation
- Ask AI
- Setup guide

The frontend also includes a sample graph renderer, node selection/inspection, filters, graph pan/zoom and 2D/3D presentation modes, light/dark theme switching, sample traceability paths, a change-impact review panel, and a local code-draft editor.

## What is not implemented yet
The current site itself explicitly identifies these as disconnected:
- Repository upload or GitHub repository ingestion
- Real source-code parsing / static analysis
- Real requirement, architecture, test, and documentation extraction
- Persistent Software Knowledge Graph storage
- Neo4j integration
- Real GraphRAG retrieval
- LLM-backed answers grounded in repository evidence
- Real change-impact computation
- Actual test execution or coverage analysis
- Git writes or code changes in the connected repository

The graph and example entities are sample data. The Ask AI and impact-analysis experiences are previews; they must not be treated as real repository analysis.

## Immediate engineering implication
Do not spend the next milestone adding more mock dashboard pages. Connect one real repository to one real parser and one persistent graph, then make a single user-facing workflow work end to end with verifiable evidence.
