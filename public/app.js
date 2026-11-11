(() => {
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const landing = $("#landing"), workspace = $("#workspace"), screen = $("#screen-content"), toast = $("#toast");

// Application State
let activeRepoId = null;
let activeSnapshotId = null;
let activeRepoName = "Sample Project";
let backendAvailable = false;
let backendStatus = "checking";

// View & Navigation State
let view = "overview";
let selected = "authenticate";
let filter = "all";
let tab = "overview";
let tourIndex = 0;
let draft = "";
let baseline = "";
let dirty = false;
let toastTimer = null;

// Graph Visualization State
let graphMode = "2d";
let graphRelFilter = "all";
let graphShowLabels = true;
let graphZoom = 1;
let graphPan = { x: 0, y: 0 };
let graphRotation = { x: -0.38, y: 0.58 };
let graphPositions = null;
let graphHover = null;
let graphNodeScreenPoints = [];

// Live Data Stores
let liveNodes = [];
let liveEdges = [];
let liveMetrics = null;
let selectedEntityDetails = null;
let selectedDependencies = null;
let selectedEntitySource = null;
let selectedEntitySourceLoading = false;
let selectedEntitySourceError = null;
let selectedEntityImpact = null;
let selectedEntityImpactLoading = false;
let selectedEntityImpactError = null;
let pageImpactResult = null;
let pageImpactLoading = false;
let pageImpactError = null;
let activeImpactHighlight = null;
let currentSourceEntityId = null;

// Milestone 2.5: Requirement-to-Code Traceability State
let liveRequirements = [];
let liveCoverage = null;
let liveCoverageLoading = false;
let selectedEntityRequirements = null;
let selectedEntityRequirementsLoading = false;
let selectedReqTraceability = null;
let selectedReqTraceabilityLoading = false;
let activeTraceabilityReqId = null;
let reqImportDropzoneWired = false;
let reqDialogsWired = false;

// Milestone 2.6: Test Intelligence & Traceability State
let liveTests = [];
let liveTestsLoading = false;
let liveTestingCoverage = null;
let liveTestingCoverageLoading = false;
let selectedTestEntity = null;
let selectedTestSource = null;
let selectedTestSourceLoading = false;
let selectedTestSourceError = null;
let selectedTestMappings = [];
let selectedTestMappingsLoading = false;
let activeTestingTab = "catalog"; // "catalog" | "unmapped" | "requirements"
let activeTestingFrameworkFilter = "all"; // "all" | "pytest" | "unittest"
let liveUnmappedEntities = [];
let liveUnmappedLoading = false;
let liveReqTests = [];
let liveReqTestsLoading = false;
let selectedEntityTests = null;
let selectedEntityTestsLoading = false;

// Milestone 3.2: Evidence Explorer State
let evidenceBundle = null;
let evidenceLoading = false;
let evidenceError = null;
let evidenceTargetId = null;
let activeEvidenceSection = "all"; // "all" | "target" | "requirements" | "dependencies" | "impact" | "testing" | "source" | "ai_explain"
let evidenceDepth = 3;
let evidenceMaxItems = 100;
let evidenceIncludeHeuristic = false;
let evidenceIncludeSource = true;

// Milestone 3.3: BYOK Multi-Provider LLM State
let llmConfig = null;
let llmProvidersCatalog = [];
let llmExplanation = null;
let llmExplaining = false;
let llmExplanationError = null;


// Fallback Sample Nodes & Edges (preserved from UI mock when in offline/sample mode)
const SAMPLE_NODES = [
  { id: "endpoint", name: "POST /api/login", type: "API endpoint", kind: "code", symbol: "↗", path: "src/api/auth.py", line: "Lines 10-25", x: 75, y: 175, desc: "HTTP entry point for a client sign-in request.", why: "Start here to trace external requests into application logic.", in: [], out: [["ROUTES TO", "controller"]], sample: "POST /api/login" },
  { id: "controller", name: "LoginController", type: "Class", kind: "code", symbol: "C", path: "src/services/auth.py", line: "Lines 12-58", x: 220, y: 175, desc: "Maps HTTP requests to authentication operations.", why: "Controllers coordinate domain operations.", in: [["ROUTES TO", "endpoint"]], out: [["DEFINES", "login"]], sample: "class LoginController:" },
  { id: "login", name: "login()", type: "Method", kind: "method", symbol: "ƒ", path: "src/services/auth.py", line: "Lines 28-45", x: 355, y: 175, desc: "Handles credentials and delegates to authentication service.", why: "Traces validation and delegation sequence in source.", in: [["DEFINED IN", "controller"]], out: [["CALLS", "authenticate"]], sample: "def login(self, request):" },
  { id: "authenticate", name: "authenticate()", type: "Function", kind: "method", symbol: "ƒ", path: "src/domain/auth.py", line: "Lines 28-48", x: 370, y: 285, desc: "Connects account lookup, credential verification and token creation.", why: "Follow calls to inspect credential verification.", in: [["CALLS", "login"]], out: [["CALLS", "find_user"], ["CALLS", "verify_password"]], sample: "def authenticate(email, password):" },
  { id: "find_user", name: "find_by_email()", type: "Function", kind: "method", symbol: "ƒ", path: "src/db/users.py", line: "Lines 15-30", x: 550, y: 260, desc: "Data access operation looking up an account by email.", why: "Inspect persistence mapping and missing-user handling.", in: [["CALLS", "authenticate"]], out: [], sample: "def find_by_email(email):" },
  { id: "verify_password", name: "verify_password()", type: "Function", kind: "method", symbol: "ƒ", path: "src/security/crypto.py", line: "Lines 10-22", x: 550, y: 355, desc: "Cryptographic password verification.", why: "Security sensitive password hashing logic.", in: [["CALLS", "authenticate"]], out: [], sample: "def verify_password(raw, hashed):" }
];

const SAMPLE_EDGES = [
  ["endpoint", "controller", "ROUTES TO"],
  ["controller", "login", "DEFINES"],
  ["login", "authenticate", "CALLS"],
  ["authenticate", "find_user", "CALLS"],
  ["authenticate", "verify_password", "CALLS"]
];

function isLiveMode() {
  return backendAvailable && Boolean(activeSnapshotId);
}

function getActiveNodes() {
  return isLiveMode() ? liveNodes : SAMPLE_NODES;
}

function getActiveEdges() {
  return isLiveMode() ? liveEdges : SAMPLE_EDGES;
}

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function getNode(id) {
  const nodes = getActiveNodes();
  return nodes.find(n => n.id === id) || nodes[0] || {
    id: "none",
    name: "No entity available",
    type: "None",
    kind: "code",
    symbol: "◇",
    path: "",
    line: "",
    desc: "No entity data found for this selection.",
    why: "",
    in: [],
    out: []
  };
}

function notify(msg) {
  if (!toast) return;
  toast.textContent = msg;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 3500);
}

function cls(n) {
  const k = (n.kind || n.type || "").toLowerCase();
  if (k.includes("req")) return "node-req";
  if (k.includes("method") || k.includes("func")) return "node-method";
  if (k.includes("test")) return "node-test";
  if (k.includes("doc")) return "node-doc";
  if (k.includes("config")) return "node-config";
  return "node-code";
}

function symbolForType(type) {
  const t = (type || "").toLowerCase();
  if (t === "class") return "C";
  if (t === "function") return "ƒ";
  if (t === "method") return "m";
  if (t === "module" || t === "sourcefile") return "M";
  if (t === "test") return "✓";
  return "◇";
}

// -------------------------------------------------------------
// Live Backend Synchronization & Initialization
// -------------------------------------------------------------
let neo4jConnected = false;

function updateWorkspaceStatus(state, details = {}) {
  const pill = $("#backend-status");
  const notice = $("#demo-notice-text");
  const noticeBox = $("#demo-notice");

  let label = "CHECKING…";
  let statusClass = "offline-status";
  let noticeMsg = "";

  switch (state) {
    case "live":
      label = `LIVE (${activeSnapshotId ? activeSnapshotId.slice(0, 8) : "ACTIVE"})`;
      statusClass = "live-status";
      noticeMsg = `Connected to local Neo4j backend (Snapshot: ${activeSnapshotId ? activeSnapshotId.slice(0, 8) : "Default"}). Real code intelligence active.`;
      break;
    case "connected_no_snapshot":
      label = "CONNECTED (NO SNAPSHOT)";
      statusClass = "connected-status";
      noticeMsg = "Connected to local Neo4j backend. Showing illustrative sample data — upload a repository ZIP or select a snapshot to activate real code intelligence.";
      break;
    case "ingesting":
      label = "INGESTING…";
      statusClass = "ingesting-status";
      noticeMsg = "Repository ingestion in progress. Streaming archive entries, extracting AST and writing graph to Neo4j…";
      break;
    case "ingestion_failed":
      label = "INGESTION FAILED";
      statusClass = "failed-status";
      noticeMsg = details.message || "Repository ingestion failed. Review archive contents and upload diagnostics in the upload dialog.";
      break;
    case "degraded":
      label = "DEGRADED (NEO4J OFFLINE)";
      statusClass = "degraded-status";
      noticeMsg = "Backend reachable at 127.0.0.1:8000, but Neo4j is unreachable or degraded. Showing illustrative sample data.";
      break;
    case "offline":
    default:
      label = "OFFLINE (SAMPLE MODE)";
      statusClass = "offline-status";
      noticeMsg = "Backend offline at 127.0.0.1:8000. Exploring local illustrative sample graph.";
      break;
  }

  if (pill) {
    pill.innerHTML = `<i></i> ${esc(label)}`;
    pill.className = `demo-status ${statusClass}`;
  }
  if (notice) {
    notice.textContent = noticeMsg;
  }
  if (noticeBox) {
    noticeBox.hidden = false;
  }

  // Synchronize repo pill
  if (state === "live" && activeSnapshotId) {
    updateRepoPill(activeRepoName || "Repository", activeSnapshotId);
  } else {
    updateRepoPill(isLiveMode() ? activeRepoName : "Sample Project", isLiveMode() ? activeSnapshotId : null);
  }
}

function updateStatusPill(label, state) {
  updateWorkspaceStatus(state);
}

function updateRepoPill(repoName, snapId) {
  const nameEl = $("#repo-pill-name");
  const snapEl = $("#repo-pill-snap");
  if (nameEl) nameEl.textContent = repoName || (snapId ? "Repository" : "Sample Project");
  if (snapEl) snapEl.textContent = snapId ? `Snapshot ${snapId.slice(0, 8)}` : "Illustrative Preview";
}

async function checkBackendHealth() {
  try {
    const health = await window.GraphTraceAPI.getHealth();
    backendAvailable = health.status === "healthy" || health.status === "ok";
    neo4jConnected = Boolean(health.neo4j_connected);
    backendStatus = backendAvailable ? (neo4jConnected ? "connected" : "degraded") : "offline";
    if (!neo4jConnected) {
      updateWorkspaceStatus("degraded");
    } else if (activeSnapshotId) {
      updateWorkspaceStatus("live");
    } else {
      updateWorkspaceStatus("connected_no_snapshot");
    }
  } catch (err) {
    backendAvailable = false;
    neo4jConnected = false;
    backendStatus = "offline";
    updateWorkspaceStatus("offline");
  }
}

async function loadLatestOrSampleRepository() {
  await checkBackendHealth();
  if (!backendAvailable) {
    initSamplePositions();
    updateWorkspaceStatus("offline");
    render(view);
    return;
  }

  try {
    const repos = await window.GraphTraceAPI.getRepositories();
    if (repos && repos.length > 0) {
      const latestRepo = repos[0];
      activeRepoId = latestRepo.repository_id;
      activeRepoName = latestRepo.name;
      const snapshots = await window.GraphTraceAPI.getSnapshots(activeRepoId);
      if (snapshots && snapshots.length > 0) {
        const latestSnap = snapshots[0];
        await switchSnapshot(latestSnap.snapshot_id, latestRepo.name);
        return;
      }
    }
  } catch (err) {
    console.warn("Failed loading repositories, using sample mode:", err);
  }

  // Fallback if no repos uploaded yet
  activeSnapshotId = null;
  activeRepoName = "Sample Project";
  updateWorkspaceStatus(backendAvailable ? (neo4jConnected ? "connected_no_snapshot" : "degraded") : "offline");
  initSamplePositions();
  render(view);
}

async function switchSnapshot(snapshotId, repoName = "") {
  activeSnapshotId = snapshotId;
  if (repoName) activeRepoName = repoName;

  updateRepoPill(activeRepoName, activeSnapshotId);
  try {
    const [graphData, metricsData] = await Promise.all([
      window.GraphTraceAPI.getSnapshotGraph(snapshotId, 250),
      window.GraphTraceAPI.getSnapshotMetrics(snapshotId).catch(() => null)
    ]);

    liveMetrics = metricsData;
    transformGraphData(graphData);
    if (liveNodes.length > 0) {
      selected = liveNodes[0].id;
      await fetchEntityInspectorData(selected);
    }
    liveRequirements = [];
    liveCoverage = null;
    selectedReqTraceability = null;
    loadTraceabilityData();

    // Reset Test Intelligence state for new snapshot
    liveTests = [];
    liveTestingCoverage = null;
    selectedTestEntity = null;
    selectedTestSource = null;
    selectedTestMappings = [];
    liveUnmappedEntities = [];
    liveReqTests = [];
    if (view === "tests") {
      loadTestingData(true);
    }

    // Reset Evidence Explorer state for new snapshot
    evidenceBundle = null;
    evidenceLoading = false;
    evidenceError = null;
    evidenceTargetId = null;
    if (view === "evidence" && selected) {
      loadEvidenceBundle(selected);
    }
    notify(`Loaded snapshot: ${snapshotId.slice(0, 8)}... (${liveNodes.length} nodes)`);
    updateWorkspaceStatus("live");
  } catch (err) {
    console.error("Failed loading snapshot graph:", err);
    notify(`Failed loading snapshot: ${err.message}`);
    activeSnapshotId = null;
    updateWorkspaceStatus(backendAvailable && neo4jConnected ? "connected_no_snapshot" : "degraded");
  }

  render(view);
}

function transformGraphData(graphData) {
  if (!graphData || !graphData.nodes) {
    liveNodes = [];
    liveEdges = [];
    return;
  }

  liveNodes = graphData.nodes.map(n => ({
    id: n.id,
    name: n.name || n.id,
    type: n.type || "Entity",
    kind: (n.type || "code").toLowerCase(),
    symbol: symbolForType(n.type),
    path: n.file_path || "",
    line: n.start_line ? `Lines ${n.start_line}–${n.end_line || n.start_line}` : "Declaration",
    desc: `${n.type} defined in ${n.file_path || "repository"}.`,
    why: n.qualified_name ? `Qualified name: ${n.qualified_name}` : `ID: ${n.id}`,
    in: [],
    out: [],
    sample: n.name
  }));

  const nodeMap = new Map(liveNodes.map(n => [n.id, n]));
  liveEdges = (graphData.edges || []).map(e => {
    const src = nodeMap.get(e.source_id);
    const tgt = nodeMap.get(e.target_id);
    if (src) src.out.push([e.type, e.target_id]);
    if (tgt) tgt.in.push([e.type, e.source_id]);
    return [e.source_id, e.target_id, e.type];
  });

  initLivePositions();
}

async function fetchEntityInspectorData(entityId) {
  if (!entityId) return;
  currentSourceEntityId = entityId;
  selectedEntitySource = null;
  selectedEntitySourceLoading = isLiveMode() && Boolean(activeSnapshotId);
  selectedEntitySourceError = null;
  selectedEntityImpact = null;
  selectedEntityImpactLoading = false;
  selectedEntityImpactError = null;
  selectedEntityRequirements = null;
  selectedEntityRequirementsLoading = isLiveMode() && Boolean(activeSnapshotId);
  selectedEntityTests = null;
  selectedEntityTestsLoading = isLiveMode() && Boolean(activeSnapshotId);
  activeImpactHighlight = null;

  if (!isLiveMode()) return;
  try {
    const promises = [
      window.GraphTraceAPI.getEntity(entityId).catch(() => null),
      window.GraphTraceAPI.getEntityDependencies(entityId).catch(() => null),
    ];
    if (activeSnapshotId) {
      promises.push(
        window.GraphTraceAPI.getSnapshotEntitySource(activeSnapshotId, entityId, 10).catch(err => {
          return { error: (err && (err.payload?.detail || err.message)) || "Source code unavailable" };
        })
      );
      promises.push(
        window.GraphTraceAPI.getEntityRequirements(entityId, activeSnapshotId).catch(err => {
          return { error: (err && (err.payload?.detail || err.message)) || "Requirements unavailable" };
        })
      );
      promises.push(
        window.GraphTraceAPI.getEntityTests(entityId, activeSnapshotId).catch(err => {
          return { error: (err && (err.payload?.detail || err.message)) || "Tests unavailable" };
        })
      );
    }
    const [details, deps, source, reqs, tests] = await Promise.all(promises);
    if (currentSourceEntityId === entityId) {
      selectedEntityDetails = details;
      selectedDependencies = deps;
      if (source && source.error) {
        selectedEntitySource = null;
        selectedEntitySourceError = source.error;
      } else {
        selectedEntitySource = source || null;
        selectedEntitySourceError = null;
      }
      selectedEntitySourceLoading = false;

      selectedEntityRequirements = (reqs && !reqs.error) ? reqs : null;
      selectedEntityRequirementsLoading = false;

      selectedEntityTests = (tests && !tests.error) ? tests : null;
      selectedEntityTestsLoading = false;

      if (tab === "code") {
        renderInspectorSource();
      }
      if (tab === "requirements" || tab === "tests" || tab === "evidence") {
        const insp = $(".inspector");
        if (insp) {
          const n = getNode(selected);
          insp.outerHTML = inspector(n);
          attach();
        }
      }
    }
  } catch (err) {
    console.warn("Could not fetch detailed entity data:", err);
    if (currentSourceEntityId === entityId) {
      selectedEntitySourceLoading = false;
      selectedEntitySourceError = err.message || "Failed to load source";
      selectedEntityRequirementsLoading = false;
      selectedEntityTestsLoading = false;
      if (tab === "code") {
        renderInspectorSource();
      }
    }
  }
}

// -------------------------------------------------------------
// Force-Directed Graph Layout Simulation
// -------------------------------------------------------------
function initSamplePositions() {
  graphPositions = SAMPLE_NODES.map((n, i) => ({
    id: n.id,
    x: 54 + n.x * 1.2,
    y: 42 + n.y * 1.2,
    z: ((i % 3) - 1) * 85,
    ax: 54 + n.x * 1.2,
    ay: 42 + n.y * 1.2
  }));
}

function initLivePositions() {
  const nodes = liveNodes;
  const count = nodes.length;
  if (count === 0) {
    graphPositions = [];
    return;
  }

  const radius = Math.max(180, Math.min(420, Math.sqrt(count) * 45));
  graphPositions = nodes.map((n, i) => {
    const angle = (i / count) * 2 * Math.PI;
    const px = 450 + Math.cos(angle) * (radius * (0.6 + (i % 3) * 0.25));
    const py = 290 + Math.sin(angle) * (radius * (0.6 + (i % 3) * 0.25));
    return {
      id: n.id,
      x: px,
      y: py,
      z: ((i % 5) - 2) * 55,
      ax: px,
      ay: py
    };
  });

  const posMap = new Map(graphPositions.map((p, i) => [p.id, i]));
  for (let step = 0; step < 120; step++) {
    const forces = nodes.map(() => ({ x: 0, y: 0 }));
    // Repulsion between nodes
    for (let i = 0; i < count; i++) {
      for (let j = i + 1; j < count; j++) {
        const a = graphPositions[i], b = graphPositions[j];
        const dx = b.x - a.x, dy = b.y - a.y;
        const d = Math.hypot(dx, dy) || 0.1;
        if (d < 140) {
          const push = (140 - d) * 0.025;
          const fx = (dx / d) * push, fy = (dy / d) * push;
          forces[i].x -= fx; forces[i].y -= fy;
          forces[j].x += fx; forces[j].y += fy;
        }
      }
    }
    // Attraction along edges
    liveEdges.forEach(e => {
      const i = posMap.get(e[0]), j = posMap.get(e[1]);
      if (i === undefined || j === undefined) return;
      const a = graphPositions[i], b = graphPositions[j];
      const dx = b.x - a.x, dy = b.y - a.y;
      const d = Math.hypot(dx, dy) || 0.1;
      const delta = d - 100;
      const force = delta * 0.003;
      const fx = (dx / d) * force, fy = (dy / d) * force;
      forces[i].x += fx; forces[i].y += fy;
      forces[j].x -= fx; forces[j].y -= fy;
    });

    graphPositions.forEach((p, idx) => {
      p.x += forces[idx].x + (450 - p.x) * 0.002;
      p.y += forces[idx].y + (290 - p.y) * 0.002;
      p.x = Math.max(30, Math.min(870, p.x));
      p.y = Math.max(30, Math.min(550, p.y));
    });
  }
}

// -------------------------------------------------------------
// UI Views and HTML Builders
// -------------------------------------------------------------
function hdr(k, t, d, actions) {
  return `<div class="page-header"><div><div class="page-kicker">${k}</div><h1>${t}</h1><p>${d}</p></div><div class="page-actions">${actions || ""}</div></div>`;
}

function btn(text, action, cl) {
  return `<button type="button" class="${cl || "button button-outline button-small"}" data-action="${action}">${text}</button>`;
}

function metricBox(items) {
  return `<div class="metrics">${items.map(m => `<div class="metric"><span class="metric-icon">${m.i}</span><span class="metric-label">${m.l}</span><strong>${m.n}</strong><small>${m.s}</small></div>`).join("")}</div>`;
}

function relations(items) {
  if (!items || !items.length) {
    return `<p class="empty-note">No linked relationships recorded.</p>`;
  }
  return items.map(r => `
    <div class="relation-row">
      <span class="relation-type">${esc(r[0])}</span>
      <button type="button" class="relation-node" data-select-node="${esc(r[1])}">
        ${esc(getNode(r[1]).name)}
      </button>
    </div>
  `).join("");
}

function renderInspectorSource() {
  const viewer = document.getElementById("source-code-viewer");
  if (!viewer) return;

  if (selectedEntitySourceLoading) {
    viewer.textContent = "";
    const loadingDiv = document.createElement("div");
    loadingDiv.className = "source-loading";
    const spinSpan = document.createElement("span");
    spinSpan.className = "spinner";
    loadingDiv.appendChild(spinSpan);
    loadingDiv.appendChild(document.createTextNode(" Loading persistent source code..."));
    viewer.appendChild(loadingDiv);
    return;
  }

  if (selectedEntitySourceError) {
    viewer.textContent = "";
    const errorDiv = document.createElement("div");
    errorDiv.className = "source-unavailable";
    errorDiv.textContent = `⚠️ ${selectedEntitySourceError}`;
    viewer.appendChild(errorDiv);
    return;
  }

  if (!selectedEntitySource || !Array.isArray(selectedEntitySource.lines)) {
    return;
  }

  viewer.textContent = "";

  let firstTargetLineEl = null;
  selectedEntitySource.lines.forEach(lineItem => {
    const lineRow = document.createElement("div");
    lineRow.className = "code-line" + (lineItem.is_target ? " line-target-highlight" : "");

    const lineNumSpan = document.createElement("span");
    lineNumSpan.className = "line-number";
    lineNumSpan.textContent = String(lineItem.line_number);

    const lineContentSpan = document.createElement("span");
    lineContentSpan.className = "line-content";
    lineContentSpan.textContent = lineItem.content;

    lineRow.appendChild(lineNumSpan);
    lineRow.appendChild(lineContentSpan);
    viewer.appendChild(lineRow);

    if (lineItem.is_target && !firstTargetLineEl) {
      firstTargetLineEl = lineRow;
    }
  });

  if (firstTargetLineEl) {
    firstTargetLineEl.scrollIntoView({ block: "nearest" });
  }
}

async function fetchEntityImpactData(entityId, options = {}) {
  if (!entityId) return;
  selectedEntityImpact = null;
  selectedEntityImpactLoading = isLiveMode() && Boolean(activeSnapshotId);
  selectedEntityImpactError = null;

  if (!isLiveMode() || !activeSnapshotId) {
    selectedEntityImpactLoading = false;
    renderInspectorImpact();
    return;
  }

  renderInspectorImpact();

  try {
    const res = await window.GraphTraceAPI.getEntityImpact(entityId, {
      snapshot_id: activeSnapshotId,
      max_depth: options.max_depth || 3,
      max_entities: options.max_entities || 100,
      include_heuristic: options.include_heuristic || false,
      relationship_types: options.relationship_types || ["CALLS", "IMPORTS", "EXTENDS"],
    });
    selectedEntityImpact = res;
    selectedEntityImpactLoading = false;
    selectedEntityImpactError = null;
  } catch (err) {
    selectedEntityImpactLoading = false;
    selectedEntityImpactError = (err && (err.payload?.detail || err.message)) || "Failed to analyze impact.";
  }
  renderInspectorImpact();
}

function highlightImpactPath(impactedId) {
  const result = selectedEntityImpact || pageImpactResult;
  if (!result || !result.all_entities) return;

  const ent = result.all_entities.find(e => e.entity_id === impactedId);
  if (!ent) return;

  const pathNodes = new Set(ent.representative_path || [impactedId, result.target_entity_id]);
  const pathEdges = new Set((ent.evidence || []).map(ev => ev.relationship_id));

  activeImpactHighlight = {
    targetId: result.target_entity_id,
    impactedId: ent.entity_id,
    impactedName: ent.name,
    depth: ent.depth,
    pathNodeIds: pathNodes,
    pathEdgeIds: pathEdges,
  };

  if (view !== "graph") {
    go("graph");
  } else {
    drawGraph();
    renderInspectorImpact();
    notify(`Highlighted impact path: ${ent.name} → ${result.target_name} (${ent.depth} hops).`);
  }
}

function impactCardHTML(e, targetId) {
  const isSelectedPath = activeImpactHighlight && activeImpactHighlight.impactedId === e.entity_id;
  const depthClass = e.category === "heuristic" ? "impact-depth-heuristic" : (e.depth === 1 ? "impact-depth-direct" : "impact-depth-transitive");
  const depthLabel = e.category === "heuristic" ? "Heuristic" : (e.depth === 1 ? "Direct (Depth 1)" : `Indirect (Depth ${e.depth})`);

  const pathBreadcrumbs = (e.representative_path || []).map(id => {
    const node = getNode(id);
    return node ? node.name : id.split(":").pop();
  }).join(" → ");

  const safeEvidenceId = `evidence-${e.entity_id.replace(/[^a-zA-Z0-9]/g, '_')}`;

  return `
    <div class="impact-card ${isSelectedPath ? "selected-path" : ""}">
      <div class="impact-card-head">
        <span class="impact-depth-tag ${depthClass}">${depthLabel}</span>
        <span class="pill">${esc(e.type)}</span>
      </div>
      <div class="impact-card-name">${esc(e.name)}</div>
      <div class="impact-card-path" title="${esc(e.file_path || '')}">${esc(e.file_path || 'Source artifact')}${e.start_line ? `:${e.start_line}-${e.end_line}` : ""}</div>
      <div class="impact-card-types">
        ${(e.traversed_relationship_types || []).map(t => `<span class="impact-rel-tag">${esc(t)}</span>`).join("")}
      </div>
      ${e.representative_path && e.representative_path.length > 2 ? `
        <div class="impact-path-chain" title="Dependency path">
          ⛓️ ${esc(pathBreadcrumbs)}
        </div>
      ` : ""}
      ${e.associated_tests && e.associated_tests.length > 0 ? `
        <div style="margin:4px 0 6px;display:flex;align-items:center;gap:4px;flex-wrap:wrap;">
          <span class="badge-${e.has_verified_test ? 'verified' : 'proposed'}" style="font-size:9px;padding:1px 6px;border-radius:4px;">
            ${e.has_verified_test ? '✓ Verified Test' : '⚠ Proposed Test'} (${e.associated_tests.length})
          </span>
          <span class="tiny-muted" style="font-size:8px;">${esc(e.associated_tests.map(t => t.name).join(", "))}</span>
        </div>
      ` : (e.test_status_summary ? `
        <div style="margin:4px 0 6px;">
          <span class="badge-rejected" style="font-size:8px;padding:1px 5px;border-radius:4px;">⚠️ ${esc(e.test_status_summary)}</span>
        </div>
      ` : "")}
      <div class="impact-card-actions">
        <button type="button" class="button button-outline button-small" style="padding:2px 7px;font-size:9px;" data-highlight-impact-id="${esc(e.entity_id)}">
          ${isSelectedPath ? "Path Active" : "Highlight Path"}
        </button>
        <button type="button" class="button button-dark button-small" style="padding:2px 7px;font-size:9px;" data-select-node="${esc(e.entity_id)}">
          Inspect
        </button>
        <button type="button" class="button button-outline button-small" style="padding:2px 7px;font-size:9px;" data-view-source-id="${esc(e.entity_id)}">
          Code
        </button>
        <button type="button" class="button button-outline button-small" style="padding:2px 7px;font-size:9px;" data-toggle-evidence="${safeEvidenceId}">
          Evidence (${(e.evidence || []).length})
        </button>
      </div>
      <div class="impact-evidence-details" id="${safeEvidenceId}" style="display:none;">
        ${(e.evidence || []).map(ev => `
          <div style="margin-top:4px;">
            <b>${esc(ev.relationship_type)}</b>: <code>${esc(ev.source_file)}:${ev.start_line}</code>
            <span class="tiny-muted">(${esc(ev.extraction_method)}, conf: ${ev.confidence})</span>
          </div>
        `).join("")}
      </div>
    </div>
  `;
}

function generateImpactResultsHTML(res) {
  const isHighlighted = Boolean(activeImpactHighlight);
  let html = `
    <div class="impact-disclaimer">
      <b>Change Impact Analysis</b> · <code>${esc(res.target_name)}</code> (${esc(res.target_type)})<br>
      <span class="tiny-muted">Potentially affected components if this component is modified.</span>
    </div>
    <div class="impact-metrics-grid">
      <div class="impact-metric-pill">
        <div class="impact-metric-val">${res.direct_impact_count}</div>
        <div class="impact-metric-lbl">Direct</div>
      </div>
      <div class="impact-metric-pill">
        <div class="impact-metric-val">${res.transitive_impact_count}</div>
        <div class="impact-metric-lbl">Transitive</div>
      </div>
      <div class="impact-metric-pill">
        <div class="impact-metric-val">${res.heuristic_impact_count}</div>
        <div class="impact-metric-lbl">Heuristic</div>
      </div>
    </div>
  `;

  if (isHighlighted) {
    html += `
      <div style="margin-bottom:10px;">
        <button type="button" class="button button-outline button-small" style="width:100%;font-size:10px;" data-action="clear-impact-highlight">
          ✕ Clear Path Highlighting on Canvas
        </button>
      </div>
    `;
  }

  if (res.total_impacted === 0) {
    html += `
      <div class="callout-info">
        <b>No incoming dependencies found</b><br>
        No callers, subclasses, or importers depend on this entity within the evaluated snapshot.
      </div>
    `;
    return html;
  }

  if (res.direct_entities && res.direct_entities.length > 0) {
    html += `
      <div class="impact-section-title">
        <span>Directly Affected</span>
        <span class="pill">${res.direct_impact_count}</span>
      </div>
      ${res.direct_entities.map(e => impactCardHTML(e, res.target_entity_id)).join("")}
    `;
  }

  if (res.transitive_entities && res.transitive_entities.length > 0) {
    html += `
      <div class="impact-section-title">
        <span>Indirectly Affected</span>
        <span class="pill">${res.transitive_impact_count}</span>
      </div>
      ${res.transitive_entities.map(e => impactCardHTML(e, res.target_entity_id)).join("")}
    `;
  }

  if (res.heuristic_entities && res.heuristic_entities.length > 0) {
    html += `
      <div class="impact-section-title">
        <span>Heuristic Potential</span>
        <span class="pill">${res.heuristic_impact_count}</span>
      </div>
      ${res.heuristic_entities.map(e => impactCardHTML(e, res.target_entity_id)).join("")}
    `;
  }

  return html;
}

function renderInspectorImpact() {
  const mount = document.getElementById("inspector-impact-mount");
  if (!mount) return;

  if (!isLiveMode() || !activeSnapshotId) {
    mount.innerHTML = `
      <div class="callout-info">
        <b>Sample Mode</b><br>
        Upload a repository archive (.zip) to analyze incoming dependencies across live Neo4j relationships.
      </div>
    `;
    return;
  }

  if (selectedEntityImpactLoading) {
    mount.innerHTML = `
      <div class="source-loading">
        <span class="spinner"></span> Analyzing reverse dependency tree...
      </div>
    `;
    return;
  }

  if (selectedEntityImpactError) {
    mount.innerHTML = `
      <div class="source-unavailable">
        <span>⚠️ ${esc(selectedEntityImpactError)}</span>
        <div style="margin-top:8px;">
          <button type="button" class="button button-outline button-small" data-action="retry-entity-impact">Retry Analysis</button>
        </div>
      </div>
    `;
    return;
  }

  const res = selectedEntityImpact;
  if (!res) {
    mount.innerHTML = `
      <div style="text-align:center;padding:16px;">
        <p class="tiny-muted" style="margin-bottom:8px;">Compute direct callers, subclasses, and importers that may be affected if this component changes.</p>
        <button type="button" class="button button-dark button-small" data-action="run-entity-impact">⚡ Run Impact Analysis</button>
      </div>
    `;
    wireImpactEvents(mount);
    return;
  }

  mount.innerHTML = generateImpactResultsHTML(res);
  wireImpactEvents(mount);
}

function wireImpactEvents(container) {
  if (!container) return;

  container.querySelectorAll("[data-toggle-evidence]").forEach(b => {
    b.addEventListener("click", (evt) => {
      evt.stopPropagation();
      const targetId = b.dataset.toggleEvidence;
      const el = document.getElementById(targetId);
      if (el) {
        el.style.display = el.style.display === "none" ? "block" : "none";
      }
    });
  });

  container.querySelectorAll("[data-highlight-impact-id]").forEach(b => {
    b.addEventListener("click", (evt) => {
      evt.stopPropagation();
      const id = b.dataset.highlightImpactId;
      highlightImpactPath(id);
    });
  });

  container.querySelectorAll("[data-view-source-id]").forEach(b => {
    b.addEventListener("click", (evt) => {
      evt.stopPropagation();
      const entId = b.dataset.viewSourceId;
      tab = "code";
      selectNode(entId);
    });
  });

  container.querySelectorAll("[data-select-node]").forEach(b => {
    b.addEventListener("click", (evt) => {
      evt.stopPropagation();
      selectNode(b.dataset.selectNode);
    });
  });

  container.querySelectorAll("[data-action='clear-impact-highlight']").forEach(b => {
    b.addEventListener("click", (evt) => {
      evt.stopPropagation();
      activeImpactHighlight = null;
      drawGraph();
      renderInspectorImpact();
      notify("Impact path highlighting cleared.");
    });
  });

  container.querySelectorAll("[data-action='run-entity-impact']").forEach(b => {
    b.addEventListener("click", (evt) => {
      evt.stopPropagation();
      fetchEntityImpactData(selected);
    });
  });

  container.querySelectorAll("[data-action='retry-entity-impact']").forEach(b => {
    b.addEventListener("click", (evt) => {
      evt.stopPropagation();
      fetchEntityImpactData(selected);
    });
  });
}

function inspectorContent(n) {
  if (tab === "code") {
    if (!isLiveMode()) {
      return `
        <h4>Sample Entity Source</h4>
        <div class="inline-source">${esc(n.sample || `${n.path} (${n.line})`)}</div>
        <p class="tiny-muted" style="margin-top:0.75rem;">Sample mode: Upload a repository ZIP to inspect persistent source code with line-by-line highlighting.</p>
      `;
    }

    const details = selectedEntityDetails;
    const filePath = (selectedEntitySource && selectedEntitySource.file_path) || (details && details.file_path) || n.path || "Source artifact";
    const startLine = (selectedEntitySource && selectedEntitySource.target_start_line) || (details && details.start_line) || (n.line || 1);
    const endLine = (selectedEntitySource && selectedEntitySource.target_end_line) || (details && details.end_line) || (n.line || 1);
    const totalLines = (selectedEntitySource && selectedEntitySource.total_lines) || null;

    return `
      <div class="source-viewer-card">
        <div class="source-header">
          <div class="source-file-path" title="${esc(filePath)}">${esc(filePath)}</div>
          <div class="source-meta-row">
            <span class="source-lines-tag">Lines ${esc(String(startLine))}–${esc(String(endLine))}</span>
            ${totalLines ? `<span class="source-meta-item">${totalLines} lines in file</span>` : ""}
          </div>
        </div>
        ${details && details.docstring ? `<h4>Docstring</h4><div class="inline-source">${esc(details.docstring)}</div>` : ""}
        ${selectedEntitySource && selectedEntitySource.is_truncated ? `
          <div class="source-truncation-banner">
            <span>⚠️ Source truncated: showing lines ${esc(String(selectedEntitySource.slice_start_line))}–${esc(String(selectedEntitySource.slice_end_line))} of ${selectedEntitySource.target_end_line ? `target lines ${esc(String(selectedEntitySource.target_start_line))}–${esc(String(selectedEntitySource.target_end_line))}` : `${selectedEntitySource.total_lines} total lines`}.</span>
          </div>
        ` : ""}
        <div class="source-code-viewer" id="source-code-viewer">
          ${selectedEntitySourceLoading ? `
            <div class="source-loading"><span class="spinner"></span> Loading persistent source code...</div>
          ` : selectedEntitySourceError ? `
            <div class="source-unavailable"><span>⚠️ ${esc(selectedEntitySourceError)}</span></div>
          ` : selectedEntitySource ? `
            <!-- Source lines populated safely via renderInspectorSource -->
          ` : `
            <div class="source-loading"><span class="spinner"></span> Loading persistent source code...</div>
          `}
        </div>
        ${selectedEntitySource ? `
          <div class="source-footer-meta">
            <span>SHA-256: ${esc(selectedEntitySource.sha256_hash ? selectedEntitySource.sha256_hash.slice(0, 16) + "…" : "Verified")}</span>
            <span>Encoding: ${esc(selectedEntitySource.encoding || "utf-8")}</span>
          </div>
        ` : ""}
      </div>
    `;
  }
  if (tab === "dependencies") {
    return `
      <h4>Incoming Callers & References</h4>
      ${relations(n.in)}
      <h4 class="inspector-spaced">Outgoing Calls & Declarations</h4>
      ${relations(n.out)}
    `;
  }
  if (tab === "impact") {
    return `<div id="inspector-impact-mount"></div>`;
  }
  if (tab === "requirements") {
    return renderInspectorRequirements(n);
  }
  if (tab === "tests") {
    return renderInspectorTests(n);
  }
  if (tab === "evidence") {
    return renderInspectorEvidence(n);
  }

  // Overview Tab
  const details = selectedEntityDetails;
  return `
    <h4>Purpose & Provenance</h4>
    <p>${esc(n.desc)}</p>
    <h4>Qualified Name</h4>
    <div class="inline-source">${esc(details ? details.qualified_name : (n.why || n.name))}</div>
    <h4 class="inspector-spaced">Source Coordinates</h4>
    <div class="inline-source">${esc(details ? `${details.file_path}:${details.start_line}-${details.end_line}` : `${n.path} (${n.line})`)}</div>
    <h4 class="inspector-spaced">Relationships</h4>
    <p>${n.in ? n.in.length : 0} incoming · ${n.out ? n.out.length : 0} outgoing evidence links.</p>
  `;
}

function renderInspectorRequirements(n) {
  const isReal = isLiveMode();
  if (!isReal) {
    return `
      <h4>Requirement Traceability</h4>
      <p class="tiny-muted">Requirements are available in Live Neo4j mode. Connect an indexed repository snapshot to inspect and map requirements.</p>
    `;
  }

  const reqsData = selectedEntityRequirements;
  const isLoading = selectedEntityRequirementsLoading;

  if (isLoading) {
    return `<div class="source-loading"><span class="spinner"></span> Loading mapped requirements...</div>`;
  }

  let directHtml = "";
  let transitiveHtml = "";

  if (reqsData && reqsData.requirements && reqsData.requirements.length > 0) {
    const directReqs = reqsData.requirements.filter(r => r.is_direct);
    const transReqs = reqsData.requirements.filter(r => !r.is_direct);

    if (directReqs.length > 0) {
      directHtml = `
        <h4 style="margin-top:8px;">Directly Implemented (${directReqs.length})</h4>
        ${directReqs.map(r => `
          <div class="trace-inspector-card">
            <div class="trace-inspector-card-head">
              <span class="trace-req-key">${esc(r.requirement.requirement_id)}</span>
              <span class="trace-status-badge trace-status-${esc(r.mapping_status)}">${esc(r.mapping_status)}</span>
            </div>
            <strong style="font-size:11px;">${esc(r.requirement.title)}</strong>
            <p class="tiny-muted" style="margin:4px 0;">${esc(r.evidence || r.requirement.description || "")}</p>
            <div style="display:flex;gap:4px;margin-top:6px;align-items:center;">
              <span class="trace-method-badge">${esc(r.mapping_method)}</span>
              ${r.mapping_status === "proposed" ? `
                <button type="button" class="button button-dark button-small trace-action-btn" data-action="verify-mapping" data-map-id="map:${esc(r.requirement.requirement_id)}:${esc(n.id)}:${esc(activeSnapshotId)}">✓ Verify</button>
                <button type="button" class="button button-outline button-small trace-action-btn" data-action="reject-mapping" data-map-id="map:${esc(r.requirement.requirement_id)}:${esc(n.id)}:${esc(activeSnapshotId)}">✗ Reject</button>
              ` : r.mapping_status === "verified" ? `
                <button type="button" class="button button-outline button-small trace-action-btn" data-action="reject-mapping" data-map-id="map:${esc(r.requirement.requirement_id)}:${esc(n.id)}:${esc(activeSnapshotId)}">Revoke</button>
              ` : `
                <button type="button" class="button button-outline button-small trace-action-btn" data-action="verify-mapping" data-map-id="map:${esc(r.requirement.requirement_id)}:${esc(n.id)}:${esc(activeSnapshotId)}">Approve</button>
              `}
              <button type="button" class="button button-outline button-small trace-action-btn" style="color:#dc2626;" data-action="delete-mapping" data-map-id="map:${esc(r.requirement.requirement_id)}:${esc(n.id)}:${esc(activeSnapshotId)}">🗑</button>
            </div>
          </div>
        `).join("")}
      `;
    }

    if (transReqs.length > 0) {
      transitiveHtml = `
        <h4 style="margin-top:10px;">Transitively Affected (${transReqs.length})</h4>
        <p class="tiny-muted" style="margin-bottom:6px;">This component is called/used by components implementing these requirements:</p>
        ${transReqs.map(r => `
          <div class="trace-inspector-card" style="border-left:3px solid #f59e0b;">
            <div class="trace-inspector-card-head">
              <span class="trace-req-key">${esc(r.requirement.requirement_id)}</span>
              <span class="pill" style="font-size:8px;">${r.transitive_distance} hop${r.transitive_distance > 1 ? "s" : ""}</span>
            </div>
            <strong style="font-size:11px;">${esc(r.requirement.title)}</strong>
            ${r.path_via && r.path_via.length > 0 ? `
              <div class="impact-path-chain" style="font-size:8px;margin-top:4px;">
                Via: ${r.path_via.map(p => esc(p.split(":").pop())).join(" → ")}
              </div>
            ` : ""}
          </div>
        `).join("")}
      `;
    }
  }

  const emptyMsg = (!directHtml && !transitiveHtml) ? `
    <p class="tiny-muted" style="margin:10px 0;">No requirements linked to this code entity yet. Click below to establish an implementation mapping.</p>
  ` : "";

  return `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
      <h4 style="margin:0;">Requirement Traceability</h4>
      <button type="button" class="button button-dark button-small" style="font-size:9px;padding:3px 8px;" data-action="open-map-dialog" data-entity-id="${esc(n.id)}">+ Link Requirement</button>
    </div>
    ${emptyMsg}
    ${directHtml}
    ${transitiveHtml}
  `;
}

function renderInspectorTests(n) {
  const isReal = isLiveMode();
  if (!isReal) {
    return `
      <h4>Verification Links</h4>
      <p class="tiny-muted">Test-to-code traceability is available in Live Neo4j mode. Connect an indexed repository snapshot to inspect and map test functions.</p>
    `;
  }

  const testsData = selectedEntityTests;
  const isLoading = selectedEntityTestsLoading;

  if (isLoading) {
    return `<div class="source-loading"><span class="spinner"></span> Loading associated tests...</div>`;
  }

  let directHtml = "";
  let indirectHtml = "";

  if (testsData && testsData.associated_tests) {
    const directTests = testsData.associated_tests.direct_tests || [];
    const indirectTests = testsData.associated_tests.indirect_tests || [];

    if (directTests.length > 0) {
      directHtml = `
        <h4 style="margin-top:8px;">Directly Exercising Tests (${directTests.length})</h4>
        ${directTests.map(t => {
          const m = t.mapping || {};
          const framework = t.framework || "unknown";
          return `
            <div class="trace-inspector-card">
              <div class="trace-inspector-card-head">
                <div style="display:flex;align-items:center;gap:6px;">
                  <span class="badge-${esc(framework)}" style="font-size:9px;padding:2px 6px;border-radius:4px;font-weight:600;">${esc(framework)}</span>
                  <strong style="font-size:11px;">${esc(t.name)}</strong>
                </div>
                <span class="trace-status-badge trace-status-${esc(m.status || 'proposed')}">${esc(m.status || 'proposed')}</span>
              </div>
              <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;margin:3px 0 6px;">
                ${esc(t.file_path || "unknown")}:${t.start_line}-${t.end_line}
              </div>
              ${m.evidence ? `<p class="tiny-muted" style="margin:2px 0 6px;font-style:italic;">Evidence: "${esc(m.evidence)}"</p>` : ""}
              <div style="display:flex;gap:4px;margin-top:6px;align-items:center;flex-wrap:wrap;">
                <span class="trace-method-badge">${esc(m.mapping_method || 'direct_call')}</span>
                ${m.status === "proposed" ? `
                  <button type="button" class="button button-dark button-small trace-action-btn" data-action="verify-test-mapping" data-map-id="${esc(m.id)}">✓ Verify</button>
                  <button type="button" class="button button-outline button-small trace-action-btn" data-action="reject-test-mapping" data-map-id="${esc(m.id)}">✗ Reject</button>
                ` : m.status === "verified" ? `
                  <button type="button" class="button button-outline button-small trace-action-btn" data-action="reject-test-mapping" data-map-id="${esc(m.id)}">Revoke</button>
                ` : `
                  <button type="button" class="button button-outline button-small trace-action-btn" data-action="verify-test-mapping" data-map-id="${esc(m.id)}">Approve</button>
                `}
                <button type="button" class="button button-outline button-small trace-action-btn" style="color:#dc2626;" data-action="delete-test-mapping" data-map-id="${esc(m.id)}">🗑</button>
              </div>
            </div>
          `;
        }).join("")}
      `;
    }

    if (indirectTests.length > 0) {
      indirectHtml = `
        <h4 style="margin-top:10px;">Transitively Associated Tests (Upstream Callers) (${indirectTests.length})</h4>
        <p class="tiny-muted" style="margin-bottom:6px;">These tests target upstream callers that statically depend on this component. Transitive reachability does not guarantee runtime execution or dynamic coverage.</p>
        ${indirectTests.map(t => `
          <div class="trace-inspector-card" style="border-left:3px solid #818cf8;">
            <div class="trace-inspector-card-head">
              <span class="badge-${esc(t.framework || 'unknown')}" style="font-size:9px;padding:1px 5px;border-radius:4px;">${esc(t.framework || 'unknown')}</span>
              <span class="pill" style="font-size:8px;">${t.transitive_distance} hop${t.transitive_distance > 1 ? "s" : ""}</span>
            </div>
            <strong style="font-size:11px;">${esc(t.name)}</strong>
            ${t.path_via && t.path_via.length > 0 ? `
              <div class="impact-path-chain" style="font-size:8px;margin-top:4px;">
                Via: ${t.path_via.map(p => esc(p.split(":").pop())).join(" → ")}
              </div>
            ` : ""}
          </div>
        `).join("")}
      `;
    }
  }

  const emptyMsg = (!directHtml && !indirectHtml) ? `
    <div class="source-unavailable" style="padding:12px;margin:8px 0;">
      No verified test mapping identified
    </div>
    <p class="tiny-muted" style="margin:4px 0 8px;">No test functions in this snapshot have verified call mappings to this component. Visit Test Explorer to inspect test coverage.</p>
  ` : "";

  return `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
      <h4 style="margin:0;">Test Intelligence</h4>
      <button type="button" class="button button-outline button-small" style="font-size:9px;padding:3px 8px;" data-action="goto-tests">Open Explorer ↗</button>
    </div>
    ${emptyMsg}
    ${directHtml}
    ${indirectHtml}
  `;
}

function inspector(n) {
  const isReal = isLiveMode();
  return `
    <aside class="panel inspector">
      <div class="inspector-top">
        <div class="flex-between">
          <span class="pill">${esc(n.type)}</span>
          <span class="tiny-muted">${isReal ? "LIVE NEO4J ENTITY" : "SAMPLE NODE"}</span>
        </div>
        <h3>${esc(n.name)}</h3>
        <div class="inspector-path">${esc(n.path || "Source artifact")}</div>
      </div>
      <div class="inspector-tabs">
        ${[["overview", "Overview"], ["code", "Code"], ["dependencies", "Links"], ["impact", "Impact"], ["requirements", "Requirements"], ["tests", "Tests"], ["evidence", "Evidence"]].map(t =>
          `<button type="button" data-tab="${t[0]}" class="${tab === t[0] ? "active" : ""}">${t[1]}</button>`
        ).join("")}
      </div>
      <div class="inspector-content">${inspectorContent(n)}</div>
      <div class="inspector-actions">
        ${btn("🔍 Evidence Explorer", "open-evidence-explorer", "button button-dark button-small")}
        ${btn("⚡ Analyze Impact", "run-entity-impact", "button button-outline button-small")}
        ${btn("⌘ Edit code", "edit-code", "button button-outline button-small")}
        ${btn("Trace callers", "trace-callers", "button button-outline button-small")}
        ${btn("Trace callees", "trace-callees", "button button-outline button-small")}
      </div>
    </aside>
  `;
}

function legend() {
  return `
    <div class="graph-legend legend-row">
      <span><i class="legend-dot code"></i>Class / Module</span>
      <span><i class="legend-dot" style="background:#59a7ed"></i>Function / Method</span>
      <span><i class="legend-dot test"></i>Test Artifact</span>
      <span><i class="legend-dot req"></i>Requirement</span>
      <span><i class="legend-dot docs"></i>Documentation</span>
    </div>
  `;
}

function row(icon, title, desc, tag) {
  return `<div class="list-item"><span class="list-symbol">${icon}</span><div><strong>${esc(title)}</strong><p>${esc(desc)}</p></div><span class="tag">${esc(tag)}</span></div>`;
}

// -------------------------------------------------------------
// Pages: Overview, Graph, Architecture, Traversal, etc.
// -------------------------------------------------------------
function overviewPage() {
  const nodes = getActiveNodes();
  const edges = getActiveEdges();
  const isReal = isLiveMode();
  const m = isReal ? liveMetrics : null;

  const totalEntities = m ? (m.total_nodes ?? m.total_entities ?? nodes.length) : (isReal ? nodes.length : 6);
  const totalRels = m ? (m.total_relationships ?? edges.length) : (isReal ? edges.length : 5);
  const totalClasses = m && m.node_counts ? (m.node_counts["Class"] || 0) : (isReal ? nodes.filter(n => n.type === "Class").length : 1);
  const totalFuncs = m && m.node_counts ? ((m.node_counts["Function"] || 0) + (m.node_counts["Method"] || 0)) : (isReal ? nodes.filter(n => n.type === "Function" || n.type === "Method").length : 2);
  const totalFiles = m && m.node_counts ? (m.node_counts["SourceFile"] || m.node_counts["Module"] || 1) : 1;

  const actions = `
    ${btn("Upload Repository", "open-upload-modal", "button button-dark button-small")}
    ${btn("Switch Repository", "open-repo-modal", "button button-outline button-small")}
  `;

  const headerTitle = isReal ? activeRepoName : "Sample Project";
  const headerSubtitle = isReal
    ? `Active Snapshot: ${activeSnapshotId ? activeSnapshotId.slice(0, 10) : "Default"} · Live Neo4j Knowledge Graph`
    : (backendAvailable && neo4jConnected
        ? "Illustrative Preview · Backend connected (no snapshot selected). Upload a ZIP repository to index live code."
        : "Illustrative Preview · Exploring sample project (6 entities, 5 relationships). Upload a ZIP repository to index live code.");

  return hdr("WORKSPACE OVERVIEW", headerTitle, headerSubtitle, actions) +
    metricBox([
      { n: totalEntities, l: isReal ? "Graph entities" : "Sample entities", s: isReal ? "Indexed in Neo4j" : "Illustrative demo nodes", i: "⌘" },
      { n: totalRels, l: isReal ? "Relationships" : "Sample relationships", s: isReal ? "Evidence-backed links" : "Illustrative demo links", i: "↗" },
      { n: totalClasses, l: isReal ? "Classes" : "Sample classes", s: isReal ? "Parsed AST classes" : "Illustrative demo class", i: "C" },
      { n: totalFuncs, l: isReal ? "Functions & Methods" : "Sample functions", s: isReal ? "Resolvable call targets" : "Illustrative demo functions", i: "ƒ" },
      { n: totalFiles, l: isReal ? "Source Files" : "Sample files", s: isReal ? "Ingested Python files" : "Illustrative demo file", i: "▤" }
    ]) +
    `<div class="overview-grid">
      <section class="panel">
        <div class="panel-head">
          <div><h2>Knowledge graph</h2><p>Interactive visualization of dependencies and call hierarchies.</p></div>
          ${btn("Explore Full Graph", "goto-graph")}
        </div>
        <div class="panel-body mini-graph" style="height:340px;">
          <canvas id="mini-graph-renderer" style="width:100%;height:100%;display:block;"></canvas>
        </div>
      </section>
      <section class="panel">
        <div class="panel-head">
          <div><h2>Repository Actions</h2><p>Ingest and manage software knowledge graphs.</p></div>
        </div>
        <div class="panel-body onboarding-list">
          <button class="onboarding-item item-button" type="button" data-action="open-upload-modal">
            <span class="step-number">1</span>
            <span><strong>Upload Python Repository ZIP</strong><small>Extracts AST entities, builds relationships and persists directly to Neo4j.</small></span>
            <span class="duration">Fast</span>
          </button>
          <button class="onboarding-item item-button" type="button" data-action="open-repo-modal">
            <span class="step-number">2</span>
            <span><strong>Select Existing Repository Snapshot</strong><small>Switch between existing parsed repositories and snapshots.</small></span>
            <span class="duration">Instant</span>
          </button>
          <button class="onboarding-item item-button" type="button" data-action="run-cycle-detection">
            <span class="step-number">3</span>
            <span><strong>Detect Circular Dependencies</strong><small>Executes Cypher bounded cycle detection (1-5 hops) with canonical rotation deduplication.</small></span>
            <span class="duration">Graph</span>
          </button>
        </div>
      </section>
    </div>
    <div class="two-col section-gap">
      <section class="panel">
        <div class="panel-head">
          <div><h3>Architecture Integrity</h3><p>Graph analysis & call-traceability status.</p></div>
          ${btn("Detect Cycles", "run-cycle-detection")}
        </div>
        <div class="panel-body" id="cycle-summary-container">
          ${row("↗", "Dependency Cycles", "Run cycle detection to discover circular references in this repository.", "Analysis")}
        </div>
      </section>
      <section class="panel">
        <div class="panel-head"><div><h3>Evidence First Policy</h3><p>Zero-cost, local explainability.</p></div></div>
        <div class="panel-body body-copy">
          GraphTrace AI generates all software knowledge graphs deterministically via Tree-sitter CST parsing and Neo4j graph algorithms. Every relationship retains evidentiary source coordinate links.
        </div>
      </section>
    </div>`;
}

function graphPage() {
  const nodes = getActiveNodes();
  const edges = getActiveEdges();
  const node = getNode(selected);

  return hdr("EXPLORE", "Knowledge Graph", isLiveMode() ? `Connected to live Neo4j database (${activeRepoName}).` : "Exploring sample project. Upload a Python ZIP for real repository analysis.",
    btn("Trace Path Between Entities", "prompt-path-modal", "button button-dark button-small") + " " +
    btn("Upload ZIP", "open-upload-modal", "button button-outline button-small")
  ) +
  `<div class="graph-layout">
    <section class="panel graph-panel">
      <div class="graph-toolbar">
        <div>
          <h2>Repository Relationship Map</h2>
          <p>Drag nodes to arrange · Scroll to zoom · Click node to inspect details.</p>
        </div>
        <div class="toolbar-actions">
          <select class="filter-select" id="graph-filter" aria-label="Filter node types">
            <option value="all">All entities</option>
            <option value="class">Classes</option>
            <option value="function">Functions & Methods</option>
            <option value="sourcefile">Files & Modules</option>
          </select>
          <select class="filter-select" id="graph-rel-filter" aria-label="Filter relationship types">
            <option value="all">All relationships</option>
            <option value="CALLS">CALLS</option>
            <option value="DEFINES">DEFINES</option>
            <option value="EXTENDS">EXTENDS</option>
            <option value="IMPORTS">IMPORTS</option>
            <option value="CONTAINS">CONTAINS</option>
          </select>
        </div>
      </div>
      <div class="graph-viewbar">
        <div class="segmented" role="group" aria-label="Graph view mode">
          <button type="button" data-graph-mode="2d" class="${graphMode === "2d" ? "active" : ""}" aria-pressed="${graphMode === "2d"}">2D Map</button>
          <button type="button" data-graph-mode="3d" class="${graphMode === "3d" ? "active" : ""}" aria-pressed="${graphMode === "3d"}">3D Space</button>
        </div>
        <div class="graph-tools">
          <button type="button" data-action="graph-zoom-out" title="Zoom out">−</button>
          <button type="button" data-action="graph-zoom-in" title="Zoom in">＋</button>
          <button type="button" data-action="graph-fit" title="Fit graph">Fit</button>
          <button type="button" data-action="graph-labels" title="Toggle labels">${graphShowLabels ? "Hide labels" : "Show labels"}</button>
          <button type="button" data-action="graph-fullscreen" title="Fullscreen">⛶</button>
        </div>
      </div>
      <div class="graph-canvas graph-stage" id="main-graph">
        <canvas id="graph-renderer" aria-label="Interactive software knowledge graph canvas"></canvas>
        <div class="graph-mode-hint">${graphMode === "2d" ? "2D · Drag nodes to position · Scroll to zoom" : "3D · Drag to rotate · Scroll to zoom"}</div>
      </div>
      ${legend()}
      <div class="graph-statusline">
        <span><i class="live-dot"></i> ${isLiveMode() ? "Neo4j Live" : "Sample Graph"} · ${nodes.length} entities · ${edges.length} relationships</span>
        <span>Selected: <b>${esc(node.name)}</b> (${esc(node.type)})</span>
      </div>
      <div id="trace-path-note" class="trace-path-note" hidden></div>
    </section>
    ${inspector(node)}
  </div>`;
}

function architecturePage() {
  const nodes = getActiveNodes();
  const classes = nodes.filter(n => n.type === "Class");
  const funcs = nodes.filter(n => n.type === "Function" || n.type === "Method");
  const files = nodes.filter(n => n.type === "SourceFile" || n.type === "Module");
  const others = nodes.filter(n => !["Class", "Function", "Method", "SourceFile", "Module"].includes(n.type));

  const groups = [
    { title: "Source Modules & Files", desc: "Top-level modules and repository source files.", items: files },
    { title: "Class Definitions & Hierarchy", desc: "Object-oriented classes and data structures.", items: classes },
    { title: "Functions & Methods", desc: "Executable call graph units.", items: funcs },
    { title: "Support & Miscellaneous", desc: "Requirements, tests and documentation.", items: others }
  ];

  return hdr("EXPLORE", "Architecture Layers", "Inspect repository structure categorized into architectural layers.", btn("Open Knowledge Graph", "goto-graph", "button button-dark button-small")) +
    `<div class="architecture-grid">
      ${groups.map(g => `
        <section class="panel architecture-layer">
          <div class="panel-head">
            <div><h2>${esc(g.title)}</h2><p>${esc(g.desc)}</p></div>
            <span class="layer-count">${g.items.length}</span>
          </div>
          <div class="panel-body architecture-nodes">
            ${g.items.slice(0, 20).map(n => `
              <button class="architecture-node" type="button" data-select-node="${n.id}">
                <span class="architecture-kind ${cls(n)}">${esc(n.symbol)}</span>
                <span><strong>${esc(n.name)}</strong><small>${esc(n.type)} · ${esc((n.path || "").split("/").pop())}</small></span>
                <span class="node-open">↗</span>
              </button>
            `).join("")}
            ${g.items.length > 20 ? `<p class="tiny-muted" style="padding:0.5rem;">+ ${g.items.length - 20} more entities in this layer</p>` : ""}
          </div>
        </section>
      `).join("")}
    </div>`;
}

function impactPage() {
  const nodes = getActiveNodes();
  const node = getNode(selected);
  const eligibleNodes = nodes.filter(n => ["Function", "Method", "Class", "SourceFile", "Module"].includes(n.type));
  const optionsNodes = eligibleNodes.length ? eligibleNodes : nodes;

  return hdr("CHANGE SAFETY", "Deterministic Change Impact Analysis", "Evaluate potential blast radius of modifying code symbols using reverse graph dependencies.",
    `<button class="button button-outline button-small" data-action="goto-graph">Open Graph ↗</button>`
  ) +
  `<div class="impact-page-layout">
    <section class="panel" style="margin-bottom:14px;">
      <div class="panel-head">
        <div>
          <h2>Configure Impact Analysis</h2>
          <p>Select target component and reverse traversal bounds.</p>
        </div>
      </div>
      <div class="panel-body">
        <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;">
          <div style="flex:2;min-width:220px;">
            <label class="select-label" for="page-impact-target">Target Component</label>
            <select id="page-impact-target" class="filter-select" style="width:100%;">
              ${optionsNodes.slice(0, 500).map(n => `<option value="${n.id}" ${n.id === selected ? "selected" : ""}>${esc(n.name)} (${esc(n.type)}) - ${esc(n.path || '')}</option>`).join("")}
            </select>
          </div>
          <div style="flex:1;min-width:110px;">
            <label class="select-label" for="page-impact-depth">Max Depth</label>
            <select id="page-impact-depth" class="filter-select" style="width:100%;">
              <option value="1">1 Hop (Direct only)</option>
              <option value="2">2 Hops</option>
              <option value="3" selected>3 Hops (Standard)</option>
              <option value="5">5 Hops (Deep)</option>
            </select>
          </div>
          <div style="display:flex;align-items:center;gap:6px;padding-bottom:8px;">
            <input type="checkbox" id="page-impact-heuristic">
            <label for="page-impact-heuristic" style="font-size:11px;cursor:pointer;">Include Heuristic</label>
          </div>
          <div>
            <button class="button button-dark button-small" data-action="run-page-impact">⚡ Analyze Impact →</button>
          </div>
        </div>
      </div>
    </section>

    <div id="page-impact-results-mount">
      ${pageImpactLoading ? `
        <div class="panel"><div class="panel-body"><div class="source-loading"><span class="spinner"></span> Analyzing reverse dependency tree...</div></div></div>
      ` : pageImpactError ? `
        <div class="panel"><div class="panel-body"><div class="source-unavailable"><span>⚠️ ${esc(pageImpactError)}</span></div></div></div>
      ` : pageImpactResult ? `
        <div class="panel"><div class="panel-body">${generateImpactResultsHTML(pageImpactResult)}</div></div>
      ` : isLiveMode() ? `
        <div class="panel">
          <div class="panel-body">
            <div style="text-align:center;padding:24px;">
              <h3 style="margin-bottom:8px;">Ready to Analyze Impact</h3>
              <p class="tiny-muted" style="margin-bottom:16px;">Target: <b>${esc(node ? node.name : selected)}</b>. Click below to compute incoming dependency paths from live Neo4j data.</p>
              <button class="button button-dark button-small" data-action="run-page-impact">⚡ Run Impact Analysis</button>
            </div>
          </div>
        </div>
      ` : `
        <div class="two-col">
          <section class="panel">
            <div class="panel-head"><div><h2>Recorded Callers & Dependencies</h2><p>Entities directly linked to ${esc(node.name)}</p></div></div>
            <div class="panel-body">${relations((node.in || []).concat(node.out || []))}</div>
          </section>
          <section class="panel">
            <div class="panel-head"><div><h2>Change Safety Checklist</h2><p>Pre-modification verification steps.</p></div></div>
            <div class="panel-body">
              ${row("1", "Check Callers", "Ensure all callers can accommodate changes to signature or return types.", "Required")}
              ${row("2", "Review Callees", "Verify that internal dependencies remain satisfied.", "Check")}
              ${row("3", "Run Tests", "Execute targeted unit tests verifying caller and callee contracts.", "Verify")}
            </div>
          </section>
        </div>
      `}
    </div>
  </div>`;
}

function traceabilityPage() {
  const isReal = isLiveMode();
  return hdr("AUDITABLE TRACEABILITY", "Requirement-to-Code Traceability Matrix", "Explore explicit deterministic links connecting software requirements to implementation classes, methods, and functions.",
    `<div style="display:flex;gap:8px;">
      <button class="button button-outline button-small" data-action="refresh-traceability">↻ Refresh</button>
      <button class="button button-dark button-small" data-action="open-req-import">↑ Import Requirements</button>
    </div>`
  ) +
  `<div class="traceability-page-layout">
    ${renderTraceabilityCoverage()}
    <div style="display:grid;grid-template-columns:3fr 2fr;gap:16px;">
      <div class="panel">
        <div class="panel-head flex-between">
          <div>
            <h2>Requirements Catalog</h2>
            <p>${liveRequirements ? liveRequirements.length : 0} specification requirements stored for active repository.</p>
          </div>
        </div>
        <div class="panel-body" style="padding:0;">
          ${renderTraceabilityTable()}
        </div>
      </div>
      <div class="panel" id="traceability-detail-panel">
        ${renderTraceabilityDetail()}
      </div>
    </div>
  </div>`;
}

function renderTraceabilityCoverage() {
  if (liveCoverageLoading) {
    return `<div class="trace-coverage-card"><div class="source-loading"><span class="spinner"></span> Loading traceability coverage metrics...</div></div>`;
  }
  if (!liveCoverage) {
    return `
      <div class="trace-coverage-card">
        <div class="trace-coverage-head">
          <div>
            <span class="tiny-muted">AUDITABLE VERIFICATION METRIC</span>
            <h3 style="margin:2px 0 0;">Verified Implementation Coverage</h3>
          </div>
          <div class="trace-coverage-pct">0.0%</div>
        </div>
        <div class="trace-coverage-bar"><div class="trace-coverage-fill" style="width:0%"></div></div>
        <p class="tiny-muted">No coverage calculated yet. Select an active snapshot and import requirements to see metrics.</p>
      </div>
    `;
  }
  const pct = Number(liveCoverage.verified_coverage_percentage || 0).toFixed(1);
  return `
    <div class="trace-coverage-card">
      <div class="trace-coverage-head">
        <div>
          <span class="tiny-muted">AUDITABLE VERIFICATION METRIC</span>
          <h3 style="margin:2px 0 0;">Verified Implementation Coverage</h3>
        </div>
        <div class="trace-coverage-pct">${pct}%</div>
      </div>
      <div class="trace-coverage-bar">
        <div class="trace-coverage-fill" style="width:${Math.min(100, Math.max(0, pct))}%"></div>
      </div>
      <div class="trace-metrics-grid">
        <div class="trace-metric-pill">
          <div class="trace-metric-val">${liveCoverage.total_requirements}</div>
          <div class="trace-metric-lbl">Total Requirements</div>
        </div>
        <div class="trace-metric-pill">
          <div class="trace-metric-val" style="color:#059669;">${liveCoverage.verified_mapped_requirements}</div>
          <div class="trace-metric-lbl">Verified Mapped</div>
        </div>
        <div class="trace-metric-pill">
          <div class="trace-metric-val" style="color:#d97706;">${liveCoverage.proposed_mapped_requirements}</div>
          <div class="trace-metric-lbl">Proposed (Pending)</div>
        </div>
        <div class="trace-metric-pill">
          <div class="trace-metric-val" style="color:#dc2626;">${liveCoverage.unmapped_requirements}</div>
          <div class="trace-metric-lbl">Unmapped Requirements</div>
        </div>
      </div>
    </div>
  `;
}

function renderTraceabilityTable() {
  if (!isLiveMode()) {
    return `<div class="source-unavailable" style="padding:20px;">Traceability requires an active repository snapshot in Neo4j. Select or upload a repository to begin.</div>`;
  }
  if (!liveRequirements || liveRequirements.length === 0) {
    return `<div class="source-unavailable" style="padding:24px;">No requirements imported yet. Click <strong>Import Requirements</strong> to upload JSON, CSV, Markdown, or plain text specs.</div>`;
  }
  return `
    <div class="trace-table-container">
      <table class="trace-table">
        <thead>
          <tr>
            <th>Key</th>
            <th>Type</th>
            <th>Priority</th>
            <th>Title</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          ${liveRequirements.map(r => `
            <tr class="${activeTraceabilityReqId === r.requirement_id ? "active-row" : ""}">
              <td><span class="trace-req-key">${esc(r.requirement_id)}</span></td>
              <td><span class="tag">${esc(r.requirement_type)}</span></td>
              <td><span class="pill" style="font-size:9px;padding:1px 5px;">${esc(r.priority)}</span></td>
              <td><strong>${esc(r.title)}</strong><div class="tiny-muted" style="max-width:240px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(r.description)}</div></td>
              <td>
                <button type="button" class="button button-outline button-small" style="padding:2px 7px;font-size:9px;" data-action="view-req-trace" data-req-id="${esc(r.requirement_id)}">View Trace →</button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderTraceabilityDetail() {
  if (selectedReqTraceabilityLoading) {
    return `<div class="panel-body"><div class="source-loading"><span class="spinner"></span> Loading forward implementations...</div></div>`;
  }
  if (!selectedReqTraceability) {
    return `
      <div class="panel-body">
        <div style="text-align:center;padding:32px 16px;">
          <h3 style="margin-bottom:8px;">Select a Requirement</h3>
          <p class="tiny-muted">Click <strong>View Trace</strong> on any requirement from the catalog to inspect implementing code components and audit verification provenance.</p>
        </div>
      </div>
    `;
  }

  const trace = selectedReqTraceability;
  const req = trace.requirement;
  const imps = trace.implementations || [];

  return `
    <div class="panel-head flex-between">
      <div>
        <div class="flex-between" style="gap:8px;">
          <span class="trace-req-key" style="font-size:14px;">${esc(req.requirement_id)}</span>
          <span class="tag">${esc(req.requirement_type)}</span>
          <span class="pill" style="font-size:9px;">${esc(req.priority)}</span>
        </div>
        <h3 style="margin:4px 0 2px;">${esc(req.title)}</h3>
        <span class="tiny-muted">${esc(req.document_name)} · SHA: ${esc(req.content_hash.slice(0, 10))}…</span>
      </div>
    </div>
    <div class="panel-body">
      <div style="margin-bottom:14px;padding:10px;background:var(--panel-soft);border-radius:8px;font-size:11px;line-height:1.5;">
        ${esc(req.description)}
      </div>

      <div class="flex-between" style="margin-bottom:8px;">
        <h4 style="margin:0;">Implementing Code Entities (${imps.length})</h4>
      </div>

      ${imps.length === 0 ? `
        <div class="source-unavailable" style="padding:16px;">
          No code entities currently implement this requirement in snapshot ${esc(trace.snapshot_id.slice(0, 8))}…
        </div>
      ` : `
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${imps.map(imp => `
            <div class="trace-inspector-card">
              <div class="trace-inspector-card-head">
                <div style="display:flex;align-items:center;gap:6px;">
                  <span class="pill">${esc(imp.entity_type)}</span>
                  <strong>${esc(imp.entity_name)}</strong>
                </div>
                <span class="trace-status-badge trace-status-${esc(imp.mapping.status)}">${esc(imp.mapping.status)}</span>
              </div>
              <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;margin:3px 0 6px;">
                ${esc(imp.file_path || "unknown")}:${imp.start_line}-${imp.end_line}
              </div>
              ${imp.mapping.evidence ? `<p class="tiny-muted" style="margin:0 0 6px;font-style:italic;">"${esc(imp.mapping.evidence)}"</p>` : ""}
              <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                <span class="trace-method-badge">${esc(imp.mapping.mapping_method)}</span>
                ${imp.mapping.status === "proposed" ? `
                  <button type="button" class="button button-dark button-small trace-action-btn" data-action="verify-mapping" data-map-id="${esc(imp.mapping.id)}">✓ Verify</button>
                  <button type="button" class="button button-outline button-small trace-action-btn" data-action="reject-mapping" data-map-id="${esc(imp.mapping.id)}">✗ Reject</button>
                ` : imp.mapping.status === "verified" ? `
                  <button type="button" class="button button-outline button-small trace-action-btn" data-action="reject-mapping" data-map-id="${esc(imp.mapping.id)}">Revoke Verification</button>
                ` : `
                  <button type="button" class="button button-outline button-small trace-action-btn" data-action="verify-mapping" data-map-id="${esc(imp.mapping.id)}">Approve Link</button>
                `}
                <button type="button" class="button button-outline button-small trace-action-btn" style="color:#dc2626;" data-action="delete-mapping" data-map-id="${esc(imp.mapping.id)}">🗑 Delete</button>
                <button type="button" class="button button-outline button-small trace-action-btn" data-select-node="${esc(imp.entity_id)}">Open in Graph ↗</button>
              </div>
            </div>
          `).join("")}
        </div>
      `}
    </div>
  `;
}

async function loadTraceabilityData(force = false) {
  if (!isLiveMode()) return;
  const repoId = activeRepoId || (activeSnapshotId ? activeSnapshotId.split(":")[1] : null);
  if (!repoId) return;

  try {
    if (force || !liveRequirements || liveRequirements.length === 0) {
      liveRequirements = await window.GraphTraceAPI.getRepositoryRequirements(repoId);
    }
    if (activeSnapshotId) {
      liveCoverageLoading = true;
      liveCoverage = await window.GraphTraceAPI.getTraceabilityCoverage(activeSnapshotId).catch(() => null);
      liveCoverageLoading = false;
    }
    if (view === "traceability") {
      render(view);
    }
  } catch (err) {
    console.warn("Failed loading traceability data:", err);
    liveCoverageLoading = false;
  }
}

async function loadRequirementTraceability(reqId) {
  if (!activeSnapshotId || !reqId) return;
  activeTraceabilityReqId = reqId;
  selectedReqTraceabilityLoading = true;
  if (view === "traceability") {
    const detailPanel = $("#traceability-detail-panel");
    if (detailPanel) detailPanel.innerHTML = renderTraceabilityDetail();
  }
  try {
    selectedReqTraceability = await window.GraphTraceAPI.getRequirementTraceability(reqId, activeSnapshotId);
  } catch (err) {
    console.warn("Failed loading requirement traceability:", err);
    notify(`Failed loading traceability: ${err.message}`);
    selectedReqTraceability = null;
  } finally {
    selectedReqTraceabilityLoading = false;
    if (view === "traceability") {
      const detailPanel = $("#traceability-detail-panel");
      if (detailPanel) detailPanel.innerHTML = renderTraceabilityDetail();
      attach();
    }
  }
}

function wireTraceability() {
  wireReqDialogs();
  if (isLiveMode() && (!liveRequirements || liveRequirements.length === 0 || !liveCoverage)) {
    loadTraceabilityData();
  }
}

function openReqImportDialog() {
  const dialog = $("#req-import-dialog");
  if (!dialog) return;
  wireReqDialogs();
  const statusEl = $("#req-import-status");
  if (statusEl) {
    statusEl.hidden = true;
    statusEl.textContent = "";
  }
  dialog.showModal();
}

function openReqMapDialog(targetEntityId) {
  const dialog = $("#req-map-dialog");
  if (!dialog) return;
  wireReqDialogs();

  const entityInput = $("#req-map-entity-id");
  if (entityInput) entityInput.value = targetEntityId || selected || "";

  const selectEl = $("#req-map-req-select");
  if (selectEl) {
    selectEl.innerHTML = '<option value="">Select requirement...</option>' +
      (liveRequirements || []).map(r => `<option value="${esc(r.requirement_id)}">${esc(r.requirement_id)} — ${esc(r.title)}</option>`).join("");
  }

  const statusEl = $("#req-map-status-msg");
  if (statusEl) {
    statusEl.hidden = true;
    statusEl.textContent = "";
  }

  dialog.showModal();
}

function wireReqDialogs() {
  if (reqDialogsWired) return;
  reqDialogsWired = true;

  const importCancel = $("#req-import-cancel-btn");
  if (importCancel) {
    importCancel.addEventListener("click", () => {
      const d = $("#req-import-dialog");
      if (d) d.close();
    });
  }
  const mapCancel = $("#req-map-cancel-btn");
  if (mapCancel) {
    mapCancel.addEventListener("click", () => {
      const d = $("#req-map-dialog");
      if (d) d.close();
    });
  }

  const dropzone = $("#req-import-dropzone");
  const fileInput = $("#req-import-file-input");
  const fileLabel = $("#req-import-file-label");
  if (dropzone && fileInput) {
    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("dragover", e => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", e => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        fileInput.files = e.dataTransfer.files;
        if (fileLabel) fileLabel.textContent = fileInput.files[0].name;
      }
    });
    fileInput.addEventListener("change", () => {
      if (fileInput.files && fileInput.files.length > 0 && fileLabel) {
        fileLabel.textContent = fileInput.files[0].name;
      }
    });
  }

  const importSubmit = $("#req-import-submit-btn");
  if (importSubmit) {
    importSubmit.addEventListener("click", async () => {
      const repoId = activeRepoId || (activeSnapshotId ? activeSnapshotId.split(":")[1] : null);
      if (!repoId) {
        notify("Select an active repository first.");
        return;
      }
      const file = fileInput && fileInput.files && fileInput.files[0];
      const formatSelect = $("#req-import-format");
      const setInput = $("#req-import-set-id");
      const rawText = $("#req-import-raw-content");
      const statusEl = $("#req-import-status");

      const format = formatSelect ? formatSelect.value : "";
      const setId = setInput ? setInput.value.trim() : "";
      const content = rawText ? rawText.value.trim() : "";

      if (!file && !content) {
        if (statusEl) {
          statusEl.hidden = false;
          statusEl.className = "upload-status error";
          statusEl.textContent = "Please select a file or paste content directly.";
        }
        return;
      }

      if (statusEl) {
        statusEl.hidden = false;
        statusEl.className = "upload-status";
        statusEl.innerHTML = '<span class="spinner"></span> Importing and parsing requirements...';
      }

      try {
        let res;
        if (file) {
          res = await window.GraphTraceAPI.importRequirements(repoId, file, {
            format: format || undefined,
            requirement_set_id: setId || undefined,
          });
        } else {
          res = await window.GraphTraceAPI.importRequirements(repoId, {
            content: content,
            format: format || "json",
            requirement_set_id: setId || undefined,
            document_name: "pasted_requirements",
          });
        }

        if (statusEl) {
          statusEl.className = "upload-status success";
          statusEl.textContent = `Successfully imported ${res.length} requirements!`;
        }
        notify(`Imported ${res.length} requirements!`);
        setTimeout(() => {
          const d = $("#req-import-dialog");
          if (d) d.close();
          loadTraceabilityData(true);
        }, 600);
      } catch (err) {
        if (statusEl) {
          statusEl.className = "upload-status error";
          statusEl.textContent = `Import failed: ${err.message}`;
        }
      }
    });
  }

  const mapSubmit = $("#req-map-submit-btn");
  if (mapSubmit) {
    mapSubmit.addEventListener("click", async () => {
      const selectEl = $("#req-map-req-select");
      const entityInput = $("#req-map-entity-id");
      const statusSelect = $("#req-map-status");
      const methodSelect = $("#req-map-method");
      const evidenceInput = $("#req-map-evidence");
      const statusEl = $("#req-map-status-msg");

      const reqId = selectEl ? selectEl.value : "";
      const entityId = entityInput ? entityInput.value : "";
      const mapStatus = statusSelect ? statusSelect.value : "proposed";
      const mapMethod = methodSelect ? methodSelect.value : "manual";
      const evidence = evidenceInput ? evidenceInput.value.trim() : "";

      if (!reqId || !entityId) {
        if (statusEl) {
          statusEl.hidden = false;
          statusEl.className = "upload-status error";
          statusEl.textContent = "Please select a requirement and entity.";
        }
        return;
      }

      if (!activeSnapshotId) {
        notify("No active snapshot selected.");
        return;
      }

      if (statusEl) {
        statusEl.hidden = false;
        statusEl.className = "upload-status";
        statusEl.innerHTML = '<span class="spinner"></span> Creating implementation link...';
      }

      try {
        await window.GraphTraceAPI.createMapping(reqId, {
          entity_id: entityId,
          snapshot_id: activeSnapshotId,
          status: mapStatus,
          mapping_method: mapMethod,
          confidence: 1.0,
          evidence: evidence || undefined,
        });

        if (statusEl) {
          statusEl.className = "upload-status success";
          statusEl.textContent = "Implementation link created successfully!";
        }
        notify("Implementation mapping created!");

        setTimeout(async () => {
          const d = $("#req-map-dialog");
          if (d) d.close();
          if (selected) {
            await fetchEntityInspectorData(selected);
          }
          if (activeTraceabilityReqId) {
            await loadRequirementTraceability(activeTraceabilityReqId);
          }
          await loadTraceabilityData(true);
          render(view);
        }, 600);
      } catch (err) {
        if (statusEl) {
          statusEl.className = "upload-status error";
          statusEl.textContent = `Mapping failed: ${err.message}`;
        }
      }
    });
  }
}

