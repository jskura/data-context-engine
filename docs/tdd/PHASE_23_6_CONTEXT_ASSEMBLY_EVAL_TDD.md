# Phase 23.6 Technical Design Document: Context Assembly Evaluation

**Version**: 1.0
**Date**: 2026-02-11
**Status**: Ready for Implementation
**Depends on**: Phase 23.1 (BaseRunner/BaseEvaluator abstractions, EvalStorageAdapter)
**PRD**: `docs/design/BENCHMARKING_PRD.md` (Section 5.3, Phase 23.6)

---

## 1. Context

### 1.1 Problem

The platform's 7-step context generation pipeline (`POST /api/v1/deep/context/generate`) assembles context packages that include table schemas, glossary terms, relationships, semantic mappings, and discovery provenance. This pipeline is the backbone of NL2SQL and any future LLM-powered feature -- yet there is no systematic way to measure its quality.

Today, the only feedback on context quality is indirect: if NL2SQL produces bad SQL, was it the context pipeline's fault or the LLM's? Without isolating context quality, debugging regressions is guesswork.

### 1.2 What We Are Building

A context assembly evaluation runner and evaluator that:

1. Sends each of 75 business questions (from `demo/data/BUSINESS_QUESTIONS.md`) to the context generation endpoint with each of 6 persona roles.
2. Parses the returned `ContextPackage` to extract tables, terms, relationships, token counts, and discovery provenance.
3. Compares against per-question expected values defined in a YAML overlay file (`eval/questions/context_expected.yaml`).
4. Produces metrics: table coverage, term resolution accuracy, schema completeness, relationship inclusion, role sensitivity, embedding discovery stats, token budget compliance, pipeline latency, and provenance accuracy.
5. Outputs an `EvalReport` compatible with the Phase 23.1 framework, storable in Neo4j's `eval` database and displayable in the Benchmarks UI.

### 1.3 What We Are NOT Building

- SQL execution validation (that is NL2SQL eval, Phase 23.1 scope).
- Changes to the context generation pipeline itself.
- New API endpoints (we consume the existing `/deep/context/generate`).
- UI components (the Benchmarks page from Phase 23.3-23.4 renders any `EvalReport`).

---

## 2. Architecture

### 2.1 Component Hierarchy

```
knowledge_extraction/eval/
    __init__.py                          # Existing
    models.py                            # Existing (EvalQuestion, PersonaRole, etc.)
    questions.py                         # Existing (QuestionLoader)
    base.py                              # Phase 23.1 (BaseRunner, BaseEvaluator)
    storage.py                           # Phase 23.1 (EvalStorageAdapter)
    runner.py                            # Existing NL2SQL runner
    evaluator.py                         # Existing NL2SQL evaluator
    reporter.py                          # Existing
    tracker.py                           # Existing
    context_assembly/                    # NEW (this TDD)
        __init__.py
        models.py                        # ContextAssemblyResult, ContextExpectedValues
        runner.py                        # ContextAssemblyRunner(BaseRunner)
        evaluator.py                     # ContextAssemblyEvaluator(BaseEvaluator)

eval/
    questions/
        context_expected.yaml            # NEW: per-question expected tables/terms

tests/unit/eval/
    test_context_assembly_runner.py      # NEW
    test_context_assembly_evaluator.py   # NEW
```

### 2.2 Data Flow

```
BUSINESS_QUESTIONS.md ──► QuestionLoader ──► EvalQuestion[]
                                                  │
eval/questions/context_expected.yaml ──► ContextExpectedLoader ──► ContextExpected{}
                                                  │                   (keyed by question_id)
                                                  ▼
                                    ContextAssemblyRunner
                                         │
                                         │  POST /api/v1/deep/context/generate
                                         │  { question, user_role, enable_embeddings }
                                         │
                                         ▼
                                  ContextGenerationResponse
                                    {context_package, tables_included,
                                     token_estimate, took_ms}
                                         │
                                         ▼  (parse response)
                                  ContextAssemblyResult[]
                                         │
                                         ▼
                                  ContextAssemblyEvaluator
                                    - table coverage
                                    - term resolution accuracy
                                    - schema completeness
                                    - relationship inclusion
                                    - role sensitivity
                                    - embedding discovery
                                    - token budget
                                    - pipeline latency
                                    - provenance accuracy
                                         │
                                         ▼
                                     EvalReport
                                     (eval_type="context_assembly")
```

### 2.3 API Contract

The runner calls the existing endpoint:

```
POST /api/v1/deep/context/generate
```

**Request** (from `ContextGenerationRequest` in `knowledge_extraction/api/routers/deep.py`):

```json
{
  "question": "What was our revenue last quarter?",
  "user_role": "FINANCE",
  "enable_embeddings": true,
  "max_tokens": 128000,
  "include_examples": false
}
```

**Response** (from `ContextGenerationResponse`):

```json
{
  "question": "What was our revenue last quarter?",
  "context_package": {
    "question": "...",
    "confidence": 0.82,
    "confidence_level": "medium",
    "business_concepts": [
      {"concept": "revenue", "type": "metric", "confidence": 0.9, ...}
    ],
    "semantic_mappings": [
      {
        "concept": {"concept": "revenue", ...},
        "glossary_term": {"term_name": "revenue", "definition": "...", "discovery_source": "keyword"},
        "sql_expression": "SUM(gross_amount)",
        "column_references": ["col:fct_revenue.gross_amount"],
        "discovery_source": "keyword",
        ...
      }
    ],
    "recommended_tables": [
      {
        "canonical_id": "table:fct_revenue",
        "name": "fct_revenue",
        "columns": [...],
        "relevance_score": 0.95,
        "discovery_source": "keyword",
        ...
      }
    ],
    "join_paths": [...],
    "prompt_context": "# Question\n...",
    "metadata": {
      "traversal_time_ms": 150,
      "layers_traversed": 4,
      "nodes_visited": 42,
      ...
    },
    ...
  },
  "tables_included": 5,
  "columns_included": 48,
  "examples_included": 0,
  "token_estimate": 2500,
  "took_ms": 1200
}
```

Key fields extracted by the runner:

| Response Field | What We Extract |
|---|---|
| `context_package.recommended_tables[].name` | Table names in context |
| `context_package.recommended_tables[].columns` | Column count per table |
| `context_package.recommended_tables[].discovery_source` | Discovery provenance per table |
| `context_package.semantic_mappings[]` | Concept-to-entity resolutions |
| `context_package.semantic_mappings[].glossary_term` | Resolved glossary terms |
| `context_package.semantic_mappings[].discovery_source` | Discovery source per mapping |
| `context_package.join_paths` | Relationships between tables |
| `context_package.business_concepts` | Extracted concepts |
| `context_package.confidence` | Pipeline confidence |
| `token_estimate` | Token count of generated context |
| `took_ms` | Pipeline latency |

---

## 3. Pydantic Models

### 3.1 `ContextAssemblyResult`

File: `knowledge_extraction/eval/context_assembly/models.py`

```python
"""Pydantic models for context assembly evaluation."""

from typing import Optional

from pydantic import BaseModel, Field

from ..models import PersonaRole, QuestionCategory


class ContextExpectedValues(BaseModel):
    """Expected values for a single question in context assembly eval.

    Loaded from eval/questions/context_expected.yaml.
    """

    question_id: str = Field(description="Question ID, e.g., 'Q1.1'")
    expected_tables: list[str] = Field(
        default_factory=list,
        description="Tables that should appear in context package",
    )
    expected_terms: dict[str, str] = Field(
        default_factory=dict,
        description="Ambiguous term -> expected resolution. "
        "E.g., {'revenue': 'gross_amount'} for Finance role.",
    )
    expected_relationships: list[list[str]] = Field(
        default_factory=list,
        description="Expected table pairs that should have a relationship. "
        "Each inner list is [source_table, target_table].",
    )
    role_sensitive: bool = Field(
        default=False,
        description="Whether this question should produce different context per role",
    )
    role_expected_tables: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Per-role expected tables override. "
        "Keys are role names (FINANCE, SALES, etc.). "
        "If absent, falls back to expected_tables.",
    )
    role_expected_terms: dict[str, dict[str, str]] = Field(
        default_factory=dict,
        description="Per-role expected term resolutions. "
        "Keys are role names. If absent, falls back to expected_terms.",
    )
    min_columns: int = Field(
        default=0,
        description="Minimum total columns expected across all tables. "
        "0 means no assertion.",
    )


class ContextAssemblyResult(BaseModel):
    """Result of running context assembly for one question x one role."""

    # Identity
    question_id: str
    question_text: str
    category: QuestionCategory
    role: PersonaRole

    # Context package contents
    tables_in_context: list[str] = Field(default_factory=list)
    tables_expected: list[str] = Field(default_factory=list)
    table_coverage: float = Field(
        default=0.0,
        description="|intersection| / |expected|; 1.0 if no expected tables",
    )

    # Term resolution
    terms_resolved: dict[str, str] = Field(
        default_factory=dict,
        description="concept -> resolved glossary term name",
    )
    terms_expected: dict[str, str] = Field(default_factory=dict)
    term_resolution_accuracy: float = Field(
        default=0.0,
        description="Fraction of expected terms resolved correctly; "
        "1.0 if no expected terms",
    )

    # Schema completeness
    schema_entries: int = Field(
        default=0, description="Total columns across all tables in context"
    )
    min_columns_expected: int = Field(default=0)
    schema_complete: Optional[bool] = Field(
        default=None,
        description="True if schema_entries >= min_columns_expected",
    )

    # Relationships
    relationships_in_context: list[list[str]] = Field(
        default_factory=list,
        description="[source, target] pairs from join_paths",
    )
    relationships_expected: list[list[str]] = Field(default_factory=list)
    relationship_coverage: float = Field(
        default=0.0,
        description="|intersection| / |expected|; 1.0 if no expected relationships",
    )

    # Discovery provenance
    keyword_discoveries: int = 0
    embedding_discoveries: int = 0
    hybrid_discoveries: int = 0
    provenance_entries: dict[str, str] = Field(
        default_factory=dict,
        description="table_name -> discovery_source for provenance audit",
    )

    # Context package stats
    token_count: int = 0
    confidence: float = 0.0
    concepts_extracted: list[str] = Field(default_factory=list)
    relationship_count: int = 0

    # Timing
    pipeline_latency_ms: int = 0

    # Status
    status: str = "SUCCESS"  # SUCCESS or ERROR
    error_message: Optional[str] = None
```

