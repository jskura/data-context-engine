"""
Pytest configuration and fixtures for unit tests.

This module imports fixtures from the fixtures directory
to make them available to unit tests.
"""

# Import Dataplex fixtures
from tests.fixtures.dataplex.conftest import (
    fixtures_dir,
    mock_entry_groups_data,
    mock_entries_data,
    mock_entry_group,
    mock_entry_bigquery_table,
    mock_entry_with_lineage,
    mock_entry_custom,
    dataplex_config,
    mock_dataplex_client,
    dataplex_extractor,
)

# Re-export all fixtures
__all__ = [
    "fixtures_dir",
    "mock_entry_groups_data",
    "mock_entries_data",
    "mock_entry_group",
    "mock_entry_bigquery_table",
    "mock_entry_with_lineage",
    "mock_entry_custom",
    "dataplex_config",
    "mock_dataplex_client",
    "dataplex_extractor",
]
