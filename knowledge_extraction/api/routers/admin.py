"""
Admin API — Pipeline runner, config, and system status.

Provides endpoints to trigger extraction/intelligence pipeline steps,
monitor job progress, and view system configuration.
"""

import asyncio
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class PipelineStep(str, Enum):
    EXTRACT_BIGQUERY = "extract_bigquery"
    EXTRACT_USAGE = "extract_usage"
    EXTRACT_DBT = "extract_dbt"
    EXTRACT_DATAPLEX = "extract_dataplex"
    RESOLVE = "resolve"
    RESOLVE_COLUMNS = "resolve_columns"
    DISCOVER = "discover"
    ENRICH_TAGS = "enrich_tags"
    ENRICH_VOCABULARY = "enrich_vocabulary"
    HEALTH_SNAPSHOT = "health_snapshot"
    VECTOR_INDEX = "vector_index"
    EMBEDDINGS = "embeddings"
    FULL_PIPELINE = "full_pipeline"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class PipelineJob(BaseModel):
    job_id: str
    step: PipelineStep
    status: JobStatus = JobStatus.PENDING
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_seconds: Optional[float] = None
    output: List[str] = Field(default_factory=list)
    error: Optional[str] = None


class RunPipelineRequest(BaseModel):
    step: PipelineStep = Field(..., description="Pipeline step to run")
    config_path: str = Field(default="config/plugins.yaml", description="Config file path")


class SystemConfig(BaseModel):
    gcp_project_id: Optional[str] = None
    neo4j_uri: str = ""
    neo4j_database: str = "neo4j"
    neo4j_connected: bool = False
    entity_count: int = 0
    relationship_count: int = 0
    config_path: str = "config/plugins.yaml"
    environment: str = "development"
    plugins: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# In-memory job store (survives for the lifetime of the process)
# ---------------------------------------------------------------------------

_jobs: Dict[str, PipelineJob] = {}


def _get_subprocess_env() -> Dict[str, str]:
    """Build environment for subprocess calls.

    Maps API config values (API_NEO4J_* prefix) to the env var names
    that config/plugins.yaml expects (NEO4J_*, GCP_PROJECT_ID).
    """
    from ..config import config

    env = os.environ.copy()
    env["NEO4J_URI"] = config.neo4j_uri
    env["NEO4J_USER"] = config.neo4j_username
    env["NEO4J_PASSWORD"] = config.neo4j_password
    env["NEO4J_DATABASE"] = config.neo4j_database
    env["GCP_PROJECT_ID"] = (
        os.environ.get("GOOGLE_CLOUD_PROJECT")
        or os.environ.get("GCP_PROJECT_ID")
        or ""
    )
    return env


def _get_neo4j_adapter():
    """Get a Neo4j adapter using current API config."""
    from knowledge_extraction.core.storage_adapter import StorageConfig
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from ..config import config

    cfg = StorageConfig(
        uri=config.neo4j_uri,
        username=config.neo4j_username,
        password=config.neo4j_password,
        database=config.neo4j_database,
        encrypted=config.neo4j_encrypted,
    )
    adapter = Neo4jAdapter(cfg)
    adapter.connect()
    return adapter


# ---------------------------------------------------------------------------
# Pipeline step implementations
# ---------------------------------------------------------------------------

def _run_step(job: PipelineJob, config_path: str):
    """Execute a pipeline step synchronously (called in a thread)."""
    adapter = None
    try:
        job.status = JobStatus.RUNNING
        job.started_at = datetime.now(timezone.utc).isoformat()
        step = job.step

        if step == PipelineStep.RESOLVE:
            _step_resolve(job, config_path)
        elif step == PipelineStep.RESOLVE_COLUMNS:
            _step_resolve_columns(job)
        elif step == PipelineStep.DISCOVER:
            _step_discover(job, config_path)
        elif step == PipelineStep.ENRICH_TAGS:
            _step_enrich_tags(job, config_path)
        elif step == PipelineStep.HEALTH_SNAPSHOT:
            _step_health_snapshot(job, config_path)
        elif step == PipelineStep.EMBEDDINGS:
            _step_embeddings(job)
        elif step == PipelineStep.EXTRACT_BIGQUERY:
            _step_extract_bigquery(job)
        elif step == PipelineStep.EXTRACT_USAGE:
            _step_extract_usage(job)
        elif step == PipelineStep.EXTRACT_DBT:
            _step_extract_dbt(job)
        elif step == PipelineStep.EXTRACT_DATAPLEX:
            _step_extract_dataplex(job)
        elif step == PipelineStep.ENRICH_VOCABULARY:
            _step_enrich_vocabulary(job)
        elif step == PipelineStep.VECTOR_INDEX:
            _step_vector_index(job)
        elif step == PipelineStep.FULL_PIPELINE:
            _step_full_pipeline(job, config_path)
        else:
            raise ValueError(f"Unknown step: {step}")

        job.status = JobStatus.COMPLETED
    except Exception as e:
        job.status = JobStatus.FAILED
        job.error = str(e)
        logger.exception(f"Pipeline step {job.step} failed: {e}")
    finally:
        job.finished_at = datetime.now(timezone.utc).isoformat()
        if job.started_at:
            start = datetime.fromisoformat(job.started_at)
            end = datetime.fromisoformat(job.finished_at)
            job.duration_seconds = round((end - start).total_seconds(), 1)


