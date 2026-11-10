"""
Knowledge Graph schema definitions, constraints, indexes, and allowlist validation.

Enforces strict security validation for dynamic Cypher identifiers and manages
uniqueness constraints and performance indexes in Neo4j Community Edition.
"""

from typing import Set, List
import logging
from src.graph.models import NodeLabel
from src.resolution.models import RelationshipType
from src.integrations.neo4j.repository import Neo4jRepository
from src.integrations.neo4j.driver import GraphError

logger = logging.getLogger(__name__)

# Strict allowlists preventing Cypher injection through dynamic label/type formatting
ALLOWLIST_NODE_LABELS: Set[str] = {label.value for label in NodeLabel}
ALLOWLIST_RELATIONSHIP_TYPES: Set[str] = {rel.value for rel in RelationshipType}


def validate_node_label(label: str) -> str:
    """
    Validate that a node label exists in the strict schema allowlist.

    Raises:
        ValueError: If the label is not in the allowlist.
    """
    if label not in ALLOWLIST_NODE_LABELS:
        raise ValueError(f"Disallowed node label '{label}'. Allowed labels: {sorted(ALLOWLIST_NODE_LABELS)}")
    return label


def validate_relationship_type(rel_type: str) -> str:
    """
    Validate that a relationship type exists in the strict schema allowlist.

    Raises:
        ValueError: If the relationship type is not in the allowlist.
    """
    if rel_type not in ALLOWLIST_RELATIONSHIP_TYPES:
        raise ValueError(
            f"Disallowed relationship type '{rel_type}'. Allowed types: {sorted(ALLOWLIST_RELATIONSHIP_TYPES)}"
        )
    return rel_type


class SchemaInitializer:
    """
    Manages idempotent creation of uniqueness constraints and indexes in Neo4j.
    """

    def __init__(self, repository: Neo4jRepository):
        self.repository = repository

    def initialize_schema(self) -> List[str]:
        """
        Idempotently create all required uniqueness constraints and performance indexes.

        Returns:
            List of successfully executed constraint/index statements.
        """
        statements = [
            # Node Uniqueness Constraints (Neo4j 5+ syntax)
            "CREATE CONSTRAINT constraint_repository_id IF NOT EXISTS FOR (r:Repository) REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_snapshot_id IF NOT EXISTS FOR (s:Snapshot) REQUIRE s.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_sourcefile_id IF NOT EXISTS FOR (f:SourceFile) REQUIRE f.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_module_id IF NOT EXISTS FOR (m:Module) REQUIRE m.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_class_id IF NOT EXISTS FOR (c:Class) REQUIRE c.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_function_id IF NOT EXISTS FOR (fn:Function) REQUIRE fn.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_method_id IF NOT EXISTS FOR (m:Method) REQUIRE m.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_requirement_id IF NOT EXISTS FOR (req:Requirement) REQUIRE req.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_testcase_id IF NOT EXISTS FOR (t:TestCase) REQUIRE t.id IS UNIQUE",

            # Relationship Property Uniqueness Constraints (Supported in Neo4j Community 5+ / 2025+ / 2026+)
            "CREATE CONSTRAINT constraint_rel_calls_id IF NOT EXISTS FOR ()-[r:CALLS]-() REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_rel_imports_id IF NOT EXISTS FOR ()-[r:IMPORTS]-() REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_rel_extends_id IF NOT EXISTS FOR ()-[r:EXTENDS]-() REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_rel_defines_id IF NOT EXISTS FOR ()-[r:DEFINES]-() REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_rel_contains_id IF NOT EXISTS FOR ()-[r:CONTAINS]-() REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_rel_contains_method_id IF NOT EXISTS FOR ()-[r:CONTAINS_METHOD]-() REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_rel_implements_id IF NOT EXISTS FOR ()-[r:IMPLEMENTS]-() REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT constraint_rel_tests_id IF NOT EXISTS FOR ()-[r:TESTS]-() REQUIRE r.id IS UNIQUE",

            # Performance and Lookup Indexes
            "CREATE INDEX index_snapshot_repo IF NOT EXISTS FOR (s:Snapshot) ON (s.repository_id)",
            "CREATE INDEX index_sourcefile_path IF NOT EXISTS FOR (f:SourceFile) ON (f.path)",
            "CREATE INDEX index_class_symbol_key IF NOT EXISTS FOR (c:Class) ON (c.symbol_key)",
            "CREATE INDEX index_function_symbol_key IF NOT EXISTS FOR (fn:Function) ON (fn.symbol_key)",
            "CREATE INDEX index_method_symbol_key IF NOT EXISTS FOR (m:Method) ON (m.symbol_key)",
            "CREATE INDEX index_requirement_repo IF NOT EXISTS FOR (req:Requirement) ON (req.repository_id)",
            "CREATE INDEX index_requirement_set IF NOT EXISTS FOR (req:Requirement) ON (req.requirement_set_id)",
        ]

        executed = []
        for stmt in statements:
            try:
                self.repository.execute_write(stmt)
                executed.append(stmt)
                logger.debug("Successfully executed schema statement: %s", stmt)
            except Exception as e:
                logger.error("Failed executing schema statement '%s': %s", stmt, e)
                raise GraphError(f"Schema initialization error: {e}") from e

        logger.info("Successfully initialized %d Neo4j schema constraints and indexes.", len(executed))
        return executed