### 3.2 `ContextAssemblyReport`

The evaluator produces a standard `EvalReport` (from `knowledge_extraction/eval/models.py`). The `summary` dict contains context-assembly-specific metrics:

```python
summary = {
    "eval_type": "context_assembly",
    "total_runs": 450,          # 75 questions x 6 roles
    "success_count": 430,
    "error_count": 20,
    "success_rate": 0.956,
    "error_rate": 0.044,

    # Context assembly specific
    "avg_table_coverage": 0.87,
    "avg_term_resolution_accuracy": 0.82,
    "avg_schema_completeness_rate": 0.78,
    "avg_relationship_coverage": 0.81,
    "role_sensitivity_rate": 0.92,
    "avg_token_count": 3200,
    "token_budget_compliance_rate": 0.94,  # % under 4000 tokens
    "token_budget_exceeded_count": 27,     # runs exceeding 6000 tokens
    "avg_pipeline_latency_ms": 1800,
    "latency_budget_compliance_rate": 0.97,  # % under 10s
    "avg_keyword_discoveries": 3.2,
    "avg_embedding_discoveries": 1.5,
    "avg_hybrid_discoveries": 0.8,
    "avg_confidence": 0.75,
}
```

---

## 4. Expected Values YAML

### 4.1 Schema

File: `eval/questions/context_expected.yaml`

```yaml
# Context Assembly Expected Values
#
# Per-question expected tables, terms, and relationships for context eval.
# Used by ContextAssemblyEvaluator to calculate coverage metrics.
#
# Structure:
#   - question_id: matches EvalQuestion.id from BUSINESS_QUESTIONS.md
#   - expected_tables: tables that SHOULD appear in context package
#   - expected_terms: {ambiguous_term: expected_resolution}
#   - expected_relationships: [[source, target], ...] table pairs
#   - role_sensitive: true if context should vary by role
#   - role_expected_tables: per-role table overrides (optional)
#   - role_expected_terms: per-role term resolution overrides (optional)
#   - min_columns: minimum total columns expected (0 = no assertion)

questions:
  # -------------------------------------------------------------------
  # Category 1: Revenue Disambiguation (Q1.1 - Q1.10)
  # -------------------------------------------------------------------
  - question_id: "Q1.1"
    expected_tables:
      - fct_revenue
      - fct_mrr
      - fct_arr
      - fct_net_revenue
      - fct_revenue_recognition
    expected_terms:
      revenue: "revenue"
    expected_relationships:
      - [fct_revenue, dim_customers]
      - [fct_mrr, dim_customers]
    role_sensitive: true
    role_expected_tables:
      FINANCE:
        - fct_net_revenue
        - fct_revenue_recognition
      SALES:
        - fct_mrr
        - fct_arr
      EXECUTIVE:
        - fct_arr
        - fct_revenue
      DATA:
        - fct_revenue
        - fct_mrr
        - fct_arr
        - fct_net_revenue
        - fct_revenue_recognition
    role_expected_terms:
      FINANCE:
        revenue: "net_amount"
      SALES:
        revenue: "mrr_amount"
      EXECUTIVE:
        revenue: "arr_value"
    min_columns: 5

  - question_id: "Q1.2"
    expected_tables:
      - rpt_revenue_waterfall
    expected_terms:
      add: "gross_new_arr"
    expected_relationships: []
    role_sensitive: false
    min_columns: 4

  - question_id: "Q1.3"
    expected_tables:
      - fct_mrr
      - fct_arr
      - rpt_revenue_waterfall
    expected_terms:
      revenue: "revenue"
    expected_relationships:
      - [fct_mrr, dim_customers]
    role_sensitive: false
    min_columns: 3

  - question_id: "Q1.4"
    expected_tables:
      - fct_revenue
      - dim_customers
    expected_terms:
      revenue: "revenue"
      segment: "segment"
    expected_relationships:
      - [fct_revenue, dim_customers]
    role_sensitive: true
    role_expected_tables:
      SALES:
        - fct_mrr
        - dim_customers
      FINANCE:
        - fct_net_revenue
        - dim_customers
    min_columns: 5

  - question_id: "Q1.5"
    expected_tables:
      - fct_revenue_recognition
    expected_terms: {}
    expected_relationships: []
    role_sensitive: false
    min_columns: 3

  - question_id: "Q1.6"
    expected_tables:
      - fct_revenue
      - dim_users
      - dim_customers
    expected_terms:
      ARPU: "ARPU"
    expected_relationships:
      - [fct_revenue, dim_customers]
    role_sensitive: true
    role_expected_tables:
      SALES:
        - fct_mrr
        - dim_customers
      DATA:
        - fct_revenue
        - dim_users
        - dim_customers
    min_columns: 4

  - question_id: "Q1.7"
    expected_tables:
      - fct_revenue
      - dim_customers
      - dim_plans
    expected_terms: {}
    expected_relationships:
      - [fct_revenue, dim_customers]
    role_sensitive: false
    min_columns: 4

  - question_id: "Q1.8"
    expected_tables:
      - rpt_revenue_waterfall
      - fct_arr
    expected_terms: {}
    expected_relationships: []
    role_sensitive: false
    min_columns: 4

  - question_id: "Q1.9"
    expected_tables:
      - fct_customer_health
      - dim_customers
    expected_terms:
      risk: "risk_category"
    expected_relationships:
      - [fct_customer_health, dim_customers]
    role_sensitive: true
    role_expected_tables:
      FINANCE:
        - fct_customer_health
        - dim_customers
        - fct_arr
      SALES:
        - fct_customer_health
        - dim_customers
    min_columns: 4

  - question_id: "Q1.10"
    expected_tables:
      - fct_revenue_recognition
    expected_terms: {}
    expected_relationships: []
    role_sensitive: false
    min_columns: 3

  # -------------------------------------------------------------------
  # Category 2: Churn & Retention (Q2.1 - Q2.8)
  # -------------------------------------------------------------------
  - question_id: "Q2.1"
    expected_tables:
      - fct_churn
      - fct_revenue_churn
    expected_terms:
      churn: "churn"
    expected_relationships: []
    role_sensitive: true
    role_expected_tables:
      FINANCE:
        - fct_revenue_churn
      SALES:
        - fct_churn
      DATA:
        - fct_churn
        - fct_revenue_churn
        - dim_users
    role_expected_terms:
      FINANCE:
        churn: "gross_revenue_churn_rate"
      SALES:
        churn: "churn"
    min_columns: 3

  - question_id: "Q2.2"
    expected_tables:
      - fct_revenue_churn
      - rpt_product_engagement
    expected_terms:
      retention: "retention"
    expected_relationships: []
    role_sensitive: true
    min_columns: 3

  - question_id: "Q2.3"
    expected_tables:
      - fct_customer_health
    expected_terms:
      churn: "risk_category"
    expected_relationships: []
    role_sensitive: false
    min_columns: 4

  - question_id: "Q2.4"
    expected_tables:
      - fct_churn
      - fct_customer_health
      - rpt_support_metrics
      - fct_adoption
    expected_terms: {}
    expected_relationships:
      - [fct_churn, dim_customers]
      - [fct_customer_health, dim_customers]
    role_sensitive: false
    min_columns: 5

  - question_id: "Q2.5"
    expected_tables:
      - rpt_revenue_waterfall
    expected_terms: {}
    expected_relationships: []
    role_sensitive: false
    min_columns: 6

  - question_id: "Q2.6"
    expected_tables:
      - fct_churn
      - dim_customers
    expected_terms: {}
    expected_relationships:
      - [fct_churn, dim_customers]
    role_sensitive: false
    min_columns: 3

  - question_id: "Q2.7"
    expected_tables:
      - rpt_customer_journey
    expected_terms: {}
    expected_relationships: []
    role_sensitive: false
    min_columns: 2

  - question_id: "Q2.8"
    expected_tables:
      - fct_churn
    expected_terms: {}
    expected_relationships: []
    role_sensitive: false
    min_columns: 3

  # -------------------------------------------------------------------
  # Category 3: Cross-System Join (Q3.1 - Q3.12)
  # -------------------------------------------------------------------
  - question_id: "Q3.1"
    expected_tables:
      - fct_tickets
      - dim_customers
      - fct_customer_health
    expected_terms: {}
    expected_relationships:
      - [fct_tickets, dim_customers]
    role_sensitive: false
    min_columns: 4

  - question_id: "Q3.8"
    expected_tables:
      - dim_accounts
      - dim_customers
      - fct_usage
      - fct_tickets
      - fct_expansion
      - rpt_customer_journey
    expected_terms: {}
    expected_relationships:
      - [dim_accounts, dim_customers]
    role_sensitive: false
    min_columns: 6

  # -------------------------------------------------------------------
  # Category 4: Role-Dependent (Q4.1 - Q4.10)
  # All role_sensitive: true
  # -------------------------------------------------------------------
  - question_id: "Q4.1"
    expected_tables:
      - dim_accounts
      - dim_customers
    expected_terms:
      conversion: "conversion"
    expected_relationships: []
    role_sensitive: true
    role_expected_tables:
      SALES:
        - dim_accounts
      DATA:
        - dim_accounts
        - dim_customers
      MARKETING:
        - dim_accounts
        - dim_customers
      FINANCE:
        - stg_stripe__invoices
    min_columns: 3

  - question_id: "Q4.2"
    expected_tables:
      - dim_customers
      - fct_revenue
    expected_terms: {}
    expected_relationships:
      - [fct_revenue, dim_customers]
    role_sensitive: true
    role_expected_tables:
      SALES:
        - dim_customers
        - fct_arr
      ENGINEERING:
        - dim_customers
        - fct_usage
      EXECUTIVE:
        - dim_customers
        - fct_customer_health
    min_columns: 3

  # -------------------------------------------------------------------
  # Remaining categories follow the same pattern.
  # Only a representative subset is shown; the full file will
  # contain entries for all 75 questions.
  # -------------------------------------------------------------------

  # Category 5: Temporal Ambiguity (Q5.1 - Q5.6)
  - question_id: "Q5.1"
    expected_tables:
      - fct_revenue
    expected_terms: {}
    expected_relationships: []
    role_sensitive: false
    min_columns: 2

  # Category 6: Aggregation Ambiguity (Q6.1 - Q6.8)
  - question_id: "Q6.1"
    expected_tables:
      - dim_customers
    expected_terms: {}
    expected_relationships: []
    role_sensitive: false
    min_columns: 2

  # Category 7: Customer Identity (Q7.1 - Q7.6)
  - question_id: "Q7.1"
    expected_tables:
      - dim_customers
      - dim_users
    expected_terms:
      customer: "customer"
    expected_relationships: []
    role_sensitive: false
    min_columns: 3

  # Category 8: Definition Ambiguity (Q8.1 - Q8.15)
  - question_id: "Q8.1"
    expected_tables:
      - dim_customers
    expected_terms:
      active: "active"
    expected_relationships: []
    role_sensitive: true
    min_columns: 2
```