def _get_gcp_project_id() -> str:
    """Resolve GCP project ID from environment."""
    return (
        os.environ.get("GCP_PROJECT_ID")
        or os.environ.get("GOOGLE_CLOUD_PROJECT")
        or ""
    )


def _get_dbt_fixture_dir() -> str:
    """Resolve dbt fixture directory path."""
    from pathlib import Path
    # Check env var first, then fall back to fixture dir
    dbt_dir = os.environ.get("DBT_PROJECT_DIR", "")
    if dbt_dir and Path(dbt_dir).exists():
        return dbt_dir
    # Default fixture dir (works in both dev and Docker)
    candidates = [
        Path("tests/fixtures/dbt/modern_saas_analytics"),
        Path("/app/tests/fixtures/dbt/modern_saas_analytics"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    raise RuntimeError(
        "dbt project directory not found. Set DBT_PROJECT_DIR env var "
        "or ensure tests/fixtures/dbt/modern_saas_analytics exists."
    )


def _step_extract_bigquery(job: PipelineJob):
    """Extract BigQuery metadata in-process."""
    from knowledge_extraction.plugins.bigquery_extractor import (
        BigQueryExtractor, BigQueryExtractorConfig,
        AuthenticationMethod as BQAuthMethod,
    )

    project_id = _get_gcp_project_id()
    if not project_id:
        raise RuntimeError("GCP_PROJECT_ID / GOOGLE_CLOUD_PROJECT not set")

    job.output.append(f"Extracting BigQuery metadata from project {project_id}...")
    config = BigQueryExtractorConfig(
        project_id=project_id,
        auth_method=BQAuthMethod.ADC,
        datasets=["salesforce", "stripe", "segment", "zendesk",
                  "staging", "intermediate", "analytics"],
        extract_column_metadata=True,
        detect_pii=True,
    )
    extractor = BigQueryExtractor(config)
    extractor.validate_config()

    adapter = _get_neo4j_adapter()
    try:
        entities, rels = [], []
        for result in extractor.extract():
            entities.extend(result.entities)
            rels.extend(result.relationships)

        job.output.append(f"Extracted {len(entities)} entities, {len(rels)} relationships")

        if entities:
            adapter.batch_create_nodes(entities)
        if rels:
            adapter.batch_create_relationships(rels)

        job.output.append(f"Stored {len(entities)} entities, {len(rels)} relationships")
    finally:
        adapter.close()


def _step_extract_usage(job: PipelineJob):
    """Extract BigQuery usage stats, QUERIED_TOGETHER and JOINED_ON from query logs."""
    from knowledge_extraction.plugins.bigquery_usage.extractor import (
        BigQueryUsageExtractor, BigQueryUsageConfig,
    )

    project_id = _get_gcp_project_id()
    if not project_id:
        raise RuntimeError("GCP_PROJECT_ID / GOOGLE_CLOUD_PROJECT not set")

    job.output.append(f"Extracting BigQuery usage data from project {project_id}...")
    bq_region = os.environ.get("BIGQUERY_LOCATION", "us-central1")
    config = BigQueryUsageConfig(
        project_id=project_id,
        regions=[bq_region],
        window_days=90,
        parse_query_text=True,
        extract_column_usage=True,
        create_co_occurrence_relationships=True,
        min_co_occurrence=3,
        create_join_path_relationships=True,
        min_join_frequency=3,
        include_datasets=["salesforce", "stripe", "segment", "zendesk",
                          "staging", "intermediate", "analytics"],
    )
    extractor = BigQueryUsageExtractor(config)
    extractor.validate_config()

    adapter = _get_neo4j_adapter()
    try:
        entities, rels = [], []
        for result in extractor.extract():
            entities.extend(result.entities)
            rels.extend(result.relationships)

        # Count relationship types
        rel_types: dict[str, int] = {}
        for r in rels:
            rt = r.type if isinstance(r.type, str) else r.type.value
            rel_types[rt] = rel_types.get(rt, 0) + 1

        job.output.append(f"Extracted {len(entities)} entities, {len(rels)} relationships")
        for rt, count in sorted(rel_types.items()):
            job.output.append(f"  {rt}: {count}")

        if entities:
            adapter.batch_create_nodes(entities)
        if rels:
            adapter.batch_create_relationships(rels)

        job.output.append(f"Stored {len(entities)} entities, {len(rels)} relationships")
    finally:
        adapter.close()


def _step_extract_dbt(job: PipelineJob):
    """Extract dbt metadata in-process."""
    from knowledge_extraction.plugins.dbt_extractor import (
        DbtExtractor, DbtExtractorConfig,
    )
    from knowledge_extraction.core.models import EntityType

    dbt_dir = _get_dbt_fixture_dir()
    job.output.append(f"Extracting dbt metadata from {dbt_dir}...")

    config = DbtExtractorConfig(
        project_dir=dbt_dir,
        extract_column_lineage=True,
        extract_test_results=False,
        extract_semantic_layer=True,
    )
    extractor = DbtExtractor(config)
    extractor.validate_config()

    adapter = _get_neo4j_adapter()
    try:
        entities, rels = [], []
        for result in extractor.extract():
            entities.extend(result.entities)
            rels.extend(result.relationships)

        # Filter out macros to keep graph manageable
        macro_ids = {e.id for e in entities if e.type == EntityType.DBT_MACRO}
        entities = [e for e in entities if e.type != EntityType.DBT_MACRO]
        rels = [r for r in rels
                if r.source_id not in macro_ids and r.target_id not in macro_ids]

        job.output.append(f"Extracted {len(entities)} entities, {len(rels)} relationships")

        # Clear existing dbt data before reload
        result = adapter.query(
            "MATCH (n:Entity) WHERE n.source_plugin = 'DbtExtractor' "
            "DETACH DELETE n RETURN count(n) AS deleted"
        )
        deleted = result[0]["deleted"] if result else 0
        job.output.append(f"Cleared {deleted} old dbt entities")

        if entities:
            adapter.batch_create_nodes(entities)
        if rels:
            adapter.batch_create_relationships(rels)

        job.output.append(f"Stored {len(entities)} entities, {len(rels)} relationships")
    finally:
        adapter.close()


def _step_extract_dataplex(job: PipelineJob):
    """Extract Dataplex catalog metadata in-process."""
    from knowledge_extraction.plugins.dataplex_catalog_extractor import (
        DataplexCatalogExtractor, DataplexCatalogExtractorConfig,
        AuthenticationMethod,
    )

    project_id = _get_gcp_project_id()
    if not project_id:
        raise RuntimeError("GCP_PROJECT_ID / GOOGLE_CLOUD_PROJECT not set")

    job.output.append(f"Extracting Dataplex catalog from project {project_id}...")
    dataplex_region = os.environ.get("DATAPLEX_LOCATION", "us-central1")
    config = DataplexCatalogExtractorConfig(
        project_id=project_id,
        locations=[dataplex_region],
        auth_method=AuthenticationMethod.ADC,
        extract_aspects=True,
        extract_schema=True,
        enable_cross_references=True,
    )
    extractor = DataplexCatalogExtractor(config)
    extractor.validate_config()

    adapter = _get_neo4j_adapter()
    try:
        entities, rels = [], []
        for result in extractor.extract():
            entities.extend(result.entities)
            rels.extend(result.relationships)

        job.output.append(f"Extracted {len(entities)} entities, {len(rels)} relationships")

        # Clear existing dataplex data before reload
        result = adapter.query(
            "MATCH (n:Entity) WHERE n.source_plugin = 'DataplexCatalogExtractor' "
            "DETACH DELETE n RETURN count(n) AS deleted"
        )
        deleted = result[0]["deleted"] if result else 0
        job.output.append(f"Cleared {deleted} old Dataplex entities")

        if entities:
            adapter.batch_create_nodes(entities)
        if rels:
            adapter.batch_create_relationships(rels)

        job.output.append(f"Stored {len(entities)} entities, {len(rels)} relationships")
    finally:
        adapter.close()


def _step_resolve(job: PipelineJob, config_path: str):
    """Entity resolution — cross-system SAME_AS links."""
    import subprocess
    result = subprocess.run(
        ["knowledge-extract", "-c", config_path, "resolve", "--rule", "all"],
        capture_output=True, text=True, timeout=300, env=_get_subprocess_env(),
    )
    job.output.extend(result.stdout.strip().split("\n") if result.stdout.strip() else [])
    if result.returncode != 0:
        raise RuntimeError(f"Resolution failed: {result.stderr[-500:] if result.stderr else 'unknown error'}")


def _step_resolve_columns(job: PipelineJob):
    """Column-level resolution (dbt_source→BQ + column matching)."""
    adapter = _get_neo4j_adapter()
    try:
        from knowledge_extraction.resolution.rules.column_resolution import run_column_resolution
        r = run_column_resolution(adapter)
        job.output.append(f"Source-table links: {r.source_table_links_created}")
        job.output.append(f"Column links: {r.column_links_created}")
    finally:
        adapter.close()


def _step_discover(job: PipelineJob, config_path: str):
    """Relationship discovery — co-occurrence patterns."""
    import subprocess
    result = subprocess.run(
        ["knowledge-extract", "-c", config_path, "discover", "--strategy", "co_occurrence"],
        capture_output=True, text=True, timeout=300, env=_get_subprocess_env(),
    )
    job.output.extend(result.stdout.strip().split("\n") if result.stdout.strip() else [])
    if result.returncode != 0:
        raise RuntimeError(f"Discovery failed: {result.stderr[-500:] if result.stderr else 'unknown error'}")


def _step_enrich_tags(job: PipelineJob, config_path: str):
    """Tag seeding + propagation along lineage."""
    import subprocess
    result = subprocess.run(
        ["knowledge-extract", "-c", config_path, "enrich", "--strategy", "tags"],
        capture_output=True, text=True, timeout=300, env=_get_subprocess_env(),
    )
    job.output.extend(result.stdout.strip().split("\n") if result.stdout.strip() else [])
    if result.returncode != 0:
        raise RuntimeError(f"Tag enrichment failed: {result.stderr[-500:] if result.stderr else 'unknown error'}")


def _step_enrich_vocabulary(job: PipelineJob):
    """Vocabulary enrichment — LLM-based alias generation."""
    adapter = _get_neo4j_adapter()
    try:
        from knowledge_extraction.enrichment.vocabulary_enricher import VocabularyEnricher
        from knowledge_extraction.llm.providers.google import GoogleClient
        from knowledge_extraction.llm.models import LLMModel

        llm_client = GoogleClient()
        enricher = VocabularyEnricher(adapter, llm_client, model=LLMModel.GEMINI_FLASH_LITE)

        loop = asyncio.new_event_loop()
        result = loop.run_until_complete(enricher.enrich_all())
        loop.close()

        job.output.append(f"Tables enriched: {result.tables_enriched}")
        job.output.append(f"Columns enriched: {result.columns_enriched}")
        job.output.append(f"Aliases generated: {result.total_aliases_generated}")
        job.output.append(f"Duration: {result.duration_seconds:.1f}s")
    finally:
        adapter.close()


def _step_vector_index(job: PipelineJob):
    """Ensure semantic vector index exists in Neo4j for embedding search."""
    from neo4j import GraphDatabase
    from ..config import config

    driver = GraphDatabase.driver(
        config.neo4j_uri,
        auth=(config.neo4j_username, config.neo4j_password),
    )
    try:
        with driver.session(database=config.neo4j_database) as session:
            existing = session.run(
                "SHOW INDEXES WHERE name = 'semantic_embedding_index'"
            ).data()
            if existing and existing[0].get("state") == "ONLINE":
                job.output.append("Vector index already ONLINE")
                return

            job.output.append("Creating semantic vector index...")
            session.run(
                "CALL db.index.vector.createNodeIndex("
                "'semantic_embedding_index', 'Entity', 'semantic_embedding', 768, 'cosine')"
            )
            # Wait for index to come online (max 60s)
            for _ in range(30):
                r = session.run(
                    "SHOW INDEXES WHERE name = 'semantic_embedding_index'"
                ).data()
                state = r[0].get("state") if r else "unknown"
                if state == "ONLINE":
                    job.output.append("Vector index ONLINE")
                    return
                time.sleep(2)
            job.output.append("WARNING: Vector index created but not yet ONLINE")
    finally:
        driver.close()


def _step_health_snapshot(job: PipelineJob, config_path: str):
    """Take a graph health snapshot."""
    import subprocess
    result = subprocess.run(
        ["knowledge-extract", "-c", config_path, "snapshot"],
        capture_output=True, text=True, timeout=120, env=_get_subprocess_env(),
    )
    job.output.extend(result.stdout.strip().split("\n") if result.stdout.strip() else [])
    if result.returncode != 0:
        raise RuntimeError(f"Snapshot failed: {result.stderr[-500:] if result.stderr else 'unknown error'}")


def _step_embeddings(job: PipelineJob):
    """Generate embeddings for entities missing them."""
    adapter = _get_neo4j_adapter()
    try:
        from knowledge_extraction.embeddings.dual_engine import DualEmbeddingEngine
        from knowledge_extraction.embeddings.models import EmbeddingConfig

        results = adapter.query(
            "MATCH (e:Entity) WHERE e.semantic_embedding IS NULL RETURN e.id AS id"
        )
        entity_ids = [r["id"] for r in results if r.get("id")]

        if not entity_ids:
            job.output.append("All entities already have embeddings")
            return

        job.output.append(f"Generating embeddings for {len(entity_ids)} entities...")
        engine = DualEmbeddingEngine(adapter, EmbeddingConfig(), use_mock_gemini=False)

        loop = asyncio.new_event_loop()
        batch_size = 50
        generated = 0
        for i in range(0, len(entity_ids), batch_size):
            batch = entity_ids[i:i + batch_size]
            try:
                loop.run_until_complete(engine.generate_embeddings(batch, store=True))
                generated += len(batch)
                job.output.append(f"Progress: {generated}/{len(entity_ids)}")
            except Exception as e:
                job.output.append(f"Batch {i // batch_size + 1} failed: {e}")
        loop.close()

        job.output.append(f"Done: {generated} embeddings generated")
    finally:
        adapter.close()


def _step_full_pipeline(job: PipelineJob, config_path: str):
    """Run the full daily intelligence pipeline."""
    steps = [
        # 1. Extract raw data into the graph
        ("Extract BigQuery", PipelineStep.EXTRACT_BIGQUERY),
        ("Extract dbt", PipelineStep.EXTRACT_DBT),
        ("Extract Dataplex", PipelineStep.EXTRACT_DATAPLEX),
        # 2. Link entities across source systems
        ("Entity Resolution", PipelineStep.RESOLVE),
        ("Column Resolution", PipelineStep.RESOLVE_COLUMNS),
        # 3. Usage & relationship discovery
        ("Usage Extraction", PipelineStep.EXTRACT_USAGE),
        ("Relationship Discovery", PipelineStep.DISCOVER),
        # 4. Enrichment
        ("Tag Enrichment", PipelineStep.ENRICH_TAGS),
        ("Vocabulary Enrichment", PipelineStep.ENRICH_VOCABULARY),
        # 5. Metrics & search infrastructure
        ("Health Snapshot", PipelineStep.HEALTH_SNAPSHOT),
        ("Vector Index", PipelineStep.VECTOR_INDEX),
        ("Embeddings", PipelineStep.EMBEDDINGS),
    ]
    for label, step in steps:
        job.output.append(f"--- {label} ---")
        sub = PipelineJob(job_id=f"{job.job_id}_sub", step=step)
        try:
            _run_step(sub, config_path)
            job.output.extend(sub.output)
            if sub.status == JobStatus.FAILED:
                job.output.append(f"WARNING: {label} failed: {sub.error}")
        except Exception as e:
            job.output.append(f"WARNING: {label} failed: {e}")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/config", response_model=SystemConfig)
async def get_system_config():
    """Get current system configuration and status."""
    from ..config import config

    neo4j_connected = False
    entity_count = 0
    relationship_count = 0
    plugins = []

    # Check Neo4j connectivity
    try:
        adapter = _get_neo4j_adapter()
        result = adapter.query("MATCH (e:Entity) RETURN count(e) AS cnt")
        entity_count = result[0]["cnt"] if result else 0
        result = adapter.query(
            "MATCH ()-[r]->() RETURN count(r) AS cnt"
        )
        relationship_count = result[0]["cnt"] if result else 0
        neo4j_connected = True
        adapter.close()
    except Exception as e:
        logger.warning(f"Neo4j connection check failed: {e}")

    # Load plugin list from config
    try:
        import yaml
        config_path = "config/plugins.yaml"
        if os.path.exists(config_path):
            with open(config_path) as f:
                raw = os.path.expandvars(f.read())
                cfg = yaml.safe_load(raw)
            plugins = [
                p.get("name", "unknown")
                for p in cfg.get("plugins", [])
                if p.get("enabled", True)
            ]
    except Exception:
        pass

    return SystemConfig(
        gcp_project_id=os.environ.get("GOOGLE_CLOUD_PROJECT")
        or os.environ.get("GCP_PROJECT_ID"),
        neo4j_uri=config.neo4j_uri,
        neo4j_database=config.neo4j_database,
        neo4j_connected=neo4j_connected,
        entity_count=entity_count,
        relationship_count=relationship_count,
        config_path="config/plugins.yaml",
        environment=config.environment,
        plugins=plugins,
    )


@router.get("/pipeline/steps")
async def list_pipeline_steps():
    """List available pipeline steps with descriptions."""
    return [
        {"id": "extract_bigquery", "name": "Extract BigQuery", "group": "extract", "description": "Extract metadata from BigQuery datasets, tables, views, and columns"},
        {"id": "extract_usage", "name": "Extract Usage", "group": "extract", "description": "Extract query logs from INFORMATION_SCHEMA — creates QUERIED_TOGETHER and JOINED_ON edges"},
        {"id": "extract_dbt", "name": "Extract dbt", "group": "extract", "description": "Extract metadata from dbt manifest (models, sources, columns, tests)"},
        {"id": "extract_dataplex", "name": "Extract Dataplex", "group": "extract", "description": "Extract catalog entries, glossaries, and lineage from Dataplex"},
        {"id": "resolve", "name": "Entity Resolution", "group": "intelligence", "description": "Create SAME_AS links across source systems (BigQuery↔dbt↔Dataplex)"},
        {"id": "resolve_columns", "name": "Column Resolution", "group": "intelligence", "description": "Link columns across SAME_AS-linked parent tables"},
        {"id": "discover", "name": "Relationship Discovery", "group": "intelligence", "description": "Discover co-occurrence and pattern-based relationships"},
        {"id": "enrich_tags", "name": "Tag Enrichment", "group": "intelligence", "description": "Seed tags from column patterns and propagate along lineage"},
        {"id": "enrich_vocabulary", "name": "Vocabulary Enrichment", "group": "intelligence", "description": "Generate LLM-based aliases and search questions"},
        {"id": "health_snapshot", "name": "Health Snapshot", "group": "intelligence", "description": "Record graph quality score and density metrics"},
        {"id": "vector_index", "name": "Vector Index", "group": "intelligence", "description": "Ensure Neo4j semantic vector index exists for embedding search"},
        {"id": "embeddings", "name": "Generate Embeddings", "group": "intelligence", "description": "Generate Vertex AI embeddings for semantic search"},
        {"id": "full_pipeline", "name": "Full Pipeline", "group": "pipeline", "description": "Run all intelligence steps: resolve → discover → enrich → health → embeddings"},
    ]


@router.post("/pipeline/run", response_model=PipelineJob)
async def run_pipeline_step(request: RunPipelineRequest):
    """Trigger a pipeline step. Returns immediately with a job ID for polling."""
    # Check if a job with same step is already running
    for j in _jobs.values():
        if j.step == request.step and j.status == JobStatus.RUNNING:
            raise HTTPException(400, f"Step '{request.step}' is already running (job {j.job_id})")

    job = PipelineJob(
        job_id=f"job_{uuid.uuid4().hex[:8]}",
        step=request.step,
    )
    _jobs[job.job_id] = job

    # Run in background thread (pipeline steps are blocking/synchronous)
    loop = asyncio.get_event_loop()
    loop.run_in_executor(None, _run_step, job, request.config_path)

    return job


@router.get("/pipeline/jobs", response_model=List[PipelineJob])
async def list_jobs():
    """List all pipeline jobs (most recent first)."""
    jobs = sorted(_jobs.values(), key=lambda j: j.started_at or "", reverse=True)
    return jobs[:50]


@router.get("/pipeline/jobs/{job_id}", response_model=PipelineJob)
async def get_job(job_id: str):
    """Get status of a specific pipeline job."""
    if job_id not in _jobs:
        raise HTTPException(404, f"Job '{job_id}' not found")
    return _jobs[job_id]
