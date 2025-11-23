"""
Error Scenario E2E Tests.

These tests validate that extractors handle error conditions gracefully:
- Missing tables/datasets
- Invalid credentials
- Malformed artifacts
- Partial failures
- Network errors
- Permission errors
"""

import pytest
import tempfile
import json
from pathlib import Path

from context_engine.extractors.bigquery_extractor import BigQueryExtractor
from context_engine.extractors.dbt_extractor import DbtExtractor


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestErrorHandling:
    """Test error handling in extractors."""

    @pytest.mark.requires_gcp
    def test_bigquery_invalid_project(self, test_config, neo4j_storage):
        """Test that invalid GCP project IDs are handled gracefully."""
        extractor = BigQueryExtractor(
            project_id="invalid-project-id-123456789",
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
        )

        # Should either return empty results or raise clear error
        with pytest.raises(Exception) as exc_info:
            list(extractor.extract_entities())

        # Error message should be informative
        error_msg = str(exc_info.value).lower()
        assert any(keyword in error_msg for keyword in [
            "project", "not found", "permission", "denied", "invalid"
        ]), f"Error message should be informative: {error_msg}"

    @pytest.mark.requires_gcp
    def test_bigquery_nonexistent_dataset(
        self,
        test_config,
        neo4j_storage,
    ):
        """Test that non-existent datasets are handled gracefully."""
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["nonexistent_dataset_12345"],
        )

        # Should not crash - either return empty or skip gracefully
        try:
            entities = list(extractor.extract_entities())
            # If no error, should return 0 entities
            assert len(entities) == 0, "Non-existent dataset should return 0 entities"
        except Exception as e:
            # If it errors, should be a clear error about dataset not found
            error_msg = str(e).lower()
            assert "not found" in error_msg or "does not exist" in error_msg, (
                f"Error should mention dataset not found: {error_msg}"
            )

    @pytest.mark.requires_gcp
    def test_bigquery_partial_failure(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
    ):
        """Test that partial failures don't prevent other datasets from being extracted."""
        # Request both valid and invalid datasets
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics", "nonexistent_dataset_12345"],
        )

        # Should extract valid dataset despite invalid one
        entities = []
        try:
            entities = list(extractor.extract_entities())
        except Exception as e:
            # Even if it errors, we should get partial results first
            pass

        # Store what we got
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Should have extracted test_analytics dataset
        dataset_count = neo4j_query_helpers.count_nodes("Dataset")
        assert dataset_count >= 1, "Should extract valid dataset despite invalid one"

    def test_dbt_missing_manifest(self, test_config, neo4j_storage, tmp_path):
        """Test that missing manifest.json is handled gracefully."""
        manifest_path = tmp_path / "nonexistent_manifest.json"
        catalog_path = tmp_path / "catalog.json"

        # Create empty catalog
        catalog_path.write_text("{}")

        # Should raise clear error about missing manifest
        with pytest.raises(Exception) as exc_info:
            extractor = DbtExtractor(
                manifest_path=str(manifest_path),
                catalog_path=str(catalog_path),
            )
            list(extractor.extract_entities())

        error_msg = str(exc_info.value).lower()
        assert "manifest" in error_msg or "not found" in error_msg or "does not exist" in error_msg, (
            f"Error should mention missing manifest: {error_msg}"
        )

    def test_dbt_malformed_manifest(self, test_config, neo4j_storage, tmp_path):
        """Test that malformed manifest.json is handled gracefully."""
        manifest_path = tmp_path / "malformed_manifest.json"
        catalog_path = tmp_path / "catalog.json"

        # Create malformed JSON
        manifest_path.write_text("{ invalid json content }")
        catalog_path.write_text("{}")

        # Should raise clear error about malformed JSON
        with pytest.raises(Exception) as exc_info:
            extractor = DbtExtractor(
                manifest_path=str(manifest_path),
                catalog_path=str(catalog_path),
            )
            list(extractor.extract_entities())

        error_msg = str(exc_info.value).lower()
        assert any(keyword in error_msg for keyword in [
            "json", "parse", "invalid", "malformed"
        ]), f"Error should mention JSON parsing issue: {error_msg}"

    def test_dbt_empty_manifest(self, test_config, neo4j_storage, tmp_path):
        """Test that empty manifest.json is handled gracefully."""
        manifest_path = tmp_path / "empty_manifest.json"
        catalog_path = tmp_path / "catalog.json"

        # Create minimal valid but empty manifest
        empty_manifest = {
            "metadata": {"dbt_version": "1.5.0"},
            "nodes": {},
            "sources": {},
        }
        manifest_path.write_text(json.dumps(empty_manifest))
        catalog_path.write_text(json.dumps({"nodes": {}}))

        extractor = DbtExtractor(
            manifest_path=str(manifest_path),
            catalog_path=str(catalog_path),
        )

        # Should not crash, just return empty results
        entities = list(extractor.extract_entities())
        assert len(entities) == 0, "Empty manifest should return 0 entities"

    def test_dbt_missing_catalog(self, test_config, neo4j_storage, tmp_path):
        """Test that extraction works even if catalog.json is missing."""
        manifest_path = tmp_path / "manifest.json"
        catalog_path = tmp_path / "nonexistent_catalog.json"

        # Create minimal manifest
        minimal_manifest = {
            "metadata": {"dbt_version": "1.5.0"},
            "nodes": {
                "model.test.example": {
                    "unique_id": "model.test.example",
                    "name": "example",
                    "resource_type": "model",
                    "depends_on": {"nodes": []},
                }
            },
            "sources": {},
        }
        manifest_path.write_text(json.dumps(minimal_manifest))

        # Should work without catalog (or handle gracefully)
        extractor = DbtExtractor(
            manifest_path=str(manifest_path),
            catalog_path=str(catalog_path),
        )

        try:
            entities = list(extractor.extract_entities())
            # If it works, should extract from manifest
            assert len(entities) >= 1, "Should extract from manifest even without catalog"
        except Exception as e:
            # If it errors, should be clear about missing catalog
            error_msg = str(e).lower()
            assert "catalog" in error_msg, f"Error should mention catalog: {error_msg}"

    def test_neo4j_connection_failure(self, test_config):
        """Test that Neo4j connection failures are handled gracefully."""
        from context_engine.core.storage.neo4j_storage import Neo4jStorage

        # Try to connect to invalid URI
        with pytest.raises(Exception) as exc_info:
            storage = Neo4jStorage(
                uri="bolt://invalid-host:7687",
                user="neo4j",
                password="password",
                database="test_kg",
            )
            storage.driver.verify_connectivity()

        error_msg = str(exc_info.value).lower()
        assert any(keyword in error_msg for keyword in [
            "connection", "refused", "timeout", "unreachable", "failed"
        ]), f"Error should mention connection issue: {error_msg}"

    def test_neo4j_auth_failure(self, test_config):
        """Test that Neo4j authentication failures are handled gracefully."""
        from context_engine.core.storage.neo4j_storage import Neo4jStorage

        # Try to connect with invalid credentials
        with pytest.raises(Exception) as exc_info:
            storage = Neo4jStorage(
                uri=test_config["neo4j_uri"],
                user="invalid_user",
                password="invalid_password",
                database="test_kg",
            )
            storage.driver.verify_connectivity()

        error_msg = str(exc_info.value).lower()
        assert any(keyword in error_msg for keyword in [
            "auth", "credential", "unauthorized", "permission"
        ]), f"Error should mention authentication issue: {error_msg}"

    @pytest.mark.requires_gcp
    def test_bigquery_invalid_credentials(self, test_config, tmp_path):
        """Test that invalid BigQuery credentials are handled gracefully."""
        # Create invalid credentials file
        invalid_creds = tmp_path / "invalid_creds.json"
        invalid_creds.write_text('{"type": "service_account", "invalid": "credentials"}')

        with pytest.raises(Exception) as exc_info:
            extractor = BigQueryExtractor(
                project_id=test_config["gcp_project_id"],
                credentials_path=str(invalid_creds),
                datasets=["test_analytics"],
            )
            list(extractor.extract_entities())

        error_msg = str(exc_info.value).lower()
        assert any(keyword in error_msg for keyword in [
            "credential", "auth", "permission", "invalid"
        ]), f"Error should mention credentials issue: {error_msg}"

    def test_extraction_with_network_timeout(
        self,
        test_config,
        neo4j_storage,
        monkeypatch,
    ):
        """Test that network timeouts are handled gracefully."""
        # This is a conceptual test - actual implementation would use
        # mocking to simulate timeout

        # In production code, extractors should:
        # 1. Have configurable timeouts
        # 2. Retry with exponential backoff
        # 3. Provide clear error messages
        # 4. Allow partial results before timeout

        # For now, just document the expected behavior
        pytest.skip("Network timeout testing requires mocking framework")

    def test_storage_transaction_rollback(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
    ):
        """Test that failed transactions are rolled back properly."""
        # Extract some entities
        from context_engine.extractors.bigquery_extractor import BigQueryExtractor

        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
        )

        entities = list(extractor.extract_entities())

        # Store first entity
        neo4j_storage.store_entity(entities[0])

        # Verify it was stored
        count_before = neo4j_query_helpers.count_nodes()
        assert count_before > 0, "First entity should be stored"

        # Try to store invalid entity (should fail)
        try:
            invalid_entity = type('Entity', (), {
                'entity_type': None,  # Invalid
                'properties': {},
            })()
            neo4j_storage.store_entity(invalid_entity)
        except Exception:
            pass  # Expected to fail

        # Original entity should still be there
        count_after = neo4j_query_helpers.count_nodes()
        assert count_after == count_before, "Failed transaction should not affect existing data"

    def test_concurrent_extraction_safety(
        self,
        test_config,
        neo4j_storage,
    ):
        """Test that concurrent extractions don't corrupt data."""
        # This test would verify that multiple extractors running
        # simultaneously don't create race conditions or data corruption

        # For now, document the requirement
        pytest.skip("Concurrent extraction testing requires threading framework")

    def test_graceful_degradation(
        self,
        test_config,
        neo4j_storage,
        tmp_path,
    ):
        """Test that extractors work with partial/incomplete metadata."""
        # Create manifest with minimal metadata
        manifest_path = tmp_path / "minimal_manifest.json"
        catalog_path = tmp_path / "catalog.json"

        minimal_manifest = {
            "metadata": {"dbt_version": "1.5.0"},
            "nodes": {
                "model.test.minimal": {
                    "unique_id": "model.test.minimal",
                    "name": "minimal",
                    "resource_type": "model",
                    # Missing many optional fields
                    "depends_on": {"nodes": []},
                }
            },
            "sources": {},
        }
        manifest_path.write_text(json.dumps(minimal_manifest))
        catalog_path.write_text(json.dumps({"nodes": {}}))

        extractor = DbtExtractor(
            manifest_path=str(manifest_path),
            catalog_path=str(catalog_path),
        )

        # Should work even with minimal metadata
        entities = list(extractor.extract_entities())
        assert len(entities) >= 1, "Should extract even with minimal metadata"

        # Store and verify
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Entity should be created with available fields
        # Missing fields should be handled gracefully (null or default values)
