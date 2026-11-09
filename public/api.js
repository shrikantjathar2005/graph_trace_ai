/**
 * GraphTrace AI — Centralized REST API Service Module
 *
 * Provides reusable, error-handled HTTP communication with the local FastAPI backend.
 * Base URL: /api/v1
 */

const GraphTraceAPI = (() => {
  "use strict";

  const BASE_URL = "/api/v1";

  /**
   * Internal request dispatcher with normalized error handling and credential protection.
   */
  async function request(endpoint, options = {}) {
    const url = `${BASE_URL}${endpoint}`;
    const headers = options.headers || {};

    if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    try {
      const response = await fetch(url, { ...options, headers });

      if (!response.ok) {
        let errorPayload = null;
        try {
          errorPayload = await response.json();
        } catch (_) {
          errorPayload = {
            error: "HttpError",
            detail: `Request failed with HTTP status ${response.status}`,
            code: `HTTP_${response.status}`,
          };
        }

        const err = new Error(
          (errorPayload && (errorPayload.detail || errorPayload.error)) ||
          `HTTP error ${response.status}`
        );
        err.status = response.status;
        err.code = (errorPayload && errorPayload.code) || `HTTP_${response.status}`;
        err.payload = errorPayload;
        throw err;
      }

      return await response.json();
    } catch (err) {
      if (err.name === "TypeError" && (err.message.includes("fetch") || err.message.includes("network") || err.message.includes("Failed"))) {
        const netErr = new Error("GraphTrace AI backend is unreachable. Verify that FastAPI is running at 127.0.0.1:8000.");
        netErr.status = 0;
        netErr.code = "BACKEND_UNAVAILABLE";
        throw netErr;
      }
      throw err;
    }
  }

  return {
    /**
     * Check backend system and Neo4j connectivity.
     */
    getHealth: () => request("/health"),

    /**
     * List all indexed repositories in the knowledge graph.
     */
    getRepositories: () => request("/repositories"),

    /**
     * List all completed/historical snapshots for a specific repository.
     */
    getRepositorySnapshots: (repoId) => request(`/repositories/${encodeURIComponent(repoId)}/snapshots`),

    /**
     * Upload repository ZIP archive to initiate ingestion, AST parsing, and Neo4j graph persistence.
     * @param {File} file - ZIP archive file
     * @param {string|null} repoName - Optional custom repository name
     */
    uploadRepository: (file, repoName = null) => {
      if (!file || !file.name.toLowerCase().endsWith(".zip")) {
        return Promise.reject(new Error("Selected file must be a .zip archive."));
      }

      const formData = new FormData();
      formData.append("file", file);
      if (repoName && repoName.trim()) {
        formData.append("repository_name", repoName.trim());
      }

      return request("/repositories/upload", {
        method: "POST",
        body: formData,
      });
    },

    /**
     * Retrieve aggregate node and relationship distributions for a snapshot.
     */
    getSnapshotMetrics: (snapshotId) => request(`/snapshots/${encodeURIComponent(snapshotId)}/metrics`),

    /**
     * Search and paginate entities within a snapshot.
     */
    getSnapshotEntities: (snapshotId, params = {}) => {
      const q = new URLSearchParams();
      if (params.entity_type) q.append("entity_type", params.entity_type);
      if (params.query) q.append("query", params.query);
      if (params.file_path) q.append("file_path", params.file_path);
      if (params.skip !== undefined) q.append("skip", params.skip);
      if (params.limit !== undefined) q.append("limit", params.limit);

      const qs = q.toString() ? `?${q.toString()}` : "";
      return request(`/snapshots/${encodeURIComponent(snapshotId)}/entities${qs}`);
    },

    /**
     * Retrieve bounded connected graph (nodes and relationships) for visualization.
     */
    getSnapshotGraph: (snapshotId, nodeLimit = 400, edgeLimit = 800) => {
      return request(
        `/snapshots/${encodeURIComponent(snapshotId)}/graph?node_limit=${Math.max(1, nodeLimit)}&edge_limit=${Math.max(1, edgeLimit)}`
      );
    },

    /**
     * Retrieve persistent source code slice for a specific entity within a snapshot.
     * @param {string} snapshotId - Snapshot UUID
     * @param {string} entityId - Entity ID in the snapshot graph
     * @param {number} contextLines - Number of context lines before and after (default 10, max 50)
     */
    getSnapshotEntitySource: (snapshotId, entityId, contextLines = 10) => {
      const q = new URLSearchParams({
        entity_id: entityId,
        context_lines: String(contextLines),
      });
      return request(`/snapshots/${encodeURIComponent(snapshotId)}/source?${q.toString()}`);
    },

    /**
     * Retrieve granular metadata for a specific entity ID.
     */
    getEntity: (entityId) => request(`/entities/${encodeURIComponent(entityId)}`),

    /**
     * Retrieve multi-hop dependencies from an entity.
     */
    getEntityDependencies: (entityId, params = {}) => {
      const q = new URLSearchParams();
      if (params.snapshot_id) q.append("snapshot_id", params.snapshot_id);
      if (params.direction) q.append("direction", params.direction);
      if (params.max_depth) q.append("max_depth", params.max_depth);
      if (params.limit) q.append("limit", params.limit);
      if (params.include_heuristic) q.append("include_heuristic", "true");

      const qs = q.toString() ? `?${q.toString()}` : "";
      return request(`/entities/${encodeURIComponent(entityId)}/dependencies${qs}`);
    },

    /**
     * Retrieve direct incoming callers for an entity.
     */
    getEntityCallers: (entityId, snapshotId = null) => {
      const qs = snapshotId ? `?snapshot_id=${encodeURIComponent(snapshotId)}` : "";
      return request(`/entities/${encodeURIComponent(entityId)}/callers${qs}`);
    },

    /**
     * Retrieve direct outgoing callees for an entity.
     */
    getEntityCallees: (entityId, snapshotId = null) => {
      const qs = snapshotId ? `?snapshot_id=${encodeURIComponent(snapshotId)}` : "";
      return request(`/entities/${encodeURIComponent(entityId)}/callees${qs}`);
    },

    /**
     * Retrieve superclass and subclass inheritance hierarchy for a class.
     */
    getEntityHierarchy: (entityId, snapshotId = null, maxDepth = 5) => {
      const q = new URLSearchParams();
      if (snapshotId) q.append("snapshot_id", snapshotId);
      q.append("max_depth", maxDepth);
      return request(`/entities/${encodeURIComponent(entityId)}/hierarchy?${q.toString()}`);
    },

    /**
     * Perform deterministic change impact analysis for an entity.
     * @param {string} entityId - Target entity ID (e.g. func:snap1:main.py:process)
     * @param {Object} params - Query options (snapshot_id, max_depth, max_entities, relationship_types, include_heuristic)
     */
    getEntityImpact: (entityId, params = {}) => {
      const q = new URLSearchParams();
      if (params.snapshot_id) q.append("snapshot_id", params.snapshot_id);
      if (params.max_depth) q.append("max_depth", String(params.max_depth));
      if (params.max_entities) q.append("max_entities", String(params.max_entities));
      if (params.include_heuristic) q.append("include_heuristic", "true");
      if (params.relationship_types && params.relationship_types.length) {
        params.relationship_types.forEach(t => q.append("relationship_types", t));
      }
      const qs = q.toString() ? `?${q.toString()}` : "";
      return request(`/entities/${encodeURIComponent(entityId)}/impact${qs}`);
    },

    /**
     * Find directed paths connecting two entities.
     */
    findPath: (startId, targetId, snapshotId, maxDepth = 5, limit = 10) => {
      const q = new URLSearchParams({
        start_entity_id: startId,
        target_entity_id: targetId,
        snapshot_id: snapshotId,
        max_depth: maxDepth,
        limit: limit,
      });
      return request(`/traversal/path?${q.toString()}`);
    },

    /**
     * Detect closed dependency cycles in a snapshot.
     */
    detectCycles: (snapshotId, relationshipType = "CALLS", maxDepth = 5, limit = 50) => {
      const q = new URLSearchParams({
        snapshot_id: snapshotId,
        relationship_type: relationshipType,
        max_depth: maxDepth,
        limit: limit,
      });
      return request(`/traversal/cycles?${q.toString()}`);
    },
  };
})();

// Export globally for browser window context
if (typeof window !== "undefined") {
  window.GraphTraceAPI = GraphTraceAPI;
}
