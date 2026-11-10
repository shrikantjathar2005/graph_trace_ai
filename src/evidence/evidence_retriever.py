"""
Deterministic Evidence Retrieval Coordinator for GraphTrace AI (Milestone 3.1).

Orchestrates multi-source graph retrieval across requirements, code structure,
change impact, test associations, and persistent source excerpts. Assembles an
immutable, verified EvidenceBundle for subsequent grounded LLM consumption.
"""

from datetime import datetime, timezone
import time
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

from src.evidence.evidence_ranker import EvidenceRanker
from src.evidence.evidence_validator import EvidenceValidator
from src.evidence.models import (
    CodeEntityEvidence,
    DependencyRelationshipEvidence,
    EvidenceBundle,
    EvidenceCertainty,
    EvidenceItem,
    EvidenceRetrievalRequest,
    EvidenceSnapshotNotCompletedError,
    EvidenceStatistics,
    EvidenceTargetNotFoundError,
    EvidenceType,
    EvidenceValidationError,
    EvidenceVerificationStatus,
    RequirementEvidence,
    SourceExcerptEvidence,
    TestEvidence,
)
from src.graph.graph_reader import GraphReader
from src.impact.impact_analyzer import ImpactAnalyzer
from src.impact.models import ImpactFilter
from src.integrations.neo4j.repository import Neo4jRepository
from src.requirements.models import MappingMethod, MappingStatus
from src.requirements.traceability_service import TraceabilityService
from src.services.source_store import SourceStore
from src.testing.models import TestMappingMethod, TestMappingStatus
from src.testing.test_intelligence_service import TestIntelligenceService


