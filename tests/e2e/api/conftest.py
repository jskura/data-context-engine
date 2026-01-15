"""
pytest Fixtures for API End-to-End Tests.

This module provides fixtures for testing the Knowledge Extraction and NL2SQL APIs
with real Neo4j database connections.

Fixtures:
- neo4j_test_storage: Real Neo4j storage adapter for tests
- test_data_loaded: Loads test entities and relationships into Neo4j
- api_client: FastAPI TestClient configured to use real Neo4j
- nl2sql_client: NL2SQL Service TestClient configured to use real Neo4j
"""

import os
import pytest
from typing import Dict, Any, List
from pathlib import Path
from fastapi.testclient import TestClient
from dotenv import load_dotenv
from neo4j import GraphDatabase

# Import from parent conftest
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.api.main import app as ke_app
from knowledge_extraction.api import dependencies as ke_dependencies
from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter


# =============================================================================
# Configuration
# =============================================================================

@pytest.fixture(scope="module")
def api_test_config() -> Dict[str, Any]:
    """Get API test configuration from environment."""
    # Load test environment
    env_file = Path(__file__).parent.parent.parent.parent / ".env.test"
    if env_file.exists():
        load_dotenv(env_file)

    return {
        "neo4j_uri": os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        "neo4j_user": os.getenv("NEO4J_USER", "neo4j"),
        "neo4j_password": os.getenv("NEO4J_PASSWORD", "password"),
        "neo4j_database": os.getenv("NEO4J_DATABASE", "neo4j"),
    }


# =============================================================================
# Neo4j Fixtures
# =============================================================================

@pytest.fixture(scope="module")
def api_neo4j_driver(api_test_config):
    """Create Neo4j driver for API tests (module-scoped)."""
    driver = GraphDatabase.driver(
        api_test_config["neo4j_uri"],
        auth=(api_test_config["neo4j_user"], api_test_config["neo4j_password"])
    )

    # Verify connection
    try:
        driver.verify_connectivity()
    except Exception as e:
        pytest.fail(
            f"[ERROR] Could not connect to Neo4j at {api_test_config['neo4j_uri']}. "
            f"Error: {e}. Make sure Neo4j Desktop is running."
        )

    yield driver
    driver.close()


@pytest.fixture(scope="module")
def api_neo4j_storage(api_test_config, api_neo4j_driver) -> Neo4jAdapter:
    """Create Neo4j storage adapter for API tests."""
    storage_config = StorageConfig(
        uri=api_test_config["neo4j_uri"],
        username=api_test_config["neo4j_user"],
        password=api_test_config["neo4j_password"],
        database=api_test_config["neo4j_database"],
        encrypted=False,  # Neo4j Desktop typically runs without encryption
    )

    storage = Neo4jAdapter(storage_config)
    storage.connect()

    yield storage

    storage.close()


@pytest.fixture(scope="module")
def api_async_storage(api_neo4j_storage) -> AsyncNeo4jAdapter:
    """Create async storage adapter wrapping the Neo4j adapter."""
    return AsyncNeo4jAdapter(adapter=api_neo4j_storage)


# =============================================================================
# Test Data Fixtures
# =============================================================================

def _clear_test_data(driver, database: str):
    """Clear all test data from Neo4j."""
    with driver.session(database=database) as session:
        # Delete all relationships first
        session.run("MATCH ()-[r]->() DELETE r")
        # Delete all nodes
        session.run("MATCH (n) DELETE n")


