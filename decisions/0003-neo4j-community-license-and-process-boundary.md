# ADR 0003: Neo4j Community Edition License Analysis and Process Boundary Exception

## Status
Accepted

## Context
ADR 0002 established the **₹0 Zero-Cost Development Policy** and stated a general preference for permissive open-source licenses (MIT, Apache 2.0, BSD) for application dependencies.

In Milestone 1 (Task 4), Neo4j was introduced as the core Property Graph database. An examination of the software licenses reveals:
1. **Official Neo4j Python Driver (`neo4j`)**: Licensed under **Apache License 2.0** (Permissive, commercial and academic friendly).
2. **Neo4j Community Edition Database Server**: Licensed under **GNU General Public License v3.0 (GPL-3.0-or-later)**.

Because ADR 0002 favored permissive licenses, a formal license compatibility and legal boundary analysis is required to determine whether the GPL-3.0 license of the database engine impacts the GraphTrace AI Python codebase or creates copyleft distribution obligations.

## Decision
We formally record an architectural license exception approving the use of **Neo4j Community Edition (GPL-3.0)** subject to strict process and network boundary isolation:

1. **Process Boundary Isolation via Bolt Protocol**:
   - The GraphTrace AI Python backend does NOT link or embed Neo4j database server binaries in-process.
   - The database server runs as an independent daemon/service (`pid:neo4j`) managed by the host OS (e.g. Homebrew or Docker).
   - Communication between the backend application and the database server occurs strictly over TCP network sockets via the binary Bolt protocol (`bolt://localhost:7687`) using the Apache-2.0 licensed driver.

2. **GPL-3.0 Copyleft Non-Infection**:
   - According to Free Software Foundation (FSF) guidelines on GPL, separate programs that communicate at arm's length over a standard network socket or pipe using a general-purpose protocol remain distinct independent works.
   - Using the Apache-2.0 Neo4j Python client library to send Cypher queries to a separate GPL-3.0 database daemon does NOT make GraphTrace AI a derivative work of Neo4j.
   - The GraphTrace AI application codebase retains its clean licensing model without copyleft contamination.

3. **Zero-Cost Policy Adherence**:
   - Neo4j Community Edition is 100% free of charge for local deployment.
   - No paid licenses, subscriptions, or credit cards are required.
   - The project strictly prohibits Neo4j Aura paid plans or Enterprise Edition upgrades that incur financial cost.

## Consequences
- **Positive**:
  - Full transparency for academic project evaluation and software audit defense.
  - Retains high-performance property graph capabilities at ₹0 cost.
  - Protects the proprietary or academic copyright of the GraphTrace AI application code.
- **Limitations**:
  - Neo4j Community Edition lacks certain Enterprise Edition features (e.g., relationship property uniqueness constraints, multi-database clustering, and fine-grained role-based access control).
  - GraphTrace AI compensates for Community Edition limitations through application-level idempotency and serialized snapshot write pipelines.