### 4.2 Expected Values Loader

```python
"""Load expected values from context_expected.yaml."""

from pathlib import Path
from typing import Optional

import yaml

from .models import ContextExpectedValues


class ContextExpectedLoader:
    """Load per-question expected values from YAML overlay file."""

    def __init__(
        self,
        yaml_path: str = "eval/questions/context_expected.yaml",
    ):
        self.yaml_path = Path(yaml_path)

    def load_all(self) -> dict[str, ContextExpectedValues]:
        """Load all expected values, keyed by question_id."""
        if not self.yaml_path.exists():
            return {}

        with open(self.yaml_path) as f:
            data = yaml.safe_load(f)

        if not data or "questions" not in data:
            return {}

        result: dict[str, ContextExpectedValues] = {}
        for entry in data["questions"]:
            ev = ContextExpectedValues(**entry)
            result[ev.question_id] = ev

        return result

    def load_for_question(
        self, question_id: str
    ) -> Optional[ContextExpectedValues]:
        """Load expected values for a single question."""
        all_expected = self.load_all()
        return all_expected.get(question_id)

    def get_expected_tables(
        self,
        question_id: str,
        role: str,
    ) -> list[str]:
        """Get expected tables for a question+role, with role override fallback."""
        ev = self.load_for_question(question_id)
        if ev is None:
            return []

        # Check for role-specific override first
        if role in ev.role_expected_tables:
            return ev.role_expected_tables[role]

        return ev.expected_tables

    def get_expected_terms(
        self,
        question_id: str,
        role: str,
    ) -> dict[str, str]:
        """Get expected term resolutions for a question+role."""
        ev = self.load_for_question(question_id)
        if ev is None:
            return {}

        if role in ev.role_expected_terms:
            return ev.role_expected_terms[role]

        return ev.expected_terms
```

---

## 5. `ContextAssemblyRunner` -- Full Implementation

File: `knowledge_extraction/eval/context_assembly/runner.py`

