"""
Knowledge extraction plugins.

This package contains extractors for various data sources.
All extractors implement the KnowledgeExtractorPlugin interface defined in core.plugin_base.

Available Extractors:
- BigQueryExtractor: Extracts metadata from Google BigQuery
- BigQueryUsageExtractor: Extracts usage statistics from BigQuery query logs
- DbtExtractor: Extracts models, tests, and lineage from dbt projects
- DataformExtractor: Extracts workflows and transformations from Dataform
- DataplexCatalogExtractor: Extracts entries and aspects from Dataplex Catalog
- DataplexLineageExtractor: Extracts lineage from Dataplex Data Lineage API
- DataplexGlossaryExtractor: Extracts business glossary from Dataplex Business Glossary API
"""

from .bigquery_extractor import BigQueryExtractor, BigQueryExtractorConfig, AuthenticationMethod
from .bigquery_usage import BigQueryUsageExtractor, BigQueryUsageConfig, BigQueryUsageExtractorConfig, UsageExtractionConfig
from .dbt_extractor import DbtExtractor, DbtExtractorConfig
from .dataform_extractor import DataformExtractor, DataformExtractorConfig
from .dataplex_catalog_extractor import DataplexCatalogExtractor, DataplexCatalogExtractorConfig
from .dataplex_lineage_extractor import DataplexLineageExtractor, DataplexLineageExtractorConfig
from .dataplex_glossary_extractor import DataplexGlossaryExtractor, DataplexGlossaryExtractorConfig

__all__ = [
    # BigQuery
    "BigQueryExtractor",
    "BigQueryExtractorConfig",
    "AuthenticationMethod",
    # BigQuery Usage
    "BigQueryUsageExtractor",
    "BigQueryUsageConfig",
    "BigQueryUsageExtractorConfig",
    "UsageExtractionConfig",
    # dbt
    "DbtExtractor",
    "DbtExtractorConfig",
    # Dataform
    "DataformExtractor",
    "DataformExtractorConfig",
    # Dataplex Catalog
    "DataplexCatalogExtractor",
    "DataplexCatalogExtractorConfig",
    # Dataplex Lineage
    "DataplexLineageExtractor",
    "DataplexLineageExtractorConfig",
    # Dataplex Glossary
    "DataplexGlossaryExtractor",
    "DataplexGlossaryExtractorConfig",
]
