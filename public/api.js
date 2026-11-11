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
     * Get active repository ingestion configuration and safety limits.
     */
    getIngestionConfig: () => request("/repositories/config"),

    /**
     * List all completed/historical snapshots for a specific repository.
     */
    getRepositorySnapshots: (repoId) => request(`/repositories/${encodeURIComponent(repoId)}/snapshots`),
    getSnapshots: (repoId) => request(`/repositories/${encodeURIComponent(repoId)}/snapshots`),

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

    /**
     * Import software requirements for a repository (file upload or raw text/json).
     * @param {string} repoId
     * @param {File|Object} source - File object or payload { content, format, document_name, requirement_set_id }
     * @param {Object} options - { format, requirement_set_id, document_name }
     */
    importRequirements: (repoId, source, options = {}) => {
      if (source instanceof File) {
        const formData = new FormData();
        formData.append("file", source);
        if (options.format) formData.append("format", options.format);
        if (options.requirement_set_id) formData.append("requirement_set_id", options.requirement_set_id);
        if (options.document_name) formData.append("document_name", options.document_name);
        return request(`/repositories/${encodeURIComponent(repoId)}/requirements/import`, {
          method: "POST",
          body: formData,
        });
      }
      return request(`/repositories/${encodeURIComponent(repoId)}/requirements/import`, {
        method: "POST",
        body: JSON.stringify(source || {}),
      });
    },

    /**
     * List all requirements for a repository.
     */
    getRepositoryRequirements: (repoId, requirementSetId = null) => {
      const q = new URLSearchParams();
      if (requirementSetId) q.append("requirement_set_id", requirementSetId);
      const qs = q.toString() ? `?${q.toString()}` : "";
      return request(`/repositories/${encodeURIComponent(repoId)}/requirements${qs}`);
    },

    /**
     * Retrieve single requirement details by identifier.
     */
    getRequirement: (requirementId) => {
      return request(`/requirements/${encodeURIComponent(requirementId)}`);
    },

    /**
     * Get forward traceability: code entities implementing a requirement.
     */
    getRequirementTraceability: (requirementId, snapshotId) => {
      const q = new URLSearchParams({ snapshot_id: snapshotId });
      return request(`/requirements/${encodeURIComponent(requirementId)}/traceability?${q.toString()}`);
    },

    /**
     * Link a requirement to an implementing code entity.
     */
    createMapping: (requirementId, mappingData) => {
      return request(`/requirements/${encodeURIComponent(requirementId)}/mappings`, {
        method: "POST",
        body: JSON.stringify(mappingData),
      });
    },

    /**
     * Update mapping verification status (PROPOSED, VERIFIED, REJECTED).
     */
    updateMappingStatus: (mappingId, updateData) => {
      return request(`/mappings/${encodeURIComponent(mappingId)}`, {
        method: "PATCH",
        body: JSON.stringify(updateData),
      });
    },

    /**
     * Delete an implementation mapping relationship.
     */
    deleteMapping: (mappingId) => {
      return request(`/mappings/${encodeURIComponent(mappingId)}`, {
        method: "DELETE",
      });
    },

    /**
     * Get reverse traceability: requirements implemented or affected by a code entity.
     */
    getEntityRequirements: (entityId, snapshotId, includeTransitive = true, maxTransitiveDepth = 3) => {
      const q = new URLSearchParams({
        snapshot_id: snapshotId,
        include_transitive: String(includeTransitive),
        max_transitive_depth: String(maxTransitiveDepth),
      });
      return request(`/entities/${encodeURIComponent(entityId)}/requirements?${q.toString()}`);
    },

    /**
     * Retrieve auditable requirement implementation coverage metrics for a snapshot.
     */
    getTraceabilityCoverage: (snapshotId, requirementSetId = null) => {
      const q = new URLSearchParams();
      if (requirementSetId) q.append("requirement_set_id", requirementSetId);
      const qs = q.toString() ? `?${q.toString()}` : "";
      return request(`/snapshots/${encodeURIComponent(snapshotId)}/traceability/coverage${qs}`);
    },

    /**
     * List discovered test cases in a repository snapshot.
     */
    getSnapshotTests: (snapshotId, framework = null, limit = 100, offset = 0) => {
      const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      if (framework && framework !== "all") q.append("framework", framework);
      return request(`/snapshots/${encodeURIComponent(snapshotId)}/tests?${q.toString()}`);
    },

    /**
     * Retrieve auditable test-mapping coverage metrics for a snapshot.
     */
    getTestingCoverage: (snapshotId) => {
      return request(`/snapshots/${encodeURIComponent(snapshotId)}/testing/coverage`);
    },

    /**
     * Retrieve eligible production components without any verified test mapping.
     */
    getUnmappedCodeEntities: (snapshotId, limit = 50, offset = 0) => {
      const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      return request(`/snapshots/${encodeURIComponent(snapshotId)}/testing/unmapped?${q.toString()}`);
    },

    /**
     * Retrieve unified Requirement -> Implementation -> Associated Test traceability items.
     */
    getRequirementTestTraceability: (snapshotId, limit = 50, offset = 0) => {
      const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      return request(`/snapshots/${encodeURIComponent(snapshotId)}/testing/requirements?${q.toString()}`);
    },

    /**
     * Get tests associated with a code entity (direct and indirect).
     */
    getEntityTests: (entityId, snapshotId = null) => {
      const q = new URLSearchParams();
      if (snapshotId) q.append("snapshot_id", snapshotId);
      const qs = q.toString() ? `?${q.toString()}` : "";
      return request(`/entities/${encodeURIComponent(entityId)}/tests${qs}`);
    },

    /**
     * Get test details and all code entities it exercises.
     */
    getTestDetail: (testEntityId, snapshotId = null) => {
      const q = new URLSearchParams();
      if (snapshotId) q.append("snapshot_id", snapshotId);
      const qs = q.toString() ? `?${q.toString()}` : "";
      return request(`/tests/${encodeURIComponent(testEntityId)}${qs}`);
    },

    /**
     * Retrieve actual source code slice for a test entity.
     */
    getTestSource: (testEntityId, snapshotId = null, contextLines = 5, maxLines = 300) => {
      const q = new URLSearchParams({
        context_lines: String(contextLines),
        max_lines: String(maxLines),
      });
      if (snapshotId) q.append("snapshot_id", snapshotId);
      return request(`/tests/${encodeURIComponent(testEntityId)}/source?${q.toString()}`);
    },

    /**
     * Create a new test-to-code mapping relationship.
     */
    createTestMapping: (testEntityId, payload) => {
      return request(`/tests/${encodeURIComponent(testEntityId)}/mappings`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },

    /**
     * Update the review status of a test mapping (verified, rejected, proposed).
     */
    updateTestMappingStatus: (mappingId, payload) => {
      return request(`/test-mappings/${encodeURIComponent(mappingId)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
    },

    /**
     * Delete a test mapping relationship.
     */
    deleteTestMapping: (mappingId) => {
      return request(`/test-mappings/${encodeURIComponent(mappingId)}`, {
        method: "DELETE",
      });
    },

    /**
     * Retrieve deterministic evidence bundle for a code entity (Milestone 3.1).
     * @param {Object} payload - { target_entity_id, snapshot_id, repository_id, max_depth, max_impacted_entities, max_evidence_items, include_heuristic }
     */
    retrieveEvidence: (payload) => {
      return request("/evidence/retrieve", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },

    /**
     * Get catalog of supported LLM providers and model presets (Milestone 3.3).
     */
    getLLMProviders: () => request("/llm/providers"),

    /**
     * Get active LLM provider configuration status (masked API key, model, test result).
     */
    getLLMProviderStatus: () => request("/llm/providers/status"),

    /**
     * Dynamically discover available models from the provider via /models endpoint.
     * @param {string|null} providerType - Optional provider identifier
     * @param {string|null} baseUrl - Optional custom base URL
     */
    getLLMDiscoveredModels: (providerType = null, baseUrl = null) => {
      const params = new URLSearchParams();
      if (providerType) params.append("provider_type", providerType);
      if (baseUrl) params.append("base_url", baseUrl);
      const query = params.toString();
      return request(`/llm/providers/models${query ? `?${query}` : ""}`);
    },

    /**
     * Configure or update active LLM provider credentials in volatile memory.
     * @param {Object} payload - { provider_type, api_key, model, base_url, timeout_seconds }
     */
    configureLLMProvider: (payload) => {
      return request("/llm/providers/configure", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },

    /**
     * Clear and purge active LLM credentials from process memory.
     */
    clearLLMProvider: () => {
      return request("/llm/providers/configure", {
        method: "DELETE",
      });
    },

    /**
     * Test connectivity with LLM provider.
     * @param {Object|null} payload - Optional override { provider_type, api_key, model, base_url }
     */
    testLLMProvider: (payload = null) => {
      return request("/llm/providers/test", {
        method: "POST",
        body: JSON.stringify(payload || {}),
      });
    },

    /**
     * Generate an evidence-grounded explanation for a code component with citation verification.
     * @param {Object} payload - { target_entity_id, snapshot_id, repository_id, question, max_depth, max_evidence_items, include_heuristic }
     */
    generateLLMExplanation: (payload) => {
      return request("/llm/explain", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
  };
})();

// Export globally for browser window context
if (typeof window !== "undefined") {
  window.GraphTraceAPI = GraphTraceAPI;
}