async function handleUpdateMappingStatus(mapId, newStatus) {
  try {
    let verifier = "lead_engineer";
    if (newStatus === "verified") {
      const input = prompt("Enter reviewer attribution for verification audit:", "lead_engineer");
      if (!input || !input.trim()) {
        notify("Verification cancelled: Verifier attribution is required.");
        return;
      }
      verifier = input.trim();
    }
    await window.GraphTraceAPI.updateMappingStatus(mapId, {
      status: newStatus,
      verified_by: verifier,
      evidence: `Updated via UI to ${newStatus}`
    });
    notify(`Mapping status updated to ${newStatus.toUpperCase()}`);
    if (activeSnapshotId) {
      liveCoverage = await window.GraphTraceAPI.getTraceabilityCoverage(activeSnapshotId).catch(() => null);
    }
    if (activeTraceabilityReqId) {
      await loadRequirementTraceability(activeTraceabilityReqId);
    }
    if (selected) {
      await fetchEntityInspectorData(selected);
    }
    render(view);
  } catch (err) {
    notify(`Failed to update mapping: ${err.message}`);
  }
}

async function handleDeleteMapping(mapId) {
  if (!confirm("Are you sure you want to delete this implementation mapping?")) return;
  try {
    await window.GraphTraceAPI.deleteMapping(mapId);
    notify("Implementation mapping removed.");
    if (activeSnapshotId) {
      liveCoverage = await window.GraphTraceAPI.getTraceabilityCoverage(activeSnapshotId).catch(() => null);
    }
    if (activeTraceabilityReqId) {
      await loadRequirementTraceability(activeTraceabilityReqId);
    }
    if (selected) {
      await fetchEntityInspectorData(selected);
    }
    render(view);
  } catch (err) {
    notify(`Failed to delete mapping: ${err.message}`);
  }
}