```python
"""Async runner for context assembly evaluation.

Sends questions to POST /api/v1/deep/context/generate and parses the
response into ContextAssemblyResult objects for downstream evaluation.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx

from ..models import EvalQuestion, PersonaRole
from .models import ContextAssemblyResult, ContextExpectedValues

logger = logging.getLogger(__name__)


class ContextAssemblyRunner:
    """Execute context assembly calls for evaluation.

    Implements the BaseRunner interface pattern from Phase 23.1.

    Usage:
        async with ContextAssemblyRunner(graph_api_url="http://localhost:8000/api/v1") as runner:
            if not await runner.health_check():
                raise RuntimeError("Graph API not reachable")
            results = await runner.run_all(questions, expected_map)
    """

    def __init__(
        self,
        graph_api_url: str = "http://localhost:8000/api/v1",
        timeout: float = 30.0,
        concurrency: int = 1,
        enable_embeddings: bool = True,
    ):
        self.graph_api_url = graph_api_url
        self.timeout = timeout
        self.concurrency = concurrency
        self.enable_embeddings = enable_embeddings
        self._client: httpx.AsyncClient | None = None
        self._batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    async def __aenter__(self) -> ContextAssemblyRunner:
        self._client = httpx.AsyncClient(
            base_url=self.graph_api_url,
            timeout=self.timeout,
        )
        return self

    async def __aexit__(self, *args) -> None:
        if self._client:
            await self._client.aclose()

    async def health_check(self) -> bool:
        """Check if Graph API deep endpoint is reachable."""
        try:
            resp = await self._client.get("/deep/health")
            return resp.status_code == 200
        except Exception:
            return False

    async def run_single(
        self,
        question: EvalQuestion,
        role: PersonaRole,
        expected: Optional[ContextExpectedValues] = None,
    ) -> ContextAssemblyResult:
        """Run context assembly for a single question + role.

        Args:
            question: The business question to evaluate.
            role: The persona role to use for context generation.
            expected: Optional expected values for comparison.

        Returns:
            ContextAssemblyResult with parsed response and coverage metrics.
        """
        payload = {
            "question": question.text,
            "user_role": role.value,
            "enable_embeddings": self.enable_embeddings,
            "max_tokens": 128000,
            "include_examples": False,  # Skip examples to reduce noise
        }

        try:
            response = await self._client.post(
                "/deep/context/generate", json=payload
            )
            response.raise_for_status()
            data = response.json()
            return self._parse_response(question, role, data, expected)

        except httpx.TimeoutException:
            return ContextAssemblyResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                status="ERROR",
                error_message=f"Pipeline timeout after {self.timeout}s",
            )
        except httpx.HTTPStatusError as e:
            return ContextAssemblyResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                status="ERROR",
                error_message=f"HTTP {e.response.status_code}: {e.response.text[:200]}",
            )
        except Exception as e:
            return ContextAssemblyResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                status="ERROR",
                error_message=str(e),
            )

    async def run_all(
        self,
        questions: list[EvalQuestion],
        expected_map: dict[str, ContextExpectedValues] | None = None,
        roles: list[PersonaRole] | None = None,
        progress_callback: Optional[Callable] = None,
    ) -> list[ContextAssemblyResult]:
        """Run all questions against all roles.

        Args:
            questions: List of business questions.
            expected_map: Dict mapping question_id -> ContextExpectedValues.
            roles: Roles to evaluate. Defaults to all 6 roles.
            progress_callback: Called with (completed, total, question_id, role).

        Returns:
            List of ContextAssemblyResult, one per question x role.
        """
        if roles is None:
            roles = list(PersonaRole)

        if expected_map is None:
            expected_map = {}

        if self.concurrency > 1:
            return await self._run_all_parallel(
                questions, expected_map, roles, progress_callback
            )

        results: list[ContextAssemblyResult] = []
        total = len(questions) * len(roles)
        completed = 0

        for question in questions:
            expected = expected_map.get(question.id)
            for role in roles:
                result = await self.run_single(question, role, expected)
                results.append(result)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, question.id, role.value)

        return results

    async def _run_all_parallel(
        self,
        questions: list[EvalQuestion],
        expected_map: dict[str, ContextExpectedValues],
        roles: list[PersonaRole],
        progress_callback: Optional[Callable] = None,
    ) -> list[ContextAssemblyResult]:
        """Run all questions in parallel with semaphore-based concurrency."""
        semaphore = asyncio.Semaphore(self.concurrency)
        completed = 0
        total = len(questions) * len(roles)

        async def run_with_semaphore(
            q: EvalQuestion, r: PersonaRole
        ) -> ContextAssemblyResult:
            nonlocal completed
            async with semaphore:
                expected = expected_map.get(q.id)
                result = await self.run_single(q, r, expected)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, q.id, r.value)
                return result

        tasks = [
            run_with_semaphore(q, r) for q in questions for r in roles
        ]
        return list(await asyncio.gather(*tasks))

    def _parse_response(
        self,
        question: EvalQuestion,
        role: PersonaRole,
        data: dict,
        expected: Optional[ContextExpectedValues] = None,
    ) -> ContextAssemblyResult:
        """Parse API response into ContextAssemblyResult.

        Extracts table names, glossary terms, discovery provenance,
        relationships, and token counts from the ContextGenerationResponse.
        """
        context_pkg = data.get("context_package", {})

        # --- Extract tables ---
        recommended_tables = context_pkg.get("recommended_tables", [])
        tables_in_context = [
            t.get("name", "")
            for t in recommended_tables
            if t.get("name")
        ]

        # --- Extract column count ---
        schema_entries = sum(
            len(t.get("columns", []))
            for t in recommended_tables
        )

        # --- Extract discovery provenance per table ---
        provenance_entries: dict[str, str] = {}
        keyword_count = 0
        embedding_count = 0
        hybrid_count = 0

        for t in recommended_tables:
            source = t.get("discovery_source", "keyword")
            name = t.get("name", "")
            if name:
                provenance_entries[name] = source
            if source == "keyword":
                keyword_count += 1
            elif source == "embedding":
                embedding_count += 1
            elif source == "hybrid":
                hybrid_count += 1

        # Also count provenance from semantic_mappings
        for mapping in context_pkg.get("semantic_mappings", []):
            source = mapping.get("discovery_source", "keyword")
            if source == "keyword":
                keyword_count += 1
            elif source == "embedding":
                embedding_count += 1
            elif source == "hybrid":
                hybrid_count += 1

        # --- Extract resolved terms ---
        terms_resolved: dict[str, str] = {}
        for mapping in context_pkg.get("semantic_mappings", []):
            concept_data = mapping.get("concept", {})
            concept_name = concept_data.get("concept", "")
            glossary = mapping.get("glossary_term")
            if concept_name and glossary:
                terms_resolved[concept_name] = glossary.get("term_name", "")

        # --- Extract concepts ---
        concepts_extracted = [
            c.get("concept", "")
            for c in context_pkg.get("business_concepts", [])
            if c.get("concept")
        ]

        # --- Extract relationships from join_paths ---
        relationships_in_context: list[list[str]] = []
        join_paths = context_pkg.get("join_paths", [])
        for jp in join_paths:
            table_names = jp.get("table_names", [])
            # Create pair from consecutive table names
            for i in range(len(table_names) - 1):
                pair = sorted([table_names[i], table_names[i + 1]])
                if pair not in relationships_in_context:
                    relationships_in_context.append(pair)

        relationship_count = len(relationships_in_context)

        # --- Determine expected values ---
        tables_expected: list[str] = []
        terms_expected: dict[str, str] = {}
        relationships_expected: list[list[str]] = []
        min_columns_expected = 0

        if expected:
            # Use role-specific overrides if available
            if role.value in expected.role_expected_tables:
                tables_expected = expected.role_expected_tables[role.value]
            else:
                tables_expected = expected.expected_tables

            if role.value in expected.role_expected_terms:
                terms_expected = expected.role_expected_terms[role.value]
            else:
                terms_expected = expected.expected_terms

            relationships_expected = [
                sorted(pair) for pair in expected.expected_relationships
            ]
            min_columns_expected = expected.min_columns

        # --- Calculate table coverage ---
        if tables_expected:
            intersection = set(tables_in_context) & set(tables_expected)
            table_coverage = len(intersection) / len(tables_expected)
        else:
            table_coverage = 1.0  # No expected tables = pass

        # --- Calculate term resolution accuracy ---
        if terms_expected:
            correct = 0
            for term, expected_resolution in terms_expected.items():
                resolved_to = terms_resolved.get(term, "")
                # Check if the resolved term contains the expected resolution
                # (case-insensitive substring match for flexibility)
                if (
                    resolved_to
                    and expected_resolution.lower() in resolved_to.lower()
                ):
                    correct += 1
            term_resolution_accuracy = correct / len(terms_expected)
        else:
            term_resolution_accuracy = 1.0

        # --- Calculate relationship coverage ---
        if relationships_expected:
            found = 0
            for expected_pair in relationships_expected:
                if expected_pair in relationships_in_context:
                    found += 1
            relationship_coverage = found / len(relationships_expected)
        else:
            relationship_coverage = 1.0

        # --- Schema completeness ---
        schema_complete = None
        if min_columns_expected > 0:
            schema_complete = schema_entries >= min_columns_expected

        # --- Build result ---
        return ContextAssemblyResult(
            question_id=question.id,
            question_text=question.text,
            category=question.category,
            role=role,
            tables_in_context=tables_in_context,
            tables_expected=tables_expected,
            table_coverage=table_coverage,
            terms_resolved=terms_resolved,
            terms_expected=terms_expected,
            term_resolution_accuracy=term_resolution_accuracy,
            schema_entries=schema_entries,
            min_columns_expected=min_columns_expected,
            schema_complete=schema_complete,
            relationships_in_context=relationships_in_context,
            relationships_expected=relationships_expected,
            relationship_coverage=relationship_coverage,
            keyword_discoveries=keyword_count,
            embedding_discoveries=embedding_count,
            hybrid_discoveries=hybrid_count,
            provenance_entries=provenance_entries,
            token_count=data.get("token_estimate", 0),
            confidence=context_pkg.get("confidence", 0.0),
            concepts_extracted=concepts_extracted,
            relationship_count=relationship_count,
            pipeline_latency_ms=data.get("took_ms", 0),
            status="SUCCESS",
        )
```

---

## 6. `ContextAssemblyEvaluator` -- Full Implementation

File: `knowledge_extraction/eval/context_assembly/evaluator.py`

