"""
pytest Fixtures for Graph Traversal E2E Tests.

This module provides comprehensive fixtures for testing the Graph Traversal Strategy
against a real Neo4j database with realistic demo data.

Test Fixtures:
- neo4j_with_demo_data: Neo4j with full e-commerce graph loaded
- glossary_terms_loaded: Business glossary with synonyms
- user_history_loaded: Simulated usage patterns
- role_configs_loaded: Role-based default configurations

Demo Data:
- 6 core tables: customers, products, orders, order_items, payments, subscriptions
- 30+ glossary terms with synonyms
- 4 role configurations (Sales, Finance, Product, Marketing)
- 20+ historical query patterns
"""

import asyncio
import os
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

import pytest
from dotenv import load_dotenv
from neo4j import GraphDatabase

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.traversal import (
    AlgorithmConfig,
    BidirectionalSearch,
    DirectMatcher,
    EntryPointConfig,
    GlossarySearcher,
    GraphPartitioner,
    HistoryAnalyzer,
    HybridEntryPointSearch,
    HybridSearchRequest,
    IndexedEntryPoints,
    RelevancePruner,
    ResultMerger,
    SearchMode,
)


# =============================================================================
# Configuration
# =============================================================================

@pytest.fixture(scope="session")
def traversal_test_config() -> Dict[str, Any]:
    """Get test configuration for traversal tests."""
    # Load from .env.test if exists
    env_file = Path(__file__).parent.parent.parent / ".env.test"
    if env_file.exists():
        load_dotenv(env_file)

    return {
        # Neo4j
        "neo4j_uri": os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        "neo4j_user": os.getenv("NEO4J_USER", "neo4j"),
        "neo4j_password": os.getenv("NEO4J_PASSWORD", "test_password"),
        "neo4j_database": os.getenv("NEO4J_DATABASE", "traversal_test"),

        # Performance thresholds
        "fast_api_timeout_ms": int(os.getenv("FAST_API_TIMEOUT_MS", "200")),
        "deep_api_timeout_ms": int(os.getenv("DEEP_API_TIMEOUT_MS", "5000")),

        # Test settings
        "skip_gemini_tests": os.getenv("SKIP_GEMINI_TESTS", "true").lower() == "true",
        "gemini_api_key": os.getenv("GOOGLE_API_KEY", ""),
    }


# =============================================================================
# Neo4j Fixtures
# =============================================================================

@pytest.fixture(scope="session")
def neo4j_driver_traversal(traversal_test_config):
    """Create Neo4j driver for traversal tests (session-scoped)."""
    try:
        driver = GraphDatabase.driver(
            traversal_test_config["neo4j_uri"],
            auth=(
                traversal_test_config["neo4j_user"],
                traversal_test_config["neo4j_password"]
            )
        )
        driver.verify_connectivity()
        yield driver
        driver.close()
    except Exception as e:
        pytest.skip(
            f"Neo4j not available: {e}. "
            "Start Neo4j Desktop and ensure your database is running."
        )


@pytest.fixture(scope="function")
def neo4j_storage_traversal(traversal_test_config, neo4j_driver_traversal):
    """Create Neo4j storage adapter for traversal tests."""
    config = StorageConfig(
        uri=traversal_test_config["neo4j_uri"],
        username=traversal_test_config["neo4j_user"],
        password=traversal_test_config["neo4j_password"],
        database=traversal_test_config["neo4j_database"],
        encrypted=False  # Neo4j Desktop typically doesn't use SSL locally
    )
    storage = Neo4jAdapter(config)

    # Clear before test
    _clear_traversal_test_data(storage)

    yield storage

    # Clear after test
    _clear_traversal_test_data(storage)
    storage.close()


