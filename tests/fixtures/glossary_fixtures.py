"""
Test fixtures for Dataplex Glossary Extractor.

Provides mock Glossary, GlossaryCategory, and GlossaryTerm objects for testing.
These fixtures enable testing without the actual Dataplex Business Glossary API installed.

Note: These fixtures always use mock types to ensure consistent behavior across
environments, regardless of whether google-cloud-dataplex is installed.
"""

from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any
from unittest.mock import Mock


# Always use mock types for fixtures to ensure consistent testing
# This avoids issues where the real API types have different field names
GLOSSARY_API_AVAILABLE = False


class Glossary:
    """Mock Glossary class for testing."""
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


class GlossaryCategory:
    """Mock GlossaryCategory class for testing."""
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


class GlossaryTerm:
    """Mock GlossaryTerm class for testing."""
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


# =============================================================================
# Glossary Fixtures
# =============================================================================

def create_mock_glossary(
    project_id: str = "test-project",
    location: str = "us-central1",
    glossary_id: str = "business-glossary",
    display_name: str = "Business Glossary",
    description: str = "Enterprise business glossary for data governance"
) -> Glossary:
    """
    Create a mock Glossary object.

    Args:
        project_id: GCP project ID
        location: GCP location
        glossary_id: Glossary identifier
        display_name: Human-readable glossary name
        description: Glossary description

    Returns:
        Mock Glossary object
    """
    name = f"projects/{project_id}/locations/{location}/glossaries/{glossary_id}"

    return Glossary(
        name=name,
        display_name=display_name,
        description=description,
        uid=f"uid-{glossary_id}",
        create_time=datetime.now(timezone.utc) - timedelta(days=30),
        update_time=datetime.now(timezone.utc) - timedelta(days=1),
        labels={"environment": "production", "domain": "enterprise"}
    )


def create_mock_glossary_list(count: int = 3) -> List[Glossary]:
    """
    Create a list of mock Glossary objects.

    Args:
        count: Number of glossaries to create

    Returns:
        List of mock Glossary objects
    """
    glossaries = []
    glossary_configs = [
        ("business-glossary", "Business Glossary", "Main enterprise glossary"),
        ("finance-glossary", "Finance Glossary", "Financial terms and metrics"),
        ("marketing-glossary", "Marketing Glossary", "Marketing terminology"),
        ("engineering-glossary", "Engineering Glossary", "Technical terms"),
        ("hr-glossary", "HR Glossary", "Human resources terminology"),
    ]

    for i in range(min(count, len(glossary_configs))):
        gid, name, desc = glossary_configs[i]
        glossaries.append(create_mock_glossary(
            glossary_id=gid,
            display_name=name,
            description=desc
        ))

    return glossaries


# =============================================================================
# Category Fixtures
# =============================================================================

def create_mock_category(
    project_id: str = "test-project",
    location: str = "us-central1",
    glossary_id: str = "business-glossary",
    category_id: str = "customer-metrics",
    display_name: str = "Customer Metrics",
    description: str = "Metrics related to customer engagement and value",
    parent_category: Optional[str] = None
) -> GlossaryCategory:
    """
    Create a mock GlossaryCategory object.

    Args:
        project_id: GCP project ID
        location: GCP location
        glossary_id: Parent glossary ID
        category_id: Category identifier
        display_name: Human-readable category name
        description: Category description
        parent_category: Optional parent category resource name (for hierarchical categories)

    Returns:
        Mock GlossaryCategory object
    """
    name = f"projects/{project_id}/locations/{location}/glossaries/{glossary_id}/categories/{category_id}"

    return GlossaryCategory(
        name=name,
        display_name=display_name,
        description=description,
        parent_category=parent_category,
        uid=f"uid-{category_id}",
        create_time=datetime.now(timezone.utc) - timedelta(days=20),
        update_time=datetime.now(timezone.utc) - timedelta(days=2),
        labels={"domain": "customer"}
    )