```python
"""Evaluation logic for context assembly results.

Calculates aggregate metrics, role sensitivity, token budget compliance,
and builds a report compatible with the Phase 23.1 EvalReport format.
"""

import logging
from collections import defaultdict

from ..models import EvalReport, PersonaRole, QuestionCategory
from .models import ContextAssemblyResult, ContextExpectedValues

logger = logging.getLogger(__name__)

# Metric targets from PRD
TABLE_COVERAGE_TARGET = 0.85
TERM_RESOLUTION_TARGET = 0.80
SCHEMA_COMPLETENESS_TARGET = 0.75
RELATIONSHIP_COVERAGE_TARGET = 0.80
ROLE_SENSITIVITY_TARGET = 0.90
TOKEN_BUDGET_AVG = 4000
TOKEN_BUDGET_MAX = 6000
LATENCY_BUDGET_MS = 10000
PROVENANCE_ACCURACY_TARGET = 0.95


class ContextAssemblyEvaluator:
    """Score context assembly results against deterministic criteria.

    Implements the BaseEvaluator interface from Phase 23.1.
    """

    def evaluate(
        self,
        results: list[ContextAssemblyResult],
        expected_map: dict[str, ContextExpectedValues] | None = None,
    ) -> EvalReport:
        """Evaluate all results and produce a report.

        Args:
            results: List of ContextAssemblyResult from the runner.
            expected_map: Dict mapping question_id -> ContextExpectedValues
                for role sensitivity checks.

        Returns:
            EvalReport with context-assembly-specific metrics in summary.
        """
        if not results:
            return EvalReport(
                metadata={"eval_type": "context_assembly"},
                summary={"eval_type": "context_assembly", "total_runs": 0},
                by_category={},
                by_role={},
                results=[],
            )

        if expected_map is None:
            expected_map = {}

        # Calculate role sensitivity
        role_sensitivity_rate = self._calculate_role_sensitivity(
            results, expected_map
        )

        summary = self._build_summary(results, role_sensitivity_rate)
        by_category = self._build_by_category(results)
        by_role = self._build_by_role(results)

        return EvalReport(
            metadata={"eval_type": "context_assembly"},
            summary=summary,
            by_category=by_category,
            by_role=by_role,
            results=results,
        )

    def _build_summary(
        self,
        results: list[ContextAssemblyResult],
        role_sensitivity_rate: float,
    ) -> dict:
        """Build summary statistics from all results."""
        total = len(results)
        success_results = [r for r in results if r.status == "SUCCESS"]
        success_count = len(success_results)
        error_count = total - success_count

        # --- Table coverage ---
        coverages = [r.table_coverage for r in success_results]
        avg_table_coverage = (
            sum(coverages) / len(coverages) if coverages else 0.0
        )

        # --- Term resolution ---
        term_accuracies = [
            r.term_resolution_accuracy
            for r in success_results
            if r.terms_expected  # Only count questions with expected terms
        ]
        avg_term_resolution_accuracy = (
            sum(term_accuracies) / len(term_accuracies)
            if term_accuracies
            else 0.0
        )

        # --- Schema completeness ---
        schema_results = [
            r
            for r in success_results
            if r.schema_complete is not None
        ]
        schema_completeness_rate = (
            sum(1 for r in schema_results if r.schema_complete)
            / len(schema_results)
            if schema_results
            else 0.0
        )

        # --- Relationship coverage ---
        rel_coverages = [
            r.relationship_coverage
            for r in success_results
            if r.relationships_expected  # Only count with expected rels
        ]
        avg_relationship_coverage = (
            sum(rel_coverages) / len(rel_coverages) if rel_coverages else 0.0
        )

        # --- Token budget ---
        token_counts = [r.token_count for r in success_results]
        avg_token_count = (
            sum(token_counts) / len(token_counts) if token_counts else 0
        )
        under_budget = sum(
            1 for t in token_counts if t <= TOKEN_BUDGET_AVG
        )
        token_budget_compliance_rate = (
            under_budget / len(token_counts) if token_counts else 0.0
        )
        token_budget_exceeded_count = sum(
            1 for t in token_counts if t > TOKEN_BUDGET_MAX
        )

        # --- Latency ---
        latencies = [r.pipeline_latency_ms for r in success_results]
        avg_latency = (
            sum(latencies) / len(latencies) if latencies else 0
        )
        under_latency_budget = sum(
            1 for l in latencies if l <= LATENCY_BUDGET_MS
        )
        latency_compliance_rate = (
            under_latency_budget / len(latencies) if latencies else 0.0
        )

        # --- Discovery stats ---
        avg_keyword = (
            sum(r.keyword_discoveries for r in success_results)
            / len(success_results)
            if success_results
            else 0.0
        )
        avg_embedding = (
            sum(r.embedding_discoveries for r in success_results)
            / len(success_results)
            if success_results
            else 0.0
        )
        avg_hybrid = (
            sum(r.hybrid_discoveries for r in success_results)
            / len(success_results)
            if success_results
            else 0.0
        )

        # --- Confidence ---
        confidences = [
            r.confidence for r in success_results if r.confidence > 0
        ]
        avg_confidence = (
            sum(confidences) / len(confidences) if confidences else 0.0
        )

        return {
            "eval_type": "context_assembly",
            "total_runs": total,
            "success_count": success_count,
            "error_count": error_count,
            "success_rate": success_count / total if total else 0.0,
            "error_rate": error_count / total if total else 0.0,
            # Context assembly metrics
            "avg_table_coverage": round(avg_table_coverage, 4),
            "avg_term_resolution_accuracy": round(
                avg_term_resolution_accuracy, 4
            ),
            "avg_schema_completeness_rate": round(
                schema_completeness_rate, 4
            ),
            "avg_relationship_coverage": round(avg_relationship_coverage, 4),
            "role_sensitivity_rate": round(role_sensitivity_rate, 4),
            # Token budget
            "avg_token_count": round(avg_token_count),
            "token_budget_compliance_rate": round(
                token_budget_compliance_rate, 4
            ),
            "token_budget_exceeded_count": token_budget_exceeded_count,
            # Latency
            "avg_pipeline_latency_ms": round(avg_latency),
            "latency_budget_compliance_rate": round(
                latency_compliance_rate, 4
            ),
            # Discovery
            "avg_keyword_discoveries": round(avg_keyword, 2),
            "avg_embedding_discoveries": round(avg_embedding, 2),
            "avg_hybrid_discoveries": round(avg_hybrid, 2),
            # Confidence
            "avg_confidence": round(avg_confidence, 4),
            # Targets for dashboard rendering
            "targets": {
                "table_coverage": TABLE_COVERAGE_TARGET,
                "term_resolution": TERM_RESOLUTION_TARGET,
                "schema_completeness": SCHEMA_COMPLETENESS_TARGET,
                "relationship_coverage": RELATIONSHIP_COVERAGE_TARGET,
                "role_sensitivity": ROLE_SENSITIVITY_TARGET,
                "token_budget_avg": TOKEN_BUDGET_AVG,
                "token_budget_max": TOKEN_BUDGET_MAX,
                "latency_budget_ms": LATENCY_BUDGET_MS,
                "provenance_accuracy": PROVENANCE_ACCURACY_TARGET,
            },
        }

    def _build_by_category(
        self, results: list[ContextAssemblyResult]
    ) -> dict:
        """Build per-category breakdown."""
        by_category: dict[str, dict] = {}

        for cat in QuestionCategory:
            cat_results = [r for r in results if r.category == cat]
            if not cat_results:
                continue

            cat_total = len(cat_results)
            cat_success = [r for r in cat_results if r.status == "SUCCESS"]

            coverages = [r.table_coverage for r in cat_success]
            avg_coverage = (
                sum(coverages) / len(coverages) if coverages else 0.0
            )

            term_accs = [
                r.term_resolution_accuracy
                for r in cat_success
                if r.terms_expected
            ]
            avg_term_acc = (
                sum(term_accs) / len(term_accs) if term_accs else 0.0
            )

            latencies = [r.pipeline_latency_ms for r in cat_success]
            avg_latency = (
                sum(latencies) / len(latencies) if latencies else 0
            )

            tokens = [r.token_count for r in cat_success]
            avg_tokens = sum(tokens) / len(tokens) if tokens else 0

            by_category[cat.value] = {
                "total": cat_total,
                "success_rate": len(cat_success) / cat_total,
                "error_rate": (cat_total - len(cat_success)) / cat_total,
                "avg_table_coverage": round(avg_coverage, 4),
                "avg_term_resolution_accuracy": round(avg_term_acc, 4),
                "avg_pipeline_latency_ms": round(avg_latency),
                "avg_token_count": round(avg_tokens),
            }

        return by_category

    def _build_by_role(self, results: list[ContextAssemblyResult]) -> dict:
        """Build per-role breakdown."""
        by_role: dict[str, dict] = {}

        for role in PersonaRole:
            role_results = [r for r in results if r.role == role]
            if not role_results:
                continue

            role_total = len(role_results)
            role_success = [r for r in role_results if r.status == "SUCCESS"]

            coverages = [r.table_coverage for r in role_success]
            avg_coverage = (
                sum(coverages) / len(coverages) if coverages else 0.0
            )

            tokens = [r.token_count for r in role_success]
            avg_tokens = sum(tokens) / len(tokens) if tokens else 0

            by_role[role.value] = {
                "total": role_total,
                "success_rate": len(role_success) / role_total,
                "avg_table_coverage": round(avg_coverage, 4),
                "avg_token_count": round(avg_tokens),
            }

        return by_role

    def _calculate_role_sensitivity(
        self,
        results: list[ContextAssemblyResult],
        expected_map: dict[str, ContextExpectedValues],
    ) -> float:
        """Calculate role sensitivity rate.

        For questions marked as role_sensitive in the expected values,
        check whether the context package actually varies across roles.
        Variation is detected by comparing the set of tables returned
        for different roles.

        Returns:
            Fraction of role-sensitive questions where context actually
            varied across roles. 1.0 if no role-sensitive questions.
        """
        # Find questions marked as role_sensitive
        role_sensitive_ids = {
            qid
            for qid, ev in expected_map.items()
            if ev.role_sensitive
        }

        if not role_sensitive_ids:
            return 1.0

        # Group results by question_id
        results_by_question: dict[str, list[ContextAssemblyResult]] = (
            defaultdict(list)
        )
        for r in results:
            if r.question_id in role_sensitive_ids and r.status == "SUCCESS":
                results_by_question[r.question_id].append(r)

        if not results_by_question:
            return 0.0

        # For each role-sensitive question, check if tables vary
        varied_count = 0
        total_count = 0

        for qid, q_results in results_by_question.items():
            if len(q_results) < 2:
                continue  # Need at least 2 roles to compare

            total_count += 1

            # Get unique table sets across roles
            table_sets = [
                frozenset(r.tables_in_context) for r in q_results
            ]
            unique_sets = set(table_sets)

            if len(unique_sets) > 1:
                varied_count += 1

        return varied_count / total_count if total_count else 1.0
```

---

## 7. `__init__.py`

File: `knowledge_extraction/eval/context_assembly/__init__.py`

```python
"""Context assembly evaluation package."""

from .evaluator import ContextAssemblyEvaluator
from .models import ContextAssemblyResult, ContextExpectedValues
from .runner import ContextAssemblyRunner

__all__ = [
    "ContextAssemblyEvaluator",
    "ContextAssemblyResult",
    "ContextAssemblyRunner",
    "ContextExpectedValues",
]
```

---

## 8. CLI Integration

### 8.1 How `--type context_assembly` Flows

The Phase 23.1 TDD extends `scripts/eval_loop.py` with a `--type` option. For context assembly, the flow is:

