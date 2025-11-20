"""
Pytest fixtures for Dataplex Catalog Extractor tests.

Provides mock data and helper functions for testing the Dataplex extractor.
"""

import pytest
import json
from pathlib import Path
from typing import Dict, List, Any
from unittest.mock import MagicMock, Mock
from datetime import datetime

from google.cloud.dataplex_v1.types import (
    Entry,
    EntryGroup,
    Aspect,
    SearchEntriesResponse,
    ListEntriesResponse,
    ListEntryGroupsResponse,
)
from google.protobuf import timestamp_pb2, struct_pb2
from google.protobuf.json_format import ParseDict

from knowledge_extraction.plugins.dataplex_catalog_extractor import (
    DataplexCatalogExtractor,
    DataplexCatalogExtractorConfig,
    AuthenticationMethod,
    EntryDiscoveryMode,
)


@pytest.fixture
def fixtures_dir() -> Path:
    """Get path to fixtures directory."""
    return Path(__file__).parent


@pytest.fixture
def mock_entry_groups_data(fixtures_dir) -> Dict:
    """Load mock entry groups data from JSON."""
    with open(fixtures_dir / "mock_entry_groups.json") as f:
        return json.load(f)


@pytest.fixture
def mock_entries_data(fixtures_dir) -> Dict:
    """Load mock entries data from JSON."""
    with open(fixtures_dir / "mock_entries.json") as f:
        return json.load(f)


@pytest.fixture
def mock_entry_group(mock_entry_groups_data) -> EntryGroup:
    """Create mock EntryGroup protobuf object."""
    data = mock_entry_groups_data["entry_groups"][0]

    entry_group = EntryGroup()
    entry_group.name = data["name"]
    entry_group.uid = data["uid"]
    entry_group.display_name = data["display_name"]
    entry_group.description = data["description"]

    # Set timestamps
    create_time = timestamp_pb2.Timestamp()
    create_time.FromDatetime(datetime.fromisoformat(data["create_time"].replace("Z", "+00:00")))
    entry_group.create_time.CopyFrom(create_time)

    update_time = timestamp_pb2.Timestamp()
    update_time.FromDatetime(datetime.fromisoformat(data["update_time"].replace("Z", "+00:00")))
    entry_group.update_time.CopyFrom(update_time)

    # Set labels
    for key, value in data["labels"].items():
        entry_group.labels[key] = value

    return entry_group


@pytest.fixture
def mock_entry_bigquery_table(mock_entries_data) -> Entry:
    """Create mock BigQuery table Entry protobuf object."""
    data = mock_entries_data["entries"][0]  # customers table

    entry = Entry()
    entry.name = data["name"]
    entry.entry_type = data["entry_type"]
    entry.fully_qualified_name = data["fully_qualified_name"]

    # Set timestamps
    create_time = timestamp_pb2.Timestamp()
    create_time.FromDatetime(datetime.fromisoformat(data["create_time"].replace("Z", "+00:00")))
    entry.create_time.CopyFrom(create_time)

    update_time = timestamp_pb2.Timestamp()
    update_time.FromDatetime(datetime.fromisoformat(data["update_time"].replace("Z", "+00:00")))
    entry.update_time.CopyFrom(update_time)

    # Set entry source
    entry.entry_source.resource = data["entry_source"]["resource"]
    entry.entry_source.system = data["entry_source"]["system"]
    entry.entry_source.platform = data["entry_source"]["platform"]
    entry.entry_source.display_name = data["entry_source"]["display_name"]
    entry.entry_source.description = data["entry_source"]["description"]

    # Set aspects
    for aspect_key, aspect_data in data["aspects"].items():
        aspect = Aspect()
        aspect.aspect_type = aspect_data["aspect_type"]
        aspect.path = aspect_data["path"]

        # Create aspect data as Struct
        aspect_struct = struct_pb2.Struct()
        ParseDict(aspect_data["data"], aspect_struct)
        aspect.data.CopyFrom(aspect_struct)

        entry.aspects[aspect_key].CopyFrom(aspect)

    return entry


@pytest.fixture
def mock_entry_with_lineage(mock_entries_data) -> Entry:
    """Create mock Entry with lineage aspect."""
    data = mock_entries_data["entries"][1]  # orders table with lineage

    entry = Entry()
    entry.name = data["name"]
    entry.entry_type = data["entry_type"]
    entry.fully_qualified_name = data["fully_qualified_name"]

    # Set entry source
    entry.entry_source.resource = data["entry_source"]["resource"]
    entry.entry_source.system = data["entry_source"]["system"]

    # Set aspects (including lineage)
    for aspect_key, aspect_data in data["aspects"].items():
        aspect = Aspect()
        aspect.aspect_type = aspect_data["aspect_type"]
        aspect.path = aspect_data["path"]

        aspect_struct = struct_pb2.Struct()
        ParseDict(aspect_data["data"], aspect_struct)
        aspect.data.CopyFrom(aspect_struct)

        entry.aspects[aspect_key].CopyFrom(aspect)

    return entry


@pytest.fixture
def mock_entry_custom(mock_entries_data) -> Entry:
    """Create mock custom Entry (non-BigQuery)."""
    data = mock_entries_data["entries"][2]  # GCS-based custom entry

    entry = Entry()
    entry.name = data["name"]
    entry.entry_type = data["entry_type"]
    entry.fully_qualified_name = data["fully_qualified_name"]

    # Set entry source
    entry.entry_source.resource = data["entry_source"]["resource"]
    entry.entry_source.system = data["entry_source"]["system"]

    # Set aspects
    for aspect_key, aspect_data in data["aspects"].items():
        aspect = Aspect()
        aspect.aspect_type = aspect_data["aspect_type"]
        aspect.path = aspect_data["path"]

        aspect_struct = struct_pb2.Struct()
        ParseDict(aspect_data["data"], aspect_struct)
        aspect.data.CopyFrom(aspect_struct)

        entry.aspects[aspect_key].CopyFrom(aspect)

    return entry


@pytest.fixture
def dataplex_config() -> DataplexCatalogExtractorConfig:
    """Create test Dataplex extractor configuration."""
    return DataplexCatalogExtractorConfig(
        project_id="test-project",
        location="global",
        auth_method=AuthenticationMethod.ADC,
        discovery_mode=EntryDiscoveryMode.SEARCH,
        extract_aspects=True,
        extract_schema=True,
        extract_tags=True,
        extract_entry_links=True,
        extract_lineage=True,
        enable_rate_limiting=False,  # Disable for tests
        enable_checkpoints=False,  # Disable for tests
        enable_cross_references=True,
        page_size=100,
    )


@pytest.fixture
def mock_dataplex_client():
    """Create mock CatalogServiceClient."""
    mock_client = MagicMock()

    # Mock list_entry_groups
    mock_client.list_entry_groups.return_value = []

    # Mock search_entries
    mock_client.search_entries.return_value = Mock(
        next_page_token=None
    )

    # Mock list_entries
    mock_client.list_entries.return_value = []

    return mock_client


@pytest.fixture
def dataplex_extractor(dataplex_config, mock_dataplex_client, monkeypatch):
    """Create Dataplex extractor with mocked client."""
    extractor = DataplexCatalogExtractor(dataplex_config)

    # Inject mock client
    extractor._client = mock_dataplex_client

    return extractor