def create_mock_category_hierarchy(
    project_id: str = "test-project",
    location: str = "us-central1",
    glossary_id: str = "business-glossary"
) -> List[GlossaryCategory]:
    """
    Create a hierarchical set of mock categories (3 levels).

    Structure:
    - Metrics (root)
      - Customer Metrics (level 1)
        - Engagement Metrics (level 2)
      - Financial Metrics (level 1)
        - Revenue Metrics (level 2)
    - Dimensions (root)
      - Time Dimensions (level 1)
      - Geographic Dimensions (level 1)

    Returns:
        List of mock GlossaryCategory objects representing hierarchy
    """
    base = f"projects/{project_id}/locations/{location}/glossaries/{glossary_id}"
    categories = []

    # Root level categories
    metrics_root = create_mock_category(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        category_id="metrics",
        display_name="Metrics",
        description="All business metrics",
        parent_category=None
    )
    categories.append(metrics_root)

    dimensions_root = create_mock_category(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        category_id="dimensions",
        display_name="Dimensions",
        description="All analysis dimensions",
        parent_category=None
    )
    categories.append(dimensions_root)

    # Level 1 categories under Metrics
    customer_metrics = create_mock_category(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        category_id="customer-metrics",
        display_name="Customer Metrics",
        description="Metrics related to customers",
        parent_category=f"{base}/categories/metrics"
    )
    categories.append(customer_metrics)

    financial_metrics = create_mock_category(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        category_id="financial-metrics",
        display_name="Financial Metrics",
        description="Financial performance metrics",
        parent_category=f"{base}/categories/metrics"
    )
    categories.append(financial_metrics)

    # Level 2 categories (nested)
    engagement_metrics = create_mock_category(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        category_id="engagement-metrics",
        display_name="Engagement Metrics",
        description="Customer engagement tracking metrics",
        parent_category=f"{base}/categories/customer-metrics"
    )
    categories.append(engagement_metrics)

    revenue_metrics = create_mock_category(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        category_id="revenue-metrics",
        display_name="Revenue Metrics",
        description="Revenue and sales metrics",
        parent_category=f"{base}/categories/financial-metrics"
    )
    categories.append(revenue_metrics)

    # Level 1 categories under Dimensions
    time_dimensions = create_mock_category(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        category_id="time-dimensions",
        display_name="Time Dimensions",
        description="Date and time-based dimensions",
        parent_category=f"{base}/categories/dimensions"
    )
    categories.append(time_dimensions)

    geo_dimensions = create_mock_category(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        category_id="geographic-dimensions",
        display_name="Geographic Dimensions",
        description="Location-based dimensions",
        parent_category=f"{base}/categories/dimensions"
    )
    categories.append(geo_dimensions)

    return categories


# =============================================================================
# Term Fixtures
# =============================================================================

def create_mock_term(
    project_id: str = "test-project",
    location: str = "us-central1",
    glossary_id: str = "business-glossary",
    term_id: str = "customer-lifetime-value",
    display_name: str = "Customer Lifetime Value",
    description: str = "The total revenue expected from a customer over the entire relationship",
    abbreviation: Optional[str] = "CLV",
    synonyms: Optional[List[str]] = None,
    related_terms: Optional[List[str]] = None,
    data_asset_links: Optional[List[Dict[str, str]]] = None,
    category: Optional[str] = None
) -> GlossaryTerm:
    """
    Create a mock GlossaryTerm object.

    Args:
        project_id: GCP project ID
        location: GCP location
        glossary_id: Parent glossary ID
        term_id: Term identifier
        display_name: Human-readable term name
        description: Term definition/description
        abbreviation: Optional abbreviation
        synonyms: Optional list of synonym term resource names
        related_terms: Optional list of related term resource names
        data_asset_links: Optional list of linked data assets
        category: Optional category resource name

    Returns:
        Mock GlossaryTerm object
    """
    name = f"projects/{project_id}/locations/{location}/glossaries/{glossary_id}/terms/{term_id}"
    base = f"projects/{project_id}/locations/{location}/glossaries/{glossary_id}"

    # Build term attributes
    term_kwargs = {
        "name": name,
        "display_name": display_name,
        "description": description,
        "uid": f"uid-{term_id}",
        "create_time": datetime.now(timezone.utc) - timedelta(days=15),
        "update_time": datetime.now(timezone.utc) - timedelta(days=3),
        "labels": {"status": "approved"},
    }

    # Add optional attributes
    if abbreviation:
        term_kwargs["abbreviation"] = abbreviation

    if synonyms:
        term_kwargs["synonyms"] = synonyms

    if related_terms:
        term_kwargs["related_terms"] = related_terms

    if data_asset_links:
        term_kwargs["data_asset_links"] = data_asset_links

    if category:
        term_kwargs["parent_entry"] = category

    return GlossaryTerm(**term_kwargs)