@pytest.fixture(scope="module")
def neo4j_with_demo_data(traversal_test_config, neo4j_driver_traversal):
    """
    Neo4j storage with full e-commerce demo data loaded.

    Module-scoped to avoid reloading for every test.
    """
    config = StorageConfig(
        uri=traversal_test_config["neo4j_uri"],
        username=traversal_test_config["neo4j_user"],
        password=traversal_test_config["neo4j_password"],
        database=traversal_test_config["neo4j_database"],
        encrypted=False  # Neo4j Desktop typically doesn't use SSL locally
    )
    storage = Neo4jAdapter(config)

    # Clear and load demo data
    _clear_traversal_test_data(storage)
    _load_demo_schema(storage)
    _load_glossary_terms(storage)
    _load_role_configurations(storage)
    _load_user_history(storage)

    yield storage

    # Cleanup after all tests in module
    _clear_traversal_test_data(storage)
    storage.close()


def _clear_traversal_test_data(storage: Neo4jAdapter):
    """Clear all nodes and relationships from test database."""
    if not storage.is_connected():
        storage.connect()
    with storage._driver.session(database=storage.config.database) as session:
        # Delete all relationships
        session.run("MATCH ()-[r]->() DELETE r")
        # Delete all nodes
        session.run("MATCH (n) DELETE n")


# =============================================================================
# Demo Data Loading
# =============================================================================

