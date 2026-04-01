"""Tests for the output schema (Pydantic model used by Formatter Agent)."""

from knowledge_extraction.context_search.output_schema import (
    ContextSearchResultSchema,
    SearchTableSchema,
    SearchColumnSchema,
    SearchJoinSchema,
    SearchConceptSchema,
    ExampleQuerySchema,
)


def test_minimal_valid_schema():
    schema = ContextSearchResultSchema(
        tables=[
            SearchTableSchema(entity_id="t:1", name="orders")
        ],
        confidence=0.5,
    )
    assert len(schema.tables) == 1
    assert schema.confidence == 0.5
    assert schema.joins == []
    assert schema.concepts == []


def test_full_schema():
    schema = ContextSearchResultSchema(
        tables=[
            SearchTableSchema(
                entity_id="t:1",
                name="orders",
                description="Order table",
                dataset="analytics",
                columns=[
                    SearchColumnSchema(
                        name="id", data_type="INT64", is_key=True
                    )
                ],
                relevance_reasoning="primary fact table",
                confidence=0.95,
            )
        ],
        joins=[
            SearchJoinSchema(
                from_table="orders",
                to_table="customers",
                join_condition="orders.cust_id = customers.id",
                confidence=0.8,
                source="foreign_key",
            )
        ],
        concepts=[
            SearchConceptSchema(
                concept="revenue",
                resolved_entity_id="t:1",
                definition="total sales",
                confidence=0.9,
            )
        ],
        example_queries=[
            ExampleQuerySchema(
                natural_language="total orders",
                sql="SELECT COUNT(*) FROM orders",
                tables_used=["orders"],
            )
        ],
        sql_guidance={"revenue": "SUM(amount)"},
        confidence=0.85,
        reasoning="test reasoning",
    )
    assert len(schema.tables[0].columns) == 1
    assert schema.tables[0].columns[0].is_key is True
    assert schema.sql_guidance["revenue"] == "SUM(amount)"


def test_schema_json_roundtrip():
    schema = ContextSearchResultSchema(
        tables=[SearchTableSchema(entity_id="t:1", name="orders")],
        confidence=0.7,
        reasoning="test",
    )
    json_str = schema.model_dump_json()
    parsed = ContextSearchResultSchema.model_validate_json(json_str)
    assert parsed.tables[0].name == "orders"
    assert parsed.confidence == 0.7