def create_mock_term_list(
    project_id: str = "test-project",
    location: str = "us-central1",
    glossary_id: str = "business-glossary"
) -> List[GlossaryTerm]:
    """
    Create a list of mock GlossaryTerm objects with various configurations.

    Returns:
        List of mock GlossaryTerm objects covering different scenarios:
        - Basic term
        - Term with synonyms
        - Term with related terms
        - Term with data asset links
        - Term with category
    """
    base = f"projects/{project_id}/locations/{location}/glossaries/{glossary_id}"
    terms = []

    # Basic term
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="customer-lifetime-value",
        display_name="Customer Lifetime Value",
        description="The total revenue expected from a customer over their relationship",
        abbreviation="CLV",
        category=f"{base}/categories/customer-metrics"
    ))

    # Term with synonyms (bidirectional - both reference each other)
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="revenue",
        display_name="Revenue",
        description="Total income generated from business operations",
        synonyms=[f"{base}/terms/sales", f"{base}/terms/income"],
        category=f"{base}/categories/financial-metrics"
    ))

    # Synonym term (references back to revenue)
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="sales",
        display_name="Sales",
        description="Total sales amount",
        synonyms=[f"{base}/terms/revenue"],
        category=f"{base}/categories/financial-metrics"
    ))

    # Another synonym term
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="income",
        display_name="Income",
        description="Money received",
        synonyms=[f"{base}/terms/revenue"],
        category=f"{base}/categories/financial-metrics"
    ))

    # Term with related terms (non-synonym relationships)
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="active-users",
        display_name="Active Users",
        description="Users who have engaged within a defined time period",
        abbreviation="MAU/DAU",
        related_terms=[
            f"{base}/terms/customer-lifetime-value",
            f"{base}/terms/engagement-rate"
        ],
        category=f"{base}/categories/engagement-metrics"
    ))

    # Term with data asset links (definitions)
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="monthly-recurring-revenue",
        display_name="Monthly Recurring Revenue",
        description="Predictable revenue expected each month from subscriptions",
        abbreviation="MRR",
        data_asset_links=[
            {
                "asset": "//bigquery.googleapis.com/projects/test-project/datasets/analytics/tables/mrr_metrics",
                "column": "mrr_amount"
            },
            {
                "asset": "//bigquery.googleapis.com/projects/test-project/datasets/finance/tables/revenue_summary",
                "column": "recurring_revenue"
            }
        ],
        category=f"{base}/categories/revenue-metrics"
    ))

    # Term without category (uncategorized)
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="engagement-rate",
        display_name="Engagement Rate",
        description="Percentage of users who actively engage with content",
        related_terms=[f"{base}/terms/active-users"],
        category=None
    ))

    # Term with all features combined
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="churn-rate",
        display_name="Churn Rate",
        description="Percentage of customers who stop doing business in a period",
        abbreviation="Churn",
        synonyms=[f"{base}/terms/attrition-rate"],
        related_terms=[
            f"{base}/terms/customer-lifetime-value",
            f"{base}/terms/monthly-recurring-revenue"
        ],
        data_asset_links=[
            {
                "asset": "//bigquery.googleapis.com/projects/test-project/datasets/analytics/tables/customer_health",
                "column": "churn_indicator"
            }
        ],
        category=f"{base}/categories/customer-metrics"
    ))

    # Attrition rate (synonym of churn rate)
    terms.append(create_mock_term(
        project_id=project_id,
        location=location,
        glossary_id=glossary_id,
        term_id="attrition-rate",
        display_name="Attrition Rate",
        description="Rate at which customers leave",
        synonyms=[f"{base}/terms/churn-rate"],
        category=f"{base}/categories/customer-metrics"
    ))

    return terms


# =============================================================================
# Complete Test Scenario Fixtures
# =============================================================================

def create_full_glossary_scenario(
    project_id: str = "test-project",
    location: str = "us-central1"
) -> Dict[str, Any]:
    """
    Create a complete glossary scenario with all entity types.

    Returns:
        Dictionary containing:
        - glossaries: List of Glossary objects
        - categories: List of GlossaryCategory objects
        - terms: List of GlossaryTerm objects
        - expected_counts: Expected entity/relationship counts
    """
    glossaries = [create_mock_glossary(project_id=project_id, location=location)]
    categories = create_mock_category_hierarchy(
        project_id=project_id,
        location=location
    )
    terms = create_mock_term_list(
        project_id=project_id,
        location=location
    )

    # Calculate expected counts
    expected_entity_count = len(glossaries) + len(categories) + len(terms)

    # Count expected relationships:
    # - CONTAINS: glossary->categories (8 root-level), categories->terms (varies)
    # - CATEGORIZED_IN: term->category for each categorized term
    # - SYNONYM_OF: bidirectional synonym links
    # - RELATED_TO: related term links
    # - DEFINES: term->asset definition links

    synonym_count = 0
    related_count = 0
    defines_count = 0
    categorized_count = 0

    for term in terms:
        if hasattr(term, 'synonyms') and term.synonyms:
            synonym_count += len(term.synonyms)
        if hasattr(term, 'related_terms') and term.related_terms:
            related_count += len(term.related_terms)
        if hasattr(term, 'data_asset_links') and term.data_asset_links:
            defines_count += len(term.data_asset_links)
        if hasattr(term, 'parent_entry') and term.parent_entry:
            categorized_count += 1

    # CONTAINS relationships: glossary->root categories + parent->child categories
    contains_count = 2 + 6  # 2 root categories + 6 child categories

    expected_relationship_count = (
        contains_count +      # CONTAINS: glossary/category hierarchy
        categorized_count +   # CATEGORIZED_IN: term->category
        synonym_count +       # SYNONYM_OF: bidirectional
        related_count +       # RELATED_TO: term->term
        defines_count         # DEFINES: term->asset
    )

    return {
        "glossaries": glossaries,
        "categories": categories,
        "terms": terms,
        "expected_counts": {
            "glossaries": len(glossaries),
            "categories": len(categories),
            "terms": len(terms),
            "total_entities": expected_entity_count,
            "contains_relationships": contains_count,
            "categorized_relationships": categorized_count,
            "synonym_relationships": synonym_count,
            "related_relationships": related_count,
            "defines_relationships": defines_count,
            "total_relationships": expected_relationship_count
        }
    }


