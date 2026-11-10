"""
Request DTO schemas and query parameter models for GraphTrace AI REST APIs.
"""

from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field
from src.evidence.models import EvidenceRetrievalRequest
from src.llm.models import (
    ConfigureProviderRequest,
    LLMExplainRequest,
    TestProviderRequest,
)
from src.traversal.models import TraversalDirection


class EntityFilterParams(BaseModel):
    """
    Query parameters for filtering and paginating entities in a snapshot.
    """
    model_config = ConfigDict(extra="forbid")

    entity_type: Optional[str] = Field(None, description="Filter by node label: Class, Function, Method, SourceFile")
    query: Optional[str] = Field(None, description="Case-insensitive substring search over entity name or qualified name")
    file_path: Optional[str] = Field(None, description="Filter entities defined within a specific file path substring")
    skip: int = Field(0, ge=0, description="Number of matching records to skip")
    limit: int = Field(50, ge=1, le=200, description="Maximum number of records to return (1-200)")


class DependencyFilterParams(BaseModel):
    """
    Query parameters for dependency traversal requests.
    """
    model_config = ConfigDict(extra="forbid")

    direction: TraversalDirection = Field(TraversalDirection.OUTGOING, description="Traversal direction: outgoing, incoming, both")
    max_depth: int = Field(1, ge=1, le=10, description="Traversal depth limit (1-10 hops)")
    relationship_types: Optional[List[str]] = Field(None, description="Allowed relationship types (e.g. CALLS, IMPORTS)")
    include_heuristic: bool = Field(False, description="Whether to include heuristic relationships (default False: deterministic only)")
    limit: int = Field(100, ge=1, le=1000, description="Maximum dependencies to return")


class PathFindingParams(BaseModel):
    """
    Query parameters for path finding between two entities.
    """
    model_config = ConfigDict(extra="forbid")

    start_entity_id: str = Field(..., description="Source entity ID")
    target_entity_id: str = Field(..., description="Target entity ID")
    snapshot_id: str = Field(..., description="Completed snapshot ID")
    relationship_types: Optional[List[str]] = Field(None, description="Allowed relationship types")
    max_depth: int = Field(5, ge=1, le=10, description="Maximum path length")
    limit: int = Field(10, ge=1, le=100, description="Maximum paths to return")
    include_heuristic: bool = Field(False, description="Whether to include heuristic relationships")


class CycleDetectionParams(BaseModel):
    """
    Query parameters for dependency cycle detection.
    """
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(..., description="Completed snapshot ID")
    relationship_type: str = Field("CALLS", description="Relationship type to inspect for cycles")
    max_depth: int = Field(5, ge=1, le=10, description="Maximum cycle length")
    limit: int = Field(100, ge=1, le=1000, description="Maximum cycles to return")
    include_heuristic: bool = Field(False, description="Whether to include heuristic relationships")


class CreateMappingRequest(BaseModel):
    """
    Payload for creating an implementation mapping between a requirement and a code entity.
    """
    model_config = ConfigDict(extra="forbid")

    entity_id: str = Field(..., description="Target code entity ID to link")
    snapshot_id: str = Field(..., description="Target repository snapshot ID")
    mapping_method: str = Field("manual", description="Link origin: manual or heuristic")
    status: str = Field("proposed", description="Initial status: proposed or verified")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Link certainty score")
    evidence: Optional[str] = Field(None, description="Human rationale or doc reference")
    verified_by: Optional[str] = Field(None, description="Submitted verifier attribution")
    verification_notes: Optional[str] = Field(None, description="Human review rationale")


class UpdateMappingRequest(BaseModel):
    """
    Payload for updating a requirement implementation mapping status and review evidence.
    """
    model_config = ConfigDict(extra="forbid")

    status: str = Field(..., description="Updated status: proposed, verified, or rejected")
    verified_by: Optional[str] = Field(None, description="Submitted reviewer attribution")
    evidence: Optional[str] = Field(None, description="Updated review notes or justification")
    verification_notes: Optional[str] = Field(None, description="Detailed human review notes")


class ImportRequirementsRequest(BaseModel):
    """
    Payload for importing requirements from raw text or structured string payloads.
    """
    model_config = ConfigDict(extra="forbid")

    content: Optional[str] = Field(None, description="Raw document content")
    format: Optional[str] = Field("json", description="Document format: json, csv, markdown, or text")
    document_name: Optional[str] = Field("imported_doc", description="Artifact document name")
    requirement_set_id: Optional[str] = Field(None, description="Optional custom requirement set identifier")


class CreateTestMappingRequest(BaseModel):
    """
    Payload for manually associating a test function/method to a target code entity.
    """
    model_config = ConfigDict(extra="forbid")

    code_entity_id: str = Field(..., description="Target code entity ID to link")
    snapshot_id: str = Field(..., description="Target repository snapshot ID")
    status: str = Field("verified", description="Initial verification status: proposed or verified")
    mapping_method: str = Field("manual", description="Mapping technique: manual or heuristic")
    evidence: Optional[str] = Field(None, description="Human review rationale or documentation evidence")
    verification_notes: Optional[str] = Field(None, description="Detailed human review notes")
    verified_by: Optional[str] = Field(None, description="Submitted reviewer attribution")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Mapping certainty score")


class UpdateTestMappingRequest(BaseModel):
    """
    Payload for reviewing or updating a test-to-code mapping.
    """
    model_config = ConfigDict(extra="forbid")

    status: str = Field(..., description="Target status: proposed, verified, or rejected")
    verification_notes: Optional[str] = Field(None, description="Detailed human review notes")
    verified_by: Optional[str] = Field(None, description="Submitted reviewer attribution")


