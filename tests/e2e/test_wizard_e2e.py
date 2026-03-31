"""
E2E Test: Metadata Wizard — Description Generation with Maximum Accuracy

Tests the full wizard pipeline end-to-end against the live knowledge graph:
1. Context assembly (GRAPH_ENRICHED strategy, depth=2)
2. LLM-powered description generation (Vertex AI / Gemini)
3. Quality evaluation against expected characteristics

Selected tables span multiple categories:
- Source tables (already described) → validate against existing descriptions
- Dimension tables (undocumented) → validate rich context utilization
- Fact tables (undocumented) → validate lineage/glossary integration
- Report tables (undocumented) → validate cross-domain context
"""

import asyncio
import json
import sys
import time
import traceback
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

# ── Neo4j + Wizard imports ────────────────────────────────────────────
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.wizard.context_assembler import (
    WizardContextAssembler,
    TableContext,
)
from knowledge_extraction.wizard.description_generator import DescriptionGenerator
from knowledge_extraction.wizard.models import GenerationStrategy


# ── Vertex AI LLM wrapper (uses ADC, no API key needed) ──────────────

class VertexAILLMClient:
    """Thin LLM client using Vertex AI SDK with Application Default Credentials."""

    def __init__(self, project: str = "jsk-dataplex-demo-380508", location: str = "us-central1"):
        import vertexai
        from vertexai.generative_models import GenerativeModel
        vertexai.init(project=project, location=location)
        self._model = GenerativeModel("gemini-2.5-flash")

    async def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> str:
        import asyncio
        from vertexai.generative_models import GenerationConfig

        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        gen_config = GenerationConfig(
            max_output_tokens=max_tokens,
            temperature=temperature,
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self._model.generate_content(full_prompt, generation_config=gen_config),
        )
        return response.text if response.text else ""


# ── Expected outcomes ─────────────────────────────────────────────────

@dataclass
class ExpectedOutcome:
    """What we expect from a generated description."""
    entity_id: str
    table_name: str
    category: str  # "source", "dimension", "fact", "report"
    # Keywords that SHOULD appear in the description (case-insensitive)
    expected_keywords: List[str]
    # Keywords that MUST NOT appear (hallucination indicators)
    forbidden_keywords: List[str]
    # Minimum context signals the assembler should find
    min_columns: int
    expected_glossary_terms: List[str]  # glossary term name fragments
    expected_upstream: List[str]  # upstream table name fragments
    expected_semantic_layer: List[str]  # metric/measure name fragments
    # Existing description (for source tables) to validate against
    existing_description: Optional[str] = None
    # Minimum confidence threshold
    min_confidence: float = 0.5


