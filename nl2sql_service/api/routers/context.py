"""
Context Endpoint - Assemble rich context package for LLM

Step 3 of the NL2SQL pipeline.
Builds a comprehensive context package with schema, semantic, and sample data.
"""

import time
from datetime import datetime, date
from typing import List, Dict, Any
from fastapi import APIRouter, Depends

from ..models.requests import ContextRequest
from ..models.responses import (
    ContextResponse,
    ResponseStatus,
    ContextPackage,
    SchemaContext,
    SemanticContext,
    TemporalContext,
    SamplesContext,
    TableSchema,
    ColumnInfo,
    Relationship,
    MetricDefinition,
    DimensionDefinition,
    BusinessTermDefinition,
    ExampleQuery,
)
from ..dependencies import get_graph_api_client

router = APIRouter(prefix="/context", tags=["context"])


@router.post("", response_model=ContextResponse)
async def build_context(
    request: ContextRequest,
    # graph_client = Depends(get_graph_api_client),
) -> ContextResponse:
    """
    Build a rich context package for LLM SQL generation.

    This is Step 3 of the NL2SQL pipeline:
    1. Fetch full schema details for selected tables
    2. Include semantic metadata (metrics, dimensions, business terms)
    3. Add temporal context for date handling
    4. Include example queries for few-shot learning

    The context package is designed for Google Conversational Analytics format
    but can be adapted to other LLM formats.

    Returns:
        ContextResponse with complete context package.
    """
    start_time = time.time()

    # Build schema context
    schema_context = await _build_schema_context(request)

    # Build semantic context
    semantic_context = await _build_semantic_context(request)

    # Build temporal context
    temporal_context = _build_temporal_context()

    # Build samples context
    samples_context = await _build_samples_context(request)

    # Assemble full context package
    context_package = ContextPackage(
        schema_context=schema_context,
        semantic=semantic_context,
        temporal=temporal_context,
        samples=samples_context
    )

    processing_time = int((time.time() - start_time) * 1000)

    return ContextResponse(
        request_id=request.request_id,
        status=ResponseStatus.SUCCESS,
        context_package=context_package,
        processing_time_ms=processing_time
    )


async def _build_schema_context(request: ContextRequest) -> SchemaContext:
    """
    Build schema context with full table and column details.

    TODO: Fetch actual metadata from Graph API.
    """
    tables = []
    relationships = []

    # Build table schemas from request
    for table_input in request.tables:
        columns = _build_column_info(table_input.name, table_input.columns)

        # Derive fully-qualified name from canonical ID
        # e.g. "bigquery:proj.dataset.table" → "proj.dataset.table"
        table_id = table_input.id
        if table_id.startswith("bigquery:"):
            full_name = table_id[len("bigquery:"):]
        elif table_id.startswith("dbt_model:"):
            # dbt_model:package.model → just use table name (no project prefix)
            full_name = table_input.name
        else:
            full_name = table_input.name

        tables.append(TableSchema(
            name=table_input.name,
            full_name=full_name,
            description=_get_table_description(table_input.name),
            columns=columns,
            row_count=_get_mock_row_count(table_input.name),
            partition_key=_get_partition_key(table_input.name)
        ))

    # Build relationships from join paths
    for join_path in request.join_paths:
        if len(join_path.tables) == 2:
            # Parse join condition to get columns
            condition = join_path.condition
            # Simple parsing: "table1.col1 = table2.col2"
            parts = condition.replace(" ", "").split("=")
            if len(parts) == 2:
                relationships.append(Relationship(
                    **{
                        "from": parts[0],
                        "to": parts[1],
                        "type": "MANY_TO_ONE",
                        "cardinality": "N:1"
                    }
                ))

    return SchemaContext(
        tables=tables,
        relationships=relationships
    )


async def _build_semantic_context(request: ContextRequest) -> SemanticContext:
    """
    Build semantic context with metrics, dimensions, and business terms.

    TODO: Fetch from Graph API semantic layer.
    """
    metrics = []
    dimensions = []
    business_terms = []

    # Extract from tables
    table_names = {t.name for t in request.tables}

    if "fct_orders" in table_names:
        metrics.extend([
            MetricDefinition(
                name="Total Revenue",
                expression="SUM(revenue)",
                description="Sum of net revenue across all orders"
            ),
            MetricDefinition(
                name="Order Count",
                expression="COUNT(DISTINCT order_id)",
                description="Number of unique orders"
            ),
            MetricDefinition(
                name="Average Order Value",
                expression="SUM(revenue) / COUNT(DISTINCT order_id)",
                description="Average revenue per order"
            ),
        ])

        business_terms.append(BusinessTermDefinition(
            term="revenue",
            definition="Net revenue after discounts and returns, in USD",
            synonyms=["sales", "income", "earnings"],
            related_columns=["fct_orders.revenue"]
        ))

    if "dim_customers" in table_names:
        dimensions.append(DimensionDefinition(
            name="Customer",
            table="dim_customers",
            key_column="customer_id",
            display_column="customer_name"
        ))

        business_terms.append(BusinessTermDefinition(
            term="customer",
            definition="A person or organization that purchases products",
            synonyms=["client", "buyer", "account"],
            related_columns=["dim_customers.customer_id", "dim_customers.customer_name"]
        ))

    if "dim_products" in table_names:
        dimensions.append(DimensionDefinition(
            name="Product",
            table="dim_products",
            key_column="product_id",
            display_column="product_name"
        ))

    return SemanticContext(
        metrics=metrics,
        dimensions=dimensions,
        business_terms=business_terms
    )


