# GraphTrace AI | Review walkthrough

Use a full Git clone with history. A ZIP lacks the revisions needed for comparison. From the repository root, run `python3 studio.py` with Python 3.10+ and Git. Open http://127.0.0.1:8765/ if the browser does not open automatically. Stop with Ctrl+C. No keys, network requests to model providers or database setup are needed for this path.

## Four-person demonstration

1. **Artifact intelligence** — Search for `src.api.main`. Show the path and top-level symbols. Explain that the server reads committed Python files at HEAD without executing them. It excludes root tests and virtual environments and lists parse errors. Unsaved edits, Java and dynamic imports are outside this view.
2. **Graph engine** — Select the module and choose “What does it use?” Follow a link to see its incoming dependencies. The local directed graph resolves internal imports by module path. Dashed links include possible submodules in from-imports. Deterministic denotes a static match, not runtime execution. The canvas shows up to ten neighbors. The details panel lists the remaining links.
3. **Reasoning** — Enter “What does src.api.main import?” and inspect the cited line in the matching Git revision. Ask “What is the impact of src.api.dependencies?” Reverse traversal visits each reachable importer once. Explain why a possible dependency does not prove a failure. This path uses keyword routing and exact symbol matching. It does not invoke an LLM.
4. **Visualization** — Pan, zoom, switch deterministic filtering on and compare revisions. The baseline is the parent of the latest commit touching src, falling back to the parent of HEAD. Added, modified and removed parsed files use paths and SHA-256. A missing parent requires more Git history. An unchanged result is valid.

## Existing platform

Follow the root README for Neo4j and FastAPI startup. Open /studio.html on that server and enter an existing snapshot ID from the original app. This reads the bounded graph API. Counts and impact apply only to returned nodes and edges. Git comparison is available only in the local launcher. Use the original app for ingestion and model explanations.

## Validation record — 18 December 2026

Run `python3 -m pip install playwright` and `python3 -m playwright install chromium` once in a test environment. Keep studio.py running and execute `python3 studio_check.py` from the root in another terminal.

The Chromium smoke script passed on a temporary two-commit fixture with six parsed files and nine import edges, including selected project files. It exercised relative import classification, invalid syntax handling, search, navigation, impact selection, filtering, a cited answer, comparison response, mobile width and an intercepted sample API response. The browser test checks interaction, not completeness of extracted edges. No live database, full checkout, Java pipeline, LLM or full regression suite was validated in this run.
