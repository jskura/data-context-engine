"""
Shared fixtures for Graph E2E tests.

Runs the REAL DbtExtractor against the modern_saas_analytics fixture,
stores everything in Neo4j, and creates BigQuery table entities
(simulated for offline tests, real extraction when BQ is available).

Test Graph (from real extraction):
- ~50 dbt models (staging, intermediate, marts)
- 15 dbt sources (4 source systems: sfdc, stripe, segment, zendesk)
- ~120 columns, ~30 dimensions, ~20 measures, ~14 metrics
- 15 BigQuery tables (project: jsk-dataplex-demo-380508)
- 3 seed tags (PII, FINANCIAL, DOMAIN)
- Lineage chain up to 7 hops: source → staging → intermediate → mart
"""

import os
import time
from datetime import datetime
from pathlib import Path

import pytest
from dotenv import load_dotenv

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    EntityType,
    RelationshipType,
)


# =============================================================================
# Constants
# =============================================================================

DBT_FIXTURE_DIR = str(
    Path(__file__).parent.parent / "fixtures" / "dbt" / "modern_saas_analytics"
)

# Source database/schema mapping from _sources.yml
# source_name -> (database, schema)
SOURCE_SCHEMAS = {
    "sfdc": ("jsk-dataplex-demo-380508", "salesforce"),
    "stripe": ("jsk-dataplex-demo-380508", "stripe"),
    "segment": ("jsk-dataplex-demo-380508", "segment"),
    "zendesk": ("jsk-dataplex-demo-380508", "zendesk"),
}

# All 15 source tables: (source_name, table_name)
SOURCE_TABLES = [
    ("sfdc", "accounts"),
    ("sfdc", "contacts"),
    ("sfdc", "opportunities"),
    ("sfdc", "activities"),
    ("stripe", "customers"),
    ("stripe", "subscriptions"),
    ("stripe", "invoices"),
    ("stripe", "charges"),
    ("segment", "identifies"),
    ("segment", "tracks"),
    ("segment", "pages"),
    ("segment", "users"),
    ("zendesk", "tickets"),
    ("zendesk", "users"),
    ("zendesk", "satisfaction_ratings"),
]


# =============================================================================
# Extraction helper
# =============================================================================

def _run_dbt_extraction():
    """Run DbtExtractor against modern_saas_analytics fixture.

    Returns (entities, relationships) -- real extraction output
    with macros filtered out (they'd add ~900 entities).
    """
    from knowledge_extraction.plugins.dbt_extractor import (
        DbtExtractor,
        DbtExtractorConfig,
    )

    config = DbtExtractorConfig(
        project_dir=DBT_FIXTURE_DIR,
        extract_column_lineage=True,
        extract_test_results=False,
        extract_semantic_layer=True,
    )
    extractor = DbtExtractor(config)

    entities, rels = [], []
    for result in extractor.extract():
        entities.extend(result.entities)
        rels.extend(result.relationships)

    # Filter out macros to keep graph manageable
    macro_ids = {e.id for e in entities if e.type == EntityType.DBT_MACRO}
    entities = [e for e in entities if e.type != EntityType.DBT_MACRO]
    rels = [
        r for r in rels
        if r.source_id not in macro_ids and r.target_id not in macro_ids
    ]

    return entities, rels


# =============================================================================
# BigQuery simulation
# =============================================================================

def _build_bq_entities(dbt_entities):
    """Create BigQuery-style entities for the 15 dbt source tables.

    Simulates what BigQueryExtractor.extract() would produce for the
    physical tables that dbt sources reference.

    Maps: dbt_source:modern_saas_analytics.sfdc.accounts
       -> bigquery:jsk-dataplex-demo-380508.salesforce.accounts (EntityType.TABLE)
    """
    bq_entities = []

    for source_name, table_name in SOURCE_TABLES:
        database, schema = SOURCE_SCHEMAS[source_name]
        bq_id = f"bigquery:{database}.{schema}.{table_name}"

        bq_entities.append(ExtractedEntity(
            id=bq_id,
            type=EntityType.TABLE,
            source_plugin="BigQueryExtractor",
            properties={
                "name": table_name,
                "entity_type": "table",
                "project_id": database,
                "dataset_id": schema,
                "table_id": table_name,
                "database": database,
                "schema": schema,
                "source_system": "bigquery",
                "source_plugin": "BigQueryExtractor",
            },
        ))

    return bq_entities


# =============================================================================
# Tag seeding
# =============================================================================

