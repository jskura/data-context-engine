"""
pytest Fixtures for End-to-End Tests.

This module provides comprehensive fixtures for E2E testing including:
- Neo4j database setup and teardown
- BigQuery test data management
- dbt project configuration
- Plugin manager setup
- Test data validation helpers
"""

# Register additional fixtures from conftest_traversal.py
pytest_plugins = ["tests.e2e.conftest_traversal", "tests.e2e.conftest_graph_e2e"]

import os
import time
from typing import Dict, Any, Generator
from pathlib import Path

import pytest
from dotenv import load_dotenv
from neo4j import GraphDatabase
from google.cloud import bigquery

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.manager.plugin_manager import PluginManager


# =============================================================================
# Configuration Loading
# =============================================================================

@pytest.fixture(scope="session", autouse=True)
def load_test_env():
    """Load test environment variables from .env.test."""
    env_file = Path(__file__).parent.parent.parent / ".env.test"
    if env_file.exists():
        load_dotenv(env_file)
    else:
        pytest.fail(
            f"[ERROR] .env.test not found at {env_file}. "
            "Create from .env.test.example and configure your test environment"
        )


@pytest.fixture(scope="session")
def test_config() -> Dict[str, Any]:
    """Get test configuration from environment."""
    return {
        # Neo4j
        "neo4j_uri": os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        "neo4j_user": os.getenv("NEO4J_USER", "neo4j"),
        "neo4j_password": os.getenv("NEO4J_PASSWORD"),
        "neo4j_database": os.getenv("NEO4J_DATABASE", "test_kg"),
        
        # GCP
        "gcp_project_id": os.getenv("GCP_PROJECT_ID"),
        "service_account_key": os.getenv("TEST_SERVICE_ACCOUNT_KEY"),
        
        # dbt
        "dbt_project_dir": os.getenv(
            "TEST_DBT_PROJECT_DIR",
            str(Path(__file__).parent.parent / "fixtures" / "dbt" / "test_project")
        ),
        
        # Test settings
        "log_level": os.getenv("LOG_LEVEL", "DEBUG"),
        "skip_gcp_tests": os.getenv("SKIP_GCP_TESTS", "false").lower() == "true",
        "test_data_row_count": int(os.getenv("TEST_DATA_ROW_COUNT", "20")),
        
        # Performance thresholds
        "max_bigquery_extraction_time": int(os.getenv("MAX_BIGQUERY_EXTRACTION_TIME", "60")),
        "max_dbt_extraction_time": int(os.getenv("MAX_DBT_EXTRACTION_TIME", "60")),
        "max_total_extraction_time": int(os.getenv("MAX_TOTAL_EXTRACTION_TIME", "120")),
        
        # Expected counts
        "expected_min_entities": int(os.getenv("EXPECTED_MIN_ENTITIES", "75")),
        "expected_min_relationships": int(os.getenv("EXPECTED_MIN_RELATIONSHIPS", "150")),
    }


# =============================================================================
# Neo4j Fixtures
# =============================================================================

@pytest.fixture(scope="session")
def neo4j_driver(test_config):
    """Create Neo4j driver for session (connection pool)."""
    driver = GraphDatabase.driver(
        test_config["neo4j_uri"],
        auth=(test_config["neo4j_user"], test_config["neo4j_password"])
    )
    
    # Verify connection
    try:
        driver.verify_connectivity()
    except Exception as e:
        pytest.fail(
            f"[ERROR] Could not connect to Neo4j at {test_config['neo4j_uri']}. "
            f"Error: {e}. Make sure Neo4j Desktop is running and the database is started."
        )
    
    yield driver
    
    driver.close()


@pytest.fixture(scope="function")
def neo4j_storage(test_config, neo4j_driver):
    """
    Create Neo4j storage instance for a test.
    
    Automatically cleans up test data after each test.
    """
    storage = Neo4jAdapter(
        uri=test_config["neo4j_uri"],
        user=test_config["neo4j_user"],
        password=test_config["neo4j_password"],
        database=test_config["neo4j_database"]
    )
    
    # Clear existing test data before test
    _clear_neo4j_database(storage)
    
    yield storage
    
    # Clear test data after test
    _clear_neo4j_database(storage)
    
    storage.close()


def _clear_neo4j_database(storage: Neo4jAdapter):
    """Clear all nodes and relationships from Neo4j test database."""
    with storage.driver.session(database=storage.database) as session:
        # Delete all relationships
        session.run("MATCH ()-[r]->() DELETE r")
        # Delete all nodes
        session.run("MATCH (n) DELETE n")


@pytest.fixture(scope="function")
def neo4j_session(neo4j_driver, test_config):
    """
    Create a Neo4j session for direct Cypher queries.
    
    Use this when you need to run custom Cypher queries
    that aren't part of the storage abstraction.
    """
    with neo4j_driver.session(database=test_config["neo4j_database"]) as session:
        yield session


