#!/usr/bin/env python3
"""
Load synthetic Dataplex demo data into Neo4j.

Creates glossary terms, catalog entries with aspects, and all relationships
matching what the real DataplexGlossaryExtractor and DataplexCatalogExtractor
would produce. Idempotent: clears existing Dataplex entities before loading.

Usage:
    python3 scripts/load_dataplex_demo.py
"""

import json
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

PROJECT = "test-project"
LOCATION = "us-central1"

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
    """dataplex_entry:test-project.raw_data.salesforce.accounts"""
    # table_fqn like 'bigquery:raw_data.salesforce.accounts'
    table_part = table_fqn.replace("bigquery:", "")
    return f"dataplex_entry:{PROJECT}.{table_part}"


# Source database/schema mapping from dbt _sources.yml
SOURCE_SCHEMAS = {
    "sfdc": ("raw_data", "salesforce"),
    "stripe": ("raw_data", "stripe"),
    "segment": ("raw_data", "segment"),
    "zendesk": ("raw_data", "zendesk"),
}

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


def build_bq_simulation_entities():
    """Create simulated BigQuery TABLE entities for the 15 dbt source tables.

    These are the target nodes for DEFINES (glossary->table) and
    SAME_AS (catalog_entry->table) relationships.
    Matches the pattern from conftest_graph_e2e._build_bq_entities.
    """
    entities = []
    now = datetime.now(timezone.utc).isoformat()

    for source_name, table_name in SOURCE_TABLES:
        database, schema = SOURCE_SCHEMAS[source_name]
        bq_id = f"bigquery:{database}.{schema}.{table_name}"

        entities.append(ExtractedEntity(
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
            metadata={"extraction_timestamp": now},
        ))

    return entities


def aspect_id(entry_id: str, aspect_key: str) -> str:
    """dataplex_aspect:test-project.raw_data.salesforce.accounts:data-quality"""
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
                "synonym_count": len(t.get("synonyms", [])),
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
# Main
# ---------------------------------------------------------------------------

def main():
    # Load env
    env_file = Path(__file__).parent.parent / ".env.test"
    if env_file.exists():
        load_dotenv(env_file)

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "knowledge_graph_password")
    database = os.getenv("NEO4J_DATABASE", "neo4j")

    print(f"Connecting to Neo4j at {uri} (database={database})...")

    config = StorageConfig(
        uri=uri,
        username=user,
        password=password,
        database=database,
        max_connection_pool_size=10,
        connection_timeout=10,
        encrypted=False,
    )
    adapter = Neo4jAdapter(config)
    adapter.connect()

    # Step 1: Clear existing Dataplex demo data
    print("Clearing existing Dataplex demo entities...")
    result = adapter.query(
        "MATCH (n:Entity) WHERE n.source_plugin IN $plugins DETACH DELETE n RETURN count(n) AS deleted",
        {"plugins": [GLOSSARY_SOURCE_PLUGIN, CATALOG_SOURCE_PLUGIN]},
    )
    deleted = result[0]["deleted"] if result else 0
    print(f"  Deleted {deleted} existing entities")

    # Step 2: Ensure simulated BigQuery table entities exist (DEFINES/SAME_AS targets)
    bq_entities = build_bq_simulation_entities()
    print(f"Upserting {len(bq_entities)} simulated BigQuery table entities...")
    adapter.batch_create_nodes(bq_entities)

    # Step 3: Load glossary data
    print(f"Loading glossary from {GLOSSARY_FILE}...")
    with open(GLOSSARY_FILE) as f:
        glossary_data = json.load(f)
    g_entities, g_rels = build_glossary_data(glossary_data)

    # Step 4: Load catalog data
    print(f"Loading catalog entries from {CATALOG_FILE}...")
    with open(CATALOG_FILE) as f:
        catalog_data = json.load(f)
    c_entities, c_rels = build_catalog_data(catalog_data)

    # Step 5: Store all entities then relationships
    all_entities = g_entities + c_entities
    all_rels = g_rels + c_rels

    print(f"Storing {len(all_entities)} Dataplex entities...")
    adapter.batch_create_nodes(all_entities)

    print(f"Storing {len(all_rels)} relationships...")
    adapter.batch_create_relationships(all_rels)

    # Step 6: Print summary
    entity_counts = Counter(e.type for e in all_entities)
    entity_counts[EntityType.TABLE] = entity_counts.get(EntityType.TABLE, 0) + len(bq_entities)
    rel_counts = Counter(r.type for r in all_rels)

    print("\n=== Summary ===")
    print(f"Total entities: {len(all_entities)}")
    for etype, count in sorted(entity_counts.items(), key=lambda x: -x[1]):
        etype_name = etype.value if hasattr(etype, "value") else str(etype)
        print(f"  {etype_name}: {count}")

    print(f"\nTotal relationships: {len(all_rels)}")
    for rtype, count in sorted(rel_counts.items(), key=lambda x: -x[1]):
        rtype_name = rtype.value if hasattr(rtype, "value") else str(rtype)
        print(f"  {rtype_name}: {count}")

    adapter.close()
    print("\nDone.")


if __name__ == "__main__":
    main()