```python
# In scripts/eval_loop.py (Phase 23.1 adds --type, Phase 23.6 adds the handler)
#
# The run() command gains an eval_type parameter. The dispatch logic is:
#
#   @cli.command()
#   @click.option("--type", "eval_type", default="nl2sql",
#                 type=click.Choice(["nl2sql", "graph_traversal", "context_assembly"]))
#   # ... other options from existing run() command ...
#   def run(eval_type, category, question, role, concurrency, ...):
#       if eval_type == "context_assembly":
#           asyncio.run(_run_context_assembly_eval(category=category, ...))
#       elif eval_type == "nl2sql":
#           asyncio.run(_run_eval(...))           # existing NL2SQL handler
#       elif eval_type == "graph_traversal":
#           asyncio.run(_run_graph_traversal_eval(...))  # Phase 23.5
#
# The full _run_context_assembly_eval implementation follows:


async def _run_context_assembly_eval(
    category=None,
    question_id=None,
    role=None,
    concurrency=1,
    graph_url="http://localhost:8000/api/v1",
    output_dir="reports/eval/context_assembly",
    timeout=30.0,
):
    logger = logging.getLogger("eval_loop")

    # 1. Load questions (reuse QuestionLoader from NL2SQL)
    from knowledge_extraction.eval.questions import QuestionLoader
    loader = QuestionLoader()
    questions = loader.load_all()

    if category:
        questions = [q for q in questions if q.category.value == category]
    if question_id:
        questions = [q for q in questions if q.id == question_id]

    if not questions:
        logger.error("No questions matched filters")
        sys.exit(1)

    # 2. Load expected values
    from knowledge_extraction.eval.context_assembly.runner import ContextAssemblyRunner
    from knowledge_extraction.eval.context_assembly.evaluator import ContextAssemblyEvaluator

    # Import loader from evaluator module (defined in section 4.2)
    from knowledge_extraction.eval.context_assembly.models import ContextExpectedValues
    import yaml
    from pathlib import Path

    expected_map = {}
    yaml_path = Path("eval/questions/context_expected.yaml")
    if yaml_path.exists():
        with open(yaml_path) as f:
            data = yaml.safe_load(f)
        for entry in data.get("questions", []):
            ev = ContextExpectedValues(**entry)
            expected_map[ev.question_id] = ev

    roles = None
    if role:
        roles = [PersonaRole(role)]

    total = len(questions) * len(roles or PersonaRole)
    logger.info(
        f"Starting context assembly eval: {len(questions)} questions x "
        f"{len(roles or PersonaRole)} roles = {total} runs"
    )

    # 3. Health check + run
    async with ContextAssemblyRunner(
        graph_api_url=graph_url,
        timeout=timeout,
        concurrency=concurrency,
    ) as runner:
        if not await runner.health_check():
            logger.error(f"Graph API not reachable at {graph_url}")
            sys.exit(1)

        def progress(done, total, qid, role_name):
            logger.info(f"[{done}/{total}] {qid} ({role_name})")

        results = await runner.run_all(
            questions, expected_map, roles, progress_callback=progress
        )

    # 4. Evaluate
    evaluator = ContextAssemblyEvaluator()
    report = evaluator.evaluate(results, expected_map)

    # 5. Generate reports
    from knowledge_extraction.eval.reporter import ReportGenerator
    reporter = ReportGenerator(output_dir=output_dir)
    json_path, md_path = reporter.generate(report)
    logger.info(f"Reports written to:\n  JSON: {json_path}\n  Markdown: {md_path}")

    # 6. Print summary
    s = report.summary
    click.echo(f"\n{'=' * 60}")
    click.echo(f"Context Assembly Evaluation Complete: {s['total_runs']} runs")
    click.echo(f"  Success:              {s['success_rate']:.1%}")
    click.echo(f"  Avg Table Coverage:   {s['avg_table_coverage']:.1%}")
    click.echo(f"  Avg Term Resolution:  {s['avg_term_resolution_accuracy']:.1%}")
    click.echo(f"  Avg Rel. Coverage:    {s['avg_relationship_coverage']:.1%}")
    click.echo(f"  Role Sensitivity:     {s['role_sensitivity_rate']:.1%}")
    click.echo(f"  Avg Token Count:      {s['avg_token_count']}")
    click.echo(f"  Token Budget OK:      {s['token_budget_compliance_rate']:.1%}")
    click.echo(f"  Avg Latency:          {s['avg_pipeline_latency_ms']}ms")
    click.echo(f"  Avg Confidence:       {s['avg_confidence']:.2f}")
    click.echo(f"  Discovery (kw/emb/hyb): {s['avg_keyword_discoveries']:.1f} / "
               f"{s['avg_embedding_discoveries']:.1f} / {s['avg_hybrid_discoveries']:.1f}")
    click.echo(f"{'=' * 60}")
```

### 8.2 Shell Wrapper

Update `scripts/run_eval_loop.sh` (Phase 23.1 scope, shown here for reference):

```bash
#!/usr/bin/env bash
# Usage: ./scripts/run_eval_loop.sh --type context_assembly [--concurrency 2]

TYPE="${TYPE:-nl2sql}"
for arg in "$@"; do
  case $arg in
    --type) shift; TYPE="$1"; shift ;;
  esac
done

python3 scripts/eval_loop.py run --type "$TYPE" "$@"
```

---

## 9. Testing Strategy

### 9.1 Unit Tests: Runner

File: `tests/unit/eval/test_context_assembly_runner.py`

```python
"""Unit tests for ContextAssemblyRunner."""

import pytest

from knowledge_extraction.eval.context_assembly.models import (
    ContextAssemblyResult,
    ContextExpectedValues,
)
from knowledge_extraction.eval.context_assembly.runner import (
    ContextAssemblyRunner,
)
from knowledge_extraction.eval.models import (
    EvalQuestion,
    PersonaRole,
    QuestionCategory,
)


def _make_question(**kwargs) -> EvalQuestion:
    defaults = {
        "id": "Q1.1",
        "text": "What was our revenue last quarter?",
        "category": QuestionCategory.REVENUE_DISAMBIGUATION,
        "section_number": 1,
        "expected_tables": ["fct_revenue", "fct_mrr"],
        "interpretation_count": 5,
    }
    defaults.update(kwargs)
    return EvalQuestion(**defaults)


def _make_expected(**kwargs) -> ContextExpectedValues:
    defaults = {
        "question_id": "Q1.1",
        "expected_tables": ["fct_revenue", "fct_mrr", "fct_arr"],
        "expected_terms": {"revenue": "revenue"},
        "expected_relationships": [["fct_revenue", "dim_customers"]],
        "role_sensitive": True,
        "role_expected_tables": {
            "FINANCE": ["fct_net_revenue", "fct_revenue_recognition"],
        },
        "role_expected_terms": {
            "FINANCE": {"revenue": "net_amount"},
        },
        "min_columns": 5,
    }
    defaults.update(kwargs)
    return ContextExpectedValues(**defaults)


def _make_api_response(**overrides) -> dict:
    """Build a realistic ContextGenerationResponse dict."""
    defaults = {
        "question": "What was our revenue last quarter?",
        "context_package": {
            "question": "What was our revenue last quarter?",
            "confidence": 0.82,
            "confidence_level": "medium",
            "business_concepts": [
                {
                    "concept": "revenue",
                    "original_text": "revenue",
                    "position": 0,
                    "type": "metric",
                    "synonyms": [],
                    "confidence": 0.9,
                },
                {
                    "concept": "last quarter",
                    "original_text": "last quarter",
                    "position": 1,
                    "type": "temporal",
                    "synonyms": [],
                    "confidence": 0.95,
                },
            ],
            "semantic_mappings": [
                {
                    "concept": {"concept": "revenue", "type": "metric"},
                    "glossary_term": {
                        "term_name": "net_amount",
                        "definition": "Net revenue after refunds",
                        "discovery_source": "keyword",
                    },
                    "sql_expression": "SUM(net_amount)",
                    "column_references": ["col:fct_net_revenue.net_amount"],
                    "model_references": [],
                    "discovery_source": "keyword",
                },
            ],
            "recommended_tables": [
                {
                    "canonical_id": "table:fct_net_revenue",
                    "name": "fct_net_revenue",
                    "description": "Net revenue fact table",
                    "relevance_score": 0.95,
                    "columns": [
                        {"name": "revenue_date", "data_type": "DATE"},
                        {"name": "net_amount", "data_type": "NUMERIC"},
                        {"name": "customer_key", "data_type": "STRING"},
                        {"name": "plan_id", "data_type": "STRING"},
                        {"name": "currency", "data_type": "STRING"},
                    ],
                    "discovery_source": "keyword",
                },
                {
                    "canonical_id": "table:fct_revenue_recognition",
                    "name": "fct_revenue_recognition",
                    "description": "Revenue recognition table",
                    "relevance_score": 0.85,
                    "columns": [
                        {"name": "recognition_date", "data_type": "DATE"},
                        {"name": "recognized_amount", "data_type": "NUMERIC"},
                        {"name": "deferred_amount", "data_type": "NUMERIC"},
                    ],
                    "discovery_source": "embedding",
                },
            ],
            "join_paths": [
                {
                    "tables": ["fct_net_revenue", "dim_customers"],
                    "table_names": ["fct_net_revenue", "dim_customers"],
                    "conditions": [],
                    "path_confidence": 0.9,
                },
            ],
            "prompt_context": "# Question\nWhat was our revenue last quarter?",
            "metadata": {
                "traversal_time_ms": 150,
                "layers_traversed": 4,
            },
        },
        "tables_included": 2,
        "columns_included": 8,
        "examples_included": 0,
        "token_estimate": 2800,
        "took_ms": 1200,
    }

    # Deep merge overrides
    for key, value in overrides.items():
        if key == "context_package" and isinstance(value, dict):
            defaults["context_package"].update(value)
        else:
            defaults[key] = value

    return defaults


class TestParseResponse:
    """Tests for ContextAssemblyRunner._parse_response."""

    def test_basic_parse(self):
        runner = ContextAssemblyRunner()
        question = _make_question()
        role = PersonaRole.FINANCE
        expected = _make_expected()
        data = _make_api_response()

        result = runner._parse_response(question, role, data, expected)

        assert result.status == "SUCCESS"
        assert result.question_id == "Q1.1"
        assert result.role == PersonaRole.FINANCE
        assert "fct_net_revenue" in result.tables_in_context
        assert "fct_revenue_recognition" in result.tables_in_context
        assert result.token_count == 2800
        assert result.pipeline_latency_ms == 1200
        assert result.confidence == 0.82

    def test_table_coverage_with_role_override(self):
        """FINANCE role uses role_expected_tables override."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # FINANCE expects [fct_net_revenue, fct_revenue_recognition]
        # Response has [fct_net_revenue, fct_revenue_recognition]
        assert result.tables_expected == [
            "fct_net_revenue",
            "fct_revenue_recognition",
        ]
        assert result.table_coverage == 1.0

    def test_table_coverage_partial(self):
        """Partial table match gives fractional coverage."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        # No role override for SALES -> falls back to default expected_tables
        expected = _make_expected()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.SALES, data, expected
        )

        # SALES expects [fct_revenue, fct_mrr, fct_arr] (default)
        # Response has [fct_net_revenue, fct_revenue_recognition]
        # Intersection = 0
        assert result.table_coverage == 0.0

    def test_table_coverage_no_expected(self):
        """No expected tables = 100% coverage (pass by default)."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(expected_tables=[], role_expected_tables={})
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        assert result.table_coverage == 1.0

    def test_term_resolution_accuracy(self):
        """Term resolution accuracy from semantic_mappings."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # FINANCE expects {"revenue": "net_amount"}
        # Response resolved "revenue" -> "net_amount"
        assert result.term_resolution_accuracy == 1.0

    def test_term_resolution_miss(self):
        """Term resolution miss when mapping doesn't match."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(
            role_expected_terms={"FINANCE": {"revenue": "gross_amount"}}
        )
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # FINANCE expects {"revenue": "gross_amount"}
        # Response resolved "revenue" -> "net_amount"
        assert result.term_resolution_accuracy == 0.0

    def test_discovery_provenance_counts(self):
        """Discovery source counts from tables and mappings."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        # 1 keyword table + 1 embedding table + 1 keyword mapping
        assert result.keyword_discoveries == 2  # table + mapping
        assert result.embedding_discoveries == 1  # table

    def test_relationship_extraction(self):
        """Join paths are extracted as sorted table pairs."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        assert ["dim_customers", "fct_net_revenue"] in result.relationships_in_context

    def test_relationship_coverage(self):
        """Relationship coverage matches expected pairs."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(
            expected_relationships=[["dim_customers", "fct_net_revenue"]]
        )
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # Expected: [dim_customers, fct_net_revenue] (sorted)
        # Found: [dim_customers, fct_net_revenue] (sorted from join_path)
        assert result.relationship_coverage == 1.0

    def test_schema_completeness(self):
        """Schema completeness based on min_columns."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(min_columns=5)
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # 5 columns in fct_net_revenue + 3 in fct_revenue_recognition = 8
        assert result.schema_entries == 8
        assert result.schema_complete is True

    def test_schema_completeness_fail(self):
        """Schema incomplete when under min_columns."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(min_columns=20)
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        assert result.schema_entries == 8
        assert result.schema_complete is False

    def test_concepts_extracted(self):
        """Business concepts are extracted from response."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        assert "revenue" in result.concepts_extracted
        assert "last quarter" in result.concepts_extracted

    def test_error_on_empty_context(self):
        """Empty context_package still produces a valid result."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = {
            "question": "test",
            "context_package": {},
            "tables_included": 0,
            "columns_included": 0,
            "examples_included": 0,
            "token_estimate": 0,
            "took_ms": 100,
        }

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        assert result.status == "SUCCESS"
        assert result.tables_in_context == []
        assert result.table_coverage == 1.0  # No expected tables
        assert result.token_count == 0
```