def _load_demo_schema(storage: Neo4jAdapter):
    """Load e-commerce schema with 6 core tables."""
    tables = [
        {
            "canonical_id": "bigquery:ecommerce.customers",
            "name": "customers",
            "dataset": "ecommerce",
            "domain": "customer",
            "description": "Customer master data including demographics and segmentation",
            "columns": [
                {"name": "customer_id", "type": "STRING", "is_pk": True},
                {"name": "email", "type": "STRING", "is_pii": True},
                {"name": "first_name", "type": "STRING"},
                {"name": "last_name", "type": "STRING"},
                {"name": "segment", "type": "STRING", "description": "Customer segment: Enterprise, SMB, Startup"},
                {"name": "region", "type": "STRING", "description": "Geographic region: AMER, EMEA, APAC"},
                {"name": "signup_date", "type": "DATE"},
                {"name": "is_active", "type": "BOOLEAN"},
                {"name": "lifetime_value", "type": "FLOAT64"},
            ],
        },
        {
            "canonical_id": "bigquery:ecommerce.products",
            "name": "products",
            "dataset": "ecommerce",
            "domain": "product",
            "description": "Product catalog with pricing and categorization",
            "columns": [
                {"name": "product_id", "type": "STRING", "is_pk": True},
                {"name": "product_name", "type": "STRING"},
                {"name": "category_name", "type": "STRING"},
                {"name": "price", "type": "FLOAT64"},
                {"name": "cost", "type": "FLOAT64", "description": "Unit cost for margin calculation"},
                {"name": "is_active", "type": "BOOLEAN"},
            ],
        },
        {
            "canonical_id": "bigquery:ecommerce.orders",
            "name": "orders",
            "dataset": "ecommerce",
            "domain": "sales",
            "description": "Order headers with customer and totals",
            "columns": [
                {"name": "order_id", "type": "STRING", "is_pk": True},
                {"name": "customer_id", "type": "STRING", "is_fk": True, "references": "customers.customer_id"},
                {"name": "order_date", "type": "DATE"},
                {"name": "order_timestamp", "type": "TIMESTAMP"},
                {"name": "status", "type": "STRING", "description": "pending, shipped, delivered, cancelled"},
                {"name": "total_amount", "type": "FLOAT64", "description": "Gross order total"},
                {"name": "net_amount", "type": "FLOAT64", "description": "After discounts"},
                {"name": "discount_amount", "type": "FLOAT64"},
                {"name": "promo_code", "type": "STRING"},
                {"name": "shipping_amount", "type": "FLOAT64"},
            ],
        },
        {
            "canonical_id": "bigquery:ecommerce.order_items",
            "name": "order_items",
            "dataset": "ecommerce",
            "domain": "sales",
            "description": "Individual line items for each order",
            "columns": [
                {"name": "order_item_id", "type": "STRING", "is_pk": True},
                {"name": "order_id", "type": "STRING", "is_fk": True, "references": "orders.order_id"},
                {"name": "product_id", "type": "STRING", "is_fk": True, "references": "products.product_id"},
                {"name": "quantity", "type": "INT64"},
                {"name": "unit_price", "type": "FLOAT64"},
                {"name": "line_total", "type": "FLOAT64"},
                {"name": "discount_percent", "type": "FLOAT64"},
            ],
        },
        {
            "canonical_id": "bigquery:ecommerce.payments",
            "name": "payments",
            "dataset": "ecommerce",
            "domain": "finance",
            "description": "Payment transactions for orders",
            "columns": [
                {"name": "payment_id", "type": "STRING", "is_pk": True},
                {"name": "order_id", "type": "STRING", "is_fk": True, "references": "orders.order_id"},
                {"name": "payment_date", "type": "DATE"},
                {"name": "payment_timestamp", "type": "TIMESTAMP"},
                {"name": "amount", "type": "FLOAT64"},
                {"name": "payment_method", "type": "STRING", "description": "credit_card, bank_transfer, paypal"},
                {"name": "status", "type": "STRING", "description": "pending, captured, failed, refunded"},
            ],
        },
        {
            "canonical_id": "bigquery:ecommerce.subscriptions",
            "name": "subscriptions",
            "dataset": "ecommerce",
            "domain": "finance",
            "description": "Recurring subscription data",
            "columns": [
                {"name": "subscription_id", "type": "STRING", "is_pk": True},
                {"name": "customer_id", "type": "STRING", "is_fk": True, "references": "customers.customer_id"},
                {"name": "plan_name", "type": "STRING"},
                {"name": "status", "type": "STRING", "description": "active, churned, paused, trial"},
                {"name": "mrr", "type": "FLOAT64", "description": "Monthly Recurring Revenue"},
                {"name": "arr", "type": "FLOAT64", "description": "Annual Recurring Revenue"},
                {"name": "start_date", "type": "DATE"},
                {"name": "end_date", "type": "DATE"},
                {"name": "renewal_date", "type": "DATE"},
            ],
        },
    ]

    with storage._driver.session(database=storage.config.database) as session:
        for table in tables:
            # Create table node
            session.run("""
                CREATE (t:Table {
                    canonical_id: $canonical_id,
                    name: $name,
                    dataset: $dataset,
                    domain: $domain,
                    description: $description
                })
            """, table)

            # Create column nodes and relationships
            for col in table["columns"]:
                col_id = f"{table['canonical_id']}.{col['name']}"
                session.run("""
                    MATCH (t:Table {canonical_id: $table_id})
                    CREATE (c:Column {
                        canonical_id: $col_id,
                        name: $name,
                        data_type: $type,
                        is_pk: $is_pk,
                        is_fk: $is_fk,
                        description: $description
                    })
                    CREATE (t)-[:HAS_COLUMN]->(c)
                """, {
                    "table_id": table["canonical_id"],
                    "col_id": col_id,
                    "name": col["name"],
                    "type": col.get("type", "STRING"),
                    "is_pk": col.get("is_pk", False),
                    "is_fk": col.get("is_fk", False),
                    "description": col.get("description", ""),
                })

        # Create foreign key relationships
        fk_relationships = [
            ("bigquery:ecommerce.orders", "bigquery:ecommerce.customers", "customer_id", "REFERENCES"),
            ("bigquery:ecommerce.order_items", "bigquery:ecommerce.orders", "order_id", "REFERENCES"),
            ("bigquery:ecommerce.order_items", "bigquery:ecommerce.products", "product_id", "REFERENCES"),
            ("bigquery:ecommerce.payments", "bigquery:ecommerce.orders", "order_id", "REFERENCES"),
            ("bigquery:ecommerce.subscriptions", "bigquery:ecommerce.customers", "customer_id", "REFERENCES"),
        ]

        for source_table, target_table, fk_column, rel_type in fk_relationships:
            session.run(f"""
                MATCH (source:Table {{canonical_id: $source_table}})
                MATCH (target:Table {{canonical_id: $target_table}})
                CREATE (source)-[:{rel_type} {{
                    column: $fk_column,
                    confidence: 1.0
                }}]->(target)
            """, {
                "source_table": source_table,
                "target_table": target_table,
                "fk_column": fk_column,
            })