function testsPage() {
  const isReal = isLiveMode();
  const c = liveTestingCoverage;
  const isLoading = liveTestingCoverageLoading || liveTestsLoading;
  const tests = liveTests || [];

  const coveragePct = c ? (c.verified_coverage_percentage ?? 0) : 0;
  const totalTests = c ? (c.total_tests ?? 0) : tests.length;
  const pytestCount = c ? (c.pytest_count ?? 0) : tests.filter(t => t.framework === "pytest").length;
  const unittestCount = c ? (c.unittest_count ?? 0) : tests.filter(t => t.framework === "unittest").length;
  const verifiedMaps = c ? (c.verified_mappings_count ?? 0) : 0;
  const proposedMaps = c ? (c.proposed_mappings_count ?? 0) : 0;
  const eligibleEntities = c ? (c.total_eligible_code_entities ?? 0) : 0;
  const unmappedEntities = c ? (c.unmapped_code_entities_count ?? 0) : 0;

  const headerActions = `
    ${btn("↻ Refresh", "refresh-testing", "button button-outline button-small")}
    ${btn("Explore Graph", "goto-graph", "button button-dark button-small")}
  `;

  if (!isReal) {
    return hdr("VERIFICATION", "Test Intelligence & Traceability", "Deterministic AST test discovery, source evidence slices, and verified test-mapping coverage.", headerActions) +
      `<section class="panel">
        <div class="panel-head">
          <div><h2>Test Intelligence</h2><p>Static AST test suite mapping and verification evidence.</p></div>
          <span class="pill">Sample Mode</span>
        </div>
        <div class="panel-body">
          <div class="callout-info">
            <b>Live Database Required:</b> Upload a Python repository ZIP to automatically discover test suites (pytest, unittest), extract AST call assertions, compute verified test-mapping coverage, and inspect test source code slices without executing code.
          </div>
        </div>
      </section>`;
  }

  // Auditable metrics bar
  const metricsHTML = `
    <div class="metric-row">
      <div class="metric-card">
        <div class="metric-num">${totalTests}</div>
        <div class="metric-label">Discovered Tests</div>
        <div class="metric-sub">${pytestCount} pytest · ${unittestCount} unittest</div>
      </div>
      <div class="metric-card">
        <div class="metric-num">${verifiedMaps}</div>
        <div class="metric-label">Verified Mappings</div>
        <div class="metric-sub">${proposedMaps} proposed for review</div>
      </div>
      <div class="metric-card">
        <div class="metric-num">${eligibleEntities}</div>
        <div class="metric-label">Eligible Code Entities</div>
        <div class="metric-sub">${unmappedEntities} unmapped production entities</div>
      </div>
      <div class="metric-card" style="min-width:220px;">
        <div class="metric-num" style="color:var(--brand);">${coveragePct.toFixed(1)}%</div>
        <div class="metric-label">Verified Test-Mapping Coverage</div>
        <div class="trace-progress-bar" style="margin-top:6px;height:8px;background:var(--line);border-radius:4px;overflow:hidden;">
          <div style="width:${Math.min(100, coveragePct)}%;height:100%;background:var(--brand);transition:width 0.3s;"></div>
        </div>
      </div>
    </div>
    <div style="margin:-8px 0 16px;font-size:10px;color:var(--muted);font-style:italic;">
      Auditable metric: Verified test-mapping coverage = (distinct eligible code entities with ≥1 verified direct TESTS mapping / total eligible production functions, methods, and classes) × 100%. Denominator strictly excludes test files, fixtures, test helpers, modules, and non-completed snapshots. Transitive callers and proposed mappings are excluded from the verified numerator.
    </div>
  `;

  // Subnavigation tabs
  const subnavHTML = `
    <div class="test-subnav">
      <button type="button" class="test-subnav-btn ${activeTestingTab === "catalog" ? "active" : ""}" data-action="switch-test-tab" data-tab="catalog">
        Test Catalog & Evidence (${totalTests})
      </button>
      <button type="button" class="test-subnav-btn ${activeTestingTab === "unmapped" ? "active" : ""}" data-action="switch-test-tab" data-tab="unmapped">
        Unmapped Production Code (${unmappedEntities})
      </button>
      <button type="button" class="test-subnav-btn ${activeTestingTab === "requirements" ? "active" : ""}" data-action="switch-test-tab" data-tab="requirements">
        Requirement-to-Test Matrix
      </button>
    </div>
  `;

  let tabBodyHTML = "";
  if (activeTestingTab === "catalog") {
    tabBodyHTML = renderTestingCatalogTab(tests, isLoading);
  } else if (activeTestingTab === "unmapped") {
    tabBodyHTML = renderTestingUnmappedTab();
  } else if (activeTestingTab === "requirements") {
    tabBodyHTML = renderTestingRequirementsTab();
  }

  return hdr("VERIFICATION", "Test Intelligence & Traceability", "Deterministic AST test discovery, source evidence slices, and verified test-mapping coverage.", headerActions) +
    metricsHTML +
    subnavHTML +
    tabBodyHTML;
}