### 9.2 Unit Tests: Evaluator

File: `tests/unit/eval/test_context_assembly_evaluator.py`

```python
"""Unit tests for ContextAssemblyEvaluator."""

import pytest

from knowledge_extraction.eval.context_assembly.evaluator import (
    ContextAssemblyEvaluator,
)
from knowledge_extraction.eval.context_assembly.models import (
    ContextAssemblyResult,
    ContextExpectedValues,
)
from knowledge_extraction.eval.models import PersonaRole, QuestionCategory


def _make_result(**kwargs) -> ContextAssemblyResult:
    defaults = {
        "question_id": "Q1.1",
        "question_text": "What was our revenue last quarter?",
        "category": QuestionCategory.REVENUE_DISAMBIGUATION,
        "role": PersonaRole.FINANCE,
        "tables_in_context": ["fct_revenue"],
        "tables_expected": ["fct_revenue", "fct_mrr"],
        "table_coverage": 0.5,
        "terms_resolved": {"revenue": "gross_amount"},
        "terms_expected": {"revenue": "gross_amount"},
        "term_resolution_accuracy": 1.0,
        "schema_entries": 10,
        "token_count": 2500,
        "pipeline_latency_ms": 1200,
        "confidence": 0.8,
        "keyword_discoveries": 3,
        "embedding_discoveries": 1,
        "hybrid_discoveries": 0,
        "status": "SUCCESS",
    }
    defaults.update(kwargs)
    return ContextAssemblyResult(**defaults)


def _make_expected(**kwargs) -> ContextExpectedValues:
    defaults = {
        "question_id": "Q1.1",
        "expected_tables": ["fct_revenue", "fct_mrr"],
        "role_sensitive": True,
    }
    defaults.update(kwargs)
    return ContextExpectedValues(**defaults)


class TestSummaryStatistics:

    def test_basic_summary(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(table_coverage=0.8, token_count=3000, pipeline_latency_ms=1000),
            _make_result(
                table_coverage=0.6,
                token_count=5000,
                pipeline_latency_ms=2000,
                role=PersonaRole.SALES,
            ),
            _make_result(
                status="ERROR",
                error_message="timeout",
                role=PersonaRole.MARKETING,
            ),
        ]

        report = evaluator.evaluate(results)
        s = report.summary

        assert s["eval_type"] == "context_assembly"
        assert s["total_runs"] == 3
        assert s["success_count"] == 2
        assert s["error_count"] == 1
        assert s["success_rate"] == pytest.approx(2 / 3)
        assert s["avg_table_coverage"] == pytest.approx(0.7, abs=0.01)
        assert s["avg_token_count"] == 4000

    def test_empty_results(self):
        evaluator = ContextAssemblyEvaluator()
        report = evaluator.evaluate([])
        assert report.summary["total_runs"] == 0

    def test_token_budget_compliance(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(token_count=2000),  # Under 4000
            _make_result(token_count=3500, role=PersonaRole.SALES),  # Under 4000
            _make_result(token_count=5000, role=PersonaRole.MARKETING),  # Over 4000
            _make_result(token_count=7000, role=PersonaRole.DATA),  # Over 6000
        ]

        report = evaluator.evaluate(results)
        s = report.summary

        assert s["token_budget_compliance_rate"] == pytest.approx(0.5)
        assert s["token_budget_exceeded_count"] == 1  # Only 7000 > 6000

    def test_latency_budget_compliance(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(pipeline_latency_ms=1000),
            _make_result(pipeline_latency_ms=9000, role=PersonaRole.SALES),
            _make_result(pipeline_latency_ms=12000, role=PersonaRole.MARKETING),
        ]

        report = evaluator.evaluate(results)
        s = report.summary

        assert s["latency_budget_compliance_rate"] == pytest.approx(2 / 3)

    def test_discovery_averages(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(keyword_discoveries=4, embedding_discoveries=2, hybrid_discoveries=1),
            _make_result(
                keyword_discoveries=2,
                embedding_discoveries=0,
                hybrid_discoveries=1,
                role=PersonaRole.SALES,
            ),
        ]

        report = evaluator.evaluate(results)
        s = report.summary

        assert s["avg_keyword_discoveries"] == 3.0
        assert s["avg_embedding_discoveries"] == 1.0
        assert s["avg_hybrid_discoveries"] == 1.0


class TestRoleSensitivity:

    def test_role_sensitivity_detected(self):
        """Context varies across roles -> role sensitivity = 1.0."""
        evaluator = ContextAssemblyEvaluator()
        expected_map = {"Q1.1": _make_expected(role_sensitive=True)}

        results = [
            _make_result(
                role=PersonaRole.FINANCE,
                tables_in_context=["fct_net_revenue"],
            ),
            _make_result(
                role=PersonaRole.SALES,
                tables_in_context=["fct_mrr", "fct_arr"],
            ),
        ]

        report = evaluator.evaluate(results, expected_map)
        assert report.summary["role_sensitivity_rate"] == 1.0

    def test_role_sensitivity_not_detected(self):
        """Context identical across roles -> role sensitivity = 0.0."""
        evaluator = ContextAssemblyEvaluator()
        expected_map = {"Q1.1": _make_expected(role_sensitive=True)}

        results = [
            _make_result(
                role=PersonaRole.FINANCE,
                tables_in_context=["fct_revenue"],
            ),
            _make_result(
                role=PersonaRole.SALES,
                tables_in_context=["fct_revenue"],
            ),
        ]

        report = evaluator.evaluate(results, expected_map)
        assert report.summary["role_sensitivity_rate"] == 0.0

    def test_role_sensitivity_no_sensitive_questions(self):
        """No role-sensitive questions -> 1.0 (pass by default)."""
        evaluator = ContextAssemblyEvaluator()
        expected_map = {"Q1.1": _make_expected(role_sensitive=False)}

        results = [_make_result()]
        report = evaluator.evaluate(results, expected_map)
        assert report.summary["role_sensitivity_rate"] == 1.0


class TestCategoryBreakdown:

    def test_by_category_grouping(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                question_id="Q1.1",
                category=QuestionCategory.REVENUE_DISAMBIGUATION,
                table_coverage=0.9,
            ),
            _make_result(
                question_id="Q2.1",
                category=QuestionCategory.CHURN_RETENTION,
                table_coverage=0.6,
                role=PersonaRole.SALES,
            ),
        ]

        report = evaluator.evaluate(results)

        assert "revenue_disambiguation" in report.by_category
        assert "churn_retention" in report.by_category
        assert report.by_category["revenue_disambiguation"]["avg_table_coverage"] == pytest.approx(0.9)
        assert report.by_category["churn_retention"]["avg_table_coverage"] == pytest.approx(0.6)


class TestRoleBreakdown:

    def test_by_role_grouping(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(role=PersonaRole.FINANCE, table_coverage=0.9),
            _make_result(role=PersonaRole.SALES, table_coverage=0.7),
        ]

        report = evaluator.evaluate(results)

        assert "FINANCE" in report.by_role
        assert "SALES" in report.by_role
        assert report.by_role["FINANCE"]["avg_table_coverage"] == pytest.approx(0.9)
        assert report.by_role["SALES"]["avg_table_coverage"] == pytest.approx(0.7)


class TestTermResolution:

    def test_term_accuracy_only_counts_questions_with_expected(self):
        """Questions without expected terms should not dilute accuracy."""
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                terms_expected={"revenue": "gross_amount"},
                terms_resolved={"revenue": "gross_amount"},
                term_resolution_accuracy=1.0,
            ),
            _make_result(
                terms_expected={},  # No expected terms
                terms_resolved={},
                term_resolution_accuracy=1.0,
                role=PersonaRole.SALES,
            ),
        ]

        report = evaluator.evaluate(results)
        # Only 1 question has expected terms, and it resolved correctly
        assert report.summary["avg_term_resolution_accuracy"] == 1.0
```