EXPECTED_OUTCOMES: List[ExpectedOutcome] = [
    # ── Source table (already documented) ──
    ExpectedOutcome(
        entity_id="bigquery:jsk-dataplex-demo-380508.stripe.customers",
        table_name="customers",
        category="source",
        expected_keywords=["stripe", "customer", "billing"],
        forbidden_keywords=["churn", "health score", "semantic model"],
        min_columns=7,
        expected_glossary_terms=[],
        expected_upstream=[],
        expected_semantic_layer=[],
        existing_description="Stripe customer records (billing entities)",
    ),
    # ── Dimension table (undocumented, rich glossary) ──
    ExpectedOutcome(
        entity_id="bigquery:jsk-dataplex-demo-380508.analytics.dim_customers",
        table_name="dim_customers",
        category="dimension",
        expected_keywords=["customer"],
        forbidden_keywords=["weather", "geographic"],
        min_columns=14,
        expected_glossary_terms=["customer", "segment"],
        expected_upstream=["int_customer__spine"],
        expected_semantic_layer=[],
    ),
    # ── Fact table (revenue, glossary + lineage + semantic layer) ──
    ExpectedOutcome(
        entity_id="bigquery:jsk-dataplex-demo-380508.analytics.fct_arr",
        table_name="fct_arr",
        category="fact",
        expected_keywords=["arr", "revenue"],
        forbidden_keywords=["weather", "temperature"],
        min_columns=13,
        expected_glossary_terms=["arr"],
        expected_upstream=["int_customer__mrr_history", "dim_customers", "int_arr__movements"],
        expected_semantic_layer=[],
    ),
    # ── Fact table (churn) ──
    ExpectedOutcome(
        entity_id="bigquery:jsk-dataplex-demo-380508.analytics.fct_churn",
        table_name="fct_churn",
        category="fact",
        expected_keywords=["churn"],
        forbidden_keywords=["weather", "satellite"],
        min_columns=9,
        expected_glossary_terms=["churn"],
        expected_upstream=["dim_customers", "int_arr__movements"],
        expected_semantic_layer=[],
    ),
    # ── Report table (cross-domain, richest lineage) ──
    ExpectedOutcome(
        entity_id="bigquery:jsk-dataplex-demo-380508.analytics.rpt_customer_journey",
        table_name="rpt_customer_journey",
        category="report",
        expected_keywords=["customer", "journey"],
        forbidden_keywords=["weather", "satellite"],
        min_columns=30,
        expected_glossary_terms=[],
        expected_upstream=[
            "fct_customer_health", "fct_expansion", "fct_churn",
            "dim_customers",
        ],
        expected_semantic_layer=[],
    ),
    # ── Dimension table (dim_plans) ──
    ExpectedOutcome(
        entity_id="bigquery:jsk-dataplex-demo-380508.analytics.dim_plans",
        table_name="dim_plans",
        category="dimension",
        expected_keywords=["plan", "subscription"],
        forbidden_keywords=["churn", "weather"],
        min_columns=12,
        expected_glossary_terms=[],
        expected_upstream=["stg_stripe__subscriptions"],
        expected_semantic_layer=[],
    ),
]


# ── Test runner ───────────────────────────────────────────────────────