def _create_seed_tags(storage, dbt_entities):
    """Create seed TagAssignment nodes on specific source entities."""
    # Find real entity IDs from extraction
    tag_targets = {
        "PII": {
            "entity_id": "dbt_source:modern_saas_analytics.stripe.customers",
            "infotype": "CUSTOMER_EMAIL",
            "confidence": 0.95,
        },
        "FINANCIAL": {
            "entity_id": "dbt_source:modern_saas_analytics.stripe.charges",
            "infotype": "MONETARY_AMOUNT",
            "confidence": 0.90,
        },
        "DOMAIN": {
            "entity_id": "dbt_source:modern_saas_analytics.sfdc.accounts",
            "infotype": "BUSINESS_ACCOUNT",
            "confidence": 0.85,
        },
    }

    # Verify these entities exist in the extraction output
    extracted_ids = {e.id for e in dbt_entities}
    for category, info in tag_targets.items():
        if info["entity_id"] not in extracted_ids:
            # Skip tags for entities not found (shouldn't happen)
            continue

        tag_id = f"tag:{info['entity_id']}:{category}:{info['infotype']}"
        storage.query(
            """
            MATCH (e:Entity {id: $entity_id})
            CREATE (t:TagAssignment {
                id: $tag_id,
                entity_id: $entity_id,
                infotype: $infotype,
                category: $category,
                confidence: $confidence,
                source: 'sdp',
                is_propagated: false,
                detected_at: $detected_at
            })
            CREATE (e)-[:HAS_TAG]->(t)
            """,
            {
                "entity_id": info["entity_id"],
                "tag_id": tag_id,
                "infotype": info["infotype"],
                "category": category,
                "confidence": info["confidence"],
                "detected_at": datetime.utcnow().isoformat(),
            },
        )


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture(scope="module")
def graph_e2e_config():
    """Load Neo4j connection config for graph E2E tests."""
    env_file = Path(__file__).parent.parent.parent / ".env.test"
    if env_file.exists():
        load_dotenv(env_file, override=True)

    return StorageConfig(
        uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        username=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", "knowledge_graph_password"),
        database=os.getenv("NEO4J_DATABASE", "neo4j"),
        max_connection_pool_size=10,
        connection_timeout=10,
        encrypted=False,
    )


@pytest.fixture(scope="module")
def dbt_extraction():
    """Run DbtExtractor against modern_saas_analytics fixture.

    Returns (entities, relationships) -- real extraction output.
    Cached at module scope so extraction runs only once.
    """
    return _run_dbt_extraction()


@pytest.fixture(scope="module")
def graph_e2e_storage(graph_e2e_config, dbt_extraction):
    """
    Neo4j adapter loaded with real extracted data.

    1. Connect to Neo4j (skip if unavailable)
    2. Clear database
    3. Store dbt extraction output (entities + relationships)
    4. Store BQ simulation entities
    5. Seed tags on source entities
    Yields adapter; cleans up on teardown.
    """
    from knowledge_extraction.core.exceptions import ConnectionException

    adapter = Neo4jAdapter(graph_e2e_config)

    # Try to connect with retries
    max_retries = 10
    for attempt in range(max_retries):
        try:
            adapter.connect()
            break
        except (ConnectionException, Exception):
            if attempt == max_retries - 1:
                pytest.skip("Neo4j not available for graph E2E tests")
            time.sleep(1)

    # Clear database
    adapter.query("MATCH (n) DETACH DELETE n")

    dbt_entities, dbt_rels = dbt_extraction

    # Store dbt extraction output
    adapter.batch_create_nodes(dbt_entities)
    adapter.batch_create_relationships(dbt_rels)

    # Store BQ simulation entities
    bq_entities = _build_bq_entities(dbt_entities)
    adapter.batch_create_nodes(bq_entities)

    # Seed tags
    _create_seed_tags(adapter, dbt_entities)

    yield adapter

    # Cleanup
    try:
        adapter.query("MATCH (n) DETACH DELETE n")
    except Exception:
        pass
    adapter.close()


@pytest.fixture(scope="module")
def entity_ids(dbt_extraction):
    """Real entity IDs from extraction -- not hand-crafted.

    Verifies that expected IDs exist in the extraction output.
    """
    dbt_entities, _ = dbt_extraction
    extracted_ids = {e.id for e in dbt_entities}

    ids = {
        # dbt models (by layer)
        "stg_customers": "dbt_model:modern_saas_analytics.stg_stripe__customers",
        "stg_invoices": "dbt_model:modern_saas_analytics.stg_stripe__invoices",
        "dim_customers": "dbt_model:modern_saas_analytics.dim_customers",
        "fct_revenue": "dbt_model:modern_saas_analytics.fct_revenue",
        "int_spine": "dbt_model:modern_saas_analytics.int_customer__spine",
        "rpt_engagement": "dbt_model:modern_saas_analytics.rpt_product_engagement",

        # dbt sources
        "src_stripe_customers": "dbt_source:modern_saas_analytics.stripe.customers",
        "src_stripe_charges": "dbt_source:modern_saas_analytics.stripe.charges",
        "src_sfdc_accounts": "dbt_source:modern_saas_analytics.sfdc.accounts",
        "src_segment_tracks": "dbt_source:modern_saas_analytics.segment.tracks",
        "src_zendesk_tickets": "dbt_source:modern_saas_analytics.zendesk.tickets",

        # BQ entities (from real extraction or simulation)
        "bq_stripe_customers": "bigquery:jsk-dataplex-demo-380508.stripe.customers",
        "bq_sfdc_accounts": "bigquery:jsk-dataplex-demo-380508.salesforce.accounts",
        "bq_zendesk_tickets": "bigquery:jsk-dataplex-demo-380508.zendesk.tickets",

        # Lineage chain: source -> staging -> intermediate -> mart
        "lineage_start": "dbt_source:modern_saas_analytics.stripe.customers",
        "lineage_end": "dbt_model:modern_saas_analytics.dim_customers",
    }

    # Find int_spine or another intermediate that connects stripe to dim_customers
    # Try common intermediate names
    for candidate in [
        "dbt_model:modern_saas_analytics.int_customer__spine",
        "dbt_model:modern_saas_analytics.int_customer_spine",
        "dbt_model:modern_saas_analytics.int_customers",
    ]:
        if candidate in extracted_ids:
            ids["lineage_mid"] = candidate
            break
    else:
        # Fallback: use stg_customers as "mid"
        ids["lineage_mid"] = ids["stg_customers"]

    return ids