def _load_test_data(driver, database: str) -> Dict[str, Any]:
    """
    Load test data into Neo4j.

    Creates a realistic data model with:
    - Datasets (BigQuery)
    - Tables (with columns)
    - dbt models
    - Lineage relationships

    Returns dict with entity IDs for use in tests.
    """
    entity_ids = {}

    with driver.session(database=database) as session:
        # Create datasets
        session.run("""
            CREATE (d:Entity:Dataset {
                id: 'bigquery:test-project.analytics',
                name: 'analytics',
                entity_type: 'dataset',
                source_system: 'bigquery',
                description: 'Analytics dataset for business metrics',
                created_at: datetime(),
                properties: '{"project_id": "test-project", "location": "US"}'
            })
        """)
        entity_ids['dataset_analytics'] = 'bigquery:test-project.analytics'

        session.run("""
            CREATE (d:Entity:Dataset {
                id: 'bigquery:test-project.raw',
                name: 'raw',
                entity_type: 'dataset',
                source_system: 'bigquery',
                description: 'Raw data landing zone',
                created_at: datetime()
            })
        """)
        entity_ids['dataset_raw'] = 'bigquery:test-project.raw'

        # Create tables
        session.run("""
            CREATE (t:Entity:Table {
                id: 'bigquery:test-project.analytics.dim_customers',
                name: 'dim_customers',
                entity_type: 'table',
                source_system: 'bigquery',
                description: 'Customer dimension table with demographic info',
                created_at: datetime(),
                tags: ['pii', 'customer'],
                properties: '{"row_count": 15000, "size_bytes": 2500000}'
            })
        """)
        entity_ids['table_dim_customers'] = 'bigquery:test-project.analytics.dim_customers'

        session.run("""
            CREATE (t:Entity:Table {
                id: 'bigquery:test-project.analytics.fct_orders',
                name: 'fct_orders',
                entity_type: 'table',
                source_system: 'bigquery',
                description: 'Fact table containing order transactions',
                created_at: datetime(),
                tags: ['financial', 'orders'],
                properties: '{"row_count": 500000, "size_bytes": 75000000}'
            })
        """)
        entity_ids['table_fct_orders'] = 'bigquery:test-project.analytics.fct_orders'

        session.run("""
            CREATE (t:Entity:Table {
                id: 'bigquery:test-project.raw.raw_customers',
                name: 'raw_customers',
                entity_type: 'table',
                source_system: 'bigquery',
                description: 'Raw customer data from source system',
                created_at: datetime(),
                tags: ['raw', 'customer']
            })
        """)
        entity_ids['table_raw_customers'] = 'bigquery:test-project.raw.raw_customers'

        session.run("""
            CREATE (t:Entity:Table {
                id: 'bigquery:test-project.raw.raw_orders',
                name: 'raw_orders',
                entity_type: 'table',
                source_system: 'bigquery',
                description: 'Raw order data from source system',
                created_at: datetime(),
                tags: ['raw', 'orders']
            })
        """)
        entity_ids['table_raw_orders'] = 'bigquery:test-project.raw.raw_orders'

        # Create columns for dim_customers
        columns_dim_customers = [
            ('customer_id', 'INT64', 'Unique customer identifier', True),
            ('customer_name', 'STRING', 'Full name of customer', False),
            ('email', 'STRING', 'Customer email address', False),
            ('created_date', 'DATE', 'Account creation date', False),
            ('lifetime_value', 'FLOAT64', 'Customer lifetime value', False),
        ]

        for col_name, col_type, col_desc, is_pk in columns_dim_customers:
            col_id = f'bigquery:test-project.analytics.dim_customers.{col_name}'
            session.run("""
                CREATE (c:Entity:Column {
                    id: $id,
                    name: $name,
                    entity_type: 'column',
                    source_system: 'bigquery',
                    description: $description,
                    data_type: $data_type,
                    is_primary_key: $is_pk,
                    is_nullable: $is_nullable,
                    created_at: datetime()
                })
            """, id=col_id, name=col_name, description=col_desc,
                data_type=col_type, is_pk=is_pk, is_nullable=not is_pk)
            entity_ids[f'column_dim_customers_{col_name}'] = col_id

        # Create columns for fct_orders
        columns_fct_orders = [
            ('order_id', 'INT64', 'Unique order identifier', True),
            ('customer_id', 'INT64', 'Foreign key to customers', False),
            ('order_date', 'DATE', 'Date order was placed', False),
            ('total_amount', 'FLOAT64', 'Total order amount', False),
            ('status', 'STRING', 'Order status', False),
        ]

        for col_name, col_type, col_desc, is_pk in columns_fct_orders:
            col_id = f'bigquery:test-project.analytics.fct_orders.{col_name}'
            session.run("""
                CREATE (c:Entity:Column {
                    id: $id,
                    name: $name,
                    entity_type: 'column',
                    source_system: 'bigquery',
                    description: $description,
                    data_type: $data_type,
                    is_primary_key: $is_pk,
                    is_nullable: $is_nullable,
                    created_at: datetime()
                })
            """, id=col_id, name=col_name, description=col_desc,
                data_type=col_type, is_pk=is_pk, is_nullable=not is_pk)
            entity_ids[f'column_fct_orders_{col_name}'] = col_id

        # Create dbt model entities
        session.run("""
            CREATE (m:Entity:Model {
                id: 'dbt:test_project.staging.stg_customers',
                name: 'stg_customers',
                entity_type: 'model',
                source_system: 'dbt',
                description: 'Staged customer data with cleansing',
                created_at: datetime(),
                tags: ['staging', 'customer'],
                properties: '{"materialized": "view", "schema": "staging"}'
            })
        """)
        entity_ids['model_stg_customers'] = 'dbt:test_project.staging.stg_customers'

        session.run("""
            CREATE (m:Entity:Model {
                id: 'dbt:test_project.marts.dim_customers',
                name: 'dim_customers',
                entity_type: 'model',
                source_system: 'dbt',
                description: 'Customer dimension built from staged data',
                created_at: datetime(),
                tags: ['marts', 'dimension', 'customer'],
                properties: '{"materialized": "table", "schema": "marts"}'
            })
        """)
        entity_ids['model_dim_customers'] = 'dbt:test_project.marts.dim_customers'

        # Create CONTAINS relationships (Dataset -> Table)
        session.run("""
            MATCH (d:Dataset {id: 'bigquery:test-project.analytics'})
            MATCH (t:Table {id: 'bigquery:test-project.analytics.dim_customers'})
            CREATE (d)-[:CONTAINS {created_at: datetime()}]->(t)
        """)

        session.run("""
            MATCH (d:Dataset {id: 'bigquery:test-project.analytics'})
            MATCH (t:Table {id: 'bigquery:test-project.analytics.fct_orders'})
            CREATE (d)-[:CONTAINS {created_at: datetime()}]->(t)
        """)

        session.run("""
            MATCH (d:Dataset {id: 'bigquery:test-project.raw'})
            MATCH (t:Table {id: 'bigquery:test-project.raw.raw_customers'})
            CREATE (d)-[:CONTAINS {created_at: datetime()}]->(t)
        """)

        session.run("""
            MATCH (d:Dataset {id: 'bigquery:test-project.raw'})
            MATCH (t:Table {id: 'bigquery:test-project.raw.raw_orders'})
            CREATE (d)-[:CONTAINS {created_at: datetime()}]->(t)
        """)

        # Create HAS_COLUMN relationships (Table -> Column)
        session.run("""
            MATCH (t:Table {id: 'bigquery:test-project.analytics.dim_customers'})
            MATCH (c:Column) WHERE c.id STARTS WITH 'bigquery:test-project.analytics.dim_customers.'
            CREATE (t)-[:HAS_COLUMN {created_at: datetime()}]->(c)
        """)

        session.run("""
            MATCH (t:Table {id: 'bigquery:test-project.analytics.fct_orders'})
            MATCH (c:Column) WHERE c.id STARTS WITH 'bigquery:test-project.analytics.fct_orders.'
            CREATE (t)-[:HAS_COLUMN {created_at: datetime()}]->(c)
        """)

        # Create DERIVED_FROM relationships (lineage)
        session.run("""
            MATCH (target:Table {id: 'bigquery:test-project.analytics.dim_customers'})
            MATCH (source:Table {id: 'bigquery:test-project.raw.raw_customers'})
            CREATE (target)-[:DERIVED_FROM {
                created_at: datetime(),
                transformation_type: 'TRANSFORMED',
                confidence: 0.95
            }]->(source)
        """)

        session.run("""
            MATCH (target:Table {id: 'bigquery:test-project.analytics.fct_orders'})
            MATCH (source:Table {id: 'bigquery:test-project.raw.raw_orders'})
            CREATE (target)-[:DERIVED_FROM {
                created_at: datetime(),
                transformation_type: 'TRANSFORMED',
                confidence: 0.95
            }]->(source)
        """)

        # Create MATERIALIZES relationship (dbt model -> BQ table)
        session.run("""
            MATCH (m:Model {id: 'dbt:test_project.marts.dim_customers'})
            MATCH (t:Table {id: 'bigquery:test-project.analytics.dim_customers'})
            CREATE (m)-[:MATERIALIZES {created_at: datetime()}]->(t)
        """)

        # Create DEPENDS_ON relationships (dbt lineage)
        session.run("""
            MATCH (downstream:Model {id: 'dbt:test_project.marts.dim_customers'})
            MATCH (upstream:Model {id: 'dbt:test_project.staging.stg_customers'})
            CREATE (downstream)-[:DEPENDS_ON {created_at: datetime()}]->(upstream)
        """)

        # Create JOINS_TO relationship (FK reference)
        session.run("""
            MATCH (orders:Table {id: 'bigquery:test-project.analytics.fct_orders'})
            MATCH (customers:Table {id: 'bigquery:test-project.analytics.dim_customers'})
            CREATE (orders)-[:JOINS_TO {
                created_at: datetime(),
                join_type: 'LEFT',
                join_columns: ['customer_id'],
                confidence: 1.0
            }]->(customers)
        """)

        # Count entities created
        result = session.run("MATCH (n) RETURN count(n) as count")
        entity_count = result.single()["count"]

        result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
        relationship_count = result.single()["count"]

        entity_ids['_counts'] = {
            'entities': entity_count,
            'relationships': relationship_count
        }

    return entity_ids