def _load_glossary_terms(storage: Neo4jAdapter):
    """Load business glossary with 30+ terms and synonyms."""
    glossary_terms = [
        # Revenue terms
        {
            "canonical_id": "glossary:revenue",
            "name": "Revenue",
            "definition": "Total income from sales of goods or services",
            "domain": "finance",
            "sql_expression": "SUM(orders.net_amount)",
            "synonyms": ["sales", "income", "turnover"],
        },
        {
            "canonical_id": "glossary:gross_revenue",
            "name": "Gross Revenue",
            "definition": "Total revenue before any deductions",
            "domain": "finance",
            "sql_expression": "SUM(orders.total_amount)",
            "synonyms": ["total revenue", "gross sales"],
        },
        {
            "canonical_id": "glossary:net_revenue",
            "name": "Net Revenue",
            "definition": "Revenue after discounts and returns",
            "domain": "finance",
            "sql_expression": "SUM(orders.net_amount)",
            "synonyms": ["net sales"],
        },
        {
            "canonical_id": "glossary:arr",
            "name": "ARR",
            "definition": "Annual Recurring Revenue from subscriptions",
            "domain": "finance",
            "sql_expression": "SUM(subscriptions.arr) WHERE status='active'",
            "synonyms": ["annual recurring revenue", "yearly recurring"],
        },
        {
            "canonical_id": "glossary:mrr",
            "name": "MRR",
            "definition": "Monthly Recurring Revenue from subscriptions",
            "domain": "finance",
            "sql_expression": "SUM(subscriptions.mrr) WHERE status='active'",
            "synonyms": ["monthly recurring revenue"],
        },
        # Customer terms
        {
            "canonical_id": "glossary:customer",
            "name": "Customer",
            "definition": "An entity that has made at least one purchase",
            "domain": "customer",
            "sql_expression": "customers",
            "synonyms": ["buyer", "client", "account"],
        },
        {
            "canonical_id": "glossary:active_customer",
            "name": "Active Customer",
            "definition": "Customer with is_active=TRUE or recent order",
            "domain": "customer",
            "sql_expression": "customers WHERE is_active = TRUE",
            "synonyms": ["current customer", "live customer"],
        },
        {
            "canonical_id": "glossary:paying_customer",
            "name": "Paying Customer",
            "definition": "Customer with at least one captured payment",
            "domain": "customer",
            "sql_expression": "customers JOIN payments WHERE status='captured'",
            "synonyms": ["paid customer"],
        },
        {
            "canonical_id": "glossary:new_customer",
            "name": "New Customer",
            "definition": "Customer who signed up within the analysis period",
            "domain": "customer",
            "sql_expression": "customers WHERE signup_date >= :period_start",
            "synonyms": ["new signup", "new account"],
        },
        # Churn terms
        {
            "canonical_id": "glossary:churn",
            "name": "Churn",
            "definition": "Customer or revenue loss over time",
            "domain": "customer",
            "synonyms": ["attrition", "customer loss"],
        },
        {
            "canonical_id": "glossary:logo_churn",
            "name": "Logo Churn",
            "definition": "Percentage of customers lost",
            "domain": "customer",
            "sql_expression": "COUNT(churned_customers) / COUNT(total_customers)",
            "synonyms": ["customer churn rate"],
        },
        {
            "canonical_id": "glossary:revenue_churn",
            "name": "Revenue Churn",
            "definition": "Percentage of MRR lost from churned customers",
            "domain": "finance",
            "sql_expression": "SUM(lost_mrr) / SUM(total_mrr)",
            "synonyms": ["mrr churn"],
        },
        {
            "canonical_id": "glossary:net_revenue_churn",
            "name": "Net Revenue Churn",
            "definition": "Revenue churn minus expansion revenue",
            "domain": "finance",
            "sql_expression": "(SUM(lost_mrr) - SUM(expansion_mrr)) / SUM(total_mrr)",
            "synonyms": ["net churn"],
        },
        # Metric terms
        {
            "canonical_id": "glossary:conversion_rate",
            "name": "Conversion Rate",
            "definition": "Percentage of prospects that convert to customers",
            "domain": "sales",
            "synonyms": ["conversion", "close rate"],
        },
        {
            "canonical_id": "glossary:aov",
            "name": "AOV",
            "definition": "Average Order Value",
            "domain": "sales",
            "sql_expression": "AVG(orders.net_amount)",
            "synonyms": ["average order value", "avg order"],
        },
        {
            "canonical_id": "glossary:ltv",
            "name": "LTV",
            "definition": "Customer Lifetime Value",
            "domain": "customer",
            "sql_expression": "SUM(orders.net_amount) per customer",
            "synonyms": ["lifetime value", "clv", "customer lifetime value"],
        },
        # Quarter terms
        {
            "canonical_id": "glossary:quarter",
            "name": "Quarter",
            "definition": "Three-month business period",
            "domain": "finance",
            "synonyms": ["q", "qtr"],
        },
        {
            "canonical_id": "glossary:calendar_quarter",
            "name": "Calendar Quarter",
            "definition": "Quarter based on calendar year (Q1=Jan-Mar)",
            "domain": "finance",
            "synonyms": ["cal quarter"],
        },
        {
            "canonical_id": "glossary:fiscal_quarter",
            "name": "Fiscal Quarter",
            "definition": "Quarter based on fiscal year (may differ)",
            "domain": "finance",
            "synonyms": ["fy quarter"],
        },
        # Performance terms
        {
            "canonical_id": "glossary:performance",
            "name": "Performance",
            "definition": "Measure of success or achievement",
            "domain": "analytics",
            "synonyms": ["results", "metrics"],
        },
        {
            "canonical_id": "glossary:growth",
            "name": "Growth",
            "definition": "Increase over time, typically in revenue or customers",
            "domain": "analytics",
            "synonyms": ["increase", "expansion"],
        },
        # Cost terms
        {
            "canonical_id": "glossary:cost",
            "name": "Cost",
            "definition": "Expense incurred in business operations",
            "domain": "finance",
            "synonyms": ["expense", "spend"],
        },
        {
            "canonical_id": "glossary:cogs",
            "name": "COGS",
            "definition": "Cost of Goods Sold - direct product costs",
            "domain": "finance",
            "sql_expression": "SUM(products.cost * order_items.quantity)",
            "synonyms": ["cost of goods sold", "direct costs"],
        },
        # Additional terms
        {
            "canonical_id": "glossary:discount",
            "name": "Discount",
            "definition": "Reduction in price from list price",
            "domain": "sales",
            "sql_expression": "orders.discount_amount",
            "synonyms": ["promo", "reduction"],
        },
        {
            "canonical_id": "glossary:payment_failure",
            "name": "Payment Failure",
            "definition": "Unsuccessful payment attempt",
            "domain": "finance",
            "sql_expression": "payments WHERE status='failed'",
            "synonyms": ["failed payment", "declined payment"],
        },
        {
            "canonical_id": "glossary:retention",
            "name": "Retention",
            "definition": "Keeping customers over time",
            "domain": "customer",
            "synonyms": ["customer retention", "loyalty"],
        },
        {
            "canonical_id": "glossary:high_value",
            "name": "High Value",
            "definition": "Customers with above-average spend or LTV",
            "domain": "customer",
            "synonyms": ["valuable", "premium", "vip"],
        },
        {
            "canonical_id": "glossary:product_category",
            "name": "Product Category",
            "definition": "Classification of products into groups",
            "domain": "product",
            "sql_expression": "products.category_name",
            "synonyms": ["category", "product type"],
        },
        {
            "canonical_id": "glossary:segment",
            "name": "Segment",
            "definition": "Customer classification by characteristics",
            "domain": "customer",
            "sql_expression": "customers.segment",
            "synonyms": ["customer segment", "tier"],
        },
        {
            "canonical_id": "glossary:region",
            "name": "Region",
            "definition": "Geographic area for business operations",
            "domain": "customer",
            "sql_expression": "customers.region",
            "synonyms": ["geography", "territory"],
        },
    ]

    with storage._driver.session(database=storage.config.database) as session:
        for term in glossary_terms:
            # Create glossary term
            session.run("""
                CREATE (g:GlossaryTerm {
                    canonical_id: $canonical_id,
                    name: $name,
                    definition: $definition,
                    domain: $domain,
                    sql_expression: $sql_expression
                })
            """, {
                "canonical_id": term["canonical_id"],
                "name": term["name"],
                "definition": term["definition"],
                "domain": term["domain"],
                "sql_expression": term.get("sql_expression", ""),
            })

            # Create synonyms
            for synonym in term.get("synonyms", []):
                session.run("""
                    MATCH (g:GlossaryTerm {canonical_id: $term_id})
                    CREATE (s:Synonym {name: $synonym})
                    CREATE (g)-[:HAS_SYNONYM]->(s)
                """, {
                    "term_id": term["canonical_id"],
                    "synonym": synonym,
                })

        # Link glossary terms to tables
        term_table_links = [
            ("glossary:revenue", "bigquery:ecommerce.orders"),
            ("glossary:gross_revenue", "bigquery:ecommerce.orders"),
            ("glossary:net_revenue", "bigquery:ecommerce.orders"),
            ("glossary:arr", "bigquery:ecommerce.subscriptions"),
            ("glossary:mrr", "bigquery:ecommerce.subscriptions"),
            ("glossary:customer", "bigquery:ecommerce.customers"),
            ("glossary:active_customer", "bigquery:ecommerce.customers"),
            ("glossary:paying_customer", "bigquery:ecommerce.customers"),
            ("glossary:ltv", "bigquery:ecommerce.customers"),
            ("glossary:aov", "bigquery:ecommerce.orders"),
            ("glossary:cogs", "bigquery:ecommerce.products"),
            ("glossary:discount", "bigquery:ecommerce.orders"),
            ("glossary:payment_failure", "bigquery:ecommerce.payments"),
            ("glossary:segment", "bigquery:ecommerce.customers"),
            ("glossary:region", "bigquery:ecommerce.customers"),
            ("glossary:product_category", "bigquery:ecommerce.products"),
        ]

        for term_id, table_id in term_table_links:
            session.run("""
                MATCH (g:GlossaryTerm {canonical_id: $term_id})
                MATCH (t:Table {canonical_id: $table_id})
                CREATE (g)-[:MAPS_TO]->(t)
            """, {
                "term_id": term_id,
                "table_id": table_id,
            })