function renderTestingCatalogTab(tests, isLoading) {
  if (isLoading && (!tests || tests.length === 0)) {
    return `<section class="panel"><div class="panel-body"><div class="source-loading"><span class="spinner"></span> Discovering test suites...</div></div></section>`;
  }

  // Left column: Filterable test list
  const leftCol = `
    <section class="panel">
      <div class="panel-head flex-between">
        <div>
          <h2 style="font-size:14px;">Discovered Tests</h2>
          <p class="tiny-muted">Static AST-detected test functions & methods</p>
        </div>
        <div class="test-filter-group">
          <button type="button" class="test-filter-btn ${activeTestingFrameworkFilter === 'all' ? 'active' : ''}" data-action="filter-test-framework" data-framework="all">All</button>
          <button type="button" class="test-filter-btn ${activeTestingFrameworkFilter === 'pytest' ? 'active' : ''}" data-action="filter-test-framework" data-framework="pytest">Pytest</button>
          <button type="button" class="test-filter-btn ${activeTestingFrameworkFilter === 'unittest' ? 'active' : ''}" data-action="filter-test-framework" data-framework="unittest">Unittest</button>
        </div>
      </div>
      <div class="panel-body" style="max-height:560px;overflow-y:auto;display:flex;flex-direction:column;gap:6px;padding:10px;">
        ${tests.length === 0 ? `
          <div class="source-unavailable" style="padding:16px;">
            No tests discovered matching framework filter "${esc(activeTestingFrameworkFilter)}".
          </div>
        ` : tests.map(t => {
          const isSelected = selectedTestEntity === t.id;
          return `
            <div class="trace-inspector-card ${isSelected ? 'selected' : ''}" style="cursor:pointer;border-left:3px solid ${t.framework === 'pytest' ? '#6366f1' : '#f97316'};${isSelected ? 'background:var(--panel-soft);' : ''}" data-action="select-test" data-test-id="${esc(t.id)}">
              <div class="trace-inspector-card-head">
                <div style="display:flex;align-items:center;gap:6px;">
                  <span class="badge-${esc(t.framework)}" style="font-size:9px;padding:1px 5px;border-radius:4px;font-weight:600;">${esc(t.framework)}</span>
                  <strong style="font-size:11px;">${esc(t.name)}</strong>
                </div>
                ${t.class_name ? `<span class="pill" style="font-size:8px;">${esc(t.class_name)}</span>` : ""}
              </div>
              <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;margin:3px 0 0;">
                ${esc(t.file_path)}:${t.start_line}-${t.end_line}
              </div>
            </div>
          `;
        }).join("")}
      </div>
    </section>
  `;

  // Right column: Source code slice & exercised targets
  const selectedTestObj = tests.find(t => t.id === selectedTestEntity) || null;
  const rightCol = `
    <section class="panel" id="testing-detail-mount">
      ${!selectedTestEntity ? `
        <div class="panel-body" style="text-align:center;padding:48px 16px;">
          <h3 style="margin-bottom:8px;">Select a Test Function</h3>
          <p class="tiny-muted">Click any test function from the catalog to inspect its persistent source code and exercised implementation entities.</p>
        </div>
      ` : selectedTestSourceLoading || selectedTestMappingsLoading ? `
        <div class="panel-body"><div class="source-loading"><span class="spinner"></span> Loading test source slice and exercised entities...</div></div>
      ` : `
        <div class="panel-head flex-between">
          <div>
            <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;">
              <span class="badge-${esc(selectedTestObj ? selectedTestObj.framework : 'unknown')}" style="font-size:9px;padding:2px 6px;border-radius:4px;font-weight:600;">
                ${esc(selectedTestObj ? selectedTestObj.framework : 'Test')}
              </span>
              <span class="pill" style="font-size:8px;">${esc(selectedTestObj ? selectedTestObj.discovery_method : 'static_ast')}</span>
            </div>
            <h2 style="font-size:14px;margin:0 0 2px;">${esc(selectedTestObj ? selectedTestObj.name : selectedTestEntity)}</h2>
            <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;">
              ${esc(selectedTestObj ? selectedTestObj.qualified_name : selectedTestEntity)}
            </div>
          </div>
          <button type="button" class="button button-outline button-small" data-select-node="${esc(selectedTestEntity)}">View in Graph ↗</button>
        </div>
        <div class="panel-body" style="max-height:560px;overflow-y:auto;padding:12px;">
          <!-- Persistent Source Code Slice Viewer -->
          <h4 style="margin:0 0 6px;font-size:11px;">Test Source Code Slice</h4>
          ${selectedTestSourceError ? `
            <div class="source-unavailable" style="margin-bottom:12px;"><span>⚠️ ${esc(selectedTestSourceError)}</span></div>
          ` : selectedTestSource ? `
            <div class="source-viewer-card" style="margin-bottom:14px;">
              <div class="source-header">
                <div class="source-file-path" title="${esc(selectedTestSource.file_path)}">${esc(selectedTestSource.file_path)}</div>
                <div class="source-meta-row">
                  <span class="source-lines-tag">Lines ${esc(String(selectedTestSource.target_start_line))}–${esc(String(selectedTestSource.target_end_line))}</span>
                  ${selectedTestSource.total_lines ? `<span class="source-meta-item">${selectedTestSource.total_lines} lines in file</span>` : ""}
                </div>
              </div>
              <div class="test-source-box">
                <pre style="margin:0;overflow-x:auto;"><code>${esc(selectedTestSource.source_code || "")}</code></pre>
              </div>
              <div class="source-footer-meta" style="margin-top:6px;">
                <span>SHA-256: ${esc(selectedTestSource.sha256_hash ? selectedTestSource.sha256_hash.slice(0, 16) + "…" : "Verified")}</span>
                <span>Encoding: ${esc(selectedTestSource.encoding || "utf-8")}</span>
              </div>
            </div>
          ` : ""}

          <!-- Exercised Code Targets -->
          <div class="flex-between" style="margin-bottom:8px;">
            <h4 style="margin:0;font-size:11px;">Exercised Code Targets (${selectedTestMappings.length})</h4>
          </div>
          ${selectedTestMappings.length === 0 ? `
            <div class="source-unavailable" style="padding:14px;">
              No direct call assertions or exercised code entities discovered for this test function.
            </div>
          ` : `
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${selectedTestMappings.map(m => `
                <div class="trace-inspector-card">
                  <div class="trace-inspector-card-head">
                    <div style="display:flex;align-items:center;gap:6px;">
                      <span class="pill">${esc(m.target_type)}</span>
                      <strong>${esc(m.target_name)}</strong>
                    </div>
                    <span class="trace-status-badge trace-status-${esc(m.status)}">${esc(m.status)}</span>
                  </div>
                  <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;margin:3px 0 6px;">
                    ${esc(m.file_path || "unknown")}:${m.start_line}-${m.end_line}
                  </div>
                  ${m.evidence ? `<p class="tiny-muted" style="margin:0 0 6px;font-style:italic;">Evidence: "${esc(m.evidence)}"</p>` : ""}
                  <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                    <span class="trace-method-badge">${esc(m.mapping_method)}</span>
                    ${m.status === "proposed" ? `
                      <button type="button" class="button button-dark button-small trace-action-btn" data-action="verify-test-mapping" data-map-id="${esc(m.id)}">✓ Verify</button>
                      <button type="button" class="button button-outline button-small trace-action-btn" data-action="reject-test-mapping" data-map-id="${esc(m.id)}">✗ Reject</button>
                    ` : m.status === "verified" ? `
                      <button type="button" class="button button-outline button-small trace-action-btn" data-action="reject-test-mapping" data-map-id="${esc(m.id)}">Revoke Verification</button>
                    ` : `
                      <button type="button" class="button button-outline button-small trace-action-btn" data-action="verify-test-mapping" data-map-id="${esc(m.id)}">Approve Link</button>
                    `}
                    <button type="button" class="button button-outline button-small trace-action-btn" style="color:#dc2626;" data-action="delete-test-mapping" data-map-id="${esc(m.id)}">🗑 Delete</button>
                    <button type="button" class="button button-outline button-small trace-action-btn" data-select-node="${esc(m.target_entity_id)}">Open in Graph ↗</button>
                  </div>
                </div>
              `).join("")}
            </div>
          `}
        </div>
      `}
    </section>
  `;

  return `<div class="testing-split-layout">${leftCol}${rightCol}</div>`;
}

function renderTestingUnmappedTab() {
  if (liveUnmappedLoading) {
    return `<section class="panel"><div class="panel-body"><div class="source-loading"><span class="spinner"></span> Loading unmapped production entities...</div></div></section>`;
  }

  const unmapped = liveUnmappedEntities || [];

  return `
    <section class="panel">
      <div class="panel-head">
        <div>
          <h2>Unmapped Production Code Entities (${unmapped.length})</h2>
          <p>Eligible production functions, methods, and classes with no verified test mappings.</p>
        </div>
      </div>
      <div class="panel-body">
        <div class="callout-info" style="margin-bottom:14px;">
          <b>Coverage Gap Analysis:</b> The following production components lack verified test relationships in snapshot <code>${esc((activeSnapshotId || "").slice(0, 10))}…</code>. Verifying proposed mappings or authoring test functions targeting these symbols will increase your verified test-mapping coverage.
        </div>
        ${unmapped.length === 0 ? `
          <div class="upload-status success" style="padding:16px;">
            ✓ All eligible production code entities have at least one verified test mapping!
          </div>
        ` : `
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${unmapped.map(u => `
              <div class="trace-inspector-card">
                <div class="trace-inspector-card-head">
                  <div style="display:flex;align-items:center;gap:6px;">
                    <span class="pill">${esc(u.type)}</span>
                    <strong>${esc(u.name)}</strong>
                  </div>
                  <span class="badge-rejected" style="font-size:9px;padding:2px 6px;border-radius:4px;">No Verified Test</span>
                </div>
                <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;margin:3px 0 6px;">
                  ${esc(u.qualified_name || u.id)} · ${esc(u.file_path || "unknown")}:${u.start_line}-${u.end_line}
                </div>
                <div style="display:flex;gap:6px;align-items:center;">
                  <button type="button" class="button button-outline button-small" data-select-node="${esc(u.id)}">Inspect in Graph ↗</button>
                  <button type="button" class="button button-outline button-small" data-view-source-id="${esc(u.id)}">Inspect Code</button>
                </div>
              </div>
            `).join("")}
          </div>
        `}
      </div>
    </section>
  `;
}

function renderTestingRequirementsTab() {
  if (liveReqTestsLoading) {
    return `<section class="panel"><div class="panel-body"><div class="source-loading"><span class="spinner"></span> Loading requirement-to-test matrix...</div></div></section>`;
  }

  const reqTests = liveReqTests || [];

  return `
    <section class="panel">
      <div class="panel-head">
        <div>
          <h2>Requirement-to-Test Traceability Matrix (${reqTests.length})</h2>
          <p>End-to-end evidence chain: Requirement → Implementing Code → Associated Test Cases.</p>
        </div>
      </div>
      <div class="panel-body">
        <div class="callout-info" style="margin-bottom:14px;">
          <b>Dual Traceability:</b> Demonstrates that specified requirements are not only implemented in code, but backed by concrete test verification artifacts.
        </div>
        ${reqTests.length === 0 ? `
          <div class="source-unavailable" style="padding:16px;">
            No requirement-to-test traceability items found for snapshot ${esc((activeSnapshotId || "").slice(0, 10))}…
          </div>
        ` : `
          <div style="display:flex;flex-direction:column;gap:12px;">
            ${reqTests.map(rt => {
              const req = rt.requirement || {};
              const impls = rt.implementing_entities || [];
              return `
                <div class="trace-inspector-card" style="padding:12px;">
                  <div class="trace-inspector-card-head">
                    <div style="display:flex;align-items:center;gap:8px;">
                      <span class="trace-req-key">${esc(req.requirement_id)}</span>
                      <strong style="font-size:12px;">${esc(req.title)}</strong>
                    </div>
                    <span class="tag">${esc(req.priority || "MEDIUM")}</span>
                  </div>
                  <div style="margin-top:8px;padding-left:8px;border-left:2px solid var(--line);">
                    <div class="tiny-muted" style="margin-bottom:4px;font-weight:600;">Implementing Entities & Associated Tests:</div>
                    ${impls.length === 0 ? `
                      <span class="tiny-muted">No implementing entities mapped.</span>
                    ` : `
                      <div style="display:flex;flex-direction:column;gap:6px;">
                        ${impls.map(impl => `
                          <div style="padding:6px;background:var(--panel-soft);border-radius:6px;font-size:11px;">
                            <div class="flex-between">
                              <span><span class="pill" style="font-size:8px;">${esc(impl.entity_type)}</span> <strong>${esc(impl.entity_name)}</strong></span>
                              <span class="trace-status-badge trace-status-${esc(impl.mapping_status)}">${esc(impl.mapping_status)}</span>
                            </div>
                            <div style="margin-top:4px;display:flex;gap:4px;align-items:center;flex-wrap:wrap;">
                              <span class="tiny-muted" style="font-size:9px;">Tests:</span>
                              ${(impl.associated_tests && impl.associated_tests.length > 0) ? impl.associated_tests.map(t => `
                                <span class="badge-${esc(t.framework || 'unknown')}" style="font-size:9px;padding:1px 5px;border-radius:4px;">
                                  ${esc(t.name)} (${esc(t.mapping_status)})
                                </span>
                              `).join("") : `<span class="badge-rejected" style="font-size:8px;padding:1px 5px;border-radius:4px;">No associated test</span>`}
                            </div>
                          </div>
                        `).join("")}
                      </div>
                    `}
                  </div>
                </div>
              `;
            }).join("")}
          </div>
        `}
      </div>
    </section>
  `;
}

async function loadTestingData(force = false) {
  if (!isLiveMode() || !activeSnapshotId) return;
  try {
    liveTestingCoverageLoading = true;
    liveTestsLoading = true;
    if (view === "tests") render("tests");

    const promises = [
      window.GraphTraceAPI.getTestingCoverage(activeSnapshotId).catch(() => null),
      window.GraphTraceAPI.getSnapshotTests(activeSnapshotId, activeTestingFrameworkFilter).catch(() => []),
    ];
    if (activeTestingTab === "unmapped" && (force || !liveUnmappedEntities.length)) {
      liveUnmappedLoading = true;
      promises.push(window.GraphTraceAPI.getUnmappedCodeEntities(activeSnapshotId).catch(() => []));
    }
    if (activeTestingTab === "requirements" && (force || !liveReqTests.length)) {
      liveReqTestsLoading = true;
      promises.push(window.GraphTraceAPI.getRequirementTestTraceability(activeSnapshotId).catch(() => []));
    }

    const [cov, tests, unmapped, reqTests] = await Promise.all(promises);
    liveTestingCoverage = cov;
    liveTestingCoverageLoading = false;
    liveTests = tests || [];
    liveTestsLoading = false;

    if (unmapped !== undefined) {
      liveUnmappedEntities = unmapped || [];
      liveUnmappedLoading = false;
    }
    if (reqTests !== undefined) {
      liveReqTests = reqTests || [];
      liveReqTestsLoading = false;
    }

    if (liveTests.length > 0 && !selectedTestEntity) {
      loadTestDetail(liveTests[0].id);
    } else if (view === "tests") {
      render("tests");
    }
  } catch (err) {
    console.warn("Failed loading testing data:", err);
    liveTestingCoverageLoading = false;
    liveTestsLoading = false;
    liveUnmappedLoading = false;
    liveReqTestsLoading = false;
    if (view === "tests") render("tests");
  }
}

async function loadSnapshotTests(framework) {
  if (!activeSnapshotId) return;
  activeTestingFrameworkFilter = framework;
  liveTestsLoading = true;
  if (view === "tests") render("tests");
  try {
    liveTests = await window.GraphTraceAPI.getSnapshotTests(activeSnapshotId, framework);
    if (liveTests.length > 0 && (!selectedTestEntity || !liveTests.find(t => t.id === selectedTestEntity))) {
      loadTestDetail(liveTests[0].id);
    }
  } catch (err) {
    console.warn("Failed loading filtered tests:", err);
    liveTests = [];
  } finally {
    liveTestsLoading = false;
    if (view === "tests") render("tests");
  }
}

async function loadTestDetail(testEntityId) {
  if (!activeSnapshotId || !testEntityId) return;
  selectedTestEntity = testEntityId;
  selectedTestSourceLoading = true;
  selectedTestMappingsLoading = true;
  selectedTestSourceError = null;

  if (view === "tests") {
    const detailMount = $("#testing-detail-mount");
    if (detailMount) detailMount.innerHTML = `<div class="source-loading"><span class="spinner"></span> Loading test detail...</div>`;
  }

  try {
    const [detail, source] = await Promise.all([
      window.GraphTraceAPI.getTestDetail(testEntityId, activeSnapshotId).catch(() => null),
      window.GraphTraceAPI.getTestSource(testEntityId, activeSnapshotId).catch(err => {
        return { error: (err && (err.payload?.detail || err.message)) || "Test source slice unavailable" };
      }),
    ]);

    selectedTestMappings = (detail && detail.exercised_entities) || [];
    if (source && source.error) {
      selectedTestSource = null;
      selectedTestSourceError = source.error;
    } else {
      selectedTestSource = source || null;
      selectedTestSourceError = null;
    }
  } catch (err) {
    console.warn("Failed loading test detail:", err);
    selectedTestSourceError = err.message || "Failed to load test detail";
  } finally {
    selectedTestSourceLoading = false;
    selectedTestMappingsLoading = false;
    if (view === "tests") {
      render("tests");
    }
  }
}

async function handleUpdateTestMappingStatus(mapId, newStatus) {
  try {
    let verifier = "lead_test_engineer";
    if (newStatus === "verified") {
      const input = prompt("Enter reviewer attribution for test verification audit:", "lead_test_engineer");
      if (!input || !input.trim()) {
        notify("Verification cancelled: Verifier attribution is required.");
        return;
      }
      verifier = input.trim();
    }
    await window.GraphTraceAPI.updateTestMappingStatus(mapId, {
      status: newStatus,
      verified_by: verifier,
      evidence: `Updated via UI to ${newStatus}`
    });
    notify(`Test mapping status updated to ${newStatus.toUpperCase()}`);
    if (activeSnapshotId) {
      liveTestingCoverage = await window.GraphTraceAPI.getTestingCoverage(activeSnapshotId).catch(() => null);
    }
    if (selectedTestEntity) {
      await loadTestDetail(selectedTestEntity);
    }
    if (selected) {
      await fetchEntityInspectorData(selected);
    }
    render(view);
  } catch (err) {
    notify(`Failed to update test mapping: ${err.message}`);
  }
}

async function handleDeleteTestMapping(mapId) {
  if (!confirm("Are you sure you want to delete this test-to-code mapping?")) return;
  try {
    await window.GraphTraceAPI.deleteTestMapping(mapId);
    notify("Test mapping removed.");
    if (activeSnapshotId) {
      liveTestingCoverage = await window.GraphTraceAPI.getTestingCoverage(activeSnapshotId).catch(() => null);
    }
    if (selectedTestEntity) {
      await loadTestDetail(selectedTestEntity);
    }
    if (selected) {
      await fetchEntityInspectorData(selected);
    }
    render(view);
  } catch (err) {
    notify(`Failed to delete test mapping: ${err.message}`);
  }
}

function wireTesting() {
  if (isLiveMode() && (!liveTests || liveTests.length === 0 || !liveTestingCoverage)) {
    loadTestingData();
  }
}