class WizardE2ETestRunner:
    def __init__(self):
        self.adapter: Optional[Neo4jAdapter] = None
        self.assembler: Optional[WizardContextAssembler] = None
        self.generator: Optional[DescriptionGenerator] = None
        self.results: List[Dict[str, Any]] = []
        self.total_time_ms = 0

    def setup(self):
        """Connect to Neo4j and initialize components."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="knowledge_graph_password",
            database="neo4j",
            encrypted=False,
        )
        self.adapter = Neo4jAdapter(config)
        self.adapter.connect()
        self.assembler = WizardContextAssembler(self.adapter)

        # Use Vertex AI for LLM (ADC-based, no API key needed)
        llm_client = VertexAILLMClient()
        self.generator = DescriptionGenerator(llm_client)

        print("[SETUP] Neo4j connected, Vertex AI initialized")

    def teardown(self):
        if self.adapter:
            self.adapter.close()
            print("[TEARDOWN] Neo4j disconnected")

    async def run_all(self):
        """Run all test cases."""
        print("=" * 80)
        print("METADATA WIZARD E2E TEST — GRAPH_ENRICHED (Maximum Accuracy)")
        print("=" * 80)

        self.setup()
        start = time.time()

        try:
            for expected in EXPECTED_OUTCOMES:
                await self.run_test(expected)
        finally:
            self.total_time_ms = int((time.time() - start) * 1000)
            self.teardown()

        self.print_summary()

    async def run_test(self, expected: ExpectedOutcome):
        """Run a single test case."""
        result = {
            "table": expected.table_name,
            "entity_id": expected.entity_id,
            "category": expected.category,
            "passed": True,
            "failures": [],
            "warnings": [],
            "context_stats": {},
            "generated_description": "",
            "confidence": 0.0,
            "generation_time_ms": 0,
        }

        print(f"\n{'─' * 70}")
        print(f"TABLE: {expected.table_name} [{expected.category}]")
        print(f"  Entity ID: {expected.entity_id}")
        print(f"{'─' * 70}")

        # ── Phase 1: Context Assembly ──────────────────────────────
        print(f"  [1/3] Assembling context (GRAPH_ENRICHED, depth=2)...")
        try:
            ctx = self.assembler.assemble_table_context(
                entity_id=expected.entity_id,
                strategy=GenerationStrategy.GRAPH_ENRICHED,
                depth=2,
            )
        except Exception as e:
            result["passed"] = False
            result["failures"].append(f"Context assembly failed: {e}")
            self.results.append(result)
            print(f"  FAIL: Context assembly error: {e}")
            return

        # Validate context
        result["context_stats"] = {
            "columns": len(ctx.columns),
            "upstream": len(ctx.upstream_tables),
            "downstream": len(ctx.downstream_tables),
            "glossary_terms": len(ctx.glossary_terms),
            "dbt_description": bool(ctx.dbt_description),
            "usage_stats": bool(ctx.usage_stats),
            "tags": len(ctx.tags),
            "semantic_layer": len(ctx.semantic_layer),
        }

        print(f"    Columns: {len(ctx.columns)}")
        print(f"    Upstream: {[t['name'] for t in ctx.upstream_tables]}")
        print(f"    Glossary: {[t['term'].split('/')[-1] for t in ctx.glossary_terms]}")
        print(f"    dbt desc: {'Yes' if ctx.dbt_description else 'No'}")
        print(f"    Semantic layer: {[m['metric_name'] for m in ctx.semantic_layer]}")

        # Check column count
        if len(ctx.columns) < expected.min_columns:
            result["failures"].append(
                f"Column count {len(ctx.columns)} < expected minimum {expected.min_columns}"
            )

        # Check upstream tables
        upstream_names = [t["name"] for t in ctx.upstream_tables]
        for expected_up in expected.expected_upstream:
            if not any(expected_up in name for name in upstream_names):
                result["failures"].append(
                    f"Expected upstream '{expected_up}' not found in {upstream_names}"
                )

        # Check glossary terms
        glossary_term_names = [t["term"].lower() for t in ctx.glossary_terms]
        for expected_term in expected.expected_glossary_terms:
            if not any(expected_term.lower() in name for name in glossary_term_names):
                result["warnings"].append(
                    f"Expected glossary term '{expected_term}' not found"
                )

        # ── Phase 2: Description Generation ───────────────────────
        print(f"  [2/3] Generating description via Gemini...")
        gen_start = time.time()
        try:
            description, confidence = await self.generator.generate_table_description(
                context=ctx,
                instructions=None,
            )
            gen_ms = int((time.time() - gen_start) * 1000)
        except Exception as e:
            result["passed"] = False
            result["failures"].append(f"Generation failed: {e}")
            result["generation_time_ms"] = int((time.time() - gen_start) * 1000)
            self.results.append(result)
            print(f"  FAIL: Generation error: {e}")
            traceback.print_exc()
            return

        result["generated_description"] = description
        result["confidence"] = confidence
        result["generation_time_ms"] = gen_ms

        print(f"    Confidence: {confidence:.2f}")
        print(f"    Generation time: {gen_ms}ms")
        print(f"    Description ({len(description)} chars):")
        # Wrap description at 70 chars for readability
        for i in range(0, len(description), 70):
            print(f"      {description[i:i+70]}")

        # ── Phase 3: Quality Evaluation ───────────────────────────
        print(f"  [3/3] Evaluating quality...")

        desc_lower = description.lower()

        # Check expected keywords
        for kw in expected.expected_keywords:
            if kw.lower() not in desc_lower:
                result["warnings"].append(
                    f"Expected keyword '{kw}' not found in description"
                )

        # Check forbidden keywords (hallucination check)
        for kw in expected.forbidden_keywords:
            if kw.lower() in desc_lower:
                result["failures"].append(
                    f"HALLUCINATION: Forbidden keyword '{kw}' found in description"
                )

        # Check minimum confidence
        if confidence < expected.min_confidence:
            result["failures"].append(
                f"Confidence {confidence:.2f} < minimum {expected.min_confidence:.2f}"
            )

        # Description quality checks
        if len(description) < 20:
            result["failures"].append(
                f"Description too short ({len(description)} chars, min 20)"
            )
        if len(description) > 2000:
            result["warnings"].append(
                f"Description very long ({len(description)} chars)"
            )

        # For source tables, compare with existing description
        if expected.existing_description:
            # Check that the generated description captures the essence
            existing_lower = expected.existing_description.lower()
            key_words_from_existing = [
                w for w in existing_lower.split()
                if len(w) > 3 and w not in ("the", "and", "for", "are", "from", "with", "that", "this")
            ]
            overlap = sum(1 for w in key_words_from_existing if w in desc_lower)
            coverage = overlap / max(len(key_words_from_existing), 1)
            if coverage < 0.3:
                result["warnings"].append(
                    f"Low overlap with existing description ({coverage:.0%}). "
                    f"Existing: '{expected.existing_description}'"
                )
            print(f"    Existing desc overlap: {coverage:.0%}")

        # Set pass/fail
        if result["failures"]:
            result["passed"] = False

        status = "PASS" if result["passed"] else "FAIL"
        warnings_str = f" ({len(result['warnings'])} warnings)" if result["warnings"] else ""
        print(f"  Result: {status}{warnings_str}")

        if result["failures"]:
            for f in result["failures"]:
                print(f"    FAIL: {f}")
        if result["warnings"]:
            for w in result["warnings"]:
                print(f"    WARN: {w}")

        self.results.append(result)

    def print_summary(self):
        """Print test summary."""
        print("\n" + "=" * 80)
        print("SUMMARY")
        print("=" * 80)

        passed = sum(1 for r in self.results if r["passed"])
        failed = len(self.results) - passed
        total_warnings = sum(len(r["warnings"]) for r in self.results)

        print(f"\nTests: {passed} passed, {failed} failed, {len(self.results)} total")
        print(f"Warnings: {total_warnings}")
        print(f"Total time: {self.total_time_ms}ms")
        print()

        # Description comparison table
        print(f"{'Table':<25s} {'Cat':<10s} {'Conf':>5s} {'Len':>5s} {'Time':>7s} {'Status':<6s}")
        print("─" * 65)
        for r in self.results:
            status = "PASS" if r["passed"] else "FAIL"
            conf = f"{r['confidence']:.2f}" if r["confidence"] else "N/A"
            desc_len = len(r["generated_description"])
            gen_time = f"{r['generation_time_ms']}ms"
            print(f"{r['table']:<25s} {r['category']:<10s} {conf:>5s} {desc_len:>5d} {gen_time:>7s} {status:<6s}")

        print()

        # Context richness table
        print(f"{'Table':<25s} {'Cols':>5s} {'Up':>3s} {'Dn':>3s} {'Gloss':>5s} {'dbt':>4s} {'Sem':>4s} {'Tags':>4s}")
        print("─" * 60)
        for r in self.results:
            cs = r["context_stats"]
            if cs:
                print(
                    f"{r['table']:<25s} "
                    f"{cs.get('columns', 0):>5d} "
                    f"{cs.get('upstream', 0):>3d} "
                    f"{cs.get('downstream', 0):>3d} "
                    f"{cs.get('glossary_terms', 0):>5d} "
                    f"{'Y' if cs.get('dbt_description') else 'N':>4s} "
                    f"{cs.get('semantic_layer', 0):>4d} "
                    f"{cs.get('tags', 0):>4d}"
                )

        # Generated descriptions side by side
        print("\n" + "=" * 80)
        print("GENERATED DESCRIPTIONS")
        print("=" * 80)
        for r in self.results:
            print(f"\n--- {r['table']} [{r['category']}] (conf={r['confidence']:.2f}) ---")
            print(r["generated_description"])

        # Final verdict
        print("\n" + "=" * 80)
        if failed == 0:
            print("ALL TESTS PASSED")
        else:
            print(f"{failed} TEST(S) FAILED")
        print("=" * 80)

        return failed == 0


# ── Main ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    runner = WizardE2ETestRunner()
    success = asyncio.run(runner.run_all())
    sys.exit(0 if success else 1)