def create_empty_glossary_scenario(
    project_id: str = "test-project",
    location: str = "us-central1"
) -> Dict[str, Any]:
    """
    Create an empty glossary scenario (no categories or terms).

    Returns:
        Dictionary with single glossary, empty categories/terms
    """
    return {
        "glossaries": [create_mock_glossary(project_id=project_id, location=location)],
        "categories": [],
        "terms": [],
        "expected_counts": {
            "glossaries": 1,
            "categories": 0,
            "terms": 0,
            "total_entities": 1,
            "total_relationships": 0
        }
    }


def create_multiple_glossaries_scenario(
    project_id: str = "test-project",
    location: str = "us-central1",
    glossary_count: int = 3
) -> Dict[str, Any]:
    """
    Create a scenario with multiple glossaries.

    Args:
        project_id: GCP project ID
        location: GCP location
        glossary_count: Number of glossaries to create

    Returns:
        Dictionary with multiple glossaries and their contents
    """
    glossaries = create_mock_glossary_list(count=glossary_count)

    # Only create categories/terms for first glossary
    categories = create_mock_category_hierarchy(
        project_id=project_id,
        location=location,
        glossary_id="business-glossary"
    )
    terms = create_mock_term_list(
        project_id=project_id,
        location=location,
        glossary_id="business-glossary"
    )

    return {
        "glossaries": glossaries,
        "categories": categories,
        "terms": terms,
        "expected_counts": {
            "glossaries": glossary_count,
            "categories": len(categories),
            "terms": len(terms),
            "total_entities": glossary_count + len(categories) + len(terms)
        }
    }


# =============================================================================
# Mock Client Factory
# =============================================================================

def create_mock_glossary_client(
    glossaries: Optional[List[Glossary]] = None,
    categories: Optional[List[GlossaryCategory]] = None,
    terms: Optional[List[GlossaryTerm]] = None
) -> Mock:
    """
    Create a mock BusinessGlossaryServiceClient.

    Args:
        glossaries: List of glossaries to return
        categories: List of categories to return (keyed by glossary)
        terms: List of terms to return (keyed by glossary)

    Returns:
        Mock client configured with the provided data
    """
    client = Mock()

    # Configure list_glossaries
    if glossaries:
        client.list_glossaries.return_value = iter(glossaries)
    else:
        client.list_glossaries.return_value = iter([])

    # Configure list_categories
    if categories:
        client.list_categories.return_value = iter(categories)
    else:
        client.list_categories.return_value = iter([])

    # Configure list_terms
    if terms:
        client.list_terms.return_value = iter(terms)
    else:
        client.list_terms.return_value = iter([])

    return client


# =============================================================================
# Test Data Helpers
# =============================================================================

def get_term_by_id(terms: List[GlossaryTerm], term_id: str) -> Optional[GlossaryTerm]:
    """Find a term by its ID from a list of terms."""
    for term in terms:
        if term_id in term.name:
            return term
    return None


def get_category_by_id(categories: List[GlossaryCategory], category_id: str) -> Optional[GlossaryCategory]:
    """Find a category by its ID from a list of categories."""
    for category in categories:
        if category_id in category.name:
            return category
    return None


def count_terms_in_category(
    terms: List[GlossaryTerm],
    category_name: str
) -> int:
    """Count how many terms belong to a specific category."""
    count = 0
    for term in terms:
        if hasattr(term, 'parent_entry') and term.parent_entry == category_name:
            count += 1
    return count