class EvidenceRetriever:
    """
    Deterministic evidence retrieval engine.

    Collects, cross-references, validates, and ranks facts from the Knowledge Graph
    for a specified code entity.
    """

    def __init__(
        self,
        repository: Neo4jRepository,
        graph_reader: Optional[GraphReader] = None,
        source_store: Optional[SourceStore] = None,
        impact_analyzer: Optional[ImpactAnalyzer] = None,
        traceability_service: Optional[TraceabilityService] = None,
        test_intelligence_service: Optional[TestIntelligenceService] = None,
        ranker: Optional[EvidenceRanker] = None,
        validator: Optional[EvidenceValidator] = None,
    ):
        self.repository = repository
        self.graph_reader = graph_reader or GraphReader(repository)
        self.source_store = source_store or SourceStore()
        self.impact_analyzer = impact_analyzer or ImpactAnalyzer(repository)
        self.traceability_service = traceability_service or TraceabilityService(
            repository=repository,
            impact_analyzer=self.impact_analyzer,
        )
        self.test_intelligence_service = test_intelligence_service or TestIntelligenceService(
            repository=repository,
            source_store=self.source_store,
            graph_reader=self.graph_reader,
        )
        self.ranker = ranker or EvidenceRanker()
        self.validator = validator or EvidenceValidator()

    def retrieve_evidence(self, request: EvidenceRetrievalRequest) -> EvidenceBundle:
        """
        Execute deterministic evidence retrieval for the requested entity.

        Args:
            request: Validated evidence retrieval request parameters.

        Returns:
            Immutable EvidenceBundle with ranked evidence items, statistics, and validation reports.

        Raises:
            EvidenceTargetNotFoundError: If the entity does not exist in the snapshot.
            EvidenceSnapshotNotCompletedError: If the snapshot is missing or not COMPLETED.
            EvidenceValidationError: If request parameters or repository IDs conflict.
        """
        start_time = time.perf_counter()
        request_id = f"ev_req_{uuid.uuid4().hex[:12]}"

        # 1. Resolve and validate snapshot ID
        target_id = request.target_entity_id.strip()
        snapshot_id = request.snapshot_id
        if not snapshot_id:
            parts = target_id.split(":")
            if len(parts) >= 3:
                snapshot_id = parts[1]
            else:
                raise EvidenceValidationError(
                    f"Cannot infer snapshot_id from target_entity_id '{target_id}'."
                )

        snapshot_info = self.graph_reader.get_snapshot(snapshot_id)
        if not snapshot_info:
            raise EvidenceSnapshotNotCompletedError(f"Snapshot '{snapshot_id}' not found.")

        status_val = (
            snapshot_info.status.value
            if hasattr(snapshot_info.status, "value")
            else str(snapshot_info.status)
        )
        if status_val.lower() != "completed":
            raise EvidenceSnapshotNotCompletedError(
                f"Snapshot '{snapshot_id}' is in '{status_val}' state. Evidence retrieval requires a completed snapshot."
            )

        repository_id = request.repository_id or snapshot_info.repository_id
        if request.repository_id and request.repository_id != snapshot_info.repository_id:
            raise EvidenceValidationError(
                f"Supplied repository_id '{request.repository_id}' does not match snapshot repository '{snapshot_info.repository_id}'."
            )

        # 2. Retrieve Target Entity
        target_traversed = self.graph_reader.get_entity(target_id)
        if not target_traversed:
            raise EvidenceTargetNotFoundError(
                f"Target entity '{target_id}' not found in snapshot '{snapshot_id}'."
            )

        target_evidence = CodeEntityEvidence(
            entity_id=target_traversed.id,
            name=target_traversed.name,
            entity_type=target_traversed.label,
            file_path=target_traversed.file_path,
            start_line=target_traversed.start_line,
            end_line=target_traversed.end_line,
            symbol_key=target_traversed.symbol_key,
            docstring=getattr(target_traversed, "docstring", None),
            role="target",
        )

        raw_items: List[EvidenceItem] = []
        code_entities_map: Dict[str, CodeEntityEvidence] = {target_evidence.entity_id: target_evidence}
        rel_evidences: List[DependencyRelationshipEvidence] = []
        seen_entity_ids: Set[str] = {target_evidence.entity_id}

        # Add Target Entity Evidence Item
        raw_items.append(
            EvidenceItem(
                id=f"ev:target:{target_evidence.entity_id}",
                evidence_type=EvidenceType.TARGET_ENTITY,
                source_entity_id=target_evidence.entity_id,
                file_path=target_evidence.file_path,
                start_line=target_evidence.start_line,
                end_line=target_evidence.end_line,
                verification_status=EvidenceVerificationStatus.NOT_APPLICABLE,
                certainty=EvidenceCertainty.DETERMINISTIC,
                confidence=1.0,
                explanation=f"Target {target_evidence.entity_type} '{target_evidence.name}' defined in {target_evidence.file_path}:{target_evidence.start_line}-{target_evidence.end_line}.",
                rank=1,
                metadata={"entity_type": target_evidence.entity_type, "name": target_evidence.name},
            )
        )

        # 3. Retrieve Direct Dependencies (Outgoing CALLS, IMPORTS, EXTENDS)
        outgoing_deps = self.graph_reader.find_outgoing_dependencies(
            target_id, snapshot_id, limit=request.max_evidence_items
        )
        for dep in outgoing_deps:
            is_dep_heuristic = (
                getattr(dep, "relationship_nature", "deterministic") in ("heuristic", "inferred")
                or getattr(dep, "resolution_status", "deterministic") == "unresolved"
            )
            if is_dep_heuristic and not request.include_heuristic:
                continue

            if getattr(dep, "resolution_status", "deterministic") == "unresolved":
                certainty = EvidenceCertainty.UNRESOLVED
            elif getattr(dep, "relationship_nature", "deterministic") in ("heuristic", "inferred"):
                certainty = EvidenceCertainty.HEURISTIC
            else:
                certainty = EvidenceCertainty.DETERMINISTIC

            confidence_val = 1.0 if certainty == EvidenceCertainty.DETERMINISTIC else 0.5
            rel_ev = DependencyRelationshipEvidence(
                id=dep.relationship_id,
                source_id=target_id,
                target_id=dep.target_id,
                relationship_type=dep.relationship_type,
                certainty=certainty,
                confidence=confidence_val,
                call_line=dep.target_start_line,
            )
            rel_evidences.append(rel_ev)

            # Fetch callee entity metadata if not yet known
            if dep.target_id not in code_entities_map:
                callee_entity = self.graph_reader.get_entity(dep.target_id)
                if callee_entity:
                    callee_ev = CodeEntityEvidence(
                        entity_id=callee_entity.id,
                        name=callee_entity.name,
                        entity_type=getattr(callee_entity, "label", getattr(callee_entity, "type", "Symbol")),
                        file_path=getattr(callee_entity, "file_path", "") or dep.target_file or "",
                        start_line=getattr(callee_entity, "start_line", 1) or dep.target_start_line or 1,
                        end_line=getattr(callee_entity, "end_line", 1) or dep.target_start_line or 1,
                        symbol_key=getattr(callee_entity, "symbol_key", None),
                        docstring=getattr(callee_entity, "docstring", None),
                        role="callee",
                    )
                    code_entities_map[callee_ev.entity_id] = callee_ev
                else:
                    code_entities_map[dep.target_id] = CodeEntityEvidence(
                        entity_id=dep.target_id,
                        name=dep.target_name,
                        entity_type=dep.target_type,
                        file_path=dep.target_file or "",
                        start_line=dep.target_start_line or 1,
                        end_line=dep.target_start_line or 1,
                        role="callee",
                    )

            callee_name = code_entities_map[dep.target_id].name if dep.target_id in code_entities_map else dep.target_id
            raw_items.append(
                EvidenceItem(
                    id=f"ev:dep:{dep.relationship_id}",
                    evidence_type=EvidenceType.DIRECT_DEPENDENCY,
                    source_entity_id=target_id,
                    target_entity_id=dep.target_id,
                    file_path=dep.target_file,
                    start_line=dep.target_start_line,
                    relationship_type=dep.relationship_type,
                    verification_status=EvidenceVerificationStatus.NOT_APPLICABLE,
                    certainty=certainty,
                    confidence=confidence_val,
                    explanation=f"Directly {dep.relationship_type.lower()} symbol '{callee_name}' ({dep.target_id}).",
                    rank=1,
                    metadata={"relationship_type": dep.relationship_type, "is_direct": True},
                )
            )

        # 4. Retrieve Callers (Incoming CALLS)
        callers = self.graph_reader.find_incoming_callers(
            target_id, snapshot_id, limit=request.max_evidence_items
        )
        for caller in callers:
            is_caller_heuristic = (
                getattr(caller, "relationship_nature", "deterministic") in ("heuristic", "inferred")
                or getattr(caller, "resolution_status", "deterministic") == "unresolved"
            )
            if is_caller_heuristic and not request.include_heuristic:
                continue

            if getattr(caller, "resolution_status", "deterministic") == "unresolved":
                caller_certainty = EvidenceCertainty.UNRESOLVED
            elif is_caller_heuristic:
                caller_certainty = EvidenceCertainty.HEURISTIC
            else:
                caller_certainty = EvidenceCertainty.DETERMINISTIC

            if caller.caller_id not in code_entities_map:
                caller_ev = CodeEntityEvidence(
                    entity_id=caller.caller_id,
                    name=caller.caller_name,
                    entity_type=caller.caller_type,
                    file_path=caller.caller_file or "",
                    start_line=caller.caller_start_line or 1,
                    end_line=caller.caller_start_line or 1,
                    role="caller",
                )
                code_entities_map[caller_ev.entity_id] = caller_ev

            raw_items.append(
                EvidenceItem(
                    id=f"ev:caller:{caller.caller_id}:{target_id}",
                    evidence_type=EvidenceType.CALLER,
                    source_entity_id=caller.caller_id,
                    target_entity_id=target_id,
                    file_path=caller.caller_file,
                    start_line=caller.caller_start_line,
                    end_line=caller.caller_start_line,
                    relationship_type="CALLS",
                    verification_status=EvidenceVerificationStatus.NOT_APPLICABLE,
                    certainty=caller_certainty,
                    confidence=caller.confidence,
                    explanation=f"Directly invoked by caller '{caller.caller_name}' ({caller.caller_file}:{caller.caller_start_line}).",
                    rank=1,
                    metadata={"caller_name": caller.caller_name},
                )
            )

        # 5. Retrieve Requirements Evidence (Reverse Traceability)
        req_evidences: List[RequirementEvidence] = []
        try:
            req_items = self.traceability_service.get_reverse_traceability(
                entity_id=target_id,
                snapshot_id=snapshot_id,
                include_transitive=True,
                max_transitive_depth=request.max_depth,
            )
            for r_item in req_items:
                # Exclude rejected requirement links from active evidence collection
                req_status_str = getattr(r_item.mapping_status, "value", str(r_item.mapping_status)).lower()
                if r_item.mapping_status == MappingStatus.REJECTED or req_status_str == "rejected":
                    continue

                is_heuristic = (
                    r_item.mapping_method == MappingMethod.HEURISTIC
                    or getattr(r_item.mapping_method, "value", str(r_item.mapping_method)).lower() == "heuristic"
                )
                if is_heuristic and not request.include_heuristic:
                    continue

                is_direct = bool(r_item.is_direct)
                is_verified = (
                    r_item.mapping_status == MappingStatus.VERIFIED
                    or req_status_str == "verified"
                )

                if is_heuristic:
                    cert = EvidenceCertainty.HEURISTIC
                elif is_verified:
                    cert = EvidenceCertainty.HUMAN_VERIFIED
                else:
                    cert = EvidenceCertainty.DETERMINISTIC

                if is_direct:
                    ev_type = EvidenceType.REQUIREMENT_VERIFIED if is_verified else EvidenceType.REQUIREMENT_PROPOSED
                    v_status = EvidenceVerificationStatus.VERIFIED if is_verified else EvidenceVerificationStatus.PROPOSED
                else:
                    ev_type = EvidenceType.REQUIREMENT_TRANSITIVE
                    v_status = EvidenceVerificationStatus.VERIFIED if is_verified else EvidenceVerificationStatus.PROPOSED

                req_ev = RequirementEvidence(
                    requirement_id=r_item.requirement.id,
                    external_id=r_item.requirement.external_id or r_item.requirement.requirement_id,
                    title=r_item.requirement.title,
                    description=r_item.requirement.description,
                    priority=r_item.requirement.priority.value if hasattr(r_item.requirement.priority, "value") else str(r_item.requirement.priority),
                    status=getattr(r_item.requirement, "status", "active"),
                    is_direct=is_direct,
                    distance=r_item.transitive_distance if not is_direct else 0,
                    mapping_status=str(r_item.mapping_status.value if hasattr(r_item.mapping_status, "value") else r_item.mapping_status).lower(),
                    mapping_method=r_item.mapping_method.value if hasattr(r_item.mapping_method, "value") else str(r_item.mapping_method),
                    evidence_notes=r_item.evidence,
                    path_via=tuple(r_item.path_via),
                )
                req_evidences.append(req_ev)

                explanation_text = (
                    f"Directly implements verified requirement [{req_ev.external_id}] '{req_ev.title}'."
                    if (is_direct and is_verified)
                    else (
                        f"Directly implements proposed requirement [{req_ev.external_id}] '{req_ev.title}' (pending verification)."
                        if is_direct
                        else f"Transitively associated with requirement [{req_ev.external_id}] '{req_ev.title}' via {req_ev.distance} hops."
                    )
                )

                raw_items.append(
                    EvidenceItem(
                        id=f"ev:req:{req_ev.external_id}:{target_id}",
                        evidence_type=ev_type,
                        source_entity_id=req_ev.requirement_id,
                        target_entity_id=target_id,
                        verification_status=v_status,
                        certainty=cert,
                        confidence=1.0 if is_verified else 0.8,
                        explanation=explanation_text,
                        rank=1,
                        metadata={
                            "external_id": req_ev.external_id,
                            "title": req_ev.title,
                            "is_direct": is_direct,
                            "distance": req_ev.distance,
                        },
                    )
                )
        except Exception:
            pass

        # 6. Retrieve Change Impact Analysis Evidence
        impact_summary: Dict[str, Any] = {}
        try:
            impact_filter = ImpactFilter(
                snapshot_id=snapshot_id,
                relationship_types=("CALLS", "IMPORTS", "EXTENDS"),
                max_depth=request.max_depth,
                max_entities=request.max_impacted_entities,
                include_heuristic=request.include_heuristic,
            )
            impact_result = self.impact_analyzer.analyze_impact(target_id, impact_filter)

            impact_summary = {
                "total_impacted": impact_result.total_impacted,
                "direct_impacted_count": impact_result.direct_impact_count,
                "transitive_impacted_count": impact_result.transitive_impact_count,
                "max_depth_reached": impact_result.max_depth_reached,
            }

            # Direct impacted (depth 1)
            for imp in impact_result.direct_entities:
                if imp.entity_id not in code_entities_map:
                    code_entities_map[imp.entity_id] = CodeEntityEvidence(
                        entity_id=imp.entity_id,
                        name=imp.name,
                        entity_type=imp.type,
                        file_path=imp.file_path or "",
                        start_line=imp.start_line or 1,
                        end_line=imp.end_line or 1,
                        role="impacted_direct",
                    )
                for mid_id in imp.intermediate_entities:
                    if mid_id not in code_entities_map:
                        mid_ent = self.graph_reader.get_entity(mid_id)
                        if mid_ent:
                            code_entities_map[mid_id] = CodeEntityEvidence(
                                entity_id=mid_ent.id,
                                name=mid_ent.name,
                                entity_type=getattr(mid_ent, "label", getattr(mid_ent, "type", "Symbol")),
                                file_path=getattr(mid_ent, "file_path", "") or "",
                                start_line=getattr(mid_ent, "start_line", 1) or 1,
                                end_line=getattr(mid_ent, "end_line", 1) or 1,
                                symbol_key=getattr(mid_ent, "symbol_key", None),
                                docstring=getattr(mid_ent, "docstring", None),
                                role="intermediate",
                            )
                        else:
                            mid_name = mid_id.split(":")[-1] if ":" in mid_id else mid_id
                            code_entities_map[mid_id] = CodeEntityEvidence(
                                entity_id=mid_id,
                                name=mid_name,
                                entity_type="Symbol",
                                file_path="",
                                start_line=1,
                                end_line=1,
                                role="intermediate",
                            )
                raw_items.append(
                    EvidenceItem(
                        id=f"ev:impact:1:{imp.entity_id}",
                        evidence_type=EvidenceType.IMPACT_DIRECT,
                        source_entity_id=imp.entity_id,
                        target_entity_id=target_id,
                        file_path=imp.file_path,
                        start_line=imp.start_line,
                        end_line=imp.end_line,
                        verification_status=EvidenceVerificationStatus.NOT_APPLICABLE,
                        certainty=EvidenceCertainty.DETERMINISTIC,
                        confidence=1.0,
                        explanation=f"Direct dependent symbol '{imp.name}' ({imp.file_path}) in change blast radius (depth 1).",
                        rank=1,
                        metadata={"depth": 1, "intermediate_entities": imp.intermediate_entities},
                    )
                )

            # Transitive impacted (depth >= 2)
            for imp in impact_result.transitive_entities:
                if imp.entity_id not in code_entities_map:
                    code_entities_map[imp.entity_id] = CodeEntityEvidence(
                        entity_id=imp.entity_id,
                        name=imp.name,
                        entity_type=imp.type,
                        file_path=imp.file_path or "",
                        start_line=imp.start_line or 1,
                        end_line=imp.end_line or 1,
                        role="impacted_transitive",
                    )
                for mid_id in imp.intermediate_entities:
                    if mid_id not in code_entities_map:
                        mid_ent = self.graph_reader.get_entity(mid_id)
                        if mid_ent:
                            code_entities_map[mid_id] = CodeEntityEvidence(
                                entity_id=mid_ent.id,
                                name=mid_ent.name,
                                entity_type=getattr(mid_ent, "label", getattr(mid_ent, "type", "Symbol")),
                                file_path=getattr(mid_ent, "file_path", "") or "",
                                start_line=getattr(mid_ent, "start_line", 1) or 1,
                                end_line=getattr(mid_ent, "end_line", 1) or 1,
                                symbol_key=getattr(mid_ent, "symbol_key", None),
                                docstring=getattr(mid_ent, "docstring", None),
                                role="intermediate",
                            )
                        else:
                            mid_name = mid_id.split(":")[-1] if ":" in mid_id else mid_id
                            code_entities_map[mid_id] = CodeEntityEvidence(
                                entity_id=mid_id,
                                name=mid_name,
                                entity_type="Symbol",
                                file_path="",
                                start_line=1,
                                end_line=1,
                                role="intermediate",
                            )
                raw_items.append(
                    EvidenceItem(
                        id=f"ev:impact:{imp.depth}:{imp.entity_id}",
                        evidence_type=EvidenceType.IMPACT_TRANSITIVE,
                        source_entity_id=imp.entity_id,
                        target_entity_id=target_id,
                        file_path=imp.file_path,
                        start_line=imp.start_line,
                        end_line=imp.end_line,
                        verification_status=EvidenceVerificationStatus.NOT_APPLICABLE,
                        certainty=EvidenceCertainty.DETERMINISTIC,
                        confidence=0.9,
                        explanation=f"Transitive dependent symbol '{imp.name}' ({imp.file_path}) affected at depth {imp.depth}.",
                        rank=1,
                        metadata={"depth": imp.depth, "intermediate_entities": imp.intermediate_entities},
                    )
                )
        except Exception:
            pass

        # 7. Retrieve Testing Evidence
        test_evidences: List[TestEvidence] = []
        try:
            forward_tests = self.test_intelligence_service.get_entity_tests(
                entity_id=target_id,
                snapshot_id=snapshot_id,
            )
            for ft in forward_tests:
                test_status_str = getattr(ft.mapping.status, "value", str(ft.mapping.status)).lower()
                if ft.mapping.status == TestMappingStatus.REJECTED or test_status_str == "rejected":
                    continue

                is_heuristic = (
                    ft.mapping.mapping_method == TestMappingMethod.HEURISTIC
                    or getattr(ft.mapping.mapping_method, "value", str(ft.mapping.mapping_method)).lower() == "heuristic"
                )
                if is_heuristic and not request.include_heuristic:
                    continue

                is_direct = bool(ft.is_direct)
                is_verified = (
                    ft.mapping.status == TestMappingStatus.VERIFIED
                    or test_status_str == "verified"
                )

                if is_heuristic:
                    cert = EvidenceCertainty.HEURISTIC
                elif is_verified:
                    cert = EvidenceCertainty.HUMAN_VERIFIED
                else:
                    cert = EvidenceCertainty.DETERMINISTIC

                if is_direct:
                    ev_type = EvidenceType.TEST_DIRECT_VERIFIED if is_verified else EvidenceType.TEST_DIRECT_PROPOSED
                    v_status = EvidenceVerificationStatus.VERIFIED if is_verified else EvidenceVerificationStatus.PROPOSED
                else:
                    ev_type = EvidenceType.TEST_TRANSITIVE
                    v_status = EvidenceVerificationStatus.NOT_APPLICABLE

                t_ev = TestEvidence(
                    test_entity_id=ft.test_entity.id,
                    test_name=ft.test_entity.test_name,
                    framework=ft.test_entity.framework.value if hasattr(ft.test_entity.framework, "value") else str(ft.test_entity.framework),
                    file_path=ft.test_entity.file_path,
                    start_line=ft.test_entity.start_line,
                    end_line=ft.test_entity.end_line,
                    mapping_status=ft.mapping.status.value if hasattr(ft.mapping.status, "value") else str(ft.mapping.status),
                    mapping_method=ft.mapping.mapping_method.value if hasattr(ft.mapping.mapping_method, "value") else str(ft.mapping.mapping_method),
                    is_direct=is_direct,
                    evidence_notes=ft.mapping.evidence,
                )
                test_evidences.append(t_ev)

                exp = (
                    f"Verified test case '{t_ev.test_name}' ({t_ev.framework}) directly exercises this component."
                    if (is_direct and is_verified)
                    else (
                        f"Proposed test case '{t_ev.test_name}' ({t_ev.framework}) directly calls this component (pending verification)."
                        if is_direct
                        else f"Test case '{t_ev.test_name}' is transitively associated via upstream callers."
                    )
                )

                raw_items.append(
                    EvidenceItem(
                        id=f"ev:test:{t_ev.test_entity_id}:{target_id}",
                        evidence_type=ev_type,
                        source_entity_id=t_ev.test_entity_id,
                        target_entity_id=target_id,
                        file_path=t_ev.file_path,
                        start_line=t_ev.start_line,
                        end_line=t_ev.end_line,
                        verification_status=v_status,
                        certainty=cert,
                        confidence=1.0 if is_verified else 0.85,
                        explanation=exp,
                        rank=1,
                        metadata={
                            "test_name": t_ev.test_name,
                            "framework": t_ev.framework,
                            "is_direct": is_direct,
                        },
                    )
                )
        except Exception:
            pass

        # 8. Retrieve Persistent Source Excerpts
        source_excerpts: List[SourceExcerptEvidence] = []
        total_source_lines = 0

        if request.include_source_excerpts and target_evidence.file_path:
            try:
                slice_res = self.source_store.get_source_slice(
                    snapshot_id=snapshot_id,
                    relative_path=target_evidence.file_path,
                    start_line=target_evidence.start_line,
                    end_line=target_evidence.end_line,
                    context_lines=3,
                    max_lines=request.max_source_lines_per_excerpt,
                )
                src_ev = SourceExcerptEvidence(
                    entity_id=target_evidence.entity_id,
                    file_path=slice_res.file_path,
                    start_line=slice_res.start_line,
                    end_line=slice_res.end_line,
                    target_start_line=slice_res.target_start_line,
                    target_end_line=slice_res.target_end_line,
                    total_file_lines=slice_res.total_file_lines,
                    content=slice_res.content,
                    source_hash=slice_res.source_hash,
                    is_truncated=slice_res.is_truncated,
                    encoding=slice_res.encoding,
                )
                source_excerpts.append(src_ev)
                total_source_lines += len(slice_res.lines)

                raw_items.append(
                    EvidenceItem(
                        id=f"ev:src:{target_evidence.entity_id}",
                        evidence_type=EvidenceType.SOURCE_EXCERPT,
                        source_entity_id=target_evidence.entity_id,
                        file_path=src_ev.file_path,
                        start_line=src_ev.start_line,
                        end_line=src_ev.end_line,
                        verification_status=EvidenceVerificationStatus.NOT_APPLICABLE,
                        certainty=EvidenceCertainty.DETERMINISTIC,
                        confidence=1.0,
                        content_hash=src_ev.source_hash,
                        explanation=f"Verified source code excerpt from {src_ev.file_path} (lines {src_ev.start_line}-{src_ev.end_line}, SHA-256: {src_ev.source_hash[:8]}).",
                        rank=1,
                        metadata={
                            "target_entity_id": target_evidence.entity_id,
                            "is_truncated": src_ev.is_truncated,
                        },
                    )
                )
            except Exception:
                pass

        # 9. Rank Evidence Items Deterministically
        ranked_items, is_truncated, truncation_reasons = self.ranker.rank_items(
            items=raw_items,
            max_items=request.max_evidence_items,
        )

        # 10. Dependency-Aware Sub-Collection Synchronization
        # Keep sub-collections strictly aligned with retained ranked items to preserve provenance integrity
        retained_req_ids = {
            itm.source_entity_id
            for itm in ranked_items
            if itm.evidence_type in (
                EvidenceType.REQUIREMENT_VERIFIED,
                EvidenceType.REQUIREMENT_PROPOSED,
                EvidenceType.REQUIREMENT_TRANSITIVE,
            )
        }
        retained_requirements = [
            r for r in req_evidences if r.requirement_id in retained_req_ids
        ]

        retained_test_ids = {
            itm.source_entity_id
            for itm in ranked_items
            if itm.evidence_type in (
                EvidenceType.TEST_DIRECT_VERIFIED,
                EvidenceType.TEST_DIRECT_PROPOSED,
                EvidenceType.TEST_TRANSITIVE,
            )
        }
        retained_tests = [
            t for t in test_evidences if t.test_entity_id in retained_test_ids
        ]

        retained_rel_ids = {
            itm.id.replace("ev:dep:", "")
            for itm in ranked_items
            if itm.evidence_type == EvidenceType.DIRECT_DEPENDENCY
        }
        retained_relationships = [
            r for r in rel_evidences if r.id in retained_rel_ids
        ]

        retained_src_entity_ids = {
            itm.source_entity_id
            for itm in ranked_items
            if itm.evidence_type == EvidenceType.SOURCE_EXCERPT
        }
        retained_source_excerpts = [
            s for s in source_excerpts if s.entity_id in retained_src_entity_ids
        ]

        # Retain target entity, endpoints of all retained relationships, and all endpoints & intermediates referenced in ranked items
        retained_code_entity_ids: Set[str] = {target_evidence.entity_id}
        for itm in ranked_items:
            if itm.evidence_type in (
                EvidenceType.TARGET_ENTITY,
                EvidenceType.DIRECT_DEPENDENCY,
                EvidenceType.CALLER,
                EvidenceType.IMPACT_DIRECT,
                EvidenceType.IMPACT_TRANSITIVE,
                EvidenceType.RELATED_CLASS,
            ):
                if itm.source_entity_id and itm.source_entity_id in code_entities_map:
                    retained_code_entity_ids.add(itm.source_entity_id)
                if itm.target_entity_id and itm.target_entity_id in code_entities_map:
                    retained_code_entity_ids.add(itm.target_entity_id)
            for mid in itm.metadata.get("intermediate_entities", ()):
                if mid in code_entities_map:
                    retained_code_entity_ids.add(mid)

        for rel in retained_relationships:
            if rel.source_id in code_entities_map:
                retained_code_entity_ids.add(rel.source_id)
            if rel.target_id in code_entities_map:
                retained_code_entity_ids.add(rel.target_id)

        retained_code_entities = [
            code_entities_map[eid]
            for eid in code_entities_map
            if eid in retained_code_entity_ids
        ]

        # 11. Validate Bundle Invariants Post-Truncation
        warnings, missing_evidence = self.validator.validate_bundle(
            snapshot_id=snapshot_id,
            target_entity=target_evidence,
            requirements=retained_requirements,
            code_entities=retained_code_entities,
            relationships=retained_relationships,
            tests=retained_tests,
            source_excerpts=retained_source_excerpts,
            items=ranked_items,
        )

        # 12. Compile Quantified Statistics
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        det_cnt = sum(1 for itm in ranked_items if itm.certainty == EvidenceCertainty.DETERMINISTIC)
        hum_cnt = sum(1 for itm in ranked_items if itm.certainty == EvidenceCertainty.HUMAN_VERIFIED)
        heu_cnt = sum(1 for itm in ranked_items if itm.certainty == EvidenceCertainty.HEURISTIC)
        req_cnt = sum(1 for itm in ranked_items if "requirement" in itm.evidence_type.value)
        tst_cnt = sum(1 for itm in ranked_items if "test" in itm.evidence_type.value)
        dep_cnt = sum(1 for itm in ranked_items if itm.evidence_type == EvidenceType.DIRECT_DEPENDENCY)
        imp_cnt = sum(1 for itm in ranked_items if "impact" in itm.evidence_type.value)
        total_src_lines = sum(s.end_line - s.start_line + 1 for s in retained_source_excerpts)

        stats = EvidenceStatistics(
            total_items=len(ranked_items),
            deterministic_count=det_cnt,
            human_verified_count=hum_cnt,
            heuristic_count=heu_cnt,
            requirements_count=req_cnt,
            tests_count=tst_cnt,
            dependencies_count=dep_cnt,
            impacted_count=imp_cnt,
            source_excerpts_count=len(retained_source_excerpts),
            total_source_lines=total_src_lines,
            retrieval_duration_ms=duration_ms,
        )

        # 13. Assemble Final Immutable EvidenceBundle
        return EvidenceBundle(
            request_id=request_id,
            repository_id=repository_id,
            snapshot_id=snapshot_id,
            target_entity_id=target_id,
            target_entity=target_evidence,
            requirements=tuple(retained_requirements),
            code_entities=tuple(retained_code_entities),
            dependency_relationships=tuple(retained_relationships),
            impact_summary=impact_summary,
            tests=tuple(retained_tests),
            source_excerpts=tuple(retained_source_excerpts),
            items=tuple(ranked_items),
            statistics=stats,
            warnings=tuple(warnings),
            missing_evidence=tuple(missing_evidence),
            include_heuristic=request.include_heuristic,
            is_truncated=is_truncated,
            truncation_reasons=tuple(truncation_reasons),
        )