def _load_role_configurations(storage: Neo4jAdapter):
    """Load role-based default configurations."""
    roles = [
        {
            "role_id": "role:sales",
            "name": "Sales",
            "default_revenue_metric": "glossary:arr",
            "default_customer_metric": "glossary:active_customer",
            "preferred_domains": ["sales", "customer"],
            "default_tables": ["customers", "orders", "subscriptions"],
        },
        {
            "role_id": "role:finance",
            "name": "Finance",
            "default_revenue_metric": "glossary:net_revenue",
            "default_customer_metric": "glossary:paying_customer",
            "preferred_domains": ["finance"],
            "default_tables": ["payments", "subscriptions", "orders"],
        },
        {
            "role_id": "role:product",
            "name": "Product",
            "default_revenue_metric": "glossary:mrr",
            "default_customer_metric": "glossary:active_customer",
            "preferred_domains": ["product", "analytics"],
            "default_tables": ["products", "order_items", "customers"],
        },
        {
            "role_id": "role:marketing",
            "name": "Marketing",
            "default_revenue_metric": "glossary:gross_revenue",
            "default_customer_metric": "glossary:new_customer",
            "preferred_domains": ["marketing", "customer"],
            "default_tables": ["customers", "orders"],
        },
    ]

    with storage._driver.session(database=storage.config.database) as session:
        for role in roles:
            session.run("""
                CREATE (r:Role {
                    canonical_id: $role_id,
                    name: $name,
                    default_revenue_metric: $default_revenue_metric,
                    default_customer_metric: $default_customer_metric,
                    preferred_domains: $preferred_domains,
                    default_tables: $default_tables
                })
            """, role)

            # Link role to preferred glossary terms
            session.run("""
                MATCH (r:Role {canonical_id: $role_id})
                MATCH (g:GlossaryTerm {canonical_id: $revenue_metric})
                CREATE (r)-[:PREFERS_METRIC {context: 'revenue'}]->(g)
            """, {
                "role_id": role["role_id"],
                "revenue_metric": role["default_revenue_metric"],
            })

            session.run("""
                MATCH (r:Role {canonical_id: $role_id})
                MATCH (g:GlossaryTerm {canonical_id: $customer_metric})
                CREATE (r)-[:PREFERS_METRIC {context: 'customer'}]->(g)
            """, {
                "role_id": role["role_id"],
                "customer_metric": role["default_customer_metric"],
            })


