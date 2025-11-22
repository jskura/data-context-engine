"""
End-to-End Tests for ContextEngine.

This package contains E2E tests that validate the complete extraction
workflow using real BigQuery, dbt, and Neo4j instances.

Test Categories:
- Full workflow tests: Complete extraction from source to graph
- BigQuery data quality tests: Validate BigQuery extractor output
- dbt data quality tests: Validate dbt extractor output
- Cross-extractor linkage tests: Validate entity resolution
- Error scenario tests: Validate error handling
- Performance tests: Validate performance benchmarks
"""
