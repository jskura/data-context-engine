#!/usr/bin/env python3
"""
Graph Exploration API Client Example.

This example demonstrates how to:
1. Connect to the Graph Exploration REST API
2. Query entities, lineage, and search
3. Use the API for common data catalog operations

Prerequisites:
- API server running: knowledge-graph-api
- Data already extracted into Neo4j

Usage:
    # Start the API server in one terminal
    knowledge-graph-api

    # Run this example in another terminal
    python examples/api_client_example.py
"""

import os
import sys
from typing import Dict, List, Optional, Any

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import httpx
except ImportError:
    print("httpx is required for this example.")
    print("Install with: pip install httpx")
    sys.exit(1)


def print_header(title: str) -> None:
    """Print a formatted section header."""
    print(f"\n{'=' * 80}")
    print(f"  {title}")
    print('=' * 80)


class GraphAPIClient:
    """
    Client for the Graph Exploration API.

    Provides typed methods for common API operations.
    """

    def __init__(self, base_url: str = "http://localhost:8000"):
        """
        Initialize the API client.

        Args:
            base_url: Base URL of the API server
        """
        self.base_url = base_url
        self.api_url = f"{base_url}/api/v1"
        self.client = httpx.Client(timeout=30.0)

    def close(self) -> None:
        """Close the HTTP client."""
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    # =========================================================================
    # Health Check
    # =========================================================================

    def health_check(self) -> Dict:
        """
        Check API health and connectivity.

        Returns:
            Health status including storage connectivity
        """
        response = self.client.get(f"{self.api_url}/health/")
        response.raise_for_status()
        return response.json()

    def is_healthy(self) -> bool:
        """Check if the API is healthy."""
        try:
            health = self.health_check()
            return health.get("status") == "healthy"
        except Exception:
            return False

    # =========================================================================
    # Entities
    # =========================================================================

    def list_entities(
        self,
        entity_type: Optional[str] = None,
        source_system: Optional[str] = None,
        name_contains: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Dict:
        """
        List entities with optional filtering.

        Args:
            entity_type: Filter by entity type (TABLE, VIEW, etc.)
            source_system: Filter by source system (bigquery, dbt, etc.)
            name_contains: Filter by name substring
            limit: Maximum results to return
            offset: Pagination offset

        Returns:
            Paginated list of entities
        """
        params = {"limit": limit, "offset": offset}
        if entity_type:
            params["entity_type"] = entity_type
        if source_system:
            params["source_system"] = source_system
        if name_contains:
            params["name_contains"] = name_contains

        response = self.client.get(f"{self.api_url}/entities/", params=params)
        response.raise_for_status()
        return response.json()

    def get_entity(self, entity_id: str) -> Dict:
        """
        Get a specific entity by ID.

        Args:
            entity_id: Canonical entity ID

        Returns:
            Entity details
        """
        response = self.client.get(f"{self.api_url}/entities/{entity_id}")
        response.raise_for_status()
        return response.json()

    def get_entity_with_relationships(self, entity_id: str) -> Dict:
        """
        Get entity with all its relationships.

        Args:
            entity_id: Canonical entity ID

        Returns:
            Entity with incoming and outgoing relationships
        """
        response = self.client.get(f"{self.api_url}/entities/{entity_id}/relationships")
        response.raise_for_status()
        return response.json()

    # =========================================================================
    # Lineage
    # =========================================================================

    def get_upstream_lineage(
        self,
        entity_id: str,
        max_depth: int = 3,
        max_nodes: int = 100,
        relationship_types: Optional[List[str]] = None,
    ) -> Dict:
        """
        Get upstream lineage (what this entity depends on).

        Args:
            entity_id: Canonical entity ID
            max_depth: Maximum depth to traverse
            max_nodes: Safety limit on returned nodes
            relationship_types: Filter by relationship types

        Returns:
            Lineage graph with nodes and edges
        """
        params = {"max_depth": max_depth, "max_nodes": max_nodes}
        if relationship_types:
            params["relationship_types"] = ",".join(relationship_types)

        response = self.client.get(
            f"{self.api_url}/lineage/{entity_id}/upstream",
            params=params,
        )
        response.raise_for_status()
        return response.json()

    def get_downstream_lineage(
        self,
        entity_id: str,
        max_depth: int = 3,
        max_nodes: int = 100,
    ) -> Dict:
        """
        Get downstream lineage (what depends on this entity).

        Args:
            entity_id: Canonical entity ID
            max_depth: Maximum depth to traverse
            max_nodes: Safety limit on returned nodes

        Returns:
            Lineage graph with nodes and edges
        """
        params = {"max_depth": max_depth, "max_nodes": max_nodes}

        response = self.client.get(
            f"{self.api_url}/lineage/{entity_id}/downstream",
            params=params,
        )
        response.raise_for_status()
        return response.json()

    # =========================================================================
    # Search
    # =========================================================================

    def search(
        self,
        query: str,
        entity_types: Optional[List[str]] = None,
        fuzzy: bool = True,
        limit: int = 20,
    ) -> Dict:
        """
        Full-text search across entities.

        Args:
            query: Search query
            entity_types: Filter by entity types
            fuzzy: Enable fuzzy matching
            limit: Maximum results

        Returns:
            Search results
        """
        payload = {
            "query": query,
            "fuzzy": fuzzy,
            "limit": limit,
        }
        if entity_types:
            payload["entity_types"] = entity_types

        response = self.client.post(f"{self.api_url}/search/", json=payload)
        response.raise_for_status()
        return response.json()

    # =========================================================================
    # Statistics
    # =========================================================================

    def get_statistics(self) -> Dict:
        """
        Get overall graph statistics.

        Returns:
            Entity and relationship counts
        """
        response = self.client.get(f"{self.api_url}/statistics/")
        response.raise_for_status()
        return response.json()

    def get_entity_statistics(self) -> Dict:
        """Get entity counts by type."""
        response = self.client.get(f"{self.api_url}/statistics/entities")
        response.raise_for_status()
        return response.json()

    def get_relationship_statistics(self) -> Dict:
        """Get relationship counts by type."""
        response = self.client.get(f"{self.api_url}/statistics/relationships")
        response.raise_for_status()
        return response.json()

    # =========================================================================
    # Glossary
    # =========================================================================

    def list_glossary_terms(
        self,
        category: Optional[str] = None,
        limit: int = 100,
    ) -> Dict:
        """
        List glossary terms.

        Args:
            category: Filter by category
            limit: Maximum results

        Returns:
            List of glossary terms
        """
        params = {"limit": limit}
        if category:
            params["category"] = category

        response = self.client.get(f"{self.api_url}/glossary/", params=params)
        response.raise_for_status()
        return response.json()

    def get_glossary_term(self, term_id: str) -> Dict:
        """Get a specific glossary term with mappings."""
        response = self.client.get(f"{self.api_url}/glossary/{term_id}")
        response.raise_for_status()
        return response.json()


# =============================================================================
# Example Usage
# =============================================================================


def example_health_check(client: GraphAPIClient) -> None:
    """Example: Check API health."""
    print_header("Health Check")

    if client.is_healthy():
        print("API is healthy!")
        health = client.health_check()
        print(f"  Status: {health.get('status')}")
        print(f"  Storage: {health.get('storage', {}).get('connected')}")
    else:
        print("API is not available. Make sure the server is running:")
        print("  knowledge-graph-api")


def example_list_entities(client: GraphAPIClient) -> None:
    """Example: List and filter entities."""
    print_header("List Entities")

    # List all tables
    print("\nFirst 5 tables:")
    result = client.list_entities(entity_type="TABLE", limit=5)
    for entity in result.get("items", []):
        print(f"  - {entity['name']} ({entity['source_system']})")

    # List views
    print("\nFirst 5 views:")
    result = client.list_entities(entity_type="VIEW", limit=5)
    for entity in result.get("items", []):
        print(f"  - {entity['name']}")

    # Search by name
    print("\nEntities containing 'customer':")
    result = client.list_entities(name_contains="customer", limit=5)
    for entity in result.get("items", []):
        print(f"  - {entity['entity_type']}: {entity['name']}")


def example_search(client: GraphAPIClient) -> None:
    """Example: Full-text search."""
    print_header("Search")

    # Search for customer-related entities
    print("\nSearching for 'customer':")
    result = client.search("customer", entity_types=["TABLE", "VIEW"], limit=10)

    for item in result.get("items", []):
        print(f"  - {item['entity_type']}: {item['name']}")
        if item.get("description"):
            desc = item["description"][:50] + "..." if len(item["description"]) > 50 else item["description"]
            print(f"    {desc}")

    # Fuzzy search
    print("\nFuzzy search for 'custmer' (typo):")
    result = client.search("custmer", fuzzy=True, limit=5)
    for item in result.get("items", []):
        print(f"  - {item['name']}")


def example_lineage(client: GraphAPIClient) -> None:
    """Example: Query lineage."""
    print_header("Lineage")

    # First, find a table to query lineage for
    result = client.list_entities(entity_type="TABLE", limit=1)
    if not result.get("items"):
        print("No tables found. Run extraction first.")
        return

    entity_id = result["items"][0]["canonical_id"]
    entity_name = result["items"][0]["name"]

    print(f"\nUpstream lineage for: {entity_name}")
    print(f"  ID: {entity_id}")

    try:
        upstream = client.get_upstream_lineage(entity_id, max_depth=3)

        nodes = upstream.get("nodes", [])
        edges = upstream.get("edges", [])

        print(f"\n  Found {len(nodes)} upstream nodes:")
        for node in nodes[:5]:
            print(f"    - {node['entity_type']}: {node['name']}")

        print(f"\n  Found {len(edges)} edges")

        if upstream.get("truncated"):
            print("  (Results truncated - increase max_nodes for more)")

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            print(f"  Entity not found: {entity_id}")
        else:
            raise


def example_entity_details(client: GraphAPIClient) -> None:
    """Example: Get entity details and relationships."""
    print_header("Entity Details")

    # Find an entity
    result = client.list_entities(limit=1)
    if not result.get("items"):
        print("No entities found. Run extraction first.")
        return

    entity_id = result["items"][0]["canonical_id"]

    print(f"\nEntity details for: {entity_id}")

    # Get entity details
    entity = client.get_entity(entity_id)
    print(f"\n  Name: {entity.get('name')}")
    print(f"  Type: {entity.get('entity_type')}")
    print(f"  Source: {entity.get('source_system')}")
    print(f"  Extracted: {entity.get('extracted_at')}")

    if entity.get("properties"):
        print(f"\n  Properties:")
        for key, value in list(entity["properties"].items())[:5]:
            print(f"    {key}: {value}")

    # Get relationships
    print("\n  Getting relationships...")
    entity_with_rels = client.get_entity_with_relationships(entity_id)

    incoming = entity_with_rels.get("incoming_relationships", [])
    outgoing = entity_with_rels.get("outgoing_relationships", [])

    print(f"  Incoming: {len(incoming)}")
    for rel in incoming[:3]:
        print(f"    <- {rel['relationship_type']}: {rel['source_id']}")

    print(f"  Outgoing: {len(outgoing)}")
    for rel in outgoing[:3]:
        print(f"    -> {rel['relationship_type']}: {rel['target_id']}")


def example_statistics(client: GraphAPIClient) -> None:
    """Example: Get graph statistics."""
    print_header("Statistics")

    # Overall stats
    stats = client.get_statistics()
    print(f"\nGraph Overview:")
    print(f"  Total entities: {stats.get('total_entities', 0)}")
    print(f"  Total relationships: {stats.get('total_relationships', 0)}")

    # Entity breakdown
    entity_stats = client.get_entity_statistics()
    print(f"\nEntity Types:")
    for entity_type, count in entity_stats.get("by_type", {}).items():
        print(f"  {entity_type}: {count}")

    # Relationship breakdown
    rel_stats = client.get_relationship_statistics()
    print(f"\nRelationship Types:")
    for rel_type, count in rel_stats.get("by_type", {}).items():
        print(f"  {rel_type}: {count}")


def example_common_use_cases(client: GraphAPIClient) -> None:
    """Example: Common data catalog use cases."""
    print_header("Common Use Cases")

    # Use Case 1: Find all tables in a dataset
    print("\n1. Find tables in a specific dataset:")
    result = client.search("analytics", entity_types=["TABLE"], limit=5)
    for item in result.get("items", []):
        print(f"   - {item['name']}")

    # Use Case 2: Find columns with PII
    print("\n2. Find entities with PII (search for 'email'):")
    result = client.search("email", limit=5)
    for item in result.get("items", []):
        pii = item.get("properties", {}).get("pii_detected", False)
        pii_label = " [PII]" if pii else ""
        print(f"   - {item['entity_type']}: {item['name']}{pii_label}")

    # Use Case 3: Impact analysis
    print("\n3. Impact Analysis - What depends on this table?")
    result = client.list_entities(entity_type="TABLE", limit=1)
    if result.get("items"):
        entity_id = result["items"][0]["canonical_id"]
        print(f"   Table: {result['items'][0]['name']}")

        try:
            downstream = client.get_downstream_lineage(entity_id, max_depth=2)
            dependents = [n for n in downstream.get("nodes", [])
                         if n["canonical_id"] != entity_id]
            print(f"   Dependents: {len(dependents)}")
            for node in dependents[:3]:
                print(f"     - {node['entity_type']}: {node['name']}")
        except Exception as e:
            print(f"   Error: {e}")


def main():
    """Run all API client examples."""
    print("\n" + "=" * 80)
    print("  Graph Exploration API Client Examples")
    print("=" * 80)

    base_url = os.environ.get("API_URL", "http://localhost:8000")
    print(f"\nConnecting to: {base_url}")

    with GraphAPIClient(base_url) as client:
        # Check if API is available
        if not client.is_healthy():
            print("\nAPI is not available at", base_url)
            print("\nTo start the API server:")
            print("  1. Make sure Neo4j is running")
            print("  2. Set NEO4J_PASSWORD environment variable")
            print("  3. Run: knowledge-graph-api")
            print("\nOr specify a different URL:")
            print("  export API_URL=http://your-server:8000")
            return

        # Run examples
        try:
            example_health_check(client)
        except Exception as e:
            print(f"Health check failed: {e}")
            return

        try:
            example_statistics(client)
        except Exception as e:
            print(f"Statistics example failed: {e}")

        try:
            example_list_entities(client)
        except Exception as e:
            print(f"List entities example failed: {e}")

        try:
            example_search(client)
        except Exception as e:
            print(f"Search example failed: {e}")

        try:
            example_entity_details(client)
        except Exception as e:
            print(f"Entity details example failed: {e}")

        try:
            example_lineage(client)
        except Exception as e:
            print(f"Lineage example failed: {e}")

        try:
            example_common_use_cases(client)
        except Exception as e:
            print(f"Use cases example failed: {e}")

    print("\n" + "=" * 80)
    print("  Examples Complete!")
    print("=" * 80)
    print("\nExplore more with Swagger UI: http://localhost:8000/api/docs")
    print("")


if __name__ == "__main__":
    main()