def _load_user_history(storage: Neo4jAdapter):
    """Load simulated user query history."""
    users = [
        {"user_id": "user:sales_rep_1", "role": "sales"},
        {"user_id": "user:finance_analyst_1", "role": "finance"},
        {"user_id": "user:product_manager_1", "role": "product"},
        {"user_id": "user:marketing_analyst_1", "role": "marketing"},
    ]

    # Simulated query patterns
    query_patterns = [
        # Sales rep queries customers and orders frequently
        {"user_id": "user:sales_rep_1", "table": "bigquery:ecommerce.customers", "count": 45},
        {"user_id": "user:sales_rep_1", "table": "bigquery:ecommerce.orders", "count": 38},
        {"user_id": "user:sales_rep_1", "table": "bigquery:ecommerce.subscriptions", "count": 22},

        # Finance analyst queries payments and subscriptions
        {"user_id": "user:finance_analyst_1", "table": "bigquery:ecommerce.payments", "count": 52},
        {"user_id": "user:finance_analyst_1", "table": "bigquery:ecommerce.subscriptions", "count": 41},
        {"user_id": "user:finance_analyst_1", "table": "bigquery:ecommerce.orders", "count": 28},

        # Product manager queries products and order_items
        {"user_id": "user:product_manager_1", "table": "bigquery:ecommerce.products", "count": 48},
        {"user_id": "user:product_manager_1", "table": "bigquery:ecommerce.order_items", "count": 35},
        {"user_id": "user:product_manager_1", "table": "bigquery:ecommerce.customers", "count": 18},

        # Marketing analyst queries customers and orders
        {"user_id": "user:marketing_analyst_1", "table": "bigquery:ecommerce.customers", "count": 55},
        {"user_id": "user:marketing_analyst_1", "table": "bigquery:ecommerce.orders", "count": 32},
    ]

    with storage._driver.session(database=storage.config.database) as session:
        # Create users
        for user in users:
            session.run("""
                CREATE (u:User {
                    id: $user_id,
                    role: $role
                })
            """, user)

        # Create query history
        now = datetime.utcnow()
        for pattern in query_patterns:
            # Distribute queries over last 90 days
            for i in range(pattern["count"]):
                days_ago = i * 90 // pattern["count"]
                query_time = now - timedelta(days=days_ago)
                session_id = str(uuid.uuid4())

                session.run("""
                    MATCH (u:User {id: $user_id})
                    MATCH (t:Table {canonical_id: $table_id})
                    CREATE (u)-[:QUERIED {
                        timestamp: $timestamp,
                        session_id: $session_id
                    }]->(t)
                """, {
                    "user_id": pattern["user_id"],
                    "table_id": pattern["table"],
                    "timestamp": query_time.isoformat(),
                    "session_id": session_id,
                })


