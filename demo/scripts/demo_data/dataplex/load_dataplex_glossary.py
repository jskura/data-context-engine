#!/usr/bin/env python3
"""
Dataplex Glossary Loader

Loads glossary definitions to Dataplex or generates mock JSON for testing.

Usage:
    python load_dataplex_glossary.py --mock              # Generate mock JSON
    python load_dataplex_glossary.py --validate         # Validate YAML only
    python load_dataplex_glossary.py --output out.json  # Save to file
    python load_dataplex_glossary.py                    # Load to Dataplex
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

SCRIPT_DIR = Path(__file__).parent


def load_yaml(path: Path) -> Dict[str, Any]:
    """Load YAML file with env var substitution."""
    if not path.exists():
        return {}

    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()

    # Substitute ${VAR:-default}
    def replace(m):
        expr = m.group(1)
        if ':-' in expr:
            var, default = expr.split(':-', 1)
        else:
            var, default = expr, ''
        return os.environ.get(var, default)

    text = re.sub(r'\$\{([^}]+)\}', replace, text)
    return yaml.safe_load(text) or {}


def load_glossary() -> Dict[str, Any]:
    """Load complete glossary from YAML files."""
    config = load_yaml(SCRIPT_DIR / 'glossary_config.yaml')

    # Load terms from category files
    all_terms = []
    for term_file in config.get('term_files', []):
        data = load_yaml(SCRIPT_DIR / term_file)
        all_terms.extend(data.get('terms', []))

    # Load relationships and mappings
    relationships = load_yaml(SCRIPT_DIR / config.get('relationship_file', 'term_relationships.yaml'))
    mappings = load_yaml(SCRIPT_DIR / config.get('column_mapping_file', 'column_mappings.yaml'))

    return {
        'glossary': config.get('glossary', {}),
        'categories': config.get('categories', []),
        'terms': all_terms,
        'relationships': relationships,
        'column_mappings': mappings
    }


def validate(data: Dict[str, Any]) -> tuple[bool, List[str]]:
    """Validate glossary structure."""
    errors = []

    # Check glossary metadata
    glossary = data.get('glossary', {})
    if not glossary.get('id'):
        errors.append("Missing glossary.id")
    if not glossary.get('display_name'):
        errors.append("Missing glossary.display_name")

    # Check categories
    cat_ids = set()
    for cat in data.get('categories', []):
        if cat.get('id'):
            cat_ids.add(cat['id'])
        for sub in cat.get('subcategories', []):
            if sub.get('id'):
                cat_ids.add(sub['id'])

    # Check terms
    term_ids = set()
    for term in data.get('terms', []):
        tid = term.get('id')
        if not tid:
            errors.append(f"Term missing id: {term.get('display_name', 'unknown')}")
        elif tid in term_ids:
            errors.append(f"Duplicate term id: {tid}")
        else:
            term_ids.add(tid)

        if not term.get('display_name'):
            errors.append(f"Term {tid} missing display_name")
        if not term.get('description'):
            errors.append(f"Term {tid} missing description")
        if not term.get('category'):
            errors.append(f"Term {tid} missing category")

    return len(errors) == 0, errors


def generate_mock(data: Dict[str, Any]) -> Dict[str, Any]:
    """Generate mock Dataplex-like output."""
    glossary = data.get('glossary', {})
    project = glossary.get('project', 'context-engine-demo')
    location = glossary.get('location', 'us-central1')
    glossary_id = glossary.get('id', 'demo-glossary')

    base = f"projects/{project}/locations/{location}/glossaries/{glossary_id}"

    output = {
        'glossary': {
            'name': base,
            'displayName': glossary.get('display_name'),
            'description': glossary.get('description'),
            'labels': glossary.get('labels', {})
        },
        'categories': [],
        'terms': [],
        'statistics': {
            'total_categories': 0,
            'total_terms': len(data.get('terms', [])),
            'terms_by_category': {}
        },
        'metadata': {
            'generated_at': datetime.now().isoformat(),
            'mock_mode': True
        }
    }

    # Add categories
    for cat in data.get('categories', []):
        cat_name = f"{base}/categories/{cat['id']}"
        output['categories'].append({
            'name': cat_name,
            'displayName': cat.get('display_name'),
            'description': cat.get('description')
        })
        output['statistics']['total_categories'] += 1

        for sub in cat.get('subcategories', []):
            output['categories'].append({
                'name': f"{base}/categories/{sub['id']}",
                'displayName': sub.get('display_name'),
                'description': sub.get('description'),
                'parentCategory': cat_name
            })
            output['statistics']['total_categories'] += 1

    # Add terms
    for term in data.get('terms', []):
        output['terms'].append({
            'name': f"{base}/terms/{term['id']}",
            'displayName': term.get('display_name'),
            'description': term.get('description'),
            'synonyms': term.get('synonyms', [])
        })

        # Count by category
        cat = term.get('category', 'unknown').split('/')[0]
        output['statistics']['terms_by_category'][cat] = \
            output['statistics']['terms_by_category'].get(cat, 0) + 1

    return output


def load_to_dataplex(data: Dict[str, Any]) -> Dict[str, Any]:
    """Load glossary to Dataplex API."""
    try:
        from google.cloud import dataplex_v1
    except ImportError:
        return {'error': 'google-cloud-dataplex not installed'}

    glossary = data.get('glossary', {})
    project = glossary.get('project', 'context-engine-demo')
    location = glossary.get('location', 'us-central1')

    results = {'created': [], 'errors': []}
    client = dataplex_v1.CatalogServiceClient()
    parent = f"projects/{project}/locations/{location}"

    # Create glossary
    try:
        g = dataplex_v1.Glossary(
            description=glossary.get('description', ''),
            display_name=glossary.get('display_name', 'Glossary'),
            labels=glossary.get('labels', {})
        )
        req = dataplex_v1.CreateGlossaryRequest(
            parent=parent,
            glossary_id=glossary.get('id', 'glossary'),
            glossary=g
        )
        resp = client.create_glossary(request=req)
        results['created'].append(resp.name)
        glossary_name = resp.name
    except Exception as e:
        results['errors'].append(f"Glossary: {e}")
        return results

    # Create categories
    for cat in data.get('categories', []):
        try:
            c = dataplex_v1.GlossaryCategory(
                description=cat.get('description', ''),
                display_name=cat.get('display_name', '')
            )
            req = dataplex_v1.CreateGlossaryCategoryRequest(
                parent=glossary_name,
                glossary_category_id=cat['id'],
                glossary_category=c
            )
            resp = client.create_glossary_category(request=req)
            results['created'].append(resp.name)
        except Exception as e:
            results['errors'].append(f"Category {cat['id']}: {e}")

    # Create terms
    for term in data.get('terms', []):
        try:
            t = dataplex_v1.GlossaryTerm(
                description=term.get('description', ''),
                display_name=term.get('display_name', '')
            )
            req = dataplex_v1.CreateGlossaryTermRequest(
                parent=glossary_name,
                glossary_term_id=term['id'],
                glossary_term=t
            )
            resp = client.create_glossary_term(request=req)
            results['created'].append(resp.name)
        except Exception as e:
            results['errors'].append(f"Term {term['id']}: {e}")

    return results


def print_summary(data: Dict[str, Any]):
    """Print glossary summary."""
    terms = data.get('terms', [])
    cats = data.get('categories', [])

    print("\n" + "=" * 50)
    print("GLOSSARY SUMMARY")
    print("=" * 50)
    print(f"Glossary: {data.get('glossary', {}).get('display_name', 'N/A')}")
    print(f"Categories: {len(cats)}")
    print(f"Subcategories: {sum(len(c.get('subcategories', [])) for c in cats)}")
    print(f"Terms: {len(terms)}")

    # Count by category
    by_cat = {}
    for t in terms:
        cat = t.get('category', 'unknown').split('/')[0]
        by_cat[cat] = by_cat.get(cat, 0) + 1

    print("\nTerms by category:")
    for cat, count in sorted(by_cat.items()):
        print(f"  {cat}: {count}")

    print("=" * 50)


def main():
    parser = argparse.ArgumentParser(description="Dataplex Glossary Loader")
    parser.add_argument('--mock', '-m', action='store_true', help='Generate mock output')
    parser.add_argument('--validate', '-v', action='store_true', help='Validate only')
    parser.add_argument('--output', '-o', help='Output file for JSON')
    parser.add_argument('--quiet', '-q', action='store_true', help='Suppress output')

    args = parser.parse_args()

    # Load glossary
    data = load_glossary()

    # Validate
    valid, errors = validate(data)
    if not valid:
        print("Validation FAILED:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    if args.validate:
        print("Validation PASSED")
        if not args.quiet:
            print_summary(data)
        sys.exit(0)

    # Generate output
    if args.mock:
        result = generate_mock(data)
    else:
        result = load_to_dataplex(data)

    # Save to file
    if args.output:
        with open(args.output, 'w') as f:
            json.dump(result, f, indent=2, default=str)
        print(f"Output saved to: {args.output}")

    if not args.quiet:
        print_summary(data)

    # Check for errors
    if 'errors' in result and result['errors']:
        print("\nErrors:")
        for e in result['errors']:
            print(f"  - {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
