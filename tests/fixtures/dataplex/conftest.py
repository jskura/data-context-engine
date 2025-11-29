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
def mock_entry_group(mock_entry_groups_data) -> MagicMock:
    """Create mock EntryGroup object."""
    data = mock_entry_groups_data["entry_groups"][0]

    entry_group = MagicMock(spec=EntryGroup)
    entry_group.name = data["name"]
    entry_group.uid = data["uid"]
    entry_group.display_name = data["display_name"]
    entry_group.description = data["description"]

    # Set timestamps as strings (simplified mock)
    entry_group.create_time = MagicMock()
    entry_group.create_time.ToDatetime.return_value = datetime.fromisoformat(
        data["create_time"].replace("Z", "+00:00")
    )

    entry_group.update_time = MagicMock()
    entry_group.update_time.ToDatetime.return_value = datetime.fromisoformat(
        data["update_time"].replace("Z", "+00:00")
    )

    # Set labels as dict-like
    entry_group.labels = data["labels"]

    return entry_group


def _create_protobuf_struct_mock(data_dict: Dict) -> MagicMock:
    """Create a MagicMock that simulates a protobuf Struct with _pb attribute."""
    mock_struct = MagicMock()
    # Create actual protobuf Struct for _pb
    pb_struct = struct_pb2.Struct()
    ParseDict(data_dict, pb_struct)
    mock_struct._pb = pb_struct
    return mock_struct


@pytest.fixture
def mock_entry_bigquery_table(mock_entries_data) -> MagicMock:
    """Create mock BigQuery table Entry object."""
    data = mock_entries_data["entries"][0]  # customers table

    entry = MagicMock(spec=Entry)
    entry.name = data["name"]
    entry.entry_type = data["entry_type"]
    entry.fully_qualified_name = data["fully_qualified_name"]

    # Set timestamps
    entry.create_time = MagicMock()
    entry.create_time.ToDatetime.return_value = datetime.fromisoformat(
        data["create_time"].replace("Z", "+00:00")
    )
    entry.update_time = MagicMock()
    entry.update_time.ToDatetime.return_value = datetime.fromisoformat(
        data["update_time"].replace("Z", "+00:00")
    )

    # Set entry source
    entry.entry_source = MagicMock()
    entry.entry_source.resource = data["entry_source"]["resource"]
    entry.entry_source.system = data["entry_source"]["system"]
    entry.entry_source.platform = data["entry_source"]["platform"]
    entry.entry_source.display_name = data["entry_source"]["display_name"]
    entry.entry_source.description = data["entry_source"]["description"]

    # Set aspects as a dict of MagicMock objects with protobuf-compatible data
    entry.aspects = {}
    for aspect_key, aspect_data in data["aspects"].items():
        aspect = MagicMock(spec=Aspect)
        aspect.aspect_type = aspect_data["aspect_type"]
        aspect.path = aspect_data["path"]

        # Create aspect data with protobuf _pb attribute
        aspect.data = _create_protobuf_struct_mock(aspect_data["data"])

        entry.aspects[aspect_key] = aspect

    # Set parent_entry (empty for this entry - no parent)
    entry.parent_entry = ""

    # Set tags as a dict of MagicMock objects
    entry.tags = {}
    if "tags" in data:
        for tag_key, tag_data in data["tags"].items():
            tag = MagicMock()
            tag.template = tag_data["template"]
            # Create fields with protobuf _pb attribute
            tag.fields = _create_protobuf_struct_mock(tag_data["fields"])
            entry.tags[tag_key] = tag

    return entry


@pytest.fixture
def mock_entry_with_lineage(mock_entries_data) -> MagicMock:
    """Create mock Entry with lineage aspect."""
    data = mock_entries_data["entries"][1]  # orders table with lineage

    entry = MagicMock(spec=Entry)
    entry.name = data["name"]
    entry.entry_type = data["entry_type"]
    entry.fully_qualified_name = data["fully_qualified_name"]

    # Set timestamps
    entry.create_time = MagicMock()
    entry.create_time.ToDatetime.return_value = datetime.fromisoformat(
        data["create_time"].replace("Z", "+00:00")
    )
    entry.update_time = MagicMock()
    entry.update_time.ToDatetime.return_value = datetime.fromisoformat(
        data["update_time"].replace("Z", "+00:00")
    )

    # Set entry source
    entry.entry_source = MagicMock()
    entry.entry_source.resource = data["entry_source"]["resource"]
    entry.entry_source.system = data["entry_source"]["system"]
    entry.entry_source.platform = data["entry_source"].get("platform", "Google Cloud")
    entry.entry_source.display_name = data["entry_source"].get("display_name", "")
    entry.entry_source.description = data["entry_source"].get("description", "")

    # Set aspects (including lineage) with protobuf-compatible data
    entry.aspects = {}
    for aspect_key, aspect_data in data["aspects"].items():
        aspect = MagicMock(spec=Aspect)
        aspect.aspect_type = aspect_data["aspect_type"]
        aspect.path = aspect_data["path"]
        # Create aspect data with protobuf _pb attribute
        aspect.data = _create_protobuf_struct_mock(aspect_data["data"])

        entry.aspects[aspect_key] = aspect

    # Set parent_entry (empty for this entry)
    entry.parent_entry = ""

    # No tags for this entry
    entry.tags = {}

    return entry


@pytest.fixture
def mock_entry_custom(mock_entries_data) -> MagicMock:
    """Create mock custom Entry (non-BigQuery)."""
    data = mock_entries_data["entries"][2]  # GCS-based custom entry

    entry = MagicMock(spec=Entry)
    entry.name = data["name"]
    entry.entry_type = data["entry_type"]
    entry.fully_qualified_name = data["fully_qualified_name"]

    # Set timestamps
    entry.create_time = MagicMock()
    entry.create_time.ToDatetime.return_value = datetime.fromisoformat(
        data["create_time"].replace("Z", "+00:00")
    )
    entry.update_time = MagicMock()
    entry.update_time.ToDatetime.return_value = datetime.fromisoformat(
        data["update_time"].replace("Z", "+00:00")
    )

    # Set entry source
    entry.entry_source = MagicMock()
    entry.entry_source.resource = data["entry_source"]["resource"]
    entry.entry_source.system = data["entry_source"]["system"]
    entry.entry_source.platform = data["entry_source"].get("platform", "Google Cloud")
    entry.entry_source.display_name = data["entry_source"].get("display_name", "")
    entry.entry_source.description = data["entry_source"].get("description", "")

    # Set aspects as a dict of MagicMock objects with protobuf-compatible data
    entry.aspects = {}
    for aspect_key, aspect_data in data["aspects"].items():
        aspect = MagicMock(spec=Aspect)
        aspect.aspect_type = aspect_data["aspect_type"]
        aspect.path = aspect_data["path"]
        # Create aspect data with protobuf _pb attribute
        aspect.data = _create_protobuf_struct_mock(aspect_data["data"])

        entry.aspects[aspect_key] = aspect

    # Set parent_entry (empty for this entry)
    entry.parent_entry = ""

    # Set tags as a dict of MagicMock objects
    entry.tags = {}
    if "tags" in data:
        for tag_key, tag_data in data["tags"].items():
            tag = MagicMock()
            tag.template = tag_data["template"]
            # Create fields with protobuf _pb attribute
            tag.fields = _create_protobuf_struct_mock(tag_data["fields"])
            entry.tags[tag_key] = tag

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