@pytest.fixture(scope="module")
def test_data_loaded(api_neo4j_driver, api_test_config) -> Dict[str, Any]:
    """
    Load test data into Neo4j before running API tests.

    This fixture:
    1. Clears any existing data
    2. Loads a comprehensive test dataset
    3. Returns entity IDs for use in assertions
    4. Cleans up after all tests in the module complete
    """
    database = api_test_config["neo4j_database"]

    # Clear existing data
    _clear_test_data(api_neo4j_driver, database)

    # Load test data
    entity_ids = _load_test_data(api_neo4j_driver, database)

    print(f"\n[SETUP] Loaded {entity_ids['_counts']['entities']} entities "
          f"and {entity_ids['_counts']['relationships']} relationships")

    yield entity_ids

    # Cleanup after all tests
    _clear_test_data(api_neo4j_driver, database)
    print("\n[CLEANUP] Test data cleared")


# =============================================================================
# FastAPI Client Fixtures
# =============================================================================

@pytest.fixture(scope="module")
def api_client(api_neo4j_storage, api_async_storage, test_data_loaded) -> TestClient:
    """
    Create FastAPI TestClient with real Neo4j dependencies.

    This overrides the default dependency injection to use the test
    Neo4j instance instead of creating new connections.
    """
    # Override dependencies to use test storage
    def override_get_neo4j_adapter():
        return api_neo4j_storage

    def override_get_storage():
        return api_async_storage

    # Apply overrides
    ke_app.dependency_overrides[ke_dependencies.get_neo4j_adapter] = override_get_neo4j_adapter
    ke_app.dependency_overrides[ke_dependencies.get_storage] = override_get_storage

    # Create client
    client = TestClient(ke_app)

    yield client

    # Clear overrides
    ke_app.dependency_overrides.clear()


# =============================================================================
# Helper Fixtures
# =============================================================================

@pytest.fixture
def verify_neo4j_data(api_neo4j_driver, api_test_config):
    """Helper to verify data in Neo4j directly."""
    def _verify(query: str, params: dict = None) -> List[dict]:
        with api_neo4j_driver.session(database=api_test_config["neo4j_database"]) as session:
            result = session.run(query, params or {})
            return [dict(record) for record in result]
    return _verify
