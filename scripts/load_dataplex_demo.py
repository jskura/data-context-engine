#!/usr/bin/env python3
"""
Load demo data into Neo4j and enrich the graph.

Full pipeline:
  1. Extract dbt data (models, sources, columns, semantic layer: metrics, dimensions, measures)
  2. Load Dataplex glossary terms and catalog entries
  3. Run entity resolution (SAME_AS cross-system links)
  4. Run relationship discovery (co-occurrence)
  5. Take health snapshot

Idempotent: clears existing entities before loading.

Usage:
    python3 scripts/load_dataplex_demo.py [--skip-enrich]
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

from knowledge_extraction.core.models import (
    EntityType,
    ExtractedEntity,
    ExtractedRelationship,
    RelationshipType,
)
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FIXTURES_DIR = Path(__file__).parent.parent / "tests" / "fixtures" / "dataplex"
GLOSSARY_FILE = FIXTURES_DIR / "demo_glossary.json"
CATALOG_FILE = FIXTURES_DIR / "demo_catalog_entries.json"

PROJECT = os.environ.get("GCP_PROJECT_ID", "jsk-dataplex-demo-380508")
LOCATION = os.environ.get("DATAPLEX_LOCATION", "us-central1")

GLOSSARY_SOURCE_PLUGIN = "DataplexGlossaryExtractor"
CATALOG_SOURCE_PLUGIN = "DataplexCatalogExtractor"


# ---------------------------------------------------------------------------
# ID helpers (match real extractor ID formats)
# ---------------------------------------------------------------------------

def glossary_id(glossary_resource_name: str) -> str:
    """dataplex:glossary:test-project/us-central1/saas-analytics-glossary"""
    parts = glossary_resource_name.split("/")
    proj = parts[parts.index("projects") + 1]
    loc = parts[parts.index("locations") + 1]
    gid = parts[parts.index("glossaries") + 1]
    return f"dataplex:glossary:{proj}/{loc}/{gid}"


def category_id(category_resource_name: str) -> str:
    """dataplex:category:test-project/us-central1/saas-analytics-glossary/customer-metrics"""
    parts = category_resource_name.split("/")
    proj = parts[parts.index("projects") + 1]
    loc = parts[parts.index("locations") + 1]
    gid = parts[parts.index("glossaries") + 1]
    cid = parts[parts.index("categories") + 1]
    return f"dataplex:category:{proj}/{loc}/{gid}/{cid}"


def term_id(term_resource_name: str) -> str:
    """dataplex:term:test-project/us-central1/saas-analytics-glossary/customer-lifetime-value"""
    parts = term_resource_name.split("/")
    proj = parts[parts.index("projects") + 1]
    loc = parts[parts.index("locations") + 1]
    gid = parts[parts.index("glossaries") + 1]
    tid = parts[parts.index("terms") + 1]
    return f"dataplex:term:{proj}/{loc}/{gid}/{tid}"


def catalog_entry_id(table_fqn: str) -> str:
    """dataplex_entry:jsk-dataplex-demo-380508.jsk-dataplex-demo-380508.salesforce.accounts"""
    # table_fqn like 'bigquery:jsk-dataplex-demo-380508.salesforce.accounts'
    table_part = table_fqn.replace("bigquery:", "")
    return f"dataplex_entry:{PROJECT}.{table_part}"


DBT_FIXTURE_DIR = str(
    Path(__file__).parent.parent / "tests" / "fixtures" / "dbt" / "modern_saas_analytics"
)


def load_dbt_data(adapter):
    """Run DbtExtractor against modern_saas_analytics fixture and store results.

    Returns (entities, relationships) from the extraction.
    """
    from knowledge_extraction.plugins.dbt_extractor import (
        DbtExtractor,
        DbtExtractorConfig,
    )

    print(f"Running DbtExtractor on {DBT_FIXTURE_DIR}...")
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

    print(f"  Extracted {len(entities)} entities, {len(rels)} relationships")

    # Clear existing dbt data
    print("  Clearing existing DbtExtractor entities...")
    adapter.query(
        "MATCH (n:Entity) WHERE n.source_plugin = 'DbtExtractor' DETACH DELETE n RETURN count(n) AS deleted",
    )

    adapter.batch_create_nodes(entities)
    adapter.batch_create_relationships(rels)
    print(f"  Stored {len(entities)} dbt entities")

    return entities, rels


def aspect_id(entry_id: str, aspect_key: str) -> str:
    return f"{entry_id}:aspect:{aspect_key}"


# ---------------------------------------------------------------------------
# Build glossary entities + relationships
# ---------------------------------------------------------------------------

def build_glossary_data(data: dict):
    """Build entities and relationships from demo_glossary.json."""
    entities = []
    relationships = []
    now = datetime.now(timezone.utc).isoformat()

    # -- Glossary entity --
    g = data["glossary"]
    g_id = glossary_id(g["name"])
    entities.append(ExtractedEntity(
        id=g_id,
        type=EntityType.GLOSSARY,
        source_plugin=GLOSSARY_SOURCE_PLUGIN,
        properties={
            "name": g["name"],
            "display_name": g["display_name"],
            "description": g["description"],
            "overview": g.get("overview", ""),
            "project_id": PROJECT,
            "location": LOCATION,
        },
        metadata={"extraction_timestamp": now},
    ))

    # -- Categories --
    cat_id_map = {}  # resource_name -> entity_id
    for cat in data["categories"]:
        c_id = category_id(cat["name"])
        cat_id_map[cat["name"]] = c_id
        entities.append(ExtractedEntity(
            id=c_id,
            type=EntityType.GLOSSARY_CATEGORY,
            source_plugin=GLOSSARY_SOURCE_PLUGIN,
            properties={
                "name": cat["name"],
                "display_name": cat["display_name"],
                "description": cat["description"],
                "overview": cat.get("overview", ""),
                "parent_glossary": g["name"],
            },
            metadata={"extraction_timestamp": now},
        ))
        # Glossary CONTAINS Category
        relationships.append(ExtractedRelationship(
            source_id=g_id,
            target_id=c_id,
            type=RelationshipType.CONTAINS,
            properties={"relationship_type": "glossary_category_containment"},
            confidence=1.0,
        ))

    # -- Terms --
    term_id_map = {}  # resource_name -> entity_id
    for t in data["terms"]:
        t_id = term_id(t["name"])
        term_id_map[t["name"]] = t_id

        # Extract human-readable synonym text from resource names
        synonym_refs = t.get("synonyms", [])
        synonym_texts = [ref.split("/terms/")[-1].replace("_", " ") for ref in synonym_refs]

        entities.append(ExtractedEntity(
            id=t_id,
            type=EntityType.GLOSSARY_TERM,
            source_plugin=GLOSSARY_SOURCE_PLUGIN,
            properties={
                "name": t["name"],
                "display_name": t["display_name"],
                "description": t["description"],
                "overview": t.get("overview", ""),
                "parent_glossary": g["name"],
                "parent_category": t.get("parent_category"),
                "contacts": json.dumps(t.get("contacts", [])),
                "synonyms": ", ".join(synonym_texts) if synonym_texts else "",
                "synonym_count": len(synonym_refs),
                "related_term_count": len(t.get("related_terms", [])),
                "definition_link_count": 1 if t.get("defines_target") else 0,
            },
            metadata={"extraction_timestamp": now},
        ))

        # CATEGORIZED_IN
        parent_cat = t.get("parent_category")
        if parent_cat and parent_cat in cat_id_map:
            relationships.append(ExtractedRelationship(
                source_id=t_id,
                target_id=cat_id_map[parent_cat],
                type=RelationshipType.CATEGORIZED_IN,
                properties={},
                confidence=1.0,
            ))

        # Category CONTAINS Term
        if parent_cat and parent_cat in cat_id_map:
            relationships.append(ExtractedRelationship(
                source_id=cat_id_map[parent_cat],
                target_id=t_id,
                type=RelationshipType.CONTAINS,
                properties={"relationship_type": "category_term_containment"},
                confidence=1.0,
            ))

        # DEFINES -> BigQuery table
        defines_target = t.get("defines_target")
        if defines_target:
            relationships.append(ExtractedRelationship(
                source_id=t_id,
                target_id=defines_target,
                type=RelationshipType.DEFINES,
                properties={"link_type": "definition"},
                confidence=0.85,
            ))

    # -- Synonym entities for non-existent synonym targets --
    seen_synonym_ids = set()
    for t in data["terms"]:
        t_id = term_id_map[t["name"]]
        for syn_ref in t.get("synonyms", []):
            if syn_ref in term_id_map:
                continue  # Target exists as a real term — handled by synonym_pairs
            syn_slug = syn_ref.split("/terms/")[-1]
            syn_id = f"glossary_synonym:{syn_slug}"

            if syn_id not in seen_synonym_ids:
                seen_synonym_ids.add(syn_id)
                syn_display = syn_slug.replace("_", " ").title()
                entities.append(ExtractedEntity(
                    id=syn_id,
                    type=EntityType.GLOSSARY_TERM,
                    source_plugin=GLOSSARY_SOURCE_PLUGIN,
                    properties={
                        "name": syn_ref,
                        "display_name": syn_display,
                        "description": f"Synonym for {t['display_name']}. {t['description']}",
                        "is_synonym": True,
                        "synonym_of": t["display_name"],
                        "parent_glossary": g["name"],
                    },
                    metadata={"extraction_timestamp": now},
                ))

            # SYNONYM_OF relationship (always create, even if entity was seen for another term)
            relationships.append(ExtractedRelationship(
                source_id=syn_id,
                target_id=t_id,
                type=RelationshipType.SYNONYM_OF,
                properties={"link_type": "synonym", "bidirectional": True},
                confidence=0.9,
            ))

    # -- Synonym pairs (deduplicated) --
    for pair in data.get("synonym_pairs", []):
        a_id = term_id_map.get(pair["term_a"])
        b_id = term_id_map.get(pair["term_b"])
        if a_id and b_id:
            relationships.append(ExtractedRelationship(
                source_id=a_id,
                target_id=b_id,
                type=RelationshipType.SYNONYM_OF,
                properties={"link_type": "synonym", "bidirectional": True},
                confidence=0.9,
            ))

    # -- Related term pairs --
    for pair in data.get("related_pairs", []):
        a_id = term_id_map.get(pair["term_a"])
        b_id = term_id_map.get(pair["term_b"])
        if a_id and b_id:
            relationships.append(ExtractedRelationship(
                source_id=a_id,
                target_id=b_id,
                type=RelationshipType.RELATED_TO,
                properties={"link_type": "related", "bidirectional": True},
                confidence=0.75,
            ))

    return entities, relationships


# ---------------------------------------------------------------------------
# Build catalog entities + relationships
# ---------------------------------------------------------------------------

def build_catalog_data(data: dict):
    """Build entities and relationships from demo_catalog_entries.json."""
    entities = []
    relationships = []
    now = datetime.now(timezone.utc).isoformat()

    for entry in data["entries"]:
        bq_table_id = entry["bigquery_table_id"]
        e_id = catalog_entry_id(bq_table_id)

        # -- Catalog Entry entity --
        entities.append(ExtractedEntity(
            id=e_id,
            type=EntityType.CATALOG_ENTRY,
            source_plugin=CATALOG_SOURCE_PLUGIN,
            properties={
                "name": entry["name"],
                "entry_type": entry["entry_type"],
                "display_name": entry["display_name"],
                "description": entry["description"],
                "fully_qualified_name": entry["fully_qualified_name"],
                "entry_source": json.dumps({
                    "resource": f"//bigquery.googleapis.com/projects/{PROJECT}/datasets/{bq_table_id.replace('bigquery:', '').replace('.', '/tables/', 1).replace('.', '/', 1)}",
                    "system": "BIGQUERY",
                    "platform": "Google Cloud",
                    "display_name": entry["display_name"],
                    "description": entry["description"],
                }),
            },
            metadata={"extraction_timestamp": now},
        ))

        # -- SAME_AS -> existing BigQuery entity --
        relationships.append(ExtractedRelationship(
            source_id=e_id,
            target_id=bq_table_id,
            type=RelationshipType.SAME_AS,
            properties={"canonical_id": bq_table_id},
            confidence=0.95,
        ))

        # -- Aspects --
        for aspect_key, aspect_data in entry.get("aspects", {}).items():
            a_id = aspect_id(e_id, aspect_key)

            entities.append(ExtractedEntity(
                id=a_id,
                type=EntityType.ASPECT,
                source_plugin=CATALOG_SOURCE_PLUGIN,
                properties={
                    "aspect_key": aspect_key,
                    "aspect_type": f"projects/{PROJECT}/locations/{LOCATION}/aspectTypes/{aspect_key}",
                    "data": json.dumps(aspect_data),
                },
                metadata={"extraction_timestamp": now},
            ))

            # HAS_ASPECT
            relationships.append(ExtractedRelationship(
                source_id=e_id,
                target_id=a_id,
                type=RelationshipType.HAS_ASPECT,
                properties={"aspect_key": aspect_key},
                confidence=1.0,
            ))

    return entities, relationships


# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "knowledge_graph_password")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")


def connect_neo4j():
    """Create and connect a Neo4jAdapter."""
    config = StorageConfig(
        uri=NEO4J_URI,
        username=NEO4J_USER,
        password=NEO4J_PASSWORD,
        database=NEO4J_DATABASE,
        max_connection_pool_size=10,
        connection_timeout=10,
        encrypted=False,
    )
    adapter = Neo4jAdapter(config)
    adapter.connect()
    return adapter


# ---------------------------------------------------------------------------
# Load and store
# ---------------------------------------------------------------------------

def load_and_store():
    """Extract from fixtures and store in Neo4j (steps 1-4)."""
    # Load env
    env_file = Path(__file__).parent.parent / ".env.test"
    if env_file.exists():
        load_dotenv(env_file)

    print(f"Connecting to Neo4j at {NEO4J_URI} (database={NEO4J_DATABASE})...")
    adapter = connect_neo4j()

    try:
        # Step 1: Clear existing Dataplex demo data
        print("\n=== Step 1: Clear existing Dataplex demo data ===")
        result = adapter.query(
            "MATCH (n:Entity) WHERE n.source_plugin IN $plugins DETACH DELETE n RETURN count(n) AS deleted",
            {"plugins": [GLOSSARY_SOURCE_PLUGIN, CATALOG_SOURCE_PLUGIN]},
        )
        deleted = result[0]["deleted"] if result else 0
        print(f"  Deleted {deleted} existing entities")

        # Step 2: Load dbt data (creates dbt source + model entities that BQ/glossary link to)
        print("\n=== Step 2: Extract and load dbt data ===")
        dbt_entities, dbt_rels = load_dbt_data(adapter)

        # Step 3: Load glossary data
        print(f"\n=== Step 3: Load glossary data ===")
        with open(GLOSSARY_FILE) as f:
            glossary_data = json.load(f)
        g_entities, g_rels = build_glossary_data(glossary_data)

        # Step 4: Load catalog data
        print(f"\n=== Step 4: Load catalog data ===")
        with open(CATALOG_FILE) as f:
            catalog_data = json.load(f)
        c_entities, c_rels = build_catalog_data(catalog_data)

        # Store all entities then relationships
        all_entities = g_entities + c_entities
        all_rels = g_rels + c_rels

        print(f"Storing {len(all_entities)} Dataplex entities...")
        adapter.batch_create_nodes(all_entities)

        print(f"Storing {len(all_rels)} relationships...")
        adapter.batch_create_relationships(all_rels)

        # Print summary
        entity_counts = Counter(e.type for e in all_entities)
        rel_counts = Counter(r.type for r in all_rels)

        print(f"\n--- Extraction Summary ---")
        dbt_entity_counts = Counter(e.type for e in dbt_entities)
        print(f"dbt entities:      {len(dbt_entities)}")
        for etype, count in sorted(dbt_entity_counts.items(), key=lambda x: -x[1]):
            etype_name = etype.value if hasattr(etype, "value") else str(etype)
            print(f"  {etype_name}: {count}")
        print(f"Dataplex entities: {len(all_entities)}")
        for etype, count in sorted(entity_counts.items(), key=lambda x: -x[1]):
            etype_name = etype.value if hasattr(etype, "value") else str(etype)
            print(f"  {etype_name}: {count}")
        print(f"Relationships:     {len(all_rels) + len(dbt_rels)}")

    finally:
        adapter.close()

    print("\nDone — extraction and storage complete.")


def run_entity_resolution(adapter):
    """Run entity resolution to create SAME_AS cross-system links."""
    from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter
    from knowledge_extraction.resolution.rules.factory import create_default_engine

    async_storage = AsyncNeo4jAdapter(adapter)
    engine = create_default_engine(async_storage)
    result = asyncio.run(engine.resolve(dry_run=False))
    print(f"  Entities processed: {result.entities_processed}")
    print(f"  Pairs compared:     {result.pairs_compared}")
    print(f"  Matches found:      {result.matches_found}")
    print(f"  Auto-merged:        {result.auto_merged}")
    if result.errors:
        print(f"  Errors:             {len(result.errors)}")
    return result


def run_relationship_discovery(adapter):
    """Run relationship discovery (co-occurrence)."""
    from knowledge_extraction.discovery.engine import RelationshipDiscoveryEngine
    from knowledge_extraction.discovery.config import DiscoveryConfig
    from knowledge_extraction.discovery.strategies.co_occurrence import (
        CoOccurrenceStrategy,
    )
    from knowledge_extraction.discovery.collectors import SchemaCollector

    config = DiscoveryConfig(
        min_confidence=0.5,
        enabled_strategies=["co_occurrence"],
        dry_run=False,
    )
    engine = RelationshipDiscoveryEngine(storage=adapter, config=config)
    engine.add_collector(SchemaCollector(adapter))
    engine.add_strategy(CoOccurrenceStrategy())

    result = asyncio.run(engine.discover(dry_run=False))
    print(f"  Entities analyzed:  {result.entities_analyzed}")
    print(f"  Discovered:         {result.relationships_discovered}")
    print(f"  Created:            {result.relationships_created}")
    print(f"  Updated:            {result.relationships_updated}")
    if result.discoveries_by_strategy:
        for strategy, count in result.discoveries_by_strategy.items():
            print(f"    {strategy}: {count}")
    if result.errors:
        print(f"  Errors:             {len(result.errors)}")
    return result


def run_column_resolution_step(adapter):
    """Run column-level entity resolution (dbt_source→BQ table + column matching)."""
    from knowledge_extraction.resolution.rules.column_resolution import run_column_resolution

    result = run_column_resolution(adapter)
    print(f"  Source-table links: {result.source_table_links_created}")
    print(f"  Column links:      {result.column_links_created}")
    if result.errors:
        print(f"  Errors:            {len(result.errors)}")
    return result


def take_health_snapshot(adapter):
    """Take a graph health snapshot."""
    from knowledge_extraction.metrics import SnapshotManager

    mgr = SnapshotManager(adapter)
    result = mgr.take_snapshot()
    quality = result.get("quality_score", 0)
    print(f"  Quality score: {quality}/100")
    print(f"  Entities:      {result.get('total_entities', 0)}")
    print(f"  Relationships: {result.get('total_relationships', 0)}")
    print(f"  Orphans:       {result.get('orphan_count', 0)}")
    return result


def main():
    parser = argparse.ArgumentParser(description="Load demo data and enrich graph")
    parser.add_argument(
        "--skip-enrich", action="store_true",
        help="Skip enrichment (entity resolution, discovery, health snapshot)",
    )
    args = parser.parse_args()

    # Run extraction + storage (original main logic)
    load_and_store()

    if args.skip_enrich:
        print("\nSkipping enrichment (--skip-enrich).")
        return

    # Reconnect for enrichment steps
    adapter = connect_neo4j()

    try:
        print("\n=== Step 5: Entity Resolution ===")
        run_entity_resolution(adapter)

        print("\n=== Step 5b: Column-Level Resolution ===")
        run_column_resolution_step(adapter)

        print("\n=== Step 6: Relationship Discovery ===")
        run_relationship_discovery(adapter)

        print("\n=== Step 7: Health Snapshot ===")
        take_health_snapshot(adapter)
    finally:
        adapter.close()

    print("\nDone — full pipeline complete.")


if __name__ == "__main__":
    main()
