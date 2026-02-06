"""
Usage Analysis Module.

Ingests query usage data from BigQuery INFORMATION_SCHEMA.JOBS
and creates co-occurrence relationships.
"""

from .ingestion import BigQueryUsageIngester
from .co_occurrence import CoOccurrenceAnalyzer
