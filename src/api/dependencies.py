"""
FastAPI dependency injection providers for GraphTrace AI.

Manages application service lifecycles, Neo4j connection pooling, and request-scoped
service injection without coupling endpoints to infrastructure details.
"""

from typing import Optional
from fastapi import Depends

from src.integrations.neo4j.config import get_neo4j_config, Neo4jConfig
from src.integrations.neo4j.driver import Neo4jDriverFactory
from src.integrations.neo4j.repository import Neo4jRepository
from src.graph.graph_reader import GraphReader
from src.traversal.traversal_service import TraversalService
from src.impact.impact_analyzer import ImpactAnalyzer
from src.requirements.traceability_service import TraceabilityService
from src.services.pipeline_service import PipelineService
from src.services.source_store import SourceStore

# Global driver factory and source store instances managed across application lifespan
_driver_factory: Optional[Neo4jDriverFactory] = None
_source_store: Optional[SourceStore] = None


def get_driver_factory() -> Neo4jDriverFactory:
    """
    Retrieve or initialize the global Neo4jDriverFactory singleton.

    Purpose:
        Provide a managed connection factory across the application lifetime.
    Arguments:
        None.
    Return Value:
        Active Neo4jDriverFactory instance.
    Exceptions Raised:
        GraphConnectionError: If connection cannot be established.
    Preconditions:
        None.
    Postconditions:
        Returns initialized driver factory with configured connection pool.
    """
    global _driver_factory
    if _driver_factory is None:
        config = get_neo4j_config()
        _driver_factory = Neo4jDriverFactory(config)
    return _driver_factory


def reset_driver_factory() -> None:
    """
    Close and reset the global driver factory during application shutdown.
    """
    global _driver_factory, _source_store
    if _driver_factory is not None:
        _driver_factory.close()
        _driver_factory = None
    _source_store = None


def get_source_store() -> SourceStore:
    """
    Dependency provider for persistent SourceStore singleton.
    """
    global _source_store
    if _source_store is None:
        _source_store = SourceStore()
    return _source_store


def get_neo4j_repository(
    factory: Neo4jDriverFactory = Depends(get_driver_factory),
) -> Neo4jRepository:
    """
    Dependency provider for Neo4jRepository.
    """
    return Neo4jRepository(factory)


def get_graph_reader(
    repository: Neo4jRepository = Depends(get_neo4j_repository),
) -> GraphReader:
    """
    Dependency provider for GraphReader.
    """
    return GraphReader(repository)


def get_traversal_service(
    repository: Neo4jRepository = Depends(get_neo4j_repository),
) -> TraversalService:
    """
    Dependency provider for TraversalService.
    """
    return TraversalService(repository)


def get_pipeline_service(
    repository: Neo4jRepository = Depends(get_neo4j_repository),
    source_store: SourceStore = Depends(get_source_store),
) -> PipelineService:
    """
    Dependency provider for PipelineService.
    """
    return PipelineService(repository=repository, source_store=source_store)


def get_impact_analyzer(
    repository: Neo4jRepository = Depends(get_neo4j_repository),
) -> ImpactAnalyzer:
    """
    Dependency provider for Deterministic Change Impact Analysis Engine.
    """
    return ImpactAnalyzer(repository)


def get_traceability_service(
    repository: Neo4jRepository = Depends(get_neo4j_repository),
    impact_analyzer: ImpactAnalyzer = Depends(get_impact_analyzer),
) -> TraceabilityService:
    """
    Dependency provider for Requirement Traceability Engine.
    """
    return TraceabilityService(repository=repository, impact_analyzer=impact_analyzer)


def get_test_intelligence_service(
    repository: Neo4jRepository = Depends(get_neo4j_repository),
    source_store: SourceStore = Depends(get_source_store),
    graph_reader: GraphReader = Depends(get_graph_reader),
):
    """
    Dependency provider for Test Intelligence and Traceability Engine (M2.6).
    """
    from src.testing.test_intelligence_service import TestIntelligenceService
    return TestIntelligenceService(
        repository=repository,
        source_store=source_store,
        graph_reader=graph_reader,
    )


def get_evidence_retriever(
    repository: Neo4jRepository = Depends(get_neo4j_repository),
    graph_reader: GraphReader = Depends(get_graph_reader),
    source_store: SourceStore = Depends(get_source_store),
    impact_analyzer: ImpactAnalyzer = Depends(get_impact_analyzer),
    traceability_service: TraceabilityService = Depends(get_traceability_service),
    test_intelligence_service=Depends(get_test_intelligence_service),
):
    """
    Dependency provider for Deterministic Evidence Retrieval Engine (Milestone 3.1).
    """
    from src.evidence.evidence_retriever import EvidenceRetriever
    return EvidenceRetriever(
        repository=repository,
        graph_reader=graph_reader,
        source_store=source_store,
        impact_analyzer=impact_analyzer,
        traceability_service=traceability_service,
        test_intelligence_service=test_intelligence_service,
    )


def get_llm_service(
    evidence_retriever=Depends(get_evidence_retriever),
):
    """
    Dependency provider for BYOK Multi-Provider LLM Integration (Milestone 3.3).
    """
    from src.llm.credential_manager import get_credential_manager
    from src.llm.llm_service import LLMService

    return LLMService(
        credential_manager=get_credential_manager(),
        evidence_retriever=evidence_retriever,
    )



