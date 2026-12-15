# GraphTrace AI design brief

## Overview

A developer should be able to find a component, follow its direct dependencies, and inspect the evidence without leaving the overview. The System Map is the next step for deeper exploration.

## Visual direction

- Use a compact, dark workbench with bright blue reserved for selection and actions. Give the architecture title, graph, and node inspector a clear reading order.
- Keep project metrics compact. Put the dependency graph above the workspace shortcuts so it remains the main surface.
- Use the first reference's slatted background and responsive preview cards. Keep motion brief, distinguish selected connections by color and stroke, and honor reduced motion.
- Keep tool descriptions, active filters, and sample-data labels visible. Preserve the scrollable shortcut row and stack the inspector below the graph on small screens.

## Interaction checks

- Node selection updates the inspector, evidence, and active connections. Focus mode shows the selected node and its direct neighbors.
- Search matches node names, labels, and file paths. Enter opens the first match and Escape clears the query. Show the match count and a clear empty state.
- Zoom changes the graph independently of its controls. The overview links to the full System Map.
- The private preview uses the built-in sample data. Check the demo path at desktop and mobile widths.
