"""
Common enums and shared models for the Graph Exploration API.

This module defines enums used across request and response models to ensure
consistent filtering and querying behavior.
"""

from enum import Enum


class EntityTypeFilter(str, Enum):
    """
    Entity types for filtering API requests.

    These values match the EntityType enum in core.models but use lowercase
    values for API consistency. The repository layer handles conversion when
    querying Neo4j.

    Note: Not all entity types from core.models are included here - only those
    commonly used for API queries. Additional types can be added as needed.
    """

    # Physical Layer: Data assets
    TABLE = "table"
    COLUMN = "column"
    DATASET = "dataset"
    VIEW = "view"

    # Catalog/Metadata Layer
    CATALOG_ENTRY = "catalog_entry"
    ASPECT = "aspect"
    TAG = "tag"
    TAG_TEMPLATE = "tag_template"
    ENTRY_GROUP = "entry_group"

    # Transformation Layer: dbt
    DBT_MODEL = "dbt_model"
    DBT_SOURCE = "dbt_source"
    DBT_SEED = "dbt_seed"
    DBT_SNAPSHOT = "dbt_snapshot"
    DBT_TEST = "dbt_test"
    DBT_MACRO = "dbt_macro"
    DBT_EXPOSURE = "dbt_exposure"

    # Transformation Layer: Dataform
    DATAFORM_REPOSITORY = "dataform_repository"
    DATAFORM_WORKFLOW = "dataform_workflow"
    DATAFORM_TABLE = "dataform_table"
    DATAFORM_ASSERTION = "dataform_assertion"
    DATAFORM_OPERATION = "dataform_operation"
    DATAFORM_DECLARATION = "dataform_declaration"

    # System Lineage Layer
    PROCESS = "process"
    JOB = "job"
    QUERY = "query"
    PIPELINE = "pipeline"

    # Logical Layer: Business glossary
    GLOSSARY_CATEGORY = "glossary_category"
    GLOSSARY_TERM = "glossary_term"

    # Quality Layer
    ASSERTION = "assertion"
    QUALITY_METRIC = "quality_metric"
    POLICY = "policy"

    # Generic
    FILE = "file"
    SCHEMA = "schema"
    DATABASE = "database"
    GCS_BUCKET = "gcs_bucket"
    GCS_FILE = "gcs_file"


class RelationshipTypeFilter(str, Enum):
    """
    Relationship types for filtering API requests.

    These values match the RelationshipType enum in core.models exactly
    (uppercase values). Used to filter lineage traversals and relationship queries.
    """

    # Structural relationships
    CONTAINS = "CONTAINS"
    PART_OF = "PART_OF"
    HAS_COLUMN = "HAS_COLUMN"

    # Lineage relationships (table-level)
    DERIVES_FROM = "DERIVES_FROM"
    DEPENDS_ON = "DEPENDS_ON"
    SOURCES_FROM = "SOURCES_FROM"
    TRANSFORMS_TO = "TRANSFORMS_TO"

    # Lineage relationships (column-level)
    DERIVED_FROM = "DERIVED_FROM"

    # Data flow relationships
    READS_FROM = "READS_FROM"
    WRITES_TO = "WRITES_TO"

    # Referential relationships
    REFERENCES = "REFERENCES"
    FOREIGN_KEY = "FOREIGN_KEY"

    # Semantic relationships
    APPLIES_TO = "APPLIES_TO"
    RELATED_TO = "RELATED_TO"

    # Metadata relationships
    HAS_TAG = "HAS_TAG"
    HAS_ASPECT = "HAS_ASPECT"
    INSTANCE_OF = "INSTANCE_OF"
    SAME_AS = "SAME_AS"

    # Quality relationships
    HAS_TEST = "HAS_TEST"
    TESTS = "TESTS"
    HAS_ASSERTION = "HAS_ASSERTION"
    HAS_QUALITY_METRIC = "HAS_QUALITY_METRIC"
    HAS_POLICY = "HAS_POLICY"

    # Execution relationships
    EXECUTES = "EXECUTES"
    PRODUCED_BY = "PRODUCED_BY"


class SortOrder(str, Enum):
    """Sort order for entity listing."""
    ASC = "asc"
    DESC = "desc"


class LineageDirection(str, Enum):
    """
    Direction for lineage traversal.

    - UPSTREAM: Find entities that the target entity depends on (sources)
    - DOWNSTREAM: Find entities that depend on the target entity (consumers)
    - BOTH: Find both upstream and downstream entities (not commonly used, expensive)
    """
    UPSTREAM = "upstream"
    DOWNSTREAM = "downstream"
    BOTH = "both"
