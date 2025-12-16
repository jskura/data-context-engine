"""
Predefined Resolution Rules.

This module provides pre-configured resolution rules for common
entity type pairs in data platforms. Each rule combines blocking
strategies and matchers optimized for specific use cases.

Available Rules:
- BigQueryDbtRule: Match BigQuery tables/views with dbt models
- BigQueryDataplexRule: Match BigQuery with Dataplex catalog entries
- GlossaryRule: Link glossary terms to data assets

Example usage:
    ```python
    from knowledge_extraction.resolution.rules import (
        BigQueryDbtRule,
        create_default_engine,
    )

    # Use predefined rule
    rule = BigQueryDbtRule()
    engine = rule.create_engine(storage)

    # Or use factory for complete setup
    engine = create_default_engine(storage)
    result = await engine.resolve()
    ```
"""

from .bigquery_dbt import BigQueryDbtRule
from .bigquery_dataplex import BigQueryDataplexRule
from .glossary import GlossaryRule
from .factory import create_default_engine, ResolutionRule

__all__ = [
    "BigQueryDbtRule",
    "BigQueryDataplexRule",
    "GlossaryRule",
    "create_default_engine",
    "ResolutionRule",
]