# =============================================================================
# BigQuery Fixtures
# =============================================================================

@pytest.fixture(scope="session")
def bigquery_client(test_config):
    """Create BigQuery client for session."""
    if test_config["skip_gcp_tests"]:
        pytest.skip("GCP tests disabled (SKIP_GCP_TESTS=true)")
    
    if not test_config["gcp_project_id"]:
        pytest.fail(
            "[ERROR] GCP_PROJECT_ID not set in .env.test. "
            "Set it to run BigQuery E2E tests"
        )
    
    # Create client
    if test_config["service_account_key"]:
        from google.oauth2 import service_account
        credentials = service_account.Credentials.from_service_account_file(
            test_config["service_account_key"],
            scopes=["https://www.googleapis.com/auth/bigquery"],
        )
        client = bigquery.Client(
            project=test_config["gcp_project_id"],
            credentials=credentials
        )
    else:
        # Use Application Default Credentials
        client = bigquery.Client(project=test_config["gcp_project_id"])
    
    yield client
    
    client.close()


@pytest.fixture(scope="session")
def bigquery_test_data(test_config, bigquery_client):
    """
    Set up BigQuery test data for the session.
    
    Creates test datasets and tables using TestDataManager.
    Cleans up after all tests complete.
    """
    from scripts.setup_test_data import TestDataManager
    
    manager = TestDataManager(
        project_id=test_config["gcp_project_id"],
        credentials_path=test_config.get("service_account_key"),
    )
    
    # Setup test environment
    print("\n[SETUP] Setting up BigQuery test data...")
    counts = manager.setup_test_environment(
        row_count=test_config["test_data_row_count"]
    )
    print(f"[SUCCESS] Created {counts.tables} tables with {counts.columns} columns")
    
    yield counts
    
    # Cleanup (optional - comment out to keep data for debugging)
    print("\n[CLEANUP] Cleaning up BigQuery test data...")
    manager.cleanup_test_environment()


@pytest.fixture(scope="function")
def bigquery_query_helper(bigquery_client):
    """Helper for running BigQuery queries in tests."""
    
    def run_query(sql: str) -> list:
        """Run a query and return results as list of dicts."""
        query_job = bigquery_client.query(sql)
        return [dict(row) for row in query_job.result()]
    
    return run_query


# =============================================================================
# dbt Fixtures
# =============================================================================

@pytest.fixture(scope="session")
def dbt_project_dir(test_config) -> Path:
    """Get dbt test project directory."""
    project_dir = Path(test_config["dbt_project_dir"])
    
    if not project_dir.exists():
        pytest.fail(
            f"[ERROR] dbt project not found at {project_dir}. "
            "Run: tests/fixtures/dbt/test_project/setup.sh"
        )
    
    return project_dir


@pytest.fixture(scope="session")
def dbt_artifacts(dbt_project_dir) -> Dict[str, Path]:
    """
    Get paths to dbt artifacts (manifest.json, catalog.json).
    
    Verifies that artifacts exist and are recent.
    """
    target_dir = dbt_project_dir / "target"
    manifest_path = target_dir / "manifest.json"
    catalog_path = target_dir / "catalog.json"
    
    if not manifest_path.exists():
        pytest.fail(
            f"[ERROR] manifest.json not found at {manifest_path}. "
            f"Run: cd {dbt_project_dir} && dbt compile"
        )

    if not catalog_path.exists():
        pytest.fail(
            f"[ERROR] catalog.json not found at {catalog_path}. "
            f"Run: cd {dbt_project_dir} && dbt docs generate"
        )

    # Check if artifacts are recent (less than 1 day old)
    manifest_age = time.time() - manifest_path.stat().st_mtime
    if manifest_age > 86400:  # 24 hours
        import warnings
        warnings.warn(
            f"[WARNING] manifest.json is {manifest_age / 3600:.1f} hours old. "
            "Consider regenerating: dbt compile"
        )
    
    return {
        "manifest": manifest_path,
        "catalog": catalog_path,
        "target_dir": target_dir,
    }


# =============================================================================
# pytest Markers
# =============================================================================

def pytest_configure(config):
    """Register custom pytest markers."""
    config.addinivalue_line(
        "markers",
        "e2e: End-to-end tests requiring real infrastructure"
    )
    config.addinivalue_line(
        "markers",
        "requires_gcp: Tests requiring GCP access (BigQuery)"
    )
    config.addinivalue_line(
        "markers",
        "requires_neo4j: Tests requiring Neo4j database"
    )
    config.addinivalue_line(
        "markers",
        "requires_dbt: Tests requiring dbt project setup"
    )
    config.addinivalue_line(
        "markers",
        "performance: Performance benchmark tests"
    )
    config.addinivalue_line(
        "markers",
        "slow: Tests that take >5 seconds"
    )