// -------------------------------------------------------------
// Milestone 3.2: Evidence Explorer User Interface
// -------------------------------------------------------------
function renderCertaintyBadge(certainty) {
  const c = (certainty || "deterministic").toLowerCase();
  if (c === "human_verified") {
    return `<span class="certainty-badge certainty-human-verified" title="Human verified provenance">Human Verified</span>`;
  }
  if (c === "heuristic") {
    return `<span class="certainty-badge certainty-heuristic" title="Inferred via heuristic conventions">Heuristic</span>`;
  }
  if (c === "unresolved") {
    return `<span class="certainty-badge certainty-unresolved" title="External or unresolved symbol">Unresolved</span>`;
  }
  return `<span class="certainty-badge certainty-deterministic" title="Syntactically extracted deterministic relationship">Deterministic</span>`;
}

function renderVerificationBadge(status) {
  const s = (status || "not_applicable").toLowerCase();
  if (s === "verified") {
    return `<span class="trace-status-badge trace-status-verified" title="Human verified">Verified</span>`;
  }
  if (s === "proposed") {
    return `<span class="trace-status-badge trace-status-proposed" title="Proposed mapping pending review">Proposed</span>`;
  }
  if (s === "rejected") {
    return `<span class="trace-status-badge trace-status-rejected" title="Rejected mapping">Rejected</span>`;
  }
  return `<span class="tiny-muted" style="font-size:9px;font-family:var(--mono-font);">N/A</span>`;
}

function renderAssociationType(isDirect, distance = 0) {
  if (isDirect) {
    return `<span class="pill" style="font-size:9px;background:rgba(16,185,129,0.15);color:#059669;border-color:rgba(16,185,129,0.3)">Direct</span>`;
  }
  return `<span class="pill" style="font-size:9px;background:rgba(147,51,234,0.15);color:#7c3aed;border-color:rgba(147,51,234,0.3)">Transitive (${distance} hops)</span>`;
}

function renderRequirementCard(r) {
  return `
    <div class="evidence-item-card" style="margin-bottom:0;">
      <div class="evidence-item-head">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <span class="trace-req-key">${esc(r.external_id || r.requirement_id)}</span>
          <span class="tag">${esc(r.priority || "MEDIUM")}</span>
          ${renderVerificationBadge(r.mapping_status)}
          ${renderAssociationType(r.is_direct, r.distance)}
        </div>
        <span class="tiny-muted" style="font-size:9px;">Method: ${esc(r.mapping_method)}</span>
      </div>
      <strong style="font-size:12px;display:block;margin:4px 0 2px;">${esc(r.title)}</strong>
      ${r.description ? `<p style="margin:2px 0 6px;font-size:11px;color:var(--ink-soft);">${esc(r.description)}</p>` : ""}
      ${r.evidence_notes ? `<div class="tiny-muted" style="font-style:italic;margin-top:4px;">Evidence: "${esc(r.evidence_notes)}"</div>` : ""}
      ${r.path_via && r.path_via.length > 0 ? `
        <div class="tiny-muted" style="margin-top:6px;font-family:var(--mono-font);font-size:9px;">
          Dependency Path: ${r.path_via.map(mid => esc(mid.split(":").pop())).join(" → ")}
        </div>
      ` : ""}
    </div>
  `;
}

function renderTestEvidenceCard(t) {
  return `
    <div class="evidence-item-card" style="margin-bottom:0;">
      <div class="evidence-item-head">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <span class="pill" style="font-size:9px;">${esc(t.framework)}</span>
          <strong>${esc(t.test_name)}</strong>
          ${renderVerificationBadge(t.mapping_status)}
          ${renderAssociationType(t.is_direct, 0)}
        </div>
        <div style="display:flex;gap:4px;">
          <button class="button button-outline button-small" style="font-size:10px;padding:2px 8px;" data-select-node="${t.test_entity_id}">Inspect Test ↗</button>
          <button class="button button-outline button-small" style="font-size:10px;padding:2px 8px;" data-view-source-id="${t.test_entity_id}">Test Source ↗</button>
        </div>
      </div>
      <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;margin:3px 0 4px;">
        ${esc(t.file_path)}:${t.start_line}-${t.end_line} · Technique: ${esc(t.mapping_method)}
      </div>
      ${t.evidence_notes ? `<div class="tiny-muted" style="font-style:italic;">Evidence: "${esc(t.evidence_notes)}"</div>` : ""}
    </div>
  `;
}

function renderEvidenceTargetSection(target, bundle) {
  if (!target) {
    return `<div class="source-unavailable">Target entity metadata could not be resolved.</div>`;
  }
  return `
    <div class="panel" style="padding:16px;">
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="pill" style="font-size:12px;">${esc(target.entity_type)}</span>
          <h3 style="margin:0;font-size:16px;">${esc(target.name)}</h3>
        </div>
        <div style="display:flex;gap:6px;">
          <button class="button button-outline button-small" data-select-node="${target.entity_id}">Inspect in Knowledge Graph ↗</button>
          <button class="button button-outline button-small" data-view-source-id="${target.entity_id}">View Source Slices ↗</button>
        </div>
      </div>
      <div class="evidence-target-grid">
        <div class="evidence-target-cell">
          <div class="evidence-target-cell-lbl">Internal Entity ID</div>
          <div class="evidence-target-cell-val">${esc(target.entity_id)}</div>
        </div>
        <div class="evidence-target-cell">
          <div class="evidence-target-cell-lbl">Qualified Symbol Key</div>
          <div class="evidence-target-cell-val">${esc(target.symbol_key || target.name)}</div>
        </div>
        <div class="evidence-target-cell">
          <div class="evidence-target-cell-lbl">Source File & Coordinates</div>
          <div class="evidence-target-cell-val">${esc(target.file_path)}:${target.start_line}-${target.end_line}</div>
        </div>
        <div class="evidence-target-cell">
          <div class="evidence-target-cell-lbl">Snapshot & Repository</div>
          <div class="evidence-target-cell-val">${esc(bundle.snapshot_id.slice(0, 12))}… (${esc(bundle.repository_id)})</div>
        </div>
      </div>
      ${target.docstring ? `
        <div style="margin-top:12px;padding:10px 12px;background:var(--panel-soft);border-radius:6px;border:1px solid var(--line);">
          <div class="evidence-target-cell-lbl">Docstring / Documentation</div>
          <p style="margin:4px 0 0;font-size:11px;color:var(--ink);">${esc(target.docstring)}</p>
        </div>
      ` : ""}
    </div>
  `;
}

function renderEvidenceRequirementsSection(requirements, bundle) {
  if (!requirements || requirements.length === 0) {
    return `
      <div class="panel" style="padding:16px;">
        <div class="source-unavailable">
          <span>ℹ️</span>
          <div>
            <strong>No Software Requirements Mapped</strong>
            <p style="margin:4px 0 0;font-size:11px;">No direct or transitive requirement links are associated with this component in the active snapshot.</p>
          </div>
          <button class="button button-outline button-small" data-action="open-map-dialog" data-entity-id="${bundle.target_entity_id}">+ Map to Requirement</button>
        </div>
      </div>
    `;
  }

  const directVerified = requirements.filter(r => r.is_direct && r.mapping_status === "verified");
  const directProposed = requirements.filter(r => r.is_direct && r.mapping_status === "proposed");
  const transitive = requirements.filter(r => !r.is_direct);

  return `
    <div style="display:flex;flex-direction:column;gap:14px;">
      ${directVerified.length > 0 ? `
        <div class="panel" style="padding:16px;">
          <h4 style="margin-top:0;display:flex;align-items:center;gap:6px;">
            <span>✓ Direct Verified Implementation Requirements</span>
            <span class="pill" style="font-size:10px;">${directVerified.length}</span>
          </h4>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${directVerified.map(r => renderRequirementCard(r)).join("")}
          </div>
        </div>
      ` : ""}

      ${directProposed.length > 0 ? `
        <div class="panel" style="padding:16px;">
          <h4 style="margin-top:0;display:flex;align-items:center;gap:6px;">
            <span>⏳ Direct Proposed Requirements (Pending Review)</span>
            <span class="pill" style="font-size:10px;">${directProposed.length}</span>
          </h4>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${directProposed.map(r => renderRequirementCard(r)).join("")}
          </div>
        </div>
      ` : ""}

      ${transitive.length > 0 ? `
        <div class="panel" style="padding:16px;">
          <h4 style="margin-top:0;display:flex;align-items:center;gap:6px;">
            <span>⤷ Transitively Associated Requirements</span>
            <span class="pill" style="font-size:10px;">${transitive.length}</span>
          </h4>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${transitive.map(r => renderRequirementCard(r)).join("")}
          </div>
        </div>
      ` : ""}
    </div>
  `;
}

function renderEvidenceDependenciesSection(relationships, codeEntities, targetId) {
  if (!relationships || relationships.length === 0) {
    return `<div class="panel" style="padding:16px;"><div class="source-unavailable">No outgoing dependencies or incoming callers recorded.</div></div>`;
  }

  const entityMap = new Map((codeEntities || []).map(e => [e.entity_id, e]));
  const outgoing = relationships.filter(r => r.source_id === targetId);
  const incoming = relationships.filter(r => r.target_id === targetId);

  return `
    <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(320px, 1fr));gap:16px;">
      <div class="panel" style="padding:16px;">
        <h4 style="margin-top:0;">Outgoing Dependencies (${outgoing.length})</h4>
        <p class="tiny-muted" style="margin-bottom:10px;">Functions, classes, or modules invoked or extended by target.</p>
        ${outgoing.length === 0 ? `<div class="tiny-muted">No outgoing calls or imports.</div>` : `
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${outgoing.map(rel => {
              const targetEnt = entityMap.get(rel.target_id);
              const targetName = targetEnt ? targetEnt.name : rel.target_id.split(":").pop();
              return `
                <div class="test-mapping-row" style="background:var(--panel-soft);border-radius:6px;padding:10px 12px;">
                  <div>
                    <div style="display:flex;align-items:center;gap:6px;">
                      <span class="pill" style="font-size:9px;">${esc(rel.relationship_type)}</span>
                      <strong>${esc(targetName)}</strong>
                      ${renderCertaintyBadge(rel.certainty)}
                    </div>
                    <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;margin-top:3px;">
                      ${esc(targetEnt ? targetEnt.file_path : "external")}${rel.call_line ? ` (line ${rel.call_line})` : ""}
                    </div>
                  </div>
                  <button class="button button-outline button-small" style="font-size:10px;padding:3px 8px;" data-select-node="${rel.target_id}">Inspect ↗</button>
                </div>
              `;
            }).join("")}
          </div>
        `}
      </div>

      <div class="panel" style="padding:16px;">
        <h4 style="margin-top:0;">Incoming Callers (${incoming.length})</h4>
        <p class="tiny-muted" style="margin-bottom:10px;">Functions or methods directly invoking target.</p>
        ${incoming.length === 0 ? `<div class="tiny-muted">No incoming callers discovered.</div>` : `
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${incoming.map(rel => {
              const callerEnt = entityMap.get(rel.source_id);
              const callerName = callerEnt ? callerEnt.name : rel.source_id.split(":").pop();
              return `
                <div class="test-mapping-row" style="background:var(--panel-soft);border-radius:6px;padding:10px 12px;">
                  <div>
                    <div style="display:flex;align-items:center;gap:6px;">
                      <span class="pill" style="font-size:9px;">${esc(rel.relationship_type)}</span>
                      <strong>${esc(callerName)}</strong>
                      ${renderCertaintyBadge(rel.certainty)}
                    </div>
                    <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;margin-top:3px;">
                      ${esc(callerEnt ? callerEnt.file_path : "unknown")}${rel.call_line ? ` (line ${rel.call_line})` : ""}
                    </div>
                  </div>
                  <button class="button button-outline button-small" style="font-size:10px;padding:3px 8px;" data-select-node="${rel.source_id}">Inspect ↗</button>
                </div>
              `;
            }).join("")}
          </div>
        `}
      </div>
    </div>
  `;
}

function renderEvidenceImpactSection(summary, items, codeEntities) {
  const entityMap = new Map((codeEntities || []).map(e => [e.entity_id, e]));
  const impactItems = (items || []).filter(it => it.evidence_type === "impact_direct" || it.evidence_type === "impact_transitive");

  const directImpact = impactItems.filter(it => it.evidence_type === "impact_direct");
  const transitiveImpact = impactItems.filter(it => it.evidence_type === "impact_transitive");

  return `
    <div class="panel" style="padding:16px;">
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:14px;">
        <div>
          <h4 style="margin:0;">Change Impact Blast Radius</h4>
          <p class="tiny-muted" style="margin:2px 0 0;">Components affected if this component is altered (max depth reached: ${summary.max_depth_reached || 0}).</p>
        </div>
        <div style="display:flex;gap:6px;">
          <span class="pill">Total: ${summary.total_impacted || impactItems.length}</span>
          <span class="pill">Direct: ${summary.direct_impacted_count || directImpact.length}</span>
          <span class="pill">Transitive: ${summary.transitive_impacted_count || transitiveImpact.length}</span>
        </div>
      </div>

      ${impactItems.length === 0 ? `
        <div class="source-unavailable">No dependent entities in blast radius. This component is an entry point or leaf in the graph.</div>
      ` : `
        <div style="display:flex;flex-direction:column;gap:10px;">
          ${impactItems.map(it => {
            const ent = entityMap.get(it.source_entity_id);
            const isDirect = it.evidence_type === "impact_direct";
            const depth = it.metadata && it.metadata.depth ? it.metadata.depth : (isDirect ? 1 : 2);
            const intermediates = (it.metadata && it.metadata.intermediate_entities) || [];
            return `
              <div class="evidence-item-card" style="margin-bottom:0;">
                <div class="evidence-item-head">
                  <div style="display:flex;align-items:center;gap:6px;">
                    <span class="pill" style="font-size:9px;">${isDirect ? "Direct (Depth 1)" : `Transitive (Depth ${depth})`}</span>
                    <strong>${esc(ent ? ent.name : it.source_entity_id.split(":").pop())}</strong>
                    ${renderCertaintyBadge(it.certainty)}
                  </div>
                  <div style="display:flex;gap:4px;">
                    <button class="button button-outline button-small" style="font-size:10px;padding:2px 8px;" data-select-node="${it.source_entity_id}">Inspect ↗</button>
                    <button class="button button-outline button-small" style="font-size:10px;padding:2px 8px;" data-view-source-id="${it.source_entity_id}">Source ↗</button>
                  </div>
                </div>
                <div class="evidence-item-explanation">${esc(it.explanation)}</div>
                ${intermediates.length > 0 ? `
                  <div style="margin-top:6px;font-size:10px;color:var(--muted);font-family:var(--mono-font);">
                    Via: ${intermediates.map(mid => {
                      const mEnt = entityMap.get(mid);
                      return esc(mEnt ? mEnt.name : mid.split(":").pop());
                    }).join(" → ")}
                  </div>
                ` : ""}
              </div>
            `;
          }).join("")}
        </div>
      `}
    </div>
  `;
}

function renderEvidenceTestingSection(tests, bundle) {
  if (!tests || tests.length === 0) {
    return `
      <div class="panel" style="padding:16px;">
        <div class="evidence-alert-box evidence-alert-warning" style="margin-bottom:12px;">
          <strong>⚠️ Coverage Gap Identified:</strong> No direct or transitive test cases were discovered exercising this component in snapshot <code>${esc(bundle.snapshot_id.slice(0, 10))}…</code>.
        </div>
        <p class="tiny-muted">Authoring an automated test function or verifying proposed test links will increase your test-to-code traceability coverage.</p>
      </div>
    `;
  }

  const directVerified = tests.filter(t => t.is_direct && t.mapping_status === "verified");
  const directProposed = tests.filter(t => t.is_direct && t.mapping_status === "proposed");
  const transitive = tests.filter(t => !t.is_direct);

  return `
    <div style="display:flex;flex-direction:column;gap:14px;">
      ${directVerified.length > 0 ? `
        <div class="panel" style="padding:16px;">
          <h4 style="margin-top:0;display:flex;align-items:center;gap:6px;">
            <span>✓ Direct Verified Test Cases</span>
            <span class="pill" style="font-size:10px;">${directVerified.length}</span>
          </h4>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${directVerified.map(t => renderTestEvidenceCard(t)).join("")}
          </div>
        </div>
      ` : `
        <div class="evidence-alert-box evidence-alert-warning">
          <strong>⚠️ Missing Verified Direct Tests:</strong> While test calls or upstream callers may exist, no direct test mapping has been explicitly verified for this component.
        </div>
      `}

      ${directProposed.length > 0 ? `
        <div class="panel" style="padding:16px;">
          <h4 style="margin-top:0;display:flex;align-items:center;gap:6px;">
            <span>⏳ Proposed Direct Tests (Pending Review)</span>
            <span class="pill" style="font-size:10px;">${directProposed.length}</span>
          </h4>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${directProposed.map(t => renderTestEvidenceCard(t)).join("")}
          </div>
        </div>
      ` : ""}

      ${transitive.length > 0 ? `
        <div class="panel" style="padding:16px;">
          <h4 style="margin-top:0;display:flex;align-items:center;gap:6px;">
            <span>⤷ Transitively Associated Tests (Upstream Callers)</span>
            <span class="pill" style="font-size:10px;">${transitive.length}</span>
          </h4>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${transitive.map(t => renderTestEvidenceCard(t)).join("")}
          </div>
        </div>
      ` : ""}
    </div>
  `;
}

function renderEvidenceSourceSection(sourceExcerpts) {
  if (!sourceExcerpts || sourceExcerpts.length === 0) {
    return `<div class="panel" style="padding:16px;"><div class="source-unavailable">No persistent source code excerpts retrieved for this bundle.</div></div>`;
  }

  return `
    <div style="display:flex;flex-direction:column;gap:14px;">
      ${sourceExcerpts.map(src => `
        <div class="evidence-source-card">
          <div class="evidence-source-meta">
            <div>
              <strong style="font-size:12px;">${esc(src.file_path)}</strong>
              <span class="tiny-muted" style="margin-left:6px;">Lines ${src.start_line}–${src.end_line} (target: ${src.target_start_line}–${src.target_end_line}, total lines: ${src.total_file_lines})</span>
            </div>
            <div style="display:flex;align-items:center;gap:6px;">
              ${src.is_truncated ? `<span class="pill" style="color:#d97706;border-color:rgba(245,158,11,0.3);">Truncated by line cap</span>` : ""}
              <span class="evidence-hash-pill" title="Cryptographic SHA-256 integrity digest">SHA-256: ${esc(src.source_hash.slice(0, 16))}…</span>
            </div>
          </div>
          <div class="test-source-box" style="max-height:360px;margin-bottom:8px;">
            <pre style="margin:0;"><code>${esc(src.content)}</code></pre>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;font-size:10px;color:var(--muted);">
            <span>Full Hash: <code>${esc(src.source_hash)}</code></span>
            <span>Encoding: ${esc(src.encoding || "utf-8")}</span>
          </div>
        </div>
      `).join("")}
    </div>
  `;
}

function renderEvidenceAllItemsSection(items, bundle) {
  if (!items || items.length === 0) {
    return `<div class="panel" style="padding:16px;"><div class="source-unavailable">No ranked evidence items available.</div></div>`;
  }

  return `
    <div class="panel" style="padding:16px;">
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
        <h4 style="margin:0;">Prioritized Evidence Items (${items.length} items)</h4>
        <span class="tiny-muted">Ranked deterministically across monotonic tiers 1–11</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:10px;">
        ${items.map(it => `
          <div class="evidence-item-card" id="evidence-item-${esc(it.id)}">
            <div class="evidence-item-head">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <span class="evidence-rank-badge">#${it.rank}</span>
                <span class="pill" style="font-size:9px;font-weight:700;">${esc(it.evidence_type)}</span>
                ${renderCertaintyBadge(it.certainty)}
                ${renderVerificationBadge(it.verification_status)}
              </div>
              <div style="display:flex;gap:4px;">
                ${it.source_entity_id ? `
                  <button class="button button-outline button-small" style="font-size:10px;padding:2px 8px;" data-select-node="${it.source_entity_id}">Inspect Entity ↗</button>
                ` : ""}
                ${it.file_path ? `
                  <button class="button button-outline button-small" style="font-size:10px;padding:2px 8px;" data-view-source-id="${it.source_entity_id}">View Source ↗</button>
                ` : ""}
              </div>
            </div>
            <div class="evidence-item-explanation">${esc(it.explanation)}</div>
            <div class="evidence-meta-row">
              <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;">
                ID: ${esc(it.id)}
              </div>
              <div class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;">
                ${it.file_path ? `${esc(it.file_path)}${it.start_line ? `:${it.start_line}-${it.end_line}` : ""}` : "Graph Traversal"}
              </div>
            </div>
          </div>
        `).join("")}
      </div>
    </div>
  `;
}

function renderEvidenceAIExplanationSection(bundle) {
  const isConfigured = llmConfig && llmConfig.is_configured;
  const activeModel = isConfigured ? `${llmConfig.provider_type}:${llmConfig.model}` : "None";

  return `
    <div class="panel" style="padding:16px;">
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
        <div>
          <h4 style="margin:0;display:flex;align-items:center;gap:6px;">
            <span>✳ Grounded AI Explanation (BYOK)</span>
            ${isConfigured ? `<span class="pill" style="font-size:10px;background:rgba(16,185,129,0.1);color:#059669;">${esc(activeModel)}</span>` : `<span class="pill" style="font-size:10px;background:rgba(239,68,68,0.1);color:#dc2626;">Not Configured</span>`}
          </h4>
          <p class="tiny-muted" style="margin:4px 0 0;">Strict evidence grounding: The LLM receives this deterministic bundle only and must cite evidence item IDs for all claims.</p>
        </div>
        <div>
          <button type="button" class="button button-outline button-small" data-action="open-ai-settings">⚙️ AI Settings</button>
        </div>
      </div>

      ${!isConfigured ? `
        <div class="callout-warning" style="margin-bottom:14px;">
          <b>No AI Provider Configured:</b> GraphTrace AI uses a Bring Your Own API Key (BYOK) model. Configure your OpenAI, Google Gemini, Anthropic, or OpenAI-compatible key to enable explanations.
          <div style="margin-top:8px;">
            <button type="button" class="button button-dark button-small" data-action="open-ai-settings">Configure API Key ↗</button>
          </div>
        </div>
      ` : `
        <div style="margin-bottom:14px;">
          <label class="select-label" for="evidence-ai-question-input">Focus Question (Optional)</label>
          <div style="display:flex;gap:8px;margin-top:4px;">
            <input type="text" id="evidence-ai-question-input" class="form-input" placeholder="e.g. How does this component authenticate requests, and what tests verify it?" style="flex:1;">
            <button type="button" class="button button-dark button-small" id="evidence-ai-generate-btn" ${llmExplaining ? "disabled" : ""}>
              ${llmExplaining ? "Generating..." : "Generate Explanation ↗"}
            </button>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;margin-top:6px;gap:8px;">
            <label style="font-size:11px;display:flex;align-items:center;gap:6px;cursor:pointer;color:var(--ink);">
              <input type="checkbox" id="evidence-ai-include-sources-check" checked>
              <span>Transmit source code excerpts to LLM (uncheck for metadata-only mode)</span>
            </label>
            <span class="tiny-muted" style="font-size:10px;">⚠️ Sends evidence to ${esc(activeModel)} via HTTPS</span>
          </div>
        </div>
      `}

      <div id="evidence-ai-results-mount">
        ${llmExplaining ? `
          <div class="source-loading" style="padding:24px 0;">
            <span class="spinner"></span>
            Grounded reasoning in progress using <b>${esc(activeModel)}</b> over ${bundle.items ? bundle.items.length : 0} deterministic evidence facts...
          </div>
        ` : llmExplanationError ? `
          <div class="evidence-alert-box evidence-alert-danger">
            <strong>⚠️ Explanation Failed:</strong> ${esc(llmExplanationError)}
            <div style="margin-top:6px;">
              <button type="button" class="button button-outline button-small" data-action="retry-evidence-ai">Retry</button>
            </div>
          </div>
        ` : llmExplanation ? renderGroundedExplanationCard(llmExplanation) : `
          <div style="background:var(--panel-soft);border:1px dashed var(--line);border-radius:8px;padding:20px;text-align:center;">
            <div style="font-size:24px;margin-bottom:6px;">✳</div>
            <strong>Ready to Generate Grounded Explanation</strong>
            <p class="tiny-muted" style="margin:4px 0 0;">Click 'Generate Explanation' to synthesize a factual, cited summary of this component's purpose, requirements, dependencies, and test coverage.</p>
          </div>
        `}
      </div>
    </div>
  `;
}

function renderGroundedExplanationCard(explanation) {
  const claims = explanation.claims || [];
  const groundedCount = explanation.grounded_claims_count || 0;
  const flaggedCount = explanation.flagged_claims_count || 0;
  const totalCitations = explanation.total_citations || 0;
  const tokenUsage = explanation.token_usage;
  const latency = explanation.latency_ms;
  const codeIncluded = explanation.source_excerpts_transmitted;

  return `
    <div class="ai-explanation-panel">
      <div class="ai-explanation-header">
        <div class="ai-explanation-title">
          <span>✳ Grounded Explanation</span>
          <span class="pill" style="font-size:10px;">${esc(explanation.model_used)}</span>
        </div>
        <div class="ai-meta-pills">
          <span class="pill" style="font-size:10px;background:rgba(16,185,129,0.1);color:#059669;">✓ ${groundedCount} Grounded</span>
          ${flaggedCount > 0 ? `<span class="pill" style="font-size:10px;background:rgba(239,68,68,0.1);color:#dc2626;">⚠ ${flaggedCount} Flagged</span>` : ""}
          <span class="pill" style="font-size:10px;">${totalCitations} Citations</span>
          ${tokenUsage ? `<span class="pill" style="font-size:10px;">📊 ${tokenUsage.total_tokens} tok (${tokenUsage.prompt_tokens} in / ${tokenUsage.completion_tokens} out)</span>` : ""}
          ${latency != null ? `<span class="pill" style="font-size:10px;">⚡ ${latency} ms</span>` : ""}
          <span class="pill" style="font-size:10px;">${codeIncluded ? "Code Excerpts" : "Metadata-Only"}</span>
          <span class="tiny-muted" style="font-family:var(--mono-font);font-size:9px;">Bundle: ${esc(explanation.retrieval_request_id ? explanation.retrieval_request_id.slice(0, 10) : "")}…</span>
        </div>
      </div>

      <div class="ai-summary-box">
        <strong>Summary:</strong> ${esc(explanation.summary)}
      </div>

      <div style="margin-top:12px;">
        <h5 style="margin:0 0 8px;font-size:11px;text-transform:uppercase;letter-spacing:0.5px;color:var(--muted);">Factual Claims & Evidence Citations (${claims.length})</h5>
        <div class="grounded-claims-container">
          ${claims.map(c => {
            const statusClass = c.grounding_status.toLowerCase();
            const citations = c.cited_evidence_ids || [];
            return `
              <div class="grounded-claim-card">
                <div class="claim-header">
                  <div class="claim-text">${esc(c.claim_text)}</div>
                  <span class="grounding-badge ${statusClass}">${esc(c.grounding_status)}</span>
                </div>
                <div class="claim-citations">
                  <span class="tiny-muted" style="font-size:10px;margin-right:2px;">Citations:</span>
                  ${citations.length === 0 ? `<span class="tiny-muted" style="font-style:italic;">None</span>` : citations.map(cid => `
                    <button type="button" class="citation-pill" data-citation-id="${esc(cid)}" title="Jump to evidence item #${esc(cid)}">
                      #${esc(cid)} ↗
                    </button>
                  `).join("")}
                </div>
                ${c.validation_notes && c.validation_notes.length > 0 ? `
                  <div class="claim-notes">
                    ${c.validation_notes.map(n => `• ${esc(n)}`).join("<br>")}
                  </div>
                ` : ""}
              </div>
            `;
          }).join("")}
        </div>
      </div>

      ${explanation.unsupported_notes ? `
        <div class="unsupported-notes-box">
          <strong>Limitations & Missing Evidence:</strong> ${esc(explanation.unsupported_notes)}
        </div>
      ` : ""}

      <div style="font-size:9px;color:var(--muted);margin-top:8px;line-height:1.4;">
        ℹ️ <i>Verification semantics: Grounding status proves citation referential integrity (cited IDs exist in the retrieved evidence bundle) rather than semantic truth entailment.</i>
      </div>
    </div>
  `;
}