def _build_temporal_context() -> TemporalContext:
    """
    Build temporal context for date/time handling.
    """
    today = date.today()

    # Calculate current quarter
    quarter = (today.month - 1) // 3 + 1
    quarter_start_month = (quarter - 1) * 3 + 1
    quarter_start = date(today.year, quarter_start_month, 1)

    # Quarter end
    if quarter == 4:
        quarter_end = date(today.year, 12, 31)
    else:
        quarter_end = date(today.year, quarter_start_month + 3, 1)
        quarter_end = date(quarter_end.year, quarter_end.month, 1)
        # Go back one day to get last day of previous month
        from datetime import timedelta
        quarter_end = quarter_end - timedelta(days=1)

    return TemporalContext(
        current_date=today.isoformat(),
        current_quarter=f"Q{quarter} {today.year}",
        quarter_start=quarter_start.isoformat(),
        quarter_end=quarter_end.isoformat(),
        fiscal_year_start_month=1
    )


async def _build_samples_context(request: ContextRequest) -> SamplesContext:
    """
    Build samples context with example queries and sample values.

    TODO: Fetch from Graph API query history.
    """
    queries = []
    values: Dict[str, List[Any]] = {}

    # Mock example queries based on tables
    table_names = {t.name for t in request.tables}

    if "fct_orders" in table_names and "dim_customers" in table_names:
        queries.append(ExampleQuery(
            question="Top customers by revenue",
            sql="""SELECT
    dc.customer_name,
    SUM(fo.revenue) as total_revenue
FROM project.analytics.fct_orders fo
JOIN project.analytics.dim_customers dc
    ON fo.customer_id = dc.customer_id
GROUP BY 1
ORDER BY 2 DESC
LIMIT 10""",
            similarity=0.85
        ))

    if "fct_orders" in table_names:
        queries.append(ExampleQuery(
            question="Monthly revenue trend",
            sql="""SELECT
    DATE_TRUNC(order_date, MONTH) as month,
    SUM(revenue) as total_revenue
FROM project.analytics.fct_orders
GROUP BY 1
ORDER BY 1""",
            similarity=0.70
        ))

    # Mock sample values
    if "dim_customers" in table_names:
        values["dim_customers.region"] = ["North America", "Europe", "Asia Pacific", "Latin America"]
        values["dim_customers.segment"] = ["Enterprise", "SMB", "Consumer"]

    if "dim_products" in table_names:
        values["dim_products.category"] = ["Electronics", "Clothing", "Home & Garden", "Sports"]

    return SamplesContext(
        queries=queries,
        values=values
    )


def _build_column_info(table_name: str, column_names: List[str]) -> List[ColumnInfo]:
    """
    Generate mock column info.

    TODO: Fetch from Graph API.
    """
    columns = []

    column_metadata = {
        # fct_orders columns
        "order_id": {"type": "STRING", "description": "Unique order identifier", "is_primary_key": True},
        "customer_id": {"type": "STRING", "description": "Reference to customer", "is_foreign_key": True},
        "product_id": {"type": "STRING", "description": "Reference to product", "is_foreign_key": True},
        "revenue": {"type": "FLOAT64", "description": "Net revenue in USD", "business_term": "revenue"},
        "quantity": {"type": "INT64", "description": "Number of items ordered"},
        "order_date": {"type": "DATE", "description": "Date when order was placed"},

        # dim_customers columns
        "customer_name": {"type": "STRING", "description": "Customer display name"},
        "region": {"type": "STRING", "description": "Geographic region"},
        "segment": {"type": "STRING", "description": "Customer segment (Enterprise, SMB, Consumer)"},
        "created_at": {"type": "TIMESTAMP", "description": "When customer was created"},

        # dim_products columns
        "product_name": {"type": "STRING", "description": "Product display name"},
        "category": {"type": "STRING", "description": "Product category"},
        "price": {"type": "FLOAT64", "description": "Unit price in USD"},
    }

    for col_name in column_names:
        meta = column_metadata.get(col_name, {"type": "STRING", "description": ""})
        columns.append(ColumnInfo(
            name=col_name,
            type=meta.get("type", "STRING"),
            description=meta.get("description"),
            business_term=meta.get("business_term"),
            is_primary_key=meta.get("is_primary_key", False),
            is_foreign_key=meta.get("is_foreign_key", False),
        ))

    return columns


def _get_table_description(table_name: str) -> str:
    """Get table description."""
    descriptions = {
        "fct_orders": "Fact table containing all order transactions with revenue and quantity metrics",
        "dim_customers": "Customer dimension with demographic and segmentation data",
        "dim_products": "Product dimension with category and pricing information",
    }
    return descriptions.get(table_name, f"Table {table_name}")


def _get_mock_row_count(table_name: str) -> int:
    """Get mock row count."""
    counts = {
        "fct_orders": 15000000,
        "dim_customers": 500000,
        "dim_products": 50000,
    }
    return counts.get(table_name, 10000)


def _get_partition_key(table_name: str) -> str | None:
    """Get partition key if applicable."""
    partitions = {
        "fct_orders": "order_date",
    }
    return partitions.get(table_name)
