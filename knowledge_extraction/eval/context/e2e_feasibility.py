"""End-to-end SQL feasibility test for context packages."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Optional

from .models import ContextEvalResult, E2EFeasibilityResult, FeasibilityScore

logger = logging.getLogger(__name__)

E2E_MODEL = "gemini-3-pro-preview"

SQL_GENERATION_PROMPT = """You are a BigQuery SQL expert. Write a SQL query to answer the following question using ONLY the tables, columns, and joins described in the context below.

Question: {question}

Context:
{prompt_context}

Write a single BigQuery SQL query. Output ONLY the SQL, no explanation."""

FEASIBILITY_ANALYSIS_PROMPT = """You are analyzing whether a generated SQL query correctly answers a business question based on a context package.

Question: "{question}"

## Reference SQL (expected correct answer)
```sql
{reference_sql}
```

## Generated SQL (from context package)
```sql
{generated_sql}
```

## Analysis Criteria
Compare the generated SQL to the reference SQL:

1. **Tables**: Does the generated SQL use the same primary tables?
2. **Columns/Fields**: Does it reference the correct columns for metrics and dimensions?
3. **Joins**: Are join conditions correct?
4. **Aggregation**: Is the aggregation logic (SUM, COUNT, AVG, etc.) correct?
5. **Filters**: Are WHERE clauses appropriate?

Note: The queries do NOT need to be identical — they need to be semantically equivalent.

Respond ONLY with valid JSON (no markdown fences):
{{"feasibility_score": "fully_feasible|partially_feasible|not_feasible", "tables_correct": true|false, "columns_correct": true|false, "joins_correct": true|false, "aggregation_correct": true|false, "reasoning": "<brief explanation>"}}"""


class E2EFeasibilityTest:
    """Two-step feasibility test: generate SQL from context, then analyze."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = E2E_MODEL,
    ):
        self.model_name = model
        self._api_key = api_key or os.environ.get("GOOGLE_API_KEY")
        self._genai = None

    def _ensure_client(self) -> None:
        """Lazy-init the genai client."""
        if self._genai is not None:
            return
        try:
            import google.generativeai as genai
            genai.configure(api_key=self._api_key)
            self._genai = genai
        except ImportError:
            raise ImportError("google-generativeai package required for E2E test")

    async def test(
        self,
        result: ContextEvalResult,
        reference_sql: Optional[str],
    ) -> E2EFeasibilityResult:
        """Run two-step feasibility test."""
        if result.pipeline_status != "SUCCESS" or not result.raw_context_package:
            return E2EFeasibilityResult(e2e_error="Skipped: pipeline did not succeed")

        if not reference_sql:
            return E2EFeasibilityResult(e2e_error="Skipped: no reference SQL")

        self._ensure_client()

        try:
            # Step 1: Generate SQL from context package
            prompt_context = result.raw_context_package.get("prompt_context", "")
            generated_sql = await self._generate_sql(result.question_text, prompt_context)

            if not generated_sql:
                return E2EFeasibilityResult(
                    e2e_error="Step 1 failed: no SQL generated",
                )

            # Step 2: Analyze feasibility
            analysis = await self._analyze_feasibility(
                question=result.question_text,
                reference_sql=reference_sql,
                generated_sql=generated_sql,
            )
            analysis.generated_sql = generated_sql
            return analysis

        except Exception as e:
            logger.warning("E2E test failed for %s: %s", result.question_id, e)
            return E2EFeasibilityResult(e2e_error=str(e))

    async def _generate_sql(self, question: str, prompt_context: str) -> Optional[str]:
        """Step 1: Generate SQL from context package."""
        prompt = SQL_GENERATION_PROMPT.format(
            question=question,
            prompt_context=prompt_context[:8000],  # Cap context for prompt length
        )

        model = self._genai.GenerativeModel(self.model_name)
        config = self._genai.GenerationConfig(
            temperature=0.0,
            max_output_tokens=2048,
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: model.generate_content(prompt, generation_config=config),
        )

        sql = response.text.strip()
        # Strip markdown fences if present
        if sql.startswith("```"):
            lines = sql.split("\n")
            sql = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        return sql if sql else None

    async def _analyze_feasibility(
        self,
        question: str,
        reference_sql: str,
        generated_sql: str,
    ) -> E2EFeasibilityResult:
        """Step 2: Analyze generated SQL against reference."""
        prompt = FEASIBILITY_ANALYSIS_PROMPT.format(
            question=question,
            reference_sql=reference_sql,
            generated_sql=generated_sql,
        )

        model = self._genai.GenerativeModel(self.model_name)
        config = self._genai.GenerationConfig(
            temperature=0.0,
            max_output_tokens=1024,
            response_mime_type="application/json",
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: model.generate_content(prompt, generation_config=config),
        )

        try:
            data = json.loads(response.text)
            return E2EFeasibilityResult(
                feasibility_score=FeasibilityScore(data.get("feasibility_score", "not_feasible")),
                tables_correct=data.get("tables_correct"),
                columns_correct=data.get("columns_correct"),
                joins_correct=data.get("joins_correct"),
                aggregation_correct=data.get("aggregation_correct"),
                reasoning=data.get("reasoning", ""),
            )
        except (json.JSONDecodeError, ValueError) as e:
            return E2EFeasibilityResult(e2e_error=f"Analysis parse error: {e}")
