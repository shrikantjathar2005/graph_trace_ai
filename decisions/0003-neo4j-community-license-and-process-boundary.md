# ADR 0003: Neo4j Community Edition License Analysis and Process Boundary Exception

## Status
Accepted

## Context
ADR 0002 established the **₹0 Zero-Cost Development Policy** and stated a general preference for permissive open-source licenses for application dependencies.

In Milestone 1 (Task 4), Neo4j was introduced as the core Property Graph database. An examination of the software licensing tiers reveals distinct components with differing legal frameworks:

1. **Neo4j Community Edition Database Server**: Licensed under **GNU General Public License v3.0 (GPL-3.0-or-later)**.
2. **Official Neo4j Python Driver (`neo4j`)**: Licensed under **Apache License 2.0** (Permissive, commercial and academic friendly).
3. **GraphTrace AI Application Source Code**: Project licensing has not yet been formally finalized/published (currently unreleased academic/engineering project code; not automatically MIT-licensed).

Because ADR 0002 preferred permissive licenses, a formal license compatibility and architectural boundary analysis is required to document the relationship between the GPL-3.0 database daemon, the Apache-2.0 driver, and the application codebase.

## Decision
We formally record an architectural license exception approving the use of **Neo4j Community Edition (GPL-3.0)** subject to the following structural and deployment safeguards:

### 1. Separate-Process Integration Architecture
- The GraphTrace AI Python backend does NOT link, compile, or embed Neo4j server binaries in-process.
- Neo4j Community Server runs as an independent operating system process daemon (`neo4j`) or standalone container, managed completely outside the Python runtime.
- All inter-process communication occurs strictly over TCP network sockets using the binary Bolt protocol (`bolt://localhost:7687`) via the Apache-2.0 licensed official Python driver.

### 2. Legal Nuance on Process Boundaries & FSF Guidance
- Free Software Foundation (FSF) licensing guidelines generally interpret two separate programs communicating over a network socket at arm's length via standard protocols as independent works rather than a combined or derivative work.
- However, network communication over Bolt is an engineering boundary and should not be presented as an absolute or universal legal guarantee that application code is automatically exempt from all GPL implications in every jurisdiction.
- The architectural separation minimizes legal coupling by avoiding static/dynamic in-process linking.

### 3. Implications of Bundling vs. Independent Installation
- **Bundling / Distribution Risk**: If GraphTrace AI were packaged and distributed together with Neo4j Community binaries into a single unified installer, virtual appliance, or combined container image, GPL-3.0 distribution clauses (such as source disclosure requirements) could potentially extend to the distributed package.
- **Mitigation**: GraphTrace AI does **NOT** vendor, redistribute, or bundle Neo4j binaries. Neo4j Community Edition is strictly treated as an external system prerequisite that the user or deployer installs independently through standard package managers (e.g., Homebrew, apt) or official Neo4j distribution channels.

### 4. Zero-Cost Policy Adherence
- Neo4j Community Edition is 100% free of charge for local development and academic evaluation.
- No paid licenses, subscriptions, or cloud credit cards are required.
- The project strictly prohibits paid Neo4j Aura tiers or Enterprise upgrades that violate the ₹0 budget constraint.

## Consequences
- **Positive**:
  - Transparent, academically defensible software architecture for final-year engineering evaluation.
  - Leverages property graph persistence and traversal capabilities at ₹0 expenditure.
  - Establishes clear licensing boundaries between database infrastructure, communication drivers, and application logic.
- **Architectural Scope**:
  - Installed Neo4j Community Edition 2026.10.2 supports node and relationship property uniqueness constraints.
  - Enterprise-only features (such as multi-database clustering and fine-grained RBAC) are not required and are excluded to maintain ₹0 cost.
  - GraphTrace AI treats Neo4j as an external decoupled service.
