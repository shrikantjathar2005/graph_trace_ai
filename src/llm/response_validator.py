"""
Response Validator for BYOK Multi-Provider LLM Integration (Milestone 3.3).

Verifies citation referential integrity of LLM outputs against the authoritative EvidenceBundle.
Detects hallucinated citation keys, flags unsubstantiated assertions, and normalizes
the structured GroundedResponse.

Epistemic Disclaimer:
This validator enforces strict referential integrity (ensuring every cited evidence ID
actually exists within the provided EvidenceBundle). It does NOT verify semantic entailment
or truthfulness of natural language statements.
"""

from typing import Any, Dict, List, Optional, Set

from src.evidence.models import EvidenceBundle
from src.llm.models import (
    GroundedClaim,
    GroundedResponse,
    GroundingStatus,
    ProviderType,
    TokenUsage,
)


class ResponseValidator:
    """
    Independent validator verifying factual grounding and citation referential integrity.
    """

    @staticmethod
    def validate_and_build_response(
        raw_output: Dict[str, Any],
        bundle: EvidenceBundle,
        provider_type: ProviderType,
        model_name: str,
        user_question: Optional[str] = None,
        token_usage: Optional[TokenUsage] = None,
        latency_ms: Optional[float] = None,
        source_excerpts_transmitted: bool = True,
    ) -> GroundedResponse:
        """
        Validate cited evidence IDs against the bundle and assemble an immutable GroundedResponse.

        Args:
            raw_output: Parsed dictionary from LLM provider.
            bundle: The authoritative EvidenceBundle retrieved for this request.
            provider_type: The ProviderType used.
            model_name: The specific model ID used.
            user_question: Optional user query that was answered.
            token_usage: Optional token accounting metadata.
            latency_ms: Optional round-trip request latency.
            source_excerpts_transmitted: Whether raw code excerpts were included in prompt.

        Returns:
            GroundedResponse with verified claims and citation statistics.
        """
        valid_evidence_ids: Set[str] = {
            getattr(item, "id", None) or getattr(item, "evidence_id", "")
            for item in bundle.items
        }

        summary = raw_output.get("summary")
        if not summary or not isinstance(summary, str) or not summary.strip():
            summary = "Component explanation generated based on retrieved knowledge graph evidence."
        summary = summary.strip()

        raw_claims = raw_output.get("claims")
        if not isinstance(raw_claims, list):
            # Model omitted claims array or returned unstructured text; do NOT manufacture citations!
            # The claim is recorded with empty citations and flagged as UNSUPPORTED.
            raw_claims = [
                {
                    "claim_text": summary,
                    "cited_evidence_ids": [],
                }
            ]

        validated_claims: List[GroundedClaim] = []
        grounded_count = 0
        flagged_count = 0
        total_citations = 0

        for raw_c in raw_claims:
            if not isinstance(raw_c, dict):
                continue

            claim_text = str(raw_c.get("claim_text", "")).strip()
            if not claim_text:
                continue

            raw_citations = raw_c.get("cited_evidence_ids", [])
            if not isinstance(raw_citations, list):
                raw_citations = [str(raw_citations)]

            cleaned_citations = [str(cid).strip() for cid in raw_citations if str(cid).strip()]
            total_citations += len(cleaned_citations)

            validation_notes: List[str] = []

            if not cleaned_citations:
                status = GroundingStatus.UNSUPPORTED
                validation_notes.append("No evidence cited by model for this assertion.")
                flagged_count += 1
            else:
                valid_cited = [cid for cid in cleaned_citations if cid in valid_evidence_ids]
                invalid_cited = [cid for cid in cleaned_citations if cid not in valid_evidence_ids]

                if not invalid_cited:
                    status = GroundingStatus.GROUNDED
                    grounded_count += 1
                elif valid_cited:
                    status = GroundingStatus.PARTIALLY_GROUNDED
                    validation_notes.append(
                        f"Unrecognized evidence IDs cited: {', '.join(invalid_cited)}."
                    )
                    flagged_count += 1
                else:
                    status = GroundingStatus.FLAGGED
                    validation_notes.append(
                        f"All cited evidence IDs are non-existent: {', '.join(invalid_cited)}."
                    )
                    flagged_count += 1

            validated_claims.append(
                GroundedClaim(
                    claim_text=claim_text,
                    cited_evidence_ids=cleaned_citations,
                    grounding_status=status,
                    validation_notes=validation_notes,
                )
            )

        unsupported_notes = raw_output.get("unsupported_notes")
        if unsupported_notes is not None:
            unsupported_notes = str(unsupported_notes).strip() or None

        return GroundedResponse(
            target_entity_id=bundle.target_entity_id,
            snapshot_id=bundle.snapshot_id,
            repository_id=bundle.repository_id,
            retrieval_request_id=bundle.request_id,
            question=user_question,
            summary=summary,
            claims=validated_claims,
            unsupported_notes=unsupported_notes,
            model_used=f"{provider_type.value}:{model_name}",
            provider_used=provider_type,
            total_citations=total_citations,
            grounded_claims_count=grounded_count,
            flagged_claims_count=flagged_count,
            token_usage=token_usage,
            latency_ms=latency_ms,
            source_excerpts_transmitted=source_excerpts_transmitted,
        )