function generateEvidenceResultsHTML(bundle) {
  const stats = bundle.statistics || {};
  const items = bundle.items || [];
  const reqs = bundle.requirements || [];
  const deps = bundle.dependency_relationships || [];
  const tests = bundle.tests || [];
  const excerpts = bundle.source_excerpts || [];
  const impactSummary = bundle.impact_summary || {};
  const impactTotal = impactSummary.total_impacted || 0;

  return `
    <div style="display:flex;flex-direction:column;gap:14px;">
      <!-- Alerts & Notices -->
      ${bundle.is_truncated ? `
        <div class="evidence-alert-box evidence-alert-warning">
          <strong>⚠️ Evidence Bundle Truncated:</strong> Total gathered facts exceeded <code>max_evidence_items=${items.length}</code> limit.
          ${(bundle.truncation_reasons || []).map(r => `<div>• ${esc(r)}</div>`).join("")}
        </div>
      ` : ""}

      ${bundle.warnings && bundle.warnings.length > 0 ? `
        <div class="evidence-alert-box evidence-alert-danger">
          <strong>⚠️ Validation Invariant Warnings:</strong>
          ${bundle.warnings.map(w => `<div>• ${esc(w)}</div>`).join("")}
        </div>
      ` : ""}

      ${bundle.missing_evidence && bundle.missing_evidence.length > 0 ? `
        <div class="evidence-alert-box evidence-alert-info">
          <strong>ℹ️ Missing Evidence Dimensions:</strong>
          ${bundle.missing_evidence.map(m => `<div>• ${esc(m)}</div>`).join("")}
        </div>
      ` : ""}

      <!-- KPI Summary Bar -->
      <div class="evidence-metrics-bar">
        <div class="evidence-metric-card">
          <div class="evidence-metric-val">${stats.total_items || items.length}</div>
          <div class="evidence-metric-lbl">Total Items</div>
        </div>
        <div class="evidence-metric-card">
          <div class="evidence-metric-val" style="color:#2563eb;">${stats.deterministic_count || 0}</div>
          <div class="evidence-metric-lbl">Deterministic</div>
        </div>
        <div class="evidence-metric-card">
          <div class="evidence-metric-val" style="color:#059669;">${stats.human_verified_count || 0}</div>
          <div class="evidence-metric-lbl">Human Verified</div>
        </div>
        <div class="evidence-metric-card">
          <div class="evidence-metric-val" style="color:#d97706;">${stats.heuristic_count || 0}</div>
          <div class="evidence-metric-lbl">Heuristic (${bundle.include_heuristic ? "Included" : "Excluded"})</div>
        </div>
        <div class="evidence-metric-card">
          <div class="evidence-metric-val">${stats.requirements_count || reqs.length}</div>
          <div class="evidence-metric-lbl">Requirements</div>
        </div>
        <div class="evidence-metric-card">
          <div class="evidence-metric-val">${stats.tests_count || tests.length}</div>
          <div class="evidence-metric-lbl">Test Cases</div>
        </div>
        <div class="evidence-metric-card">
          <div class="evidence-metric-val">${stats.dependencies_count || deps.length}</div>
          <div class="evidence-metric-lbl">Dependencies</div>
        </div>
        <div class="evidence-metric-card">
          <div class="evidence-metric-val">${stats.retrieval_duration_ms ? stats.retrieval_duration_ms.toFixed(1) + " ms" : "—"}</div>
          <div class="evidence-metric-lbl">Retrieval Latency</div>
        </div>
      </div>

      <!-- Section Navigation Tabs -->
      <div class="evidence-tabs-nav">
        <button type="button" class="evidence-tab-btn ${activeEvidenceSection === "all" ? "active" : ""}" data-action="switch-evidence-section" data-section="all">
          All Ranked Items (${items.length})
        </button>
        <button type="button" class="evidence-tab-btn ${activeEvidenceSection === "ai_explain" ? "active" : ""}" data-action="switch-evidence-section" data-section="ai_explain" style="color:var(--accent, #2563eb);font-weight:600;">
          ✳ Ask AI (BYOK)
        </button>
        <button type="button" class="evidence-tab-btn ${activeEvidenceSection === "target" ? "active" : ""}" data-action="switch-evidence-section" data-section="target">
          Target Entity
        </button>
        <button type="button" class="evidence-tab-btn ${activeEvidenceSection === "requirements" ? "active" : ""}" data-action="switch-evidence-section" data-section="requirements">
          Requirements (${reqs.length})
        </button>
        <button type="button" class="evidence-tab-btn ${activeEvidenceSection === "dependencies" ? "active" : ""}" data-action="switch-evidence-section" data-section="dependencies">
          Dependencies & Callers (${deps.length})
        </button>
        <button type="button" class="evidence-tab-btn ${activeEvidenceSection === "impact" ? "active" : ""}" data-action="switch-evidence-section" data-section="impact">
          Change Impact (${impactTotal})
        </button>
        <button type="button" class="evidence-tab-btn ${activeEvidenceSection === "testing" ? "active" : ""}" data-action="switch-evidence-section" data-section="testing">
          Testing (${tests.length})
        </button>
        <button type="button" class="evidence-tab-btn ${activeEvidenceSection === "source" ? "active" : ""}" data-action="switch-evidence-section" data-section="source">
          Source Evidence (${excerpts.length})
        </button>
      </div>

      <!-- Active Section View -->
      <div>
        ${activeEvidenceSection === "ai_explain" ? renderEvidenceAIExplanationSection(bundle) :
          activeEvidenceSection === "target" ? renderEvidenceTargetSection(bundle.target_entity, bundle) :
          activeEvidenceSection === "requirements" ? renderEvidenceRequirementsSection(reqs, bundle) :
          activeEvidenceSection === "dependencies" ? renderEvidenceDependenciesSection(deps, bundle.code_entities, bundle.target_entity_id) :
          activeEvidenceSection === "impact" ? renderEvidenceImpactSection(impactSummary, items, bundle.code_entities) :
          activeEvidenceSection === "testing" ? renderEvidenceTestingSection(tests, bundle) :
          activeEvidenceSection === "source" ? renderEvidenceSourceSection(excerpts) :
          renderEvidenceAllItemsSection(items, bundle)}
      </div>
    </div>
  `;
}

function renderInspectorEvidence(n) {
  const isReal = isLiveMode();
  if (!isReal) {
    return `
      <h4>Deterministic Evidence</h4>
      <div class="callout-info">
        <b>Live Neo4j Required:</b> Evidence retrieval connects requirements, AST dependencies, change blast radius, test associations, and persistent source excerpts from live indexed snapshots.
      </div>
    `;
  }

  if (evidenceLoading) {
    return `
      <h4>Deterministic Evidence</h4>
      <div class="source-loading"><span class="spinner"></span> Assembling evidence bundle...</div>
    `;
  }

  if (evidenceError) {
    return `
      <h4>Deterministic Evidence</h4>
      <div class="source-unavailable">
        <span>⚠️ ${esc(evidenceError)}</span>
        <div style="margin-top:8px;">
          <button class="button button-outline button-small" data-action="open-evidence-explorer">Open Evidence Explorer ↗</button>
        </div>
      </div>
    `;
  }

  if (evidenceBundle && evidenceTargetId === n.id) {
    const stats = evidenceBundle.statistics || {};
    const topItems = (evidenceBundle.items || []).slice(0, 3);
    return `
      <h4>Deterministic Evidence (${stats.total_items || 0} items)</h4>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 10px;">
        <span class="pill">Deterministic: ${stats.deterministic_count || 0}</span>
        <span class="pill">Verified Reqs: ${stats.requirements_count || 0}</span>
        <span class="pill">Tests: ${stats.tests_count || 0}</span>
      </div>
      ${evidenceBundle.is_truncated ? `
        <div class="evidence-alert-box evidence-alert-warning" style="margin-bottom:8px;padding:6px 8px;font-size:10px;">
          ⚠️ Truncated at max limit (${evidenceBundle.items.length} items retained).
        </div>
      ` : ""}
      <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:12px;">
        ${topItems.map(it => `
          <div class="evidence-item-card" style="padding:8px 10px;margin-bottom:0;">
            <div style="display:flex;align-items:center;gap:6px;">
              <span class="evidence-rank-badge">#${it.rank}</span>
              ${renderCertaintyBadge(it.certainty)}
              <span class="pill" style="font-size:9px;">${esc(it.evidence_type)}</span>
            </div>
            <p style="font-size:10px;margin:4px 0 0;color:var(--ink);">${esc(it.explanation)}</p>
          </div>
        `).join("")}
      </div>
      <button class="button button-dark button-small" style="width:100%;" data-action="open-evidence-explorer">Open Full Evidence Explorer →</button>
    `;
  }

  return `
    <h4>Deterministic Evidence</h4>
    <p class="tiny-muted" style="margin-bottom:12px;">Retrieve full evidence bundle across requirements, dependencies, blast radius, tests, and source excerpts for <b>${esc(n.name)}</b>.</p>
    <button class="button button-dark button-small" style="width:100%;" data-action="open-evidence-explorer">🔍 Launch Evidence Explorer →</button>
  `;
}

async function loadEvidenceBundle(entityId, options = {}) {
  if (!isLiveMode() || !activeSnapshotId) {
    evidenceBundle = null;
    evidenceLoading = false;
    evidenceError = "Evidence retrieval requires a live indexed snapshot.";
    if (view === "evidence") render("evidence");
    return;
  }

  const targetId = entityId || selected;
  evidenceTargetId = targetId;
  evidenceLoading = true;
  evidenceError = null;

  if (view === "evidence") {
    render("evidence");
  } else if (tab === "evidence") {
    const insp = $(".inspector");
    if (insp) {
      insp.outerHTML = inspector(getNode(selected));
      attach();
    }
  }

  const depth = options.depth || evidenceDepth;
  const maxItems = options.maxItems || evidenceMaxItems;
  const includeHeuristic = options.includeHeuristic !== undefined ? options.includeHeuristic : evidenceIncludeHeuristic;
  const includeSource = options.includeSource !== undefined ? options.includeSource : evidenceIncludeSource;

  try {
    const payload = {
      target_entity_id: targetId,
      snapshot_id: activeSnapshotId,
      include_heuristic: includeHeuristic,
      include_source_excerpts: includeSource,
      max_depth: depth,
      max_evidence_items: maxItems,
    };
    const bundle = await window.GraphTraceAPI.retrieveEvidence(payload);
    evidenceBundle = bundle;
    evidenceLoading = false;
    evidenceError = null;
  } catch (err) {
    console.error("Evidence retrieval failed:", err);
    evidenceBundle = null;
    evidenceLoading = false;
    evidenceError = err.message || "Failed to retrieve evidence bundle from backend.";
  }

  if (view === "evidence") {
    render("evidence");
  } else if (tab === "evidence") {
    const insp = $(".inspector");
    if (insp) {
      insp.outerHTML = inspector(getNode(selected));
      attach();
    }
  }
}

function evidencePage() {
  const nodes = getActiveNodes();
  const node = getNode(selected);
  const eligibleNodes = nodes.filter(n => ["Function", "Method", "Class", "SourceFile", "Module"].includes(n.type));
  const optionsNodes = eligibleNodes.length ? eligibleNodes : nodes;

  const header = hdr("EVIDENCE-FIRST REASONING", "Deterministic Evidence Explorer", "Inspect multi-source factual evidence connecting requirements, AST dependencies, blast radius, test suites, and source excerpts for downstream LLM explainability.",
    `<button class="button button-outline button-small" data-action="goto-graph">Open Knowledge Graph ↗</button>`
  );

  const controls = `
    <div class="evidence-page-layout">
      <section class="panel" style="margin-bottom:14px;">
        <div class="panel-head">
          <div>
            <h2>Configure Evidence Retrieval</h2>
            <p>Assemble deterministic facts from live Neo4j for a focal component.</p>
          </div>
        </div>
        <div class="panel-body">
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;">
            <div style="flex:2;min-width:220px;">
              <label class="select-label" for="page-evidence-target">Target Component</label>
              <select id="page-evidence-target" class="filter-select" style="width:100%;">
                ${optionsNodes.slice(0, 500).map(n => `<option value="${n.id}" ${n.id === selected ? "selected" : ""}>${esc(n.name)} (${esc(n.type)}) - ${esc(n.path || "")}</option>`).join("")}
              </select>
            </div>
            <div style="flex:1;min-width:100px;">
              <label class="select-label" for="page-evidence-depth">Max Depth</label>
              <select id="page-evidence-depth" class="filter-select" style="width:100%;">
                <option value="1" ${evidenceDepth === 1 ? "selected" : ""}>1 Hop</option>
                <option value="2" ${evidenceDepth === 2 ? "selected" : ""}>2 Hops</option>
                <option value="3" ${evidenceDepth === 3 ? "selected" : ""}>3 Hops (Standard)</option>
                <option value="5" ${evidenceDepth === 5 ? "selected" : ""}>5 Hops (Deep)</option>
              </select>
            </div>
            <div style="flex:1;min-width:110px;">
              <label class="select-label" for="page-evidence-max-items">Max Items</label>
              <select id="page-evidence-max-items" class="filter-select" style="width:100%;">
                <option value="25" ${evidenceMaxItems === 25 ? "selected" : ""}>25 Items</option>
                <option value="50" ${evidenceMaxItems === 50 ? "selected" : ""}>50 Items</option>
                <option value="100" ${evidenceMaxItems === 100 ? "selected" : ""}>100 Items</option>
                <option value="200" ${evidenceMaxItems === 200 ? "selected" : ""}>200 Items</option>
                <option value="300" ${evidenceMaxItems === 300 ? "selected" : ""}>300 Items</option>
              </select>
            </div>
            <div style="display:flex;align-items:center;gap:6px;padding-bottom:8px;">
              <input type="checkbox" id="page-evidence-heuristic" ${evidenceIncludeHeuristic ? "checked" : ""}>
              <label for="page-evidence-heuristic" style="font-size:11px;cursor:pointer;">Include Heuristic</label>
            </div>
            <div style="display:flex;align-items:center;gap:6px;padding-bottom:8px;">
              <input type="checkbox" id="page-evidence-source" ${evidenceIncludeSource ? "checked" : ""}>
              <label for="page-evidence-source" style="font-size:11px;cursor:pointer;">Source Slices</label>
            </div>
            <div>
              <button class="button button-dark button-small" data-action="retrieve-evidence">🔍 Retrieve Evidence →</button>
            </div>
          </div>
        </div>
      </section>

      <div id="page-evidence-results-mount">
        ${!isLiveMode() || !activeSnapshotId ? `
          <div class="panel">
            <div class="panel-body">
              <div class="callout-info">
                <b>Live Neo4j Required:</b> Evidence Explorer requires an indexed repository snapshot.
                Upload a codebase ZIP archive or switch to a live snapshot to inspect multi-dimensional graph evidence.
              </div>
            </div>
          </div>
        ` : evidenceLoading ? `
          <div class="panel">
            <div class="panel-body">
              <div class="source-loading">
                <span class="spinner"></span>
                Assembling multi-source deterministic evidence bundle for <b>${esc(node ? node.name : selected)}</b> from live Neo4j graph...
              </div>
            </div>
          </div>
        ` : evidenceError ? `
          <div class="panel">
            <div class="panel-body">
              <div class="source-unavailable">
                <span>⚠️ ${esc(evidenceError)}</span>
                <div style="margin-top:10px;">
                  <button class="button button-outline button-small" data-action="retrieve-evidence">Retry Retrieval</button>
                </div>
              </div>
            </div>
          </div>
        ` : evidenceBundle ? generateEvidenceResultsHTML(evidenceBundle) : `
          <div class="panel">
            <div class="panel-body">
              <div style="text-align:center;padding:24px;">
                <h3 style="margin-bottom:8px;">Ready to Explore Evidence</h3>
                <p class="tiny-muted" style="margin-bottom:16px;">Target component: <b>${esc(node ? node.name : selected)}</b> in snapshot <code>${esc(activeSnapshotId.slice(0, 10))}…</code>. Click below to gather cross-cutting facts.</p>
                <button class="button button-dark button-small" data-action="retrieve-evidence">🔍 Retrieve Evidence Bundle</button>
              </div>
            </div>
          </div>
        `}
      </div>
    </div>
  `;

  return header + controls;
}

function wireEvidence() {
  const targetSelect = $("#page-evidence-target");
  if (targetSelect) {
    targetSelect.addEventListener("change", () => {
      selected = targetSelect.value;
      evidenceTargetId = selected;
      evidenceBundle = null;
      evidenceError = null;
      llmExplanation = null;
      llmExplanationError = null;
      render("evidence");
      loadEvidenceBundle(selected);
    });
  }

  const generateAiBtn = $("#evidence-ai-generate-btn");
  if (generateAiBtn) {
    generateAiBtn.addEventListener("click", () => {
      const input = $("#evidence-ai-question-input");
      generateEvidenceAI(input ? input.value.trim() : "");
    });
  }

  // Auto-load if in live mode with snapshot and target, and nothing has loaded yet
  if (isLiveMode() && activeSnapshotId && selected && !evidenceBundle && !evidenceLoading && !evidenceError) {
    loadEvidenceBundle(selected);
  }
}

async function generateEvidenceAI(question) {
  if (!evidenceTargetId && !selected) {
    notify("Select a target component first.");
    return;
  }
  const targetId = evidenceTargetId || selected;
  const includeSourcesCheck = $("#evidence-ai-include-sources-check");
  const includeSources = includeSourcesCheck ? includeSourcesCheck.checked : true;

  llmExplaining = true;
  llmExplanationError = null;
  render("evidence");

  try {
    const resp = await window.GraphTraceAPI.generateLLMExplanation({
      target_entity_id: targetId,
      snapshot_id: activeSnapshotId || undefined,
      question: question || undefined,
      max_depth: evidenceDepth,
      max_evidence_items: evidenceMaxItems,
      include_heuristic: evidenceIncludeHeuristic,
      include_source_excerpts: includeSources,
    });
    llmExplanation = resp;
    notify(`Grounded explanation generated using ${resp.model_used}`);
  } catch (err) {
    llmExplanationError = (err.payload && err.payload.detail) || err.message || "Failed to generate AI explanation.";
    notify(`AI explanation failed: ${llmExplanationError}`);
  } finally {
    llmExplaining = false;
    render("evidence");
  }
}

let aiSettingsWired = false;

async function loadLLMProviderStatus() {
  try {
    llmConfig = await window.GraphTraceAPI.getLLMProviderStatus();
    updateTopbarAIStatus();
  } catch (err) {
    console.warn("Failed to load LLM provider status:", err);
  }
}

function updateTopbarAIStatus() {
  const btn = $("#topbar-ai-settings-btn");
  if (!btn) return;
  if (llmConfig && llmConfig.is_configured) {
    btn.innerHTML = `<span>✳</span> ${esc(llmConfig.provider_type)}: ${esc(llmConfig.model)}`;
    btn.classList.remove("button-glass");
    btn.classList.add("button-outline");
  } else {
    btn.innerHTML = `<span>✳</span> AI Settings`;
    btn.classList.add("button-glass");
    btn.classList.remove("button-outline");
  }
}

async function openAISettingsDialog() {
  const dialog = $("#ai-settings-dialog");
  if (!dialog) return;
  wireAISettings();

  // Load catalog if not loaded yet
  if (!llmProvidersCatalog || llmProvidersCatalog.length === 0) {
    try {
      llmProvidersCatalog = await window.GraphTraceAPI.getLLMProviders();
    } catch (err) {
      console.warn("Could not load LLM providers catalog:", err);
    }
  }

  // Load latest status
  try {
    llmConfig = await window.GraphTraceAPI.getLLMProviderStatus();
    updateTopbarAIStatus();
  } catch (err) {
    console.warn("Could not load provider status:", err);
  }

  populateAISettingsForm();
  dialog.showModal();
}

function populateAISettingsForm() {
  const badge = $("#llm-config-status-badge");
  const providerSelect = $("#llm-provider-select");
  const baseUrlInput = $("#llm-base-url-input");
  const apiKeyInput = $("#llm-api-key-input");
  const statusMsg = $("#llm-settings-status-msg");

  if (statusMsg) {
    statusMsg.hidden = true;
    statusMsg.textContent = "";
  }

  if (badge) {
    if (llmConfig && llmConfig.is_configured) {
      badge.textContent = `Active: ${llmConfig.provider_type} / ${llmConfig.model}`;
      badge.style.background = "rgba(16, 185, 129, 0.1)";
      badge.style.color = "#059669";
    } else {
      badge.textContent = "Not Configured";
      badge.style.background = "rgba(239, 68, 68, 0.1)";
      badge.style.color = "#dc2626";
    }
  }

  if (llmConfig && llmConfig.is_configured) {
    if (providerSelect) providerSelect.value = llmConfig.provider_type;
    if (baseUrlInput) baseUrlInput.value = llmConfig.base_url || "";
    if (apiKeyInput) {
      apiKeyInput.value = "";
      apiKeyInput.placeholder = `Active key: ${llmConfig.masked_api_key} (leave empty to keep)`;
    }
  } else {
    if (apiKeyInput) {
      apiKeyInput.value = "";
      apiKeyInput.placeholder = "Paste your API key (write-only; held in RAM only)";
    }
  }

  updateProviderModelsDropdown();
}

let manualModelMode = false;

function updateProviderModelsDropdown() {
  const providerSelect = $("#llm-provider-select");
  const modelSelect = $("#llm-model-select");
  const customModelInput = $("#llm-custom-model-input");
  const baseUrlGroup = $("#llm-base-url-group");
  const baseUrlHint = $("#llm-base-url-hint");
  const docsLink = $("#llm-docs-link");
  const modeToggleBtn = $("#llm-model-mode-toggle");
  if (!providerSelect || !modelSelect) return;

  const currentProvider = providerSelect.value;
  const catalogItem = (llmProvidersCatalog || []).find(p => p.provider_type === currentProvider);

  if (docsLink) {
    docsLink.href = (catalogItem && catalogItem.docs_url) || "https://platform.openai.com/api-keys";
  }

  const isGeneric = currentProvider === "openai_compatible";

  if (isGeneric) {
    if (baseUrlGroup) baseUrlGroup.style.display = "block";
    if (baseUrlHint) baseUrlHint.textContent = "(Required: e.g. http://127.0.0.1:8000/v1)";
    if (customModelInput) customModelInput.style.display = "block";
    modelSelect.style.display = "none";
    if (modeToggleBtn) modeToggleBtn.style.display = "none";
    if (llmConfig && llmConfig.provider_type === "openai_compatible" && llmConfig.model) {
      if (customModelInput) customModelInput.value = llmConfig.model;
    }
  } else {
    if (modeToggleBtn) modeToggleBtn.style.display = "inline-block";
    if (baseUrlGroup) baseUrlGroup.style.display = "block";
    if (baseUrlHint) baseUrlHint.textContent = "(Optional override endpoint)";

    if (manualModelMode) {
      if (customModelInput) customModelInput.style.display = "block";
      modelSelect.style.display = "none";
      if (modeToggleBtn) modeToggleBtn.textContent = "Presets 📋";
    } else {
      if (customModelInput) customModelInput.style.display = "none";
      modelSelect.style.display = "block";
      if (modeToggleBtn) modeToggleBtn.textContent = "Custom ID ✏️";

      const models = (catalogItem && catalogItem.default_models) || [];
      modelSelect.innerHTML = models.map(m =>
        `<option value="${esc(m.id)}" ${m.is_default ? "selected" : ""}>${esc(m.name)} — ${esc(m.description)}</option>`
      ).join("");

      if (llmConfig && llmConfig.provider_type === currentProvider && llmConfig.model) {
        modelSelect.value = llmConfig.model;
      }
    }
  }
}

