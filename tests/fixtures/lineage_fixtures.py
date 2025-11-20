"""
Test fixtures for Dataplex Lineage Extractor.

Provides mock Process, Run, and LineageEvent objects for testing.
"""

from datetime import datetime, timedelta
from unittest.mock import Mock
from google.protobuf.timestamp_pb2 import Timestamp
from google.protobuf import struct_pb2

# Try to import real types, fall back to mocks
try:
    from google.cloud.datalineage_v1.types import (
        Process,
        Run,
        LineageEvent,
        EventLink,
        EntityReference,
        Origin,
    )
    DATALINEAGE_AVAILABLE = True
except ImportError:
    # Create mock types for testing when API not available
    DATALINEAGE_AVAILABLE = False

    # Mock Process
    class Process:
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    # Mock Run
    class Run:
        class State:
            COMPLETED = "COMPLETED"
            RUNNING = "RUNNING"
            FAILED = "FAILED"

        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    # Mock LineageEvent
    class LineageEvent:
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    # Mock EventLink
    class EventLink:
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    # Mock EntityReference
    class EntityReference:
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    # Mock Origin
    class Origin:
        class SourceType:
            BIGQUERY = "BIGQUERY"
            DATAFLOW = "DATAFLOW"
            DATAPROC = "DATAPROC"
            DATA_FUSION = "DATA_FUSION"
            COMPOSER = "COMPOSER"

        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)


def create_mock_timestamp(dt: datetime) -> Timestamp:
    """Create a protobuf Timestamp from datetime."""
    ts = Timestamp()
    ts.FromDatetime(dt)
    return ts


def create_mock_struct(data: dict):
    """Create a protobuf Struct from dictionary, or simple mock if API unavailable."""
    if DATALINEAGE_AVAILABLE:
        struct = struct_pb2.Struct()
        struct.update(data)
        return struct
    else:
        # Return a simple mock object with _pb attribute
        mock_struct = Mock()
        mock_struct._pb = data
        return mock_struct


def create_mock_bigquery_process():
    """Create a mock BigQuery process."""
    now = datetime.utcnow()

    # Create origin
    origin = Origin(
        source_type=Origin.SourceType.BIGQUERY,
        name="job_abc123"
    )

    # Create attributes
    attributes = create_mock_struct({
        "job_id": "abc123",
        "user_email": "user@example.com",
        "query": "SELECT * FROM source_table"
    })

    process = Process(
        name="projects/test-project/locations/us-central1/processes/bigquery_job_123",
        display_name="BigQuery Copy Job",
        origin=origin,
        attributes=attributes
    )

    return process


def create_mock_dataflow_process():
    """Create a mock Dataflow process."""
    origin = Origin(
        source_type=Origin.SourceType.DATAFLOW,
        name="dataflow_job_xyz789"
    )

    attributes = create_mock_struct({
        "job_id": "xyz789",
        "job_name": "data-pipeline",
        "region": "us-central1"
    })

    process = Process(
        name="projects/test-project/locations/us-central1/processes/dataflow_job_789",
        display_name="Dataflow Pipeline",
        origin=origin,
        attributes=attributes
    )

    return process


def create_mock_run(process_name: str, state: Run.State = Run.State.COMPLETED):
    """Create a mock Run."""
    now = datetime.utcnow()
    start_time = now - timedelta(minutes=10)
    end_time = now

    attributes = create_mock_struct({
        "rows_processed": 1000000,
        "bytes_processed": 500000000
    })

    run = Run(
        name=f"{process_name}/runs/run_456",
        display_name="Run 2025-01-20 10:00",
        state=state,
        start_time=create_mock_timestamp(start_time),
        end_time=create_mock_timestamp(end_time),
        attributes=attributes
    )

    return run


def create_mock_lineage_event_simple(run_name: str):
    """Create a simple mock LineageEvent with one source and one target."""
    now = datetime.utcnow()
    start_time = now - timedelta(minutes=5)
    end_time = now

    # Create source asset reference
    source_ref = EntityReference(
        fully_qualified_name="bigquery:test-project.source_dataset.source_table"
    )

    # Create target asset reference
    target_ref = EntityReference(
        fully_qualified_name="bigquery:test-project.target_dataset.target_table"
    )

    # Create event link
    link = EventLink(
        source=source_ref,
        target=target_ref
    )

    event = LineageEvent(
        name=f"{run_name}/lineageEvents/event_789",
        start_time=create_mock_timestamp(start_time),
        end_time=create_mock_timestamp(end_time),
        links=[link]
    )

    return event


def create_mock_lineage_event_multiple_sources(run_name: str):
    """Create a mock LineageEvent with multiple sources (join operation)."""
    now = datetime.utcnow()
    start_time = now - timedelta(minutes=5)
    end_time = now

    # Create multiple source references
    source1_ref = EntityReference(
        fully_qualified_name="bigquery:test-project.dataset1.table_a"
    )

    source2_ref = EntityReference(
        fully_qualified_name="bigquery:test-project.dataset1.table_b"
    )

    # Create target reference
    target_ref = EntityReference(
        fully_qualified_name="bigquery:test-project.dataset2.joined_table"
    )

    # Create event links
    link1 = EventLink(source=source1_ref, target=target_ref)
    link2 = EventLink(source=source2_ref, target=target_ref)

    event = LineageEvent(
        name=f"{run_name}/lineageEvents/event_join_123",
        start_time=create_mock_timestamp(start_time),
        end_time=create_mock_timestamp(end_time),
        links=[link1, link2]
    )

    return event


def create_mock_lineage_event_gcs(run_name: str):
    """Create a mock LineageEvent with GCS assets."""
    now = datetime.utcnow()
    start_time = now - timedelta(minutes=5)
    end_time = now

    # Create GCS source reference
    source_ref = EntityReference(
        fully_qualified_name="gs://my-bucket/data/input.csv"
    )

    # Create BigQuery target reference
    target_ref = EntityReference(
        fully_qualified_name="bigquery:test-project.raw_data.imported_table"
    )

    # Create event link
    link = EventLink(source=source_ref, target=target_ref)

    event = LineageEvent(
        name=f"{run_name}/lineageEvents/event_gcs_load",
        start_time=create_mock_timestamp(start_time),
        end_time=create_mock_timestamp(end_time),
        links=[link]
    )

    return event


def create_mock_process_with_full_hierarchy():
    """
    Create a complete mock hierarchy: Process -> Run -> LineageEvent.

    Returns:
        Tuple of (process, run, event)
    """
    process = create_mock_bigquery_process()
    run = create_mock_run(process.name)
    event = create_mock_lineage_event_simple(run.name)

    return process, run, event
