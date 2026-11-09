# Hatchable Handoff Notes

## Current project
The project currently runs as a small static frontend under `public/`. The exact deployed source files are included in this archive.

## Local iteration
The existing site does not require a frontend build pipeline. Keep the HTML/CSS/JS simple unless a real need for a larger client framework appears. If using an external frontend stack outside Hatchable, choose the toolchain deliberately and document how the production build is produced.

## Hatchable platform constraints for future backend work
The current Hatchable project manifest indicates these important rules:
- Static frontend assets live under `public/`.
- API handlers live under `api/*.js` and must use the platform's default handler shape: `export default async function (req, res)`.
- Every routed API or page file must explicitly declare an access tier (`public`, `member`, `admin`, or `scheduler`).
- Use parameterized SQL through the platform database SDK; the project currently has no application tables.
- The platform does not run a build step and does not support conventional server frameworks or ORMs in its runtime.
- Do not commit API keys or tokens. Configure secrets through the platform's supported settings.

## Data architecture caution
The project brief explicitly specifies Neo4j as the Knowledge Graph Engine. The current Hatchable project also provides a PostgreSQL database, but no tables exist yet. Do not silently treat PostgreSQL relational tables as equivalent to the proposed Neo4j graph architecture. Decide whether to:
1. use Neo4j as the graph store and Hatchable as the UI/API host; or
2. revise the architecture explicitly and document why a different graph representation is sufficient.

## Deployment caution
The existing live site is a private Hatchable project. Public visitor access is controlled separately in Hatchable Settings. Deploying code does not automatically make the project public.