function wireAISettings() {
  if (aiSettingsWired) return;
  aiSettingsWired = true;

  const providerSelect = $("#llm-provider-select");
  if (providerSelect) {
    providerSelect.addEventListener("change", () => {
      manualModelMode = false;
      updateProviderModelsDropdown();
    });
  }

  const modeToggleBtn = $("#llm-model-mode-toggle");
  if (modeToggleBtn) {
    modeToggleBtn.addEventListener("click", () => {
      manualModelMode = !manualModelMode;
      updateProviderModelsDropdown();
    });
  }

  const discoverBtn = $("#llm-model-discover-btn");
  const statusMsg = $("#llm-settings-status-msg");
  if (discoverBtn) {
    discoverBtn.addEventListener("click", async () => {
      const provider = $("#llm-provider-select").value;
      const baseUrl = $("#llm-base-url-input").value.trim() || undefined;

      if (statusMsg) {
        statusMsg.hidden = false;
        statusMsg.textContent = "Discovering accessible models from provider...";
        statusMsg.style.color = "var(--muted)";
      }

      try {
        const models = await window.GraphTraceAPI.getLLMDiscoveredModels(provider, baseUrl);
        if (models && models.length > 0) {
          manualModelMode = false;
          const modelSelect = $("#llm-model-select");
          const customModelInput = $("#llm-custom-model-input");
          if (customModelInput) customModelInput.style.display = "none";
          if (modelSelect) {
            modelSelect.style.display = "block";
            modelSelect.innerHTML = models.map(m =>
              `<option value="${esc(m.id)}">${esc(m.display_name || m.id)} [${esc(m.id)}]</option>`
            ).join("");
          }
          if (statusMsg) {
            statusMsg.textContent = `✓ Discovered ${models.length} accessible models from provider.`;
            statusMsg.style.color = "#059669";
          }
        } else {
          if (statusMsg) {
            statusMsg.textContent = "No models returned by discovery endpoint. You can enter model ID manually.";
            statusMsg.style.color = "var(--muted)";
          }
        }
      } catch (err) {
        if (statusMsg) {
          statusMsg.textContent = `⚠️ Model discovery failed: ${(err.payload && err.payload.detail) || err.message}`;
          statusMsg.style.color = "#dc2626";
        }
      }
    });
  }

  const testBtn = $("#llm-test-btn");
  const saveBtn = $("#llm-save-btn");
  const clearBtn = $("#llm-clear-btn");

  function getEffectiveModel() {
    const provider = $("#llm-provider-select").value;
    const customModel = $("#llm-custom-model-input");
    const modelSelect = $("#llm-model-select");
    if (provider === "openai_compatible" || manualModelMode) {
      return customModel ? customModel.value.trim() : "";
    }
    return modelSelect ? modelSelect.value : "";
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", async () => {
      if (!confirm("Are you sure you want to disconnect and clear your API key from memory?")) return;
      try {
        await window.GraphTraceAPI.clearLLMProvider();
        llmConfig = { is_configured: false };
        updateTopbarAIStatus();
        populateAISettingsForm();
        notify("LLM configuration purged from process memory.");
        if (view === "evidence") render("evidence");
      } catch (err) {
        notify("Failed to clear LLM configuration: " + err.message);
      }
    });
  }

  if (testBtn) {
    testBtn.addEventListener("click", async () => {
      const provider = $("#llm-provider-select").value;
      const model = getEffectiveModel();
      const baseUrl = $("#llm-base-url-input").value.trim() || undefined;
      const apiKey = $("#llm-api-key-input").value.trim();

      if (!model) {
        notify("Please select or enter a model identifier.");
        return;
      }

      if (statusMsg) {
        statusMsg.hidden = false;
        statusMsg.textContent = "Testing provider connection (lightweight ping)...";
        statusMsg.style.color = "var(--muted)";
      }

      try {
        const payload = apiKey ? { provider_type: provider, api_key: apiKey, model, base_url: baseUrl } : null;
        const res = await window.GraphTraceAPI.testLLMProvider(payload);
        if (statusMsg) {
          statusMsg.hidden = false;
          if (res.success) {
            statusMsg.textContent = `✓ Connected successfully (${res.latency_ms} ms): ${res.message}`;
            statusMsg.style.color = "#059669";
          } else {
            statusMsg.textContent = `⚠️ Connection failed: ${res.message}`;
            statusMsg.style.color = "#dc2626";
          }
        }
      } catch (err) {
        if (statusMsg) {
          statusMsg.hidden = false;
          statusMsg.textContent = `⚠️ Test failed: ${(err.payload && err.payload.detail) || err.message}`;
          statusMsg.style.color = "#dc2626";
        }
      }
    });
  }

  if (saveBtn) {
    saveBtn.addEventListener("click", async () => {
      const provider = $("#llm-provider-select").value;
      const model = getEffectiveModel();
      const baseUrl = $("#llm-base-url-input").value.trim() || undefined;
      const rawApiKey = $("#llm-api-key-input").value.trim();
      const timeout = parseFloat($("#llm-timeout-input").value) || 30.0;

      if (!model) {
        notify("Please select or enter a model identifier.");
        return;
      }

      if (!rawApiKey && (!llmConfig || !llmConfig.is_configured)) {
        notify("Please enter an API key.");
        return;
      }

      if (provider === "openai_compatible" && !baseUrl) {
        notify("Generic OpenAI-compatible provider requires a Base URL.");
        return;
      }

      try {
        saveBtn.disabled = true;
        saveBtn.textContent = "Saving...";
        const payload = {
          provider_type: provider,
          api_key: rawApiKey || "KEEP_EXISTING",
          model,
          base_url: baseUrl,
          timeout_seconds: timeout,
        };
        llmConfig = await window.GraphTraceAPI.configureLLMProvider(payload);
        updateTopbarAIStatus();
        populateAISettingsForm();
        notify(`Configured ${llmConfig.provider_type} (${llmConfig.model}) successfully in RAM.`);
        const d = $("#ai-settings-dialog");
        if (d) d.close();
        if (view === "evidence") render("evidence");
      } catch (err) {
        notify("Configuration error: " + ((err.payload && err.payload.detail) || err.message));
        if (statusMsg) {
          statusMsg.hidden = false;
          statusMsg.textContent = `⚠️ ${(err.payload && err.payload.detail) || err.message}`;
          statusMsg.style.color = "#dc2626";
        }
      } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = "Save Configuration →";
      }
    });
  }

      if (!rawApiKey && (!llmConfig || !llmConfig.is_configured)) {
        notify("Please enter an API key.");
        return;
      }

      if (provider === "openai_compatible" && !baseUrl) {
        notify("Generic OpenAI-compatible provider requires a Base URL.");
        return;
      }

      try {
        saveBtn.disabled = true;
        saveBtn.textContent = "Saving...";
        const payload = {
          provider_type: provider,
          api_key: rawApiKey || "KEEP_EXISTING",
          model,
          base_url: baseUrl,
          timeout_seconds: timeout,
        };
        llmConfig = await window.GraphTraceAPI.configureLLMProvider(payload);
        updateTopbarAIStatus();
        populateAISettingsForm();
        notify(`Configured ${llmConfig.provider_type} (${llmConfig.model}) successfully in RAM.`);
        const d = $("#ai-settings-dialog");
        if (d) d.close();
        if (view === "evidence") render("evidence");
      } catch (err) {
        notify("Configuration error: " + ((err.payload && err.payload.detail) || err.message));
        if (statusMsg) {
          statusMsg.hidden = false;
          statusMsg.textContent = `⚠️ ${(err.payload && err.payload.detail) || err.message}`;
          statusMsg.style.color = "#dc2626";
        }
      } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = "Save Configuration →";
      }
    });
  }
}


function assistantPage() {
  const isConfigured = llmConfig && llmConfig.is_configured;
  const badgePill = isConfigured
    ? `<span class="pill" style="background:rgba(16,185,129,0.1);color:#059669;font-weight:600;">BYOK: ${esc(llmConfig.provider_type)} (${esc(llmConfig.model)})</span>`
    : '<span class="pill">AST / GRAPH LOOKUP</span>';

  return hdr("INTELLIGENCE", "Ask Codebase Questions", "Deterministic symbol lookup and BYOK citation-grounded reasoning.", badgePill) +
    `<div class="assistant-workspace">
      <section class="panel assistant-compose">
        <div class="assistant-intro">
          <span class="assistant-orb">✳</span>
          <div>
            <h2>What are you trying to understand?</h2>
            <p>Query extracted entities, call hierarchies, and relationships in the active repository.</p>
          </div>
        </div>
        <form id="assistant-workspace-form">
          <textarea id="assistant-workspace-prompt" rows="3" placeholder="e.g., What functions call authenticate()?"></textarea>
          <div class="assistant-form-footer">
            <span>↵ Enter to submit · ${isConfigured ? "Graph Lookup & BYOK Reasoning" : "AST & Graph Lookup"}</span>
            <div style="display:flex;gap:6px;">
              <button class="button button-outline button-small" type="button" data-action="open-ai-settings">⚙️ AI Settings</button>
              <button class="button button-dark button-small" type="submit">Search Graph ↗</button>
            </div>
          </div>
        </form>
        <div class="suggestion-list">
          <span>TRY QUERYING</span>
          <button type="button" data-suggest-query="What calls login">What calls login?</button>
          <button type="button" data-suggest-query="find authenticate">find authenticate</button>
          <button type="button" data-suggest-query="Dependencies of Controller">Dependencies of Controller</button>
        </div>
        <div id="assistant-workspace-answer" class="assistant-workspace-answer" hidden aria-live="polite"></div>
      </section>
      <aside class="panel assistant-context">
        <div class="panel-head"><h3>Architecture & Grounding Model</h3></div>
        <div class="panel-body">
          ${row("1", "Exact AST Matching", "Queries match extracted symbols and Neo4j node attributes.", "M1 & M2")}
          ${row("2", "Graph Traversal", "Retrieves call paths and dependency chains from live Neo4j.", "M1.5")}
          ${row("3", "Evidence Retrieval", "Assembles 13 evidence types and source code excerpts.", "M3.1")}
          ${row("4", "BYOK LLM Reasoning", "Grounds external LLMs with verified evidence citations.", isConfigured ? "Active" : "Ready")}
          <div class="${isConfigured ? "callout-info" : "callout-warning"}" style="margin-top:1rem;">
            ${isConfigured
              ? `Connected to <b>${esc(llmConfig.provider_type)}</b> (${esc(llmConfig.model)}). Explanations are strictly grounded in retrieved evidence.`
              : `To enable natural language explanations with citation verification, configure your API key in <a href="#" data-action="open-ai-settings" style="color:inherit;font-weight:bold;text-decoration:underline;">AI Settings</a>.`
            }
          </div>
        </div>
      </aside>
    </div>`;
}

function toursPage() {
  return hdr("ONBOARDING", "Guided Code Tours", "Structured routes through unfamiliar parts of the repository.") +
    `<section class="panel">
      <div class="panel-head"><div><h2>Architectural Exploration</h2><p>Understand the codebase systematically.</p></div></div>
      <div class="panel-body">
        ${row("1", "High-level overview", "Start with modules and class declarations to build a mental map.", "Step 1")}
        ${row("2", "Trace Entrypoints", "Follow entry functions down through internal calls to data layers.", "Step 2")}
        ${row("3", "Cycle Check", "Ensure architectural layers are cleanly separated without circular imports.", "Step 3")}
        <div style="margin-top:1.5rem;">${btn("Open Knowledge Graph", "goto-graph", "button button-dark button-small")}</div>
      </div>
    </section>`;
}

function setupPage() {
  const items = [
    ["Local Neo4j Database", "Verify Neo4j Community Edition is running locally on port 7687."],
    ["FastAPI Server", "FastAPI backend running at http://127.0.0.1:8000/ with CORS and static file serving."],
    ["Ingestion Engine", "Tree-sitter Python AST parser extracting syntax nodes from ZIP uploads."],
    ["Graph Traversal", "Cypher bounded path matching and cycle detection with canonical rotation deduplication."]
  ];
  return hdr("SYSTEM STATUS", "Environment & Verification", "Verify your local zero-cost development setup.") +
    `<section class="panel">
      <div class="panel-head"><div><h2>Architecture Checklist</h2><p>All components execute locally with ₹0 external spend.</p></div></div>
      <div class="panel-body">
        ${items.map((r, i) => `
          <label class="check-row checked">
            <input type="checkbox" checked disabled>
            <span class="step-number">0${i + 1}</span>
            <span><strong>${esc(r[0])}</strong><small>${esc(r[1])}</small></span>
          </label>
        `).join("")}
      </div>
    </section>`;
}

function codePage() {
  const n = getNode(selected);
  const loc = n.path ? `${n.path} (${n.line})` : "No source location";
  if (!draft || !dirty) {
    draft = `# Source inspection for ${n.name}\n# Qualified Name: ${n.why || n.name}\n# Location: ${loc}\n# Type: ${n.type}\n`;
    baseline = draft;
    dirty = false;
  }
  return hdr("CODE WORKSPACE", "Inspect Code Context", `Viewing syntax details for ${n.name}`, `<span class="pill">LOCAL DRAFT</span> ${btn("Back to Graph", "goto-graph")}`) +
    `<div class="code-workspace">
      <section class="panel">
        <div class="panel-head"><div><h2>Entity Metadata</h2><p>${esc(n.name)} · ${esc(n.type)}</p></div></div>
        <div class="panel-body">
          ${row("⌘", n.name, n.desc, "Selected")}
          ${row("↗", "Incoming links", (n.in ? n.in.length : 0) + " recorded caller links.", "Graph")}
          ${row("◎", "Dependencies", (n.out ? n.out.length : 0) + " outgoing calls.", "Links")}
          <div class="callout-info" style="margin-top:1rem;">In-memory draft workspace. Local changes are not written back to disk archives.</div>
        </div>
      </section>
      <section class="panel editor-panel">
        <div class="editor-top">
          <div><strong>${esc(n.name)}.py</strong><small>${esc(n.path)}</small></div>
          <div class="page-actions">
            <button class="button button-outline button-small" data-action="reset-draft">Reset</button>
            <button class="button button-dark button-small" data-action="save-draft">Save Draft</button>
          </div>
        </div>
        <textarea class="editor-area" id="code-editor" spellcheck="false">${esc(draft)}</textarea>
        <div class="editor-note" id="draft-state">Local in-memory draft · No files modified on host.</div>
      </section>
    </div>`;
}

// -------------------------------------------------------------
// Canvas Graph Drawing Engine (2D & 3D Projection)
// -------------------------------------------------------------
function graphNodeVisible(n) {
  if (filter === "all") return true;
  const t = (n.type || "").toLowerCase();
  if (filter === "class") return t === "class";
  if (filter === "function") return t === "function" || t === "method";
  if (filter === "sourcefile") return t === "sourcefile" || t === "module";
  return true;
}

function graphEdgeVisible(e) {
  return graphRelFilter === "all" || e[2] === graphRelFilter;
}

function graphProject(p, w, h) {
  const scale = Math.min(w / 920, h / 620) * graphZoom;
  if (graphMode === "2d") {
    return { x: w / 2 + (p.x - 450) * scale + graphPan.x, y: h / 2 + (p.y - 290) * scale + graphPan.y, depth: 0, scale };
  }
  const cy = Math.cos(graphRotation.y), sy = Math.sin(graphRotation.y);
  const cx = Math.cos(graphRotation.x), sx = Math.sin(graphRotation.x);
  const x = p.x - 450, y = p.y - 290, z = p.z || 0;
  const xr = x * cy + z * sy, zr = -x * sy + z * cy;
  const yr = y * cx - zr * sx, depth = y * sx + zr * cx;
  const perspective = 820 / (820 + depth);
  return { x: w / 2 + xr * scale * perspective + graphPan.x, y: h / 2 + yr * scale * perspective + graphPan.y, depth, scale };
}

function drawGraph() {
  const canvas = $("#graph-renderer");
  if (!canvas) return;

  const rect = canvas.getBoundingClientRect();
  const w = Math.max(320, rect.width), h = Math.max(360, rect.height);
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);

  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const css = getComputedStyle(document.documentElement);
  const bg = css.getPropertyValue("--graph-bg").trim() || "#f8fafc";
  const grid = css.getPropertyValue("--graph-grid").trim() || "rgba(110,130,160,.16)";
  const edge = css.getPropertyValue("--graph-edge").trim() || "#aebbd0";
  const text = css.getPropertyValue("--graph-text").trim() || "#26364d";
  const muted = css.getPropertyValue("--graph-muted").trim() || "#8190a5";

  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);

  // Grid background
  ctx.save();
  ctx.strokeStyle = grid;
  ctx.lineWidth = 1;
  const step = 28;
  for (let x = (w % step) / 2; x < w; x += step) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
  for (let y = (h % step) / 2; y < h; y += step) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
  ctx.restore();

  if (!graphPositions || graphPositions.length === 0) {
    if (isLiveMode()) initLivePositions(); else initSamplePositions();
  }

  const nodes = getActiveNodes();
  if (nodes.length === 0) {
    ctx.font = "500 13px 'IBM Plex Sans', sans-serif";
    ctx.fillStyle = muted;
    ctx.textAlign = "center";
    ctx.fillText("No entities found in this snapshot. Ingest a Python repository with code symbols.", w / 2, h / 2);
    return;
  }
  const edges = getActiveEdges();
  const points = (graphPositions || []).map(p => ({
    id: p.id,
    p,
    screen: graphProject(p, w, h),
    node: getNode(p.id)
  }));
  graphNodeScreenPoints = points;

  const selectedNode = getNode(selected);
  const neighbors = new Set([...(selectedNode.in || []).map(r => r[1]), ...(selectedNode.out || []).map(r => r[1])]);
  const pointById = new Map(points.map(p => [p.id, p]));

  // Draw Edges
  edges.filter(graphEdgeVisible).forEach(e => {
    const a = pointById.get(e[0]), b = pointById.get(e[1]);
    if (!a || !b || !graphNodeVisible(a.node) || !graphNodeVisible(b.node)) return;
    const isImpactEdge = activeImpactHighlight && (
      activeImpactHighlight.pathNodeIds.has(e[0]) && activeImpactHighlight.pathNodeIds.has(e[1])
    );
    const active = isImpactEdge || (!activeImpactHighlight && (e[0] === selected || e[1] === selected || e[0] === graphHover || e[1] === graphHover));

    ctx.beginPath();
    ctx.moveTo(a.screen.x, a.screen.y);
    ctx.lineTo(b.screen.x, b.screen.y);
    ctx.strokeStyle = isImpactEdge ? "#f97316" : (active ? "#4b9bd8" : edge);
    ctx.globalAlpha = isImpactEdge ? 1.0 : (activeImpactHighlight ? 0.12 : (active ? 0.95 : 0.55));
    ctx.lineWidth = isImpactEdge ? 3.0 : (active ? 2.2 : 1.2);
    ctx.stroke();
    ctx.globalAlpha = 1;

    if (active && graphZoom > 0.85) {
      ctx.font = (isImpactEdge ? "700 10px" : "600 9px") + " 'IBM Plex Mono', monospace";
      ctx.fillStyle = isImpactEdge ? "#f97316" : muted;
      ctx.textAlign = "center";
      ctx.fillText(e[2], (a.screen.x + b.screen.x) / 2, (a.screen.y + b.screen.y) / 2 - 5);
    }
  });

  // Draw Nodes
  points.filter(p => graphNodeVisible(p.node))
    .sort((a, b) => (a.screen.depth || 0) - (b.screen.depth || 0))
    .forEach(({ id, screen: s, node: n }) => {
      const isSelected = id === selected;
      const isNeighbor = neighbors.has(id);
      const isHover = id === graphHover;
      const isTargetNode = activeImpactHighlight && id === activeImpactHighlight.targetId;
      const isImpactedNode = activeImpactHighlight && id === activeImpactHighlight.impactedId;
      const isPathNode = activeImpactHighlight && activeImpactHighlight.pathNodeIds.has(id);

      const color = n.type === "Class" ? "#9a91e8" : (n.type === "Function" || n.type === "Method") ? "#59a7ed" : (n.type === "SourceFile" || n.type === "Module") ? "#4c87d9" : "#e2a93b";
      const radius = (isSelected || isTargetNode || isImpactedNode ? 13 : 9) * (graphMode === "3d" ? Math.max(0.7, Math.min(1.35, 820 / (820 + s.depth))) : 1);

      ctx.save();
      if (activeImpactHighlight) {
        ctx.globalAlpha = (isTargetNode || isImpactedNode || isPathNode) ? 1.0 : 0.22;
      } else {
        ctx.globalAlpha = (isSelected || isNeighbor || isHover) ? 1 : 0.88;
      }

      if (isTargetNode) {
        ctx.beginPath();
        ctx.arc(s.x, s.y, radius + 8, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(239, 68, 68, 0.35)";
        ctx.fill();
        ctx.lineWidth = 2.5;
        ctx.strokeStyle = "#ef4444";
        ctx.stroke();
      } else if (isImpactedNode) {
        ctx.beginPath();
        ctx.arc(s.x, s.y, radius + 7, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(245, 158, 11, 0.35)";
        ctx.fill();
        ctx.lineWidth = 2.5;
        ctx.strokeStyle = "#f59e0b";
        ctx.stroke();
      } else if (isPathNode) {
        ctx.beginPath();
        ctx.arc(s.x, s.y, radius + 5, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(56, 189, 248, 0.3)";
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#38bdf8";
        ctx.stroke();
      } else if (isSelected || isHover) {
        ctx.beginPath();
        ctx.arc(s.x, s.y, radius + 7, 0, Math.PI * 2);
        ctx.fillStyle = isSelected ? "rgba(66,153,225,.22)" : "rgba(120,150,190,.14)";
        ctx.fill();
      }

      ctx.beginPath();
      ctx.arc(s.x, s.y, radius, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.lineWidth = isSelected ? 2.5 : 1.2;
      ctx.strokeStyle = isSelected ? "#ffffff" : "rgba(255,255,255,.8)";
      ctx.stroke();

      ctx.font = "700 9px 'IBM Plex Mono', monospace";
      ctx.fillStyle = "#ffffff";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(n.symbol || "◇", s.x, s.y + 0.5);

      const showLabels = graphShowLabels && (graphZoom > 0.75 || isSelected || isNeighbor || isHover);
      if (showLabels) {
        ctx.font = (isSelected ? "600 11px" : "500 10px") + " 'IBM Plex Mono', monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        const label = n.name.length > 25 ? n.name.slice(0, 23) + "…" : n.name;
        ctx.fillStyle = text;
        ctx.fillText(label, s.x, s.y + radius + 5);

        if (isSelected || isHover) {
          ctx.font = "500 8px 'IBM Plex Sans', sans-serif";
          ctx.fillStyle = muted;
          ctx.fillText(n.type, s.x, s.y + radius + 18);
        }
      }
      ctx.restore();
    });
}

function wireGraph() {
  const canvas = $("#graph-renderer");
  if (!canvas) return;

  requestAnimationFrame(drawGraph);
  const f = $("#graph-filter"), rf = $("#graph-rel-filter");
  if (f) { f.value = filter; f.addEventListener("change", () => { filter = f.value; drawGraph(); }); }
  if (rf) { rf.value = graphRelFilter; rf.addEventListener("change", () => { graphRelFilter = rf.value; drawGraph(); }); }

  $$("[data-graph-mode]").forEach(b => b.addEventListener("click", () => {
    graphMode = b.dataset.graphMode;
    graphPan = { x: 0, y: 0 };
    render("graph");
  }));

  let drag = null, moved = false;
  function localPoint(e) {
    const r = canvas.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  function nearest(pt) {
    let best = null, dist = Infinity;
    graphNodeScreenPoints.forEach(v => {
      if (!graphNodeVisible(v.node)) return;
      const d = Math.hypot(v.screen.x - pt.x, v.screen.y - pt.y);
      if (d < Math.max(18, 28 * graphZoom) && d < dist) { best = v; dist = d; }
    });
    return best;
  }

  canvas.addEventListener("pointerdown", e => {
    const pt = localPoint(e), hit = nearest(pt);
    canvas.setPointerCapture(e.pointerId);
    moved = false;
    drag = { start: pt, last: pt, node: graphMode === "2d" && hit ? hit.id : null, hit: hit ? hit.id : null };
    canvas.classList.add("dragging");
  });

  canvas.addEventListener("pointermove", e => {
    const pt = localPoint(e);
    if (!drag) {
      const hit = nearest(pt), next = hit ? hit.id : null;
      if (next !== graphHover) { graphHover = next; drawGraph(); }
      canvas.style.cursor = hit ? "pointer" : "grab";
      return;
    }
    const dx = pt.x - drag.last.x, dy = pt.y - drag.last.y;
    if (Math.hypot(pt.x - drag.start.x, pt.y - drag.start.y) > 4) moved = true;

    if (graphMode === "3d") {
      graphRotation.y += dx * 0.008;
      graphRotation.x = Math.max(-1.25, Math.min(1.25, graphRotation.x + dy * 0.008));
    } else if (drag.node) {
      const pos = graphPositions.find(p => p.id === drag.node);
      const scale = Math.min(canvas.clientWidth / 920, canvas.clientHeight / 620) * graphZoom;
      if (pos && scale) { pos.x += dx / scale; pos.y += dy / scale; }
    } else {
      graphPan.x += dx;
      graphPan.y += dy;
    }
    drag.last = pt;
    drawGraph();
  });

  function finish() {
    if (!drag) return;
    const hit = drag.hit, wasMoved = moved;
    drag = null;
    canvas.classList.remove("dragging");
    if (!wasMoved && hit) {
      selectNode(hit);
    } else {
      drawGraph();
    }
  }

  canvas.addEventListener("pointerup", finish);
  canvas.addEventListener("pointercancel", finish);
  canvas.addEventListener("pointerleave", () => { if (!drag) { graphHover = null; drawGraph(); } });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    graphZoom = Math.max(0.45, Math.min(2.8, graphZoom * (e.deltaY < 0 ? 1.12 : 0.89)));
    drawGraph();
  }, { passive: false });
  canvas.addEventListener("dblclick", () => {
    graphZoom = 1;
    graphPan = { x: 0, y: 0 };
    graphRotation = { x: -0.38, y: 0.58 };
    drawGraph();
  });
}

function drawMiniGraph() {
  const canvas = $("#mini-graph-renderer");
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const w = Math.max(200, rect.width), h = Math.max(180, rect.height);
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const css = getComputedStyle(document.documentElement);
  ctx.fillStyle = css.getPropertyValue("--graph-bg").trim() || "#f8fafc";
  ctx.fillRect(0, 0, w, h);

  const nodes = getActiveNodes().slice(0, 30);
  const edges = getActiveEdges();
  if (nodes.length === 0) return;

  const count = nodes.length;
  const radius = Math.min(w, h) * 0.35;
  const miniPos = nodes.map((n, i) => ({
    id: n.id,
    x: w / 2 + Math.cos((i / count) * 2 * Math.PI) * radius,
    y: h / 2 + Math.sin((i / count) * 2 * Math.PI) * radius,
    type: n.type
  }));
  const pMap = new Map(miniPos.map(p => [p.id, p]));

  ctx.strokeStyle = css.getPropertyValue("--graph-edge").trim() || "#aebbd0";
  ctx.lineWidth = 1;
  ctx.globalAlpha = 0.45;
  edges.forEach(e => {
    const a = pMap.get(e[0]), b = pMap.get(e[1]);
    if (!a || !b) return;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  });

  ctx.globalAlpha = 0.9;
  miniPos.forEach(p => {
    ctx.beginPath();
    ctx.arc(p.x, p.y, 4.5, 0, Math.PI * 2);
    ctx.fillStyle = p.type === "Class" ? "#9a91e8" : "#59a7ed";
    ctx.fill();
  });
}

// -------------------------------------------------------------
// Interactive Operations: Upload, Repositories, Traversal
// -------------------------------------------------------------
function selectNode(id) {
  if (selected !== id) {
    evidenceBundle = null;
    evidenceError = null;
    evidenceLoading = false;
    evidenceTargetId = id;
  }
  selected = id;
  if (!tab) tab = "overview";
  fetchEntityInspectorData(id).then(() => {
    if (view === "graph") {
      drawGraph();
      const insp = $(".inspector");
      if (insp) {
        const n = getNode(selected);
        insp.outerHTML = inspector(n);
        attach();
      }
    } else if (view === "evidence") {
      render("evidence");
      loadEvidenceBundle(id);
    } else {
      go("graph");
    }
  });
}

function wireAssistant() {
  const form = $("#assistant-workspace-form");
  const input = $("#assistant-workspace-prompt");
  const answer = $("#assistant-workspace-answer");
  if (!form || !input || !answer) return;

  form.addEventListener("submit", e => {
    e.preventDefault();
    const q = input.value.trim();
    if (!q) { notify("Enter an entity or symbol to search."); return; }

    const nodes = getActiveNodes();
    const query = q.toLowerCase();
    const matches = nodes.filter(n =>
      (n.name || "").toLowerCase().includes(query) ||
      (n.path || "").toLowerCase().includes(query) ||
      (n.type || "").toLowerCase().includes(query) ||
      (n.why || "").toLowerCase().includes(query)
    );

    if (matches.length === 0) {
      answer.hidden = false;
      answer.innerHTML = `
        <div class="answer-kicker">NO DIRECT MATCH FOUND</div>
        <p>No entity in the active snapshot matched "${esc(q)}". Try searching for a specific class or function name.</p>
      `;
      return;
    }

    const first = matches[0];
    const linked = [...(first.in || []), ...(first.out || [])];
    answer.hidden = false;
    answer.innerHTML = `
      <div class="answer-kicker">AST & GRAPH LOOKUP · NOT AN LLM PREDICTION</div>
      <h3>${esc(first.name)}</h3>
      <p>${esc(first.desc)}</p>
      <div class="answer-source"><span>Source</span><code>${esc(first.path)} (${esc(first.line)})</code></div>
      <strong class="answer-links-title">Connected Entities (${linked.length})</strong>
      <div class="answer-links">
        ${linked.slice(0, 6).map(r => `
          <button type="button" data-select-node="${esc(r[1])}">
            <span>${esc(r[0])}</span><b>${esc(getNode(r[1]).name)}</b> ↗
          </button>
        `).join("")}
      </div>
      <div style="display:flex;gap:6px;margin-top:10px;flex-wrap:wrap;">
        <button class="button button-outline button-small" type="button" data-select-node="${first.id}">Inspect in Knowledge Graph ↗</button>
        <button class="button button-dark button-small" type="button" data-action="goto-evidence" data-entity-id="${first.id}">🔍 Evidence Explorer ↗</button>
      </div>
    `;

    $$("[data-select-node]", answer).forEach(b => b.addEventListener("click", () => selectNode(b.dataset.selectNode)));
    const evBtn = answer.querySelector('[data-action="goto-evidence"]');
    if (evBtn) {
      evBtn.addEventListener("click", () => {
        selected = first.id;
        activeEvidenceSection = "ai_explain";
        go("evidence");
      });
    }
  });

  $$("[data-suggest-query]").forEach(b => b.addEventListener("click", () => {
    input.value = b.dataset.suggestQuery;
    form.requestSubmit();
  }));
}

function openUploadDialog() {
  const dialog = $("#upload-dialog");
  if (dialog) {
    const fileInput = $("#zip-file-input") || $("#upload-file-input");
    const label = $("#selected-file-label") || $("#dropzone-text");
    const repoName = $("#repo-name-input");
    const progress = $("#upload-status") || $("#upload-progress");
    if (fileInput) fileInput.value = "";
    if (label) label.textContent = "";
    if (repoName) repoName.value = "";
    if (progress) { progress.hidden = true; progress.textContent = ""; }
    dialog.showModal();
  }
}

function closeUploadDialog() {
  const dialog = $("#upload-dialog");
  if (dialog) dialog.close();
}

function setupUploadListeners() {
  const dropzone = $("#upload-dropzone");
  const fileInput = $("#zip-file-input") || $("#upload-file-input");
  const cancelBtn = $("#upload-cancel-btn") || $("#upload-cancel");
  const submitBtn = $("#upload-submit-btn") || $("#upload-submit");
  const uploadStatus = $("#upload-status") || $("#upload-progress");

  if (dropzone && fileInput) {
    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("dragover", e => { e.preventDefault(); dropzone.classList.add("dragover"); });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", e => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files.length) fileInput.files = e.dataTransfer.files;
      updateDropzoneLabel();
    });
    fileInput.addEventListener("change", updateDropzoneLabel);
  }

  function updateDropzoneLabel() {
    const text = $("#selected-file-label") || $("#dropzone-text");
    if (text && fileInput && fileInput.files.length) {
      text.textContent = `Selected: ${fileInput.files[0].name} (${Math.round(fileInput.files[0].size / 1024)} KB)`;
    }
  }

  if (cancelBtn) cancelBtn.addEventListener("click", closeUploadDialog);
  if (submitBtn) {
    submitBtn.addEventListener("click", async () => {
      if (!fileInput || !fileInput.files || !fileInput.files[0]) {
        notify("Please select a .zip archive first.");
        return;
      }
      const file = fileInput.files[0];
      const customName = ($("#repo-name-input") ? $("#repo-name-input").value : "").trim();
      submitBtn.disabled = true;
      updateWorkspaceStatus("ingesting");

      if (uploadStatus) {
        uploadStatus.className = "upload-status show info";
        uploadStatus.hidden = false;
        uploadStatus.innerHTML = `
          <div style="display:flex;align-items:center;gap:8px;">
            <div class="spinner" style="display:inline-block;"></div>
            <div><strong>Ingesting & Parsing Codebase…</strong><br><span style="font-size:10px;opacity:0.85;">Streaming ZIP entries, filtering noise directories, extracting Tree-sitter AST, and persisting to Neo4j.</span></div>
          </div>`;
      }

      try {
        const result = await window.GraphTraceAPI.uploadRepository(file, customName);
        notify(`Repository uploaded! Extracted ${result.nodes_created || result.entities_extracted || 0} entities in ${result.total_files_scanned || result.files_processed || 0} files.`);
        closeUploadDialog();
        await switchSnapshot(result.snapshot_id, result.repository_name || customName || file.name.replace(".zip", ""));
      } catch (err) {
        updateWorkspaceStatus("ingestion_failed", { message: `Repository ingestion failed: ${err.message}` });
        const payload = err.payload || {};
        const rawEntries = payload.raw_entry_count;
        const acceptedFiles = payload.accepted_file_count;
        const maxEntries = payload.max_archive_entries || 100000;
        const maxAccepted = payload.max_accepted_files || 5000;
        const ignoredBreakdown = payload.ignored_by_reason;
        const recommendation = payload.recommendation || "Exclude generated or dependency directories (e.g. node_modules, .git, .venv, target, build, dist) before archiving.";

        let ignoredHtml = "";
        if (ignoredBreakdown && Object.keys(ignoredBreakdown).length > 0) {
          ignoredHtml = `
            <div style="margin-top:6px;padding:6px 8px;background:rgba(0,0,0,0.04);border-radius:6px;font-size:10px;">
              <strong>Ignored entries detected:</strong>
              <ul style="margin:4px 0 0 16px;padding:0;">
                ${Object.entries(ignoredBreakdown).map(([reason, cnt]) => `<li><b>${cnt.toLocaleString()}</b> ${esc(reason)}</li>`).join("")}
              </ul>
            </div>`;
        }

        let statsHtml = "";
        if (rawEntries !== undefined || acceptedFiles !== undefined) {
          statsHtml = `
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:8px 0;font-size:10px;">
              ${rawEntries !== undefined ? `<div style="padding:6px;background:rgba(0,0,0,0.03);border-radius:6px;"><span>Total Archive Entries:</span><br><strong>${rawEntries.toLocaleString()}</strong> <small style="opacity:0.7;">(limit: ${maxEntries.toLocaleString()})</small></div>` : ""}
              ${acceptedFiles !== undefined ? `<div style="padding:6px;background:rgba(0,0,0,0.03);border-radius:6px;"><span>Accepted Code Files:</span><br><strong>${acceptedFiles.toLocaleString()}</strong> <small style="opacity:0.7;">(limit: ${maxAccepted.toLocaleString()})</small></div>` : ""}
            </div>`;
        }

        // Clean user-safe error message (remove filesystem paths/stack traces)
        let cleanDetail = (payload.detail || err.message || "Repository upload failed.")
          .replace(/\/[\w.\/-]+/g, "[path]")
          .replace(/\\(?:[\w.\\]+)/g, "[path]");

        if (uploadStatus) {
          uploadStatus.className = "upload-status show error";
          uploadStatus.hidden = false;
          uploadStatus.innerHTML = `
            <div style="font-weight:700;margin-bottom:4px;display:flex;align-items:center;gap:6px;">
              <span>⚠️</span> Repository Ingestion Failed
            </div>
            <div style="font-size:11px;margin-bottom:6px;">${esc(cleanDetail)}</div>
            ${statsHtml}
            ${ignoredHtml}
            <div style="margin-top:8px;padding:6px 8px;background:#fff5e6;color:#8a5300;border-radius:6px;font-size:10px;border-left:3px solid #ff922b;">
              <strong>Recommendation:</strong> ${esc(recommendation)}
            </div>
          `;
        }
        notify(`Upload failed: ${cleanDetail}`);
      } finally {
        submitBtn.disabled = false;
      }
    });
  }

  const repoUploadBtn = $("#repo-dialog-upload-btn");
  if (repoUploadBtn) {
    repoUploadBtn.addEventListener("click", () => {
      const rd = $("#repo-dialog");
      if (rd) rd.close();
      openUploadDialog();
    });
  }
}