# =============================================================================
# Component Fixtures
# =============================================================================

@pytest.fixture
def entry_point_config() -> EntryPointConfig:
    """Default entry point configuration for tests."""
    return EntryPointConfig(
        max_results_per_source=20,
        max_merged_results=10,
        enable_glossary_search=True,
        enable_direct_match=True,
        enable_history_search=True,
    )


@pytest.fixture
def algorithm_config() -> AlgorithmConfig:
    """Default algorithm configuration for tests."""
    return AlgorithmConfig(
        max_forward_depth=5,
        max_backward_depth=5,
        min_confidence_threshold=0.3,
        enable_bidirectional=True,
        timeout_ms=5000,
    )


@pytest.fixture
def hybrid_search(neo4j_with_demo_data, entry_point_config) -> HybridEntryPointSearch:
    """Hybrid entry point search with demo data."""
    return HybridEntryPointSearch(neo4j_with_demo_data, entry_point_config)


@pytest.fixture
def bidirectional_search(neo4j_with_demo_data, algorithm_config) -> BidirectionalSearch:
    """Bidirectional search algorithm with demo data."""
    return BidirectionalSearch(neo4j_with_demo_data, algorithm_config)


@pytest.fixture
def relevance_pruner(neo4j_with_demo_data, algorithm_config) -> RelevancePruner:
    """Relevance pruner with demo data."""
    return RelevancePruner(neo4j_with_demo_data, algorithm_config)