---

## 10. Implementation Sequence

### Step 1: Models and Expected Values (Day 1)

1. Create `knowledge_extraction/eval/context_assembly/__init__.py`
2. Create `knowledge_extraction/eval/context_assembly/models.py` with `ContextAssemblyResult` and `ContextExpectedValues`
3. Create `eval/questions/context_expected.yaml` with expected values for all 75 questions (extrapolate from the representative examples in Section 4.1, reviewing each question in `demo/data/BUSINESS_QUESTIONS.md`)
4. Verify: models importable, YAML parseable

### Step 2: Runner (Day 1-2)

1. Create `knowledge_extraction/eval/context_assembly/runner.py` with `ContextAssemblyRunner`
2. Implement `_parse_response` with full response extraction
3. Create `tests/unit/eval/test_context_assembly_runner.py`
4. Verify: all runner unit tests pass with mocked responses

### Step 3: Evaluator (Day 2)

1. Create `knowledge_extraction/eval/context_assembly/evaluator.py` with `ContextAssemblyEvaluator`
2. Implement all metric calculations (table coverage, term resolution, role sensitivity, token budget, latency, discovery stats)
3. Create `tests/unit/eval/test_context_assembly_evaluator.py`
4. Verify: all evaluator unit tests pass

### Step 4: CLI Integration (Day 2-3)

1. Add `context_assembly` handler to `scripts/eval_loop.py` `run` command
2. Add `--type context_assembly` to `history` and `scores` commands
3. Verify: `python3 scripts/eval_loop.py run --type context_assembly --question Q1.1 --role FINANCE` works against live Graph API

### Step 5: Integration Test (Day 3)

1. Start Neo4j + Graph API
2. Run `python3 scripts/eval_loop.py run --type context_assembly` with all 75 questions
3. Verify reports generated at `reports/eval/context_assembly/`
4. Review summary metrics against PRD targets
5. Adjust expected values YAML if initial targets are unrealistic for current graph state

### Step 6: Storage Integration (Day 3, depends on Phase 23.1)

1. Wire `ContextAssemblyResult` into `EvalStorageAdapter` for Neo4j persistence
2. Verify results appear in Benchmarks UI under "Context Assembly" type selector

---

## 11. Metric Definitions and Calculation Details

### 11.1 Table Coverage

```
table_coverage = |tables_in_context INTERSECT tables_expected| / |tables_expected|
```

- Per-result metric, aggregated as average across all successful runs.
- Uses role-specific expected tables when available (from `role_expected_tables` in YAML).
- Returns 1.0 when no expected tables are defined (question not in YAML or no `expected_tables`).
- **Target**: 85%+ average.

### 11.2 Term Resolution Accuracy

```
term_resolution_accuracy = count(correctly_resolved) / count(expected_terms)
```

- A term is "correctly resolved" if the resolved glossary term name contains the expected resolution string (case-insensitive substring match).
- Uses role-specific expected terms when available.
- Returns 1.0 when no expected terms are defined.
- Only questions with expected terms contribute to the average.
- **Target**: 80%+.

### 11.3 Schema Completeness

```
schema_complete = (total_columns_in_context >= min_columns_expected)
```

- Binary per-result, aggregated as a rate across results with a `min_columns` > 0 assertion.
- **Target**: 75%+ of results with assertions pass.

### 11.4 Relationship Coverage

```
relationship_coverage = |relationships_found INTERSECT relationships_expected| / |relationships_expected|
```

- Relationships are compared as sorted `[source, target]` table name pairs.
- Extracted from `join_paths[].table_names` in the context package.
- Returns 1.0 when no expected relationships defined.
- **Target**: 80%+.

### 11.5 Role Sensitivity

```
role_sensitivity = count(questions_where_context_varied) / count(role_sensitive_questions)
```

- A question "varies" if at least 2 different sets of tables are returned across the 6 roles.
- Only questions marked `role_sensitive: true` in the YAML contribute.
- Returns 1.0 if no role-sensitive questions exist.
- **Target**: 90%+.

### 11.6 Token Budget

- **Average**: `avg(token_count)` across successful runs. **Target**: < 4000.
- **Compliance rate**: `count(token_count <= 4000) / total`. Informational.
- **Exceeded count**: `count(token_count > 6000)`. These are flagged.

### 11.7 Pipeline Latency

- **Average**: `avg(pipeline_latency_ms)` across successful runs.
- **Compliance rate**: `count(latency <= 10000ms) / total`. **Target**: 95%+.

### 11.8 Embedding Discovery

- **avg_keyword_discoveries**: Average keyword-sourced entities per run.
- **avg_embedding_discoveries**: Average embedding-sourced entities per run.
- **avg_hybrid_discoveries**: Average hybrid-sourced entities per run.
- No target. Tracked for trend analysis to measure embedding contribution over time.

### 11.9 Provenance Accuracy

Provenance accuracy measures whether `discovery_source` is correctly attributed. This metric requires ground truth about how each entity was actually discovered, which is only available from the pipeline internals. For Phase 23.6, we track provenance distributions (keyword/embedding/hybrid counts) but do not calculate an accuracy score. Provenance accuracy can be added when the pipeline emits step-level audit logs.

---

## 12. Edge Cases and Error Handling

### 12.1 Graph API Down

The runner calls `health_check()` before running. If the `/deep/health` endpoint is unreachable, the CLI exits with an error message. Individual question failures (timeouts, HTTP errors) produce `status="ERROR"` results that are included in the report but excluded from metric averages.

### 12.2 Empty Context Package

If the API returns an empty `context_package` (no tables, no mappings), the result has `table_coverage=1.0` (when no expected tables) or `0.0` (when expected tables exist). This is not an error -- it is a valid (poor) result.

### 12.3 YAML Missing Questions

Questions not present in `context_expected.yaml` have no expected values. Their `table_coverage`, `term_resolution_accuracy`, and `relationship_coverage` all default to 1.0. This means unmapped questions do not drag down aggregate metrics, but they also do not contribute to validation. The YAML should be expanded incrementally.

### 12.4 Role Overrides Not Defined

When `role_expected_tables` or `role_expected_terms` does not contain a specific role, the evaluator falls back to the question-level `expected_tables` / `expected_terms`. This means non-overridden roles use the "generic" expected values.

### 12.5 Concurrent Execution Safety

The runner uses `asyncio.Semaphore` for concurrency control, matching the NL2SQL runner pattern. The default `concurrency=1` is safe for initial runs. Higher concurrency can be used when the Graph API is load-tested and stable. The evaluator is stateless and thread-safe.

---

## 13. Dependencies

| Dependency | Version | Purpose |
|---|---|---|
| httpx | Installed | Async HTTP client for API calls |
| pydantic | Installed | Data models |
| PyYAML | Installed | Expected values loader |
| click | Installed | CLI framework |
| pytest | Installed | Testing |

All dependencies are already in the project. No new packages required.

---

## 14. Compatibility Notes

### 14.1 EvalReport Compatibility

`ContextAssemblyResult` is stored in `EvalReport.results` as a list. The existing `EvalReport` model uses `results: list[EvalRunResult]`, but Phase 23.1 generalizes this to accept any result type via `results: list`. The `by_category` and `by_role` dicts use the same structure as NL2SQL eval, with additional context-assembly-specific fields.

### 14.2 ReportGenerator Compatibility

The existing `ReportGenerator._write_markdown()` references NL2SQL-specific fields. Phase 23.1 makes the markdown template eval-type-aware. For context assembly, the markdown report shows:
- Table coverage, term resolution, relationship coverage instead of validation pass rate
- Token count and latency instead of SQL confidence
- Discovery stats (keyword/embedding/hybrid) section

### 14.3 Benchmarks UI Compatibility

The Benchmarks UI (Phase 23.3-23.4) renders any `EvalReport` via the Results API. Context assembly reports appear when the user selects "Context Assembly" from the eval type dropdown. The KPI cards adapt to show context-specific metrics (table coverage, term resolution) instead of NL2SQL metrics (validation pass rate, disambiguation).