async function openRepoDialog() {
  const dialog = $("#repo-dialog");
  if (!dialog) return;

  const listContainer = $("#repo-select-list") || $("#repo-list-container");
  listContainer.innerHTML = '<div class="spinner" style="margin:2rem auto;"></div><p class="tiny-muted" style="text-align:center;">Fetching repositories from Neo4j...</p>';
  dialog.showModal();

  try {
    const repos = await window.GraphTraceAPI.getRepositories();
    if (!repos || repos.length === 0) {
      listContainer.innerHTML = '<p class="empty-note">No repositories found. Use "Upload Repository" to ingest your first codebase.</p>';
      return;
    }

    listContainer.innerHTML = `
      <div class="repo-selector-list">
        ${repos.map(r => `
          <div class="repo-card" style="border:1px solid var(--border);border-radius:6px;padding:0.75rem;margin-bottom:0.75rem;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>${esc(r.name)}</strong>
              <small class="tiny-muted">${new Date(r.created_at).toLocaleDateString()}</small>
            </div>
            <p class="tiny-muted" style="margin:0.25rem 0;">ID: ${esc(r.repository_id)}</p>
            <div style="margin-top:0.5rem;display:flex;gap:0.5rem;" id="snap-list-${r.repository_id}">
              <button class="button button-outline button-small" data-fetch-snaps="${r.repository_id}" data-repo-name="${esc(r.name)}">View Snapshots</button>
            </div>
          </div>
        `).join("")}
      </div>
    `;

    $$("[data-fetch-snaps]", listContainer).forEach(btn => {
      btn.addEventListener("click", async () => {
        const rId = btn.dataset.fetchSnaps;
        const rName = btn.dataset.repoName;
        btn.disabled = true;
        try {
          const snaps = await window.GraphTraceAPI.getSnapshots(rId);
          const snapDiv = $(`#snap-list-${rId}`);
          snapDiv.innerHTML = snaps.map(s => `
            <button class="button button-dark button-small" data-select-snap="${s.snapshot_id}" data-repo-name="${esc(rName)}">
              Load ${s.snapshot_id.slice(0, 8)}... (${new Date(s.created_at).toLocaleTimeString()})
            </button>
          `).join("");
          $$("[data-select-snap]", snapDiv).forEach(sBtn => {
            sBtn.addEventListener("click", async () => {
              dialog.close();
              await switchSnapshot(sBtn.dataset.selectSnap, sBtn.dataset.repoName);
            });
          });
        } catch (err) {
          notify(`Failed loading snapshots: ${err.message}`);
          btn.disabled = false;
        }
      });
    });
  } catch (err) {
    listContainer.innerHTML = `<p class="empty-note">Error connecting to Neo4j: ${esc(err.message)}</p>`;
  }
}

async function runCycleDetection() {
  if (!activeSnapshotId) {
    notify("Please upload or select an active repository snapshot first.");
    return;
  }
  notify("Running Cypher bounded cycle detection (up to 5 hops)...");
  try {
    const report = await window.GraphTraceAPI.detectCycles(activeSnapshotId);
    const container = $("#cycle-summary-container");
    if (container) {
      if (report.has_cycles) {
        container.innerHTML = `
          <div class="callout-warning" style="margin-bottom:0.75rem;">
            <strong>Detected ${report.cycle_count} circular dependency components!</strong>
          </div>
          ${report.cycles.slice(0, 5).map((c, idx) => `
            <div class="list-item">
              <span class="list-symbol">⟲</span>
              <div>
                <strong>Cycle #${idx + 1} (${c.cycle_length} entities)</strong>
                <p>${c.entities.map(e => esc(e.name || e.id)).join(" → ")}</p>
              </div>
            </div>
          `).join("")}
        `;
      } else {
        container.innerHTML = `
          <div class="callout-info">
            <strong>✓ Clean Architecture:</strong> No circular dependencies detected among entities in this snapshot.
          </div>
        `;
      }
    }
    notify(`Cycle analysis complete: ${report.cycle_count} cycles found.`);
  } catch (err) {
    notify(`Cycle analysis failed: ${err.message}`);
  }
}

async function promptPathTraversal() {
  if (!activeSnapshotId) {
    notify("Please upload or select a repository snapshot first.");
    return;
  }
  const nodes = getActiveNodes();
  if (nodes.length < 2) {
    notify("Need at least 2 entities in graph to trace paths.");
    return;
  }
  const sourceId = selected;
  const targetId = prompt(`Trace path from ${getNode(sourceId).name} to another entity ID:\n(Available IDs: ${nodes.slice(0, 10).map(n => n.name + " [" + n.id + "]").join(", ")})`);
  if (!targetId) return;

  try {
    const pathResult = await window.GraphTraceAPI.findPath(activeSnapshotId, sourceId, targetId.trim());
    const note = $("#trace-path-note");
    if (note) {
      note.hidden = false;
      if (pathResult.found) {
        note.innerHTML = `
          <strong>Found Path (Length ${pathResult.path_length}):</strong><br>
          ${pathResult.nodes.map(n => esc(n.name || n.id)).join(" → ")}
        `;
      } else {
        note.innerHTML = `<strong>No path found</strong> between ${esc(getNode(sourceId).name)} and ${esc(targetId)}.`;
      }
    }
  } catch (err) {
    notify(`Path trace failed: ${err.message}`);
  }
}

async function runPageImpactAnalysis() {
  const targetSelect = $("#page-impact-target");
  const depthSelect = $("#page-impact-depth");
  const heuristicCheck = $("#page-impact-heuristic");

  const targetId = targetSelect ? targetSelect.value : selected;
  const maxDepth = depthSelect ? parseInt(depthSelect.value, 10) : 3;
  const includeHeuristic = heuristicCheck ? heuristicCheck.checked : false;

  if (!isLiveMode() || !activeSnapshotId) {
    notify("Upload a repository archive (.zip) first to run impact analysis.");
    return;
  }

  pageImpactLoading = true;
  pageImpactError = null;
  render("impact");

  try {
    const res = await window.GraphTraceAPI.getEntityImpact(targetId, {
      snapshot_id: activeSnapshotId,
      max_depth: maxDepth,
      max_entities: 100,
      include_heuristic: includeHeuristic,
      relationship_types: ["CALLS", "IMPORTS", "EXTENDS"],
    });
    pageImpactResult = res;
    pageImpactLoading = false;
    pageImpactError = null;
  } catch (err) {
    pageImpactLoading = false;
    pageImpactError = (err && (err.payload?.detail || err.message)) || "Impact analysis failed.";
  }
  render("impact");
}

// -------------------------------------------------------------
// Action Routing & Event Binding
// -------------------------------------------------------------
function attach() {
  $$("[data-select-node]", screen).forEach(b => b.addEventListener("click", () => selectNode(b.dataset.selectNode)));
  $$("[data-tab]", screen).forEach(b => b.addEventListener("click", () => {
    tab = b.dataset.tab;
    render("graph");
  }));
  if (tab === "code") {
    renderInspectorSource();
  }
  if (tab === "impact") {
    renderInspectorImpact();
    if (!selectedEntityImpact && !selectedEntityImpactLoading && isLiveMode() && activeSnapshotId) {
      fetchEntityImpactData(selected);
    }
  }
  if (tab === "evidence") {
    if (!evidenceBundle && !evidenceLoading && isLiveMode() && activeSnapshotId && selected) {
      loadEvidenceBundle(selected);
    }
  }
  if (view === "evidence") {
    wireEvidence();
  }
  if (view === "impact") {
    const mount = $("#page-impact-results-mount");
    if (mount) wireImpactEvents(mount);

    const targetSelect = $("#page-impact-target");
    if (targetSelect) {
      targetSelect.addEventListener("change", () => {
        selected = targetSelect.value;
        pageImpactResult = null;
        pageImpactError = null;
        activeImpactHighlight = null;
        render("impact");
      });
    }
  }
  if (view === "assistant") wireAssistant();
}

function action(a, b) {
  if (a === "open-workspace") go((b && b.dataset.view) || "overview");
  else if (a === "back-home" || a === "home") home();
  else if (a === "goto-graph") go("graph");
  else if (a === "goto-architecture") go("architecture");
  else if (a === "goto-impact") go("impact");
  else if (a === "goto-setup") go("setup");
  else if (a === "goto-tours") go("tours");
  else if (a === "edit-code") go("code");
  else if (a === "open-upload-modal" || a === "open-upload") openUploadDialog();
  else if (a === "open-repo-modal" || a === "open-repo-selector") openRepoDialog();
  else if (a === "open-req-import") openReqImportDialog();
  else if (a === "goto-tests") go("tests");
  else if (a === "refresh-testing") loadTestingData(true);
  else if (a === "switch-test-tab") {
    activeTestingTab = b.dataset.tab;
    render("tests");
    if (activeTestingTab === "unmapped" && !liveUnmappedEntities.length) {
      loadTestingData();
    }
    if (activeTestingTab === "requirements" && !liveReqTests.length) {
      loadTestingData();
    }
  }
  else if (a === "filter-test-framework") {
    loadSnapshotTests(b.dataset.framework);
  }
  else if (a === "select-test") {
    loadTestDetail(b.dataset.testId);
  }
  else if (a === "verify-test-mapping") {
    handleUpdateTestMappingStatus(b.dataset.mapId, "verified");
  }
  else if (a === "reject-test-mapping") {
    handleUpdateTestMappingStatus(b.dataset.mapId, "rejected");
  }
  else if (a === "delete-test-mapping") {
    handleDeleteTestMapping(b.dataset.mapId);
  }
  else if (a === "refresh-traceability") loadTraceabilityData(true);
  else if (a === "view-req-trace") loadRequirementTraceability(b.dataset.reqId);
  else if (a === "open-map-dialog") openReqMapDialog(b.dataset.entityId || selected);
  else if (a === "verify-mapping") handleUpdateMappingStatus(b.dataset.mapId, "verified");
  else if (a === "reject-mapping") handleUpdateMappingStatus(b.dataset.mapId, "rejected");
  else if (a === "delete-mapping") handleDeleteMapping(b.dataset.mapId);
  else if (a === "run-cycle-detection") runCycleDetection();
  else if (a === "prompt-path-modal") promptPathTraversal();
  else if (a === "run-entity-impact") {
    tab = "impact";
    render("graph");
    fetchEntityImpactData(selected);
  }
  else if (a === "run-page-impact" || a === "run-impact") {
    runPageImpactAnalysis();
  }
  else if (a === "open-evidence-explorer" || a === "goto-evidence") {
    go("evidence");
    if (!evidenceBundle && !evidenceLoading && selected && isLiveMode()) {
      loadEvidenceBundle(selected);
    }
  }
  else if (a === "retrieve-evidence") {
    const targetSelect = $("#page-evidence-target");
    const targetId = targetSelect ? targetSelect.value : selected;
    const depth = parseInt($("#page-evidence-depth") ? $("#page-evidence-depth").value : "3", 10);
    const maxItems = parseInt($("#page-evidence-max-items") ? $("#page-evidence-max-items").value : "100", 10);
    const includeHeuristic = $("#page-evidence-heuristic") ? $("#page-evidence-heuristic").checked : false;
    const includeSource = $("#page-evidence-source") ? $("#page-evidence-source").checked : true;
    evidenceDepth = depth;
    evidenceMaxItems = maxItems;
    evidenceIncludeHeuristic = includeHeuristic;
    evidenceIncludeSource = includeSource;
    selected = targetId;
    loadEvidenceBundle(targetId, { depth, maxItems, includeHeuristic, includeSource });
  }
  else if (a === "switch-evidence-section") {
    activeEvidenceSection = (b && b.dataset.section) || "all";
    render("evidence");
  }
  else if (a === "open-ai-settings") {
    openAISettingsDialog();
  }
  else if (a === "retry-evidence-ai") {
    const input = $("#evidence-ai-question-input");
    generateEvidenceAI(input ? input.value.trim() : "");
  }
  else if (a === "trace-callers") {
    if (!activeSnapshotId) { notify("Select an active snapshot first."); return; }
    window.GraphTraceAPI.getEntityCallers(selected).then(callers => {
      notify(`Found ${callers.length} callers for ${getNode(selected).name}.`);
    }).catch(err => notify(err.message));
  }
  else if (a === "trace-callees") {
    if (!activeSnapshotId) { notify("Select an active snapshot first."); return; }
    window.GraphTraceAPI.getEntityCallees(selected).then(callees => {
      notify(`Found ${callees.length} callees for ${getNode(selected).name}.`);
    }).catch(err => notify(err.message));
  }
  else if (a === "reset-draft") {
    draft = baseline;
    dirty = false;
    render("code");
    notify("Draft reset.");
  }
  else if (a === "save-draft") {
    const ed = $("#code-editor");
    if (ed) {
      draft = ed.value;
      baseline = draft;
      dirty = false;
      const st = $("#draft-state");
      if (st) st.textContent = "Draft saved in memory. No repository files modified.";
      notify("Draft saved to memory session.");
    }
  }
  else if (a === "graph-zoom-in") {
    graphZoom = Math.min(2.8, graphZoom * 1.15);
    drawGraph();
  }
  else if (a === "graph-zoom-out") {
    graphZoom = Math.max(0.45, graphZoom / 1.15);
    drawGraph();
  }
  else if (a === "graph-fit") {
    graphZoom = 1;
    graphPan = { x: 0, y: 0 };
    graphRotation = { x: -0.38, y: 0.58 };
    drawGraph();
  }
  else if (a === "graph-labels") {
    graphShowLabels = !graphShowLabels;
    render("graph");
  }
  else if (a === "graph-fullscreen") {
    const stage = $("#main-graph");
    if (stage && stage.requestFullscreen) {
      stage.requestFullscreen().catch(() => notify("Fullscreen unavailable."));
    }
  }
}

function render(v) {
  view = v;
  $$(".side-link[data-view]").forEach(b => b.classList.toggle("active", b.dataset.view === v));
  const renderers = {
    overview: overviewPage,
    graph: graphPage,
    architecture: architecturePage,
    traceability: traceabilityPage,
    impact: impactPage,
    tests: testsPage,
    evidence: evidencePage,
    assistant: assistantPage,
    setup: setupPage,
    code: codePage,
    tours: toursPage
  };
  screen.innerHTML = (renderers[v] || overviewPage)();
  attach();

  if (v === "graph") wireGraph();
  if (v === "overview") requestAnimationFrame(drawMiniGraph);
  if (v === "traceability") wireTraceability();
  if (v === "tests") wireTesting();
  if (v === "evidence") wireEvidence();
  if (v === "code") {
    const ed = $("#code-editor");
    if (ed) {
      ed.addEventListener("input", () => {
        draft = ed.value;
        dirty = draft !== baseline;
        const st = $("#draft-state");
        if (st) st.textContent = dirty ? "Unsaved in-memory changes." : "No unsaved changes.";
      });
    }
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function go(v) {
  landing.hidden = true;
  workspace.hidden = false;
  render(v);
  history.replaceState(null, "", location.pathname + location.search + "#workspace-" + v);
}

function home() {
  workspace.hidden = true;
  landing.hidden = false;
  history.replaceState(null, "", location.pathname + location.search);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// -------------------------------------------------------------
// Global Listeners & App Lifecycle
// -------------------------------------------------------------
document.addEventListener("click", e => {
  const cit = e.target.closest("[data-citation-id]");
  if (cit) {
    e.preventDefault();
    const cid = cit.getAttribute("data-citation-id");
    activeEvidenceSection = "all";
    render("evidence");
    setTimeout(() => {
      const el = document.getElementById(`evidence-item-${cid}`);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        el.classList.add("evidence-item-highlight");
        setTimeout(() => el.classList.remove("evidence-item-highlight"), 2500);
      } else {
        notify(`Evidence item #${cid} not found.`);
      }
    }, 50);
    return;
  }

  const b = e.target.closest("[data-action]");
  if (!b) return;
  const a = b.dataset.action;
  if (b.closest("#screen-content")) {
    action(a, b);
  } else if (a === "open-workspace") {
    e.preventDefault();
    go(b.dataset.view || "overview");
  } else if (a === "back-home" || a === "home") {
    e.preventDefault();
    home();
  } else if (a === "open-upload-modal" || a === "open-upload") {
    openUploadDialog();
  } else if (a === "open-repo-modal" || a === "open-repo-selector") {
    openRepoDialog();
  } else if (a === "open-ai-settings") {
    openAISettingsDialog();
  }
});

$$(".side-link[data-view]").forEach(b => b.addEventListener("click", () => go(b.dataset.view)));

const dismissBtn = $("#dismiss-notice");
if (dismissBtn) dismissBtn.addEventListener("click", () => { const dn = $("#demo-notice"); if (dn) dn.hidden = true; });

const repoCloseBtn = $("#repo-close");
if (repoCloseBtn) repoCloseBtn.addEventListener("click", () => { const rd = $("#repo-dialog"); if (rd) rd.close(); });

function search(q) {
  q = (q || "").trim().toLowerCase();
  if (!q) return;
  const nodes = getActiveNodes();
  const n = nodes.find(x => (x.name + " " + x.path + " " + x.type).toLowerCase().includes(q));
  if (n) {
    selectNode(n.id);
  } else {
    go("graph");
    notify(`No entity matched "${q}".`);
  }
}

const gSearch = $("#global-search");
if (gSearch) {
  gSearch.addEventListener("keydown", e => {
    if (e.key === "Enter") search(e.currentTarget.value);
  });
}

document.addEventListener("keydown", e => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if (workspace.hidden) go("graph");
    if (gSearch) gSearch.focus();
  }
});

function setTheme(theme, persist = true) {
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  if (persist) { try { localStorage.setItem("graphtrace-theme", next); } catch (e) {} }
  const button = $("#theme-toggle");
  if (button) {
    button.innerHTML = next === "dark" ? "<span aria-hidden='true'>☀</span><small>Light</small>" : "<span aria-hidden='true'>◐</span><small>Dark</small>";
    button.setAttribute("aria-label", next === "dark" ? "Switch to light theme" : "Switch to dark theme");
    button.title = next === "dark" ? "Switch to light theme" : "Switch to dark theme";
  }
  if (view === "graph") requestAnimationFrame(drawGraph);
  if (view === "overview") requestAnimationFrame(drawMiniGraph);
}

let preferredTheme = "light";
try { preferredTheme = localStorage.getItem("graphtrace-theme") || "light"; } catch (e) {}
setTheme(preferredTheme, false);

const themeToggle = $("#theme-toggle");
if (themeToggle) themeToggle.addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

document.addEventListener("fullscreenchange", () => {
  if (view === "graph") requestAnimationFrame(drawGraph);
});

window.addEventListener("resize", () => {
  if (view === "graph") requestAnimationFrame(drawGraph);
  if (view === "overview") requestAnimationFrame(drawMiniGraph);
});

// Initialize on DOM load
setupUploadListeners();
loadLatestOrSampleRepository();
loadLLMProviderStatus();

const validViews = ["overview", "graph", "architecture", "impact", "tests", "assistant", "setup", "code", "tours", "traceability", "evidence"];
const hashView = (location.hash || "").replace("#workspace-", "");
if (validViews.includes(hashView)) go(hashView);

window.GraphTraceApp = {
  go,
  selectNode,
  switchSnapshot,
  getActiveNodes,
  getActiveEdges,
  loadEvidenceBundle,
  getEvidenceState: () => ({ evidenceBundle, evidenceLoading, evidenceError, evidenceTargetId, activeEvidenceSection }),
  getLLMState: () => ({ llmConfig, llmProvidersCatalog, llmExplanation, llmExplaining, llmExplanationError }),
  openAISettingsDialog,
  generateEvidenceAI,
  getState: () => ({ activeRepoId, activeSnapshotId, activeRepoName, backendAvailable, backendStatus })
};

})();
