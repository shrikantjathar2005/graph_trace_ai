"""
Deterministic Evidence Ranking Engine for GraphTrace AI (Milestone 3.1).

Orders heterogeneous evidence items by provenance, directness, verification state,
and graph distance without embeddings, LLM evaluation, or non-deterministic scoring.
"""

from typing import List, Tuple
from src.evidence.models import (
    EvidenceCertainty,
    EvidenceItem,
    EvidenceType,
    EvidenceVerificationStatus,
)


class EvidenceRanker:
    """
    Deterministic ranker for retrieved software knowledge graph evidence.

    Ranking Hierarchy (strictly deterministic priority tiers):
        Tier 1: Target entity itself (focal point of retrieval).
        Tier 2: Direct verified requirement implementation mappings.
        Tier 3: Direct verified test-to-code mappings.
        Tier 4: Direct deterministic AST dependencies (outgoing CALLS, IMPORTS, EXTENDS).
        Tier 5: Direct deterministic callers (incoming CALLS).
        Tier 6: Direct change impact blast radius (depth 1 impacted entities).
        Tier 7: Direct proposed requirement and test mappings (pending human verification).
        Tier 8: Transitive change impact blast radius (depth >= 2, sorted by depth ascending).
        Tier 9: Transitive associated tests (upstream callers) and requirements.
        Tier 10: Source code excerpts (contextual code backing).
        Tier 11: Heuristic or unresolved relationships (when explicitly included).

    Note:
        Ranking reflects architectural directness, verification provenance, and graph proximity.
        It does NOT represent semantic relevance, statistical probability, or likelihood of correctness.
        Stable tie-breakers (using entity coordinates and unique deterministic IDs) guarantee identical,
        repeatable ordering regardless of database iteration or execution environment.
    """

    def _get_tier(self, item: EvidenceItem) -> Tuple[int, int, str, str]:
        """
        Map an EvidenceItem to a deterministic (tier, sub_tier, primary_tie_breaker, item_id) tuple.
        """
        # Tier 1: Target Entity
        if item.evidence_type == EvidenceType.TARGET_ENTITY:
            return (1, 0, item.source_entity_id, item.id)

        # Tier 2: Direct verified requirement mappings
        if item.evidence_type == EvidenceType.REQUIREMENT_VERIFIED:
            return (2, 0, item.source_entity_id, item.id)

        # Tier 3: Direct verified test mappings
        if item.evidence_type == EvidenceType.TEST_DIRECT_VERIFIED:
            return (3, 0, item.source_entity_id, item.id)

        # Tier 4: Direct deterministic outgoing dependencies
        if item.evidence_type == EvidenceType.DIRECT_DEPENDENCY:
            target_key = item.target_entity_id or item.id
            return (4, 0, target_key, item.id)

        # Tier 5: Direct deterministic incoming callers
        if item.evidence_type == EvidenceType.CALLER:
            return (5, 0, item.source_entity_id, item.id)

        # Tier 6: Direct change impact (depth 1)
        if item.evidence_type == EvidenceType.IMPACT_DIRECT:
            depth = item.metadata.get("depth", 1)
            return (6, depth, item.source_entity_id, item.id)

        # Tier 7: Direct proposed requirement or test mappings
        if item.evidence_type in (EvidenceType.REQUIREMENT_PROPOSED, EvidenceType.TEST_DIRECT_PROPOSED):
            return (7, 0, item.source_entity_id, item.id)

        # Tier 8: Transitive change impact (depth >= 2)
        if item.evidence_type == EvidenceType.IMPACT_TRANSITIVE:
            depth = item.metadata.get("depth", 2)
            return (8, depth, item.source_entity_id, item.id)

        # Tier 9: Transitive test associations and requirements
        if item.evidence_type in (EvidenceType.TEST_TRANSITIVE, EvidenceType.REQUIREMENT_TRANSITIVE):
            dist = item.metadata.get("distance", 1)
            return (9, dist, item.source_entity_id, item.id)

        # Tier 10: Source code excerpts
        if item.evidence_type == EvidenceType.SOURCE_EXCERPT:
            is_target = item.source_entity_id == item.metadata.get("target_entity_id", "")
            return (10, 0 if is_target else 1, item.source_entity_id, item.id)

        # Tier 11: Related classes, heuristic or unresolved evidence
        is_heuristic = item.certainty == EvidenceCertainty.HEURISTIC
        return (11, 1 if is_heuristic else 0, item.source_entity_id, item.id)

    def rank_items(
        self,
        items: List[EvidenceItem],
        max_items: int = 100,
    ) -> Tuple[List[EvidenceItem], bool, List[str]]:
        """
        Sort and rank evidence items deterministically, assigning 1-based ranks.

        Args:
            items: Unordered list of evidence items.
            max_items: Upper limit on returned evidence items.

        Returns:
            Tuple of (ranked_items, is_truncated, truncation_reasons).
        """
        # Sort items using deterministic key: (tier, sub_tier, primary_tie_breaker, item_id)
        sorted_items = sorted(items, key=self._get_tier)

        is_truncated = len(sorted_items) > max_items
        truncation_reasons: List[str] = []
        if is_truncated:
            truncated_count = len(sorted_items) - max_items
            truncation_reasons.append(
                f"Retrieved {len(sorted_items)} candidate evidence items; capped at max_evidence_items={max_items} ({truncated_count} lower-priority items excluded)."
            )
            sorted_items = sorted_items[:max_items]

        # Assign 1-based ranks and update explanations with rank tiering
        ranked: List[EvidenceItem] = []
        for idx, itm in enumerate(sorted_items, start=1):
            tier_info = self._get_tier(itm)
            ranked.append(
                EvidenceItem(
                    id=itm.id,
                    evidence_type=itm.evidence_type,
                    source_entity_id=itm.source_entity_id,
                    target_entity_id=itm.target_entity_id,
                    file_path=itm.file_path,
                    start_line=itm.start_line,
                    end_line=itm.end_line,
                    relationship_type=itm.relationship_type,
                    verification_status=itm.verification_status,
                    certainty=itm.certainty,
                    confidence=itm.confidence,
                    content_hash=itm.content_hash,
                    explanation=itm.explanation,
                    rank=idx,
                    metadata={**itm.metadata, "rank_tier": tier_info[0]},
                )
            )

        return ranked, is_truncated, truncation_reasons
