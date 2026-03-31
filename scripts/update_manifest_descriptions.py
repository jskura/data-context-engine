#!/usr/bin/env python3
"""
Patches manifest.json with descriptions from _schema.yml and _sources.yml files.

Since we can't run `dbt parse`, this script reads all YAML schema and source files
from the dbt project and patches the manifest.json with:
  - Model descriptions (from _schema.yml files)
  - Model column descriptions (from _schema.yml files)
  - Source column descriptions (from _sources.yml)

Usage:
    python3 scripts/update_manifest_descriptions.py

The script is idempotent - safe to re-run after any YAML changes.
"""

import json
import sys
from pathlib import Path

import yaml


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DBT_PROJECT = PROJECT_ROOT / "tests" / "fixtures" / "dbt" / "modern_saas_analytics"
MANIFEST_PATH = DBT_PROJECT / "target" / "manifest.json"
MODELS_DIR = DBT_PROJECT / "models"


def load_yaml(path: Path) -> dict:
    """Load a YAML file, returning empty dict on error."""
    try:
        with open(path) as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        print(f"  WARNING: Could not parse {path}: {e}")
        return {}


def collect_schema_models(models_dir: Path) -> dict:
    """
    Walk all _schema.yml files and collect model descriptions + column descriptions.

    Returns:
        {model_name: {"description": str, "columns": {col_name: str}}}
    """
    result = {}
    for schema_file in models_dir.rglob("_schema.yml"):
        data = load_yaml(schema_file)
        for model in data.get("models", []):
            name = model.get("name")
            if not name:
                continue
            entry = {"description": model.get("description", ""), "columns": {}}
            for col in model.get("columns", []):
                col_name = col.get("name")
                col_desc = col.get("description", "")
                if col_name and col_desc:
                    entry["columns"][col_name] = col_desc
            result[name] = entry
    return result


def collect_source_columns(models_dir: Path) -> dict:
    """
    Walk all _sources.yml files and collect source column descriptions.

    Returns:
        {(source_name, table_name): {col_name: str}}
    """
    result = {}
    for source_file in models_dir.rglob("_sources.yml"):
        data = load_yaml(source_file)
        for source in data.get("sources", []):
            source_name = source.get("name", "")
            for table in source.get("tables", []):
                table_name = table.get("name", "")
                key = (source_name, table_name)
                cols = {}
                for col in table.get("columns", []):
                    col_name = col.get("name")
                    col_desc = col.get("description", "")
                    if col_name and col_desc:
                        cols[col_name] = col_desc
                if cols:
                    result[key] = cols
    return result


def make_column_entry(name: str, description: str) -> dict:
    """Create a manifest-compatible column entry."""
    return {
        "name": name,
        "description": description,
        "meta": {},
        "data_type": None,
        "constraints": [],
        "quote": None,
        "config": {"meta": {}, "tags": []},
        "tags": [],
        "granularity": None,
        "doc_blocks": [],
    }


def patch_manifest(manifest: dict, schema_models: dict, source_columns: dict) -> dict:
    """Patch the manifest with descriptions from schema and source YAML files."""
    stats = {
        "models_patched": 0,
        "model_descriptions_added": 0,
        "model_columns_added": 0,
        "source_columns_updated": 0,
    }

    # Patch model nodes
    for node_key, node in manifest.get("nodes", {}).items():
        if node.get("resource_type") != "model":
            continue

        model_name = node.get("name", "")
        if model_name not in schema_models:
            continue

        schema = schema_models[model_name]
        patched = False

        # Patch model description
        if schema["description"] and not node.get("description"):
            desc = schema["description"]
            # Normalize multiline YAML strings
            if isinstance(desc, str):
                desc = " ".join(desc.split())
            node["description"] = desc
            stats["model_descriptions_added"] += 1
            patched = True

        # Patch model columns
        if schema["columns"]:
            if "columns" not in node:
                node["columns"] = {}
            for col_name, col_desc in schema["columns"].items():
                desc = " ".join(col_desc.split()) if isinstance(col_desc, str) else col_desc
                if col_name not in node["columns"]:
                    node["columns"][col_name] = make_column_entry(col_name, desc)
                    stats["model_columns_added"] += 1
                    patched = True
                elif not node["columns"][col_name].get("description"):
                    node["columns"][col_name]["description"] = desc
                    stats["model_columns_added"] += 1
                    patched = True

        if patched:
            stats["models_patched"] += 1

    # Patch source nodes
    for source_key, source_node in manifest.get("sources", {}).items():
        source_name = source_node.get("source_name", "")
        table_name = source_node.get("name", "")
        key = (source_name, table_name)

        if key not in source_columns:
            continue

        if "columns" not in source_node:
            source_node["columns"] = {}

        for col_name, col_desc in source_columns[key].items():
            desc = " ".join(col_desc.split()) if isinstance(col_desc, str) else col_desc
            if col_name in source_node["columns"]:
                existing = source_node["columns"][col_name]
                if not existing.get("description"):
                    existing["description"] = desc
                    stats["source_columns_updated"] += 1
                elif existing["description"] != desc:
                    # Update if different
                    existing["description"] = desc
                    stats["source_columns_updated"] += 1

    return stats


def main():
    print(f"Loading manifest from {MANIFEST_PATH}")
    with open(MANIFEST_PATH) as f:
        manifest = json.load(f)

    # Count pre-patch state
    model_nodes = {k: v for k, v in manifest["nodes"].items() if v["resource_type"] == "model"}
    pre_described = sum(1 for v in model_nodes.values() if v.get("description"))
    pre_cols = sum(len(v.get("columns", {})) for v in model_nodes.values())
    print(f"  Models: {len(model_nodes)} total, {pre_described} with descriptions, {pre_cols} total columns")

    print(f"\nScanning YAML files in {MODELS_DIR}")
    schema_models = collect_schema_models(MODELS_DIR)
    source_columns = collect_source_columns(MODELS_DIR)
    print(f"  Found {len(schema_models)} model schemas with descriptions")
    print(f"  Found {len(source_columns)} source tables with column descriptions")

    print("\nPatching manifest...")
    stats = patch_manifest(manifest, schema_models, source_columns)
    for key, value in stats.items():
        print(f"  {key}: {value}")

    # Count post-patch state
    post_described = sum(1 for v in model_nodes.values() if v.get("description"))
    post_cols = sum(len(v.get("columns", {})) for v in model_nodes.values())
    print(f"\nPost-patch: {post_described} models with descriptions, {post_cols} total model columns")

    print(f"\nWriting patched manifest to {MANIFEST_PATH}")
    with open(MANIFEST_PATH, "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

    print("Done!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