@pytest.fixture
def indexed_entry_points(neo4j_with_demo_data, algorithm_config) -> IndexedEntryPoints:
    """Indexed entry points with demo data."""
    return IndexedEntryPoints(neo4j_with_demo_data, algorithm_config)


# =============================================================================
# Test Data Access Helpers
# =============================================================================

@pytest.fixture
def table_ids() -> Dict[str, str]:
    """Canonical IDs for core tables."""
    return {
        "customers": "bigquery:ecommerce.customers",
        "products": "bigquery:ecommerce.products",
        "orders": "bigquery:ecommerce.orders",
        "order_items": "bigquery:ecommerce.order_items",
        "payments": "bigquery:ecommerce.payments",
        "subscriptions": "bigquery:ecommerce.subscriptions",
    }


@pytest.fixture
def glossary_term_ids() -> Dict[str, str]:
    """Canonical IDs for key glossary terms."""
    return {
        "revenue": "glossary:revenue",
        "gross_revenue": "glossary:gross_revenue",
        "net_revenue": "glossary:net_revenue",
        "arr": "glossary:arr",
        "mrr": "glossary:mrr",
        "customer": "glossary:customer",
        "active_customer": "glossary:active_customer",
        "churn": "glossary:churn",
        "logo_churn": "glossary:logo_churn",
        "revenue_churn": "glossary:revenue_churn",
        "conversion_rate": "glossary:conversion_rate",
        "aov": "glossary:aov",
        "ltv": "glossary:ltv",
    }


@pytest.fixture
def user_ids() -> Dict[str, str]:
    """User IDs for testing user context."""
    return {
        "sales": "user:sales_rep_1",
        "finance": "user:finance_analyst_1",
        "product": "user:product_manager_1",
        "marketing": "user:marketing_analyst_1",
    }


# =============================================================================
# Performance Measurement Helpers
# =============================================================================

class PerformanceTimer:
    """Context manager for measuring execution time."""

    def __init__(self, name: str = "operation"):
        self.name = name
        self.start_time: float = 0
        self.elapsed_ms: float = 0

    def __enter__(self):
        self.start_time = time.perf_counter()
        return self

    def __exit__(self, *args):
        self.elapsed_ms = (time.perf_counter() - self.start_time) * 1000


@pytest.fixture
def performance_timer():
    """Factory for creating performance timers."""
    return PerformanceTimer


# =============================================================================
# Async Test Helpers
# =============================================================================

@pytest.fixture
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
