"""
Gemini Client - Google Gemini API integration via Vertex AI

Uses google-genai SDK with Vertex AI and Application Default Credentials.
Implements multi-turn chat for draft → critique → refine SQL generation.
"""

import time
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum

from ..config import get_config, GeminiConfig


class GeminiRole(str, Enum):
    """Chat roles."""
    USER = "user"
    MODEL = "model"


@dataclass
class ChatMessage:
    """A message in the chat history."""
    role: GeminiRole
    content: str
    tokens: int = 0


@dataclass
class GenerationResult:
    """Result from Gemini generation."""
    text: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    time_ms: int
    finish_reason: str = "STOP"


@dataclass
class MultiTurnResult:
    """Result from multi-turn SQL generation."""
    final_sql: str
    explanation: str
    confidence: float
    turns: List[ChatMessage]
    total_tokens: int
    total_time_ms: int
    refinements_made: List[str] = field(default_factory=list)


class GeminiClient:
    """
    Client for Google Gemini API via Vertex AI.

    Uses google-genai SDK with GCP Application Default Credentials.
    Supports both single-shot and multi-turn chat.
    """

    def __init__(self, config: Optional[GeminiConfig] = None):
        self.config = config or get_config().gemini
        self._client = None
        self._initialized = False
        self._initialization_error: Optional[str] = None

    async def initialize(self) -> bool:
        """
        Initialize Gemini client using Vertex AI with ADC.

        Returns:
            True if initialization successful, False otherwise.
        """
        try:
            from google import genai

            self._client = genai.Client(
                vertexai=True,
                project=self.config.project_id,
                location=self.config.location,
            )

            self._initialized = True
            print(f"Gemini client initialized with Vertex AI model: {self.config.model} "
                  f"(project={self.config.project_id}, location={self.config.location})")
            return True

        except ImportError:
            self._initialization_error = "google-genai package not installed"
            print(f"Warning: {self._initialization_error}")
            return False

        except Exception as e:
            self._initialization_error = str(e)
            print(f"Warning: Failed to initialize Gemini: {e}")
            return False

    @property
    def is_available(self) -> bool:
        """Check if Gemini is available."""
        return self._initialized and self._client is not None

    async def generate(self, prompt: str) -> GenerationResult:
        """
        Single-shot generation.

        Args:
            prompt: The prompt to send to Gemini.

        Returns:
            GenerationResult with text and token counts.
        """
        if not self.is_available:
            return self._mock_generation(prompt)

        start_time = time.time()

        try:
            from google.genai import types

            response = await self._client.aio.models.generate_content(
                model=self.config.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=self.config.temperature,
                    max_output_tokens=self.config.max_output_tokens,
                    top_p=self.config.top_p,
                ),
            )

            # Extract token counts
            usage = response.usage_metadata
            input_tokens = usage.prompt_token_count if usage else len(prompt.split()) * 2
            output_tokens = usage.candidates_token_count if usage else len(response.text.split()) * 2

            return GenerationResult(
                text=response.text,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                time_ms=int((time.time() - start_time) * 1000),
                finish_reason=str(response.candidates[0].finish_reason) if response.candidates else "STOP"
            )

        except Exception as e:
            print(f"Gemini generation error: {e}")
            return self._mock_generation(prompt)

    async def chat(self, messages: List[ChatMessage]) -> GenerationResult:
        """
        Multi-turn chat.

        Args:
            messages: List of ChatMessage objects.

        Returns:
            GenerationResult with the assistant's response.
        """
        if not self.is_available:
            return self._mock_generation(messages[-1].content if messages else "")

        start_time = time.time()

        try:
            from google.genai import types

            # Build multi-turn history as Content objects
            contents = []
            for msg in messages:
                contents.append(types.Content(
                    role=msg.role.value,
                    parts=[types.Part(text=msg.content)],
                ))

            response = await self._client.aio.models.generate_content(
                model=self.config.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    temperature=self.config.temperature,
                    max_output_tokens=self.config.max_output_tokens,
                    top_p=self.config.top_p,
                ),
            )

            # Extract token counts
            usage = response.usage_metadata
            input_tokens = usage.prompt_token_count if usage else 0
            output_tokens = usage.candidates_token_count if usage else 0

            return GenerationResult(
                text=response.text,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                time_ms=int((time.time() - start_time) * 1000)
            )

        except Exception as e:
            print(f"Gemini chat error: {e}")
            return self._mock_generation(messages[-1].content if messages else "")

    async def generate_sql_multi_turn(
        self,
        question: str,
        context_package: Dict[str, Any],
        enable_critique: bool = True,
        max_refinements: int = 2
    ) -> MultiTurnResult:
        """
        Generate SQL using multi-turn refinement.

        Process:
        1. Generate draft SQL
        2. Self-critique for issues
        3. Refine based on critique
        4. Return final SQL

        Args:
            question: Natural language question
            context_package: Schema, semantic, and sample context
            enable_critique: Whether to enable self-critique
            max_refinements: Maximum refinement rounds

        Returns:
            MultiTurnResult with final SQL and full conversation trace.
        """
        start_time = time.time()
        turns: List[ChatMessage] = []
        total_tokens = 0
        refinements = []

        # Build system prompt with context
        system_prompt = self._build_system_prompt(context_package)

        # Turn 1: Initial generation
        user_prompt_1 = f"""{system_prompt}

## User Question
{question}

## Task
Generate a BigQuery SQL query that answers this question. Use the schema and context provided above.

IMPORTANT: Always use fully qualified table names in backticks (e.g. `project.dataset.table`).
Use the exact table references shown in the Available Tables section. Never use bare table names.

Provide:
1. The SQL query
2. A brief explanation of how it works
3. Your confidence level (0-100%)

Format your response as:
```sql
<your SQL here>
```

**Explanation:** <your explanation>

**Confidence:** <percentage>%
"""

        turns.append(ChatMessage(role=GeminiRole.USER, content=user_prompt_1))
        result_1 = await self.generate(user_prompt_1)
        turns.append(ChatMessage(role=GeminiRole.MODEL, content=result_1.text, tokens=result_1.output_tokens))
        total_tokens += result_1.total_tokens

        draft_sql = self._extract_sql(result_1.text)
        draft_explanation = self._extract_explanation(result_1.text)
        confidence = self._extract_confidence(result_1.text)

        # If critique disabled or confidence is high, return early
        if not enable_critique or confidence >= 95:
            return MultiTurnResult(
                final_sql=draft_sql,
                explanation=draft_explanation,
                confidence=confidence / 100,
                turns=turns,
                total_tokens=total_tokens,
                total_time_ms=int((time.time() - start_time) * 1000),
                refinements_made=[]
            )

        # Turn 2: Self-critique
        critique_prompt = f"""Review the SQL query you just generated for potential issues:

```sql
{draft_sql}
```

Check for:
1. **Correctness**: Does it answer the question accurately?
2. **Completeness**: Are all required filters, joins, and aggregations included?
3. **Table references**: Are ALL table names fully qualified with backticks (`project.dataset.table`)? Bare table names like `dim_customers` will fail in BigQuery.
4. **Performance**: Are there any performance concerns (missing partition filters, expensive operations)?
5. **Edge cases**: What happens with NULL values or empty results?

List any issues found, or say "No issues found" if the query is correct.
"""

        turns.append(ChatMessage(role=GeminiRole.USER, content=critique_prompt))
        result_2 = await self.generate(self._build_chat_prompt(turns))
        turns.append(ChatMessage(role=GeminiRole.MODEL, content=result_2.text, tokens=result_2.output_tokens))
        total_tokens += result_2.total_tokens

        # Check if issues were found
        critique = result_2.text.lower()
        has_issues = "no issues found" not in critique and any(
            word in critique for word in ["issue", "problem", "missing", "should", "incorrect", "wrong", "add", "change"]
        )

        if not has_issues:
            return MultiTurnResult(
                final_sql=draft_sql,
                explanation=draft_explanation,
                confidence=confidence / 100,
                turns=turns,
                total_tokens=total_tokens,
                total_time_ms=int((time.time() - start_time) * 1000),
                refinements_made=["Self-critique found no issues"]
            )

        # Turn 3: Refinement
        refine_prompt = f"""Based on the issues you identified, generate an improved SQL query.

Apply the necessary fixes and improvements. Ensure all table names are fully qualified with backticks (`project.dataset.table`).
Provide the corrected query in the same format:

```sql
<improved SQL here>
```

**Explanation:** <what was fixed and how the query works>

**Confidence:** <percentage>%
"""

        turns.append(ChatMessage(role=GeminiRole.USER, content=refine_prompt))
        result_3 = await self.generate(self._build_chat_prompt(turns))
        turns.append(ChatMessage(role=GeminiRole.MODEL, content=result_3.text, tokens=result_3.output_tokens))
        total_tokens += result_3.total_tokens

        final_sql = self._extract_sql(result_3.text)
        final_explanation = self._extract_explanation(result_3.text)
        final_confidence = self._extract_confidence(result_3.text)

        refinements.append("Applied fixes from self-critique")

        return MultiTurnResult(
            final_sql=final_sql if final_sql else draft_sql,
            explanation=final_explanation if final_explanation else draft_explanation,
            confidence=final_confidence / 100 if final_confidence else confidence / 100,
            turns=turns,
            total_tokens=total_tokens,
            total_time_ms=int((time.time() - start_time) * 1000),
            refinements_made=refinements
        )

    def _build_system_prompt(self, context_package: Dict[str, Any]) -> str:
        """Build system prompt with context.

        If the context_package contains a 'prompt_context' key (from the
        Graph API context service), use it directly — it already contains
        schema graph triples, pruned columns, metrics, and join paths.
        Otherwise fall back to building from structured data.
        """
        # Use Graph API prompt_context if available
        prompt_context = context_package.get("prompt_context")
        if prompt_context:
            return f"# SQL Generation Context\n\n{prompt_context}"

        schema = context_package.get("schema", {})
        semantic = context_package.get("semantic", {})
        temporal = context_package.get("temporal", {})
        samples = context_package.get("samples", {})

        prompt_parts = ["# SQL Generation Context\n"]

        # Schema section
        if schema:
            prompt_parts.append("## Available Tables\n")
            for table in schema.get("tables", []):
                name = table.get("full_name") or table.get("name", "unknown")
                desc = table.get("description", "")
                prompt_parts.append(f"### `{name}`")
                if desc:
                    prompt_parts.append(f"{desc}\n")

                columns = table.get("columns", [])
                if columns:
                    prompt_parts.append("| Column | Type | Description |")
                    prompt_parts.append("|--------|------|-------------|")
                    for col in columns:
                        col_name = col.get("name", "")
                        col_type = col.get("type", "")
                        col_desc = col.get("description", "")
                        prompt_parts.append(f"| {col_name} | {col_type} | {col_desc} |")
                    prompt_parts.append("")

            # Relationships
            rels = schema.get("relationships", [])
            if rels:
                prompt_parts.append("## Table Relationships\n")
                for rel in rels:
                    from_col = rel.get("from", "")
                    to_col = rel.get("to", "")
                    prompt_parts.append(f"- `{from_col}` → `{to_col}`")
                prompt_parts.append("")

        # Semantic section
        if semantic:
            metrics = semantic.get("metrics", [])
            if metrics:
                prompt_parts.append("## Metrics\n")
                for m in metrics:
                    prompt_parts.append(f"- **{m.get('name')}**: `{m.get('expression')}` - {m.get('description', '')}")
                prompt_parts.append("")

            terms = semantic.get("business_terms", [])
            if terms:
                prompt_parts.append("## Business Terms\n")
                for t in terms:
                    synonyms = ", ".join(t.get("synonyms", []))
                    prompt_parts.append(f"- **{t.get('term')}**: {t.get('definition', '')} (synonyms: {synonyms})")
                prompt_parts.append("")

        # Temporal section
        if temporal:
            prompt_parts.append("## Date Context\n")
            prompt_parts.append(f"- Current date: {temporal.get('current_date', 'unknown')}")
            if temporal.get("current_quarter"):
                prompt_parts.append(f"- Current quarter: {temporal.get('current_quarter')}")
                prompt_parts.append(f"- Quarter range: {temporal.get('quarter_start')} to {temporal.get('quarter_end')}")
            prompt_parts.append("")

        # Examples
        examples = samples.get("queries", [])
        if examples:
            prompt_parts.append("## Example Queries\n")
            for ex in examples[:3]:  # Limit to 3 examples
                prompt_parts.append(f"**Q:** {ex.get('question')}")
                prompt_parts.append(f"```sql\n{ex.get('sql')}\n```\n")

        return "\n".join(prompt_parts)

    def _build_chat_prompt(self, turns: List[ChatMessage]) -> str:
        """Build a prompt from chat history for single-shot generation."""
        parts = []
        for turn in turns:
            role = "User" if turn.role == GeminiRole.USER else "Assistant"
            parts.append(f"**{role}:**\n{turn.content}\n")
        return "\n".join(parts)

    def _extract_sql(self, text: str) -> str:
        """Extract SQL from response text."""
        import re

        # Look for SQL in code blocks
        sql_match = re.search(r'```sql\s*(.*?)\s*```', text, re.DOTALL | re.IGNORECASE)
        if sql_match:
            return sql_match.group(1).strip()

        # Look for any code block
        code_match = re.search(r'```\s*(.*?)\s*```', text, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()

        # Look for SELECT statement
        select_match = re.search(r'(SELECT\s+.*?)(?=\n\n|\*\*|$)', text, re.DOTALL | re.IGNORECASE)
        if select_match:
            return select_match.group(1).strip()

        return ""

    def _extract_explanation(self, text: str) -> str:
        """Extract explanation from response text."""
        import re

        # Look for Explanation section
        expl_match = re.search(r'\*\*Explanation:\*\*\s*(.*?)(?=\*\*|```|$)', text, re.DOTALL | re.IGNORECASE)
        if expl_match:
            return expl_match.group(1).strip()

        return ""

    def _extract_confidence(self, text: str) -> float:
        """Extract confidence percentage from response text."""
        import re

        # Look for Confidence section
        conf_match = re.search(r'\*\*Confidence:\*\*\s*(\d+)', text, re.IGNORECASE)
        if conf_match:
            return float(conf_match.group(1))

        # Look for percentage anywhere
        pct_match = re.search(r'(\d+)%', text)
        if pct_match:
            return float(pct_match.group(1))

        return 75.0  # Default confidence

    def _mock_generation(self, prompt: str) -> GenerationResult:
        """Generate mock response when Gemini is not available."""
        mock_sql = """-- Mock SQL (Gemini not available)
SELECT
    customer_name,
    SUM(revenue) as total_revenue
FROM project.analytics.fct_orders fo
JOIN project.analytics.dim_customers dc
    ON fo.customer_id = dc.customer_id
GROUP BY 1
ORDER BY 2 DESC
LIMIT 10"""

        mock_response = f"""```sql
{mock_sql}
```

**Explanation:** This is a mock response. Gemini is not initialized. Error: {self._initialization_error or 'Unknown'}

**Confidence:** 50%
"""

        return GenerationResult(
            text=mock_response,
            input_tokens=len(prompt.split()) * 2,
            output_tokens=len(mock_response.split()) * 2,
            total_tokens=len(prompt.split()) * 2 + len(mock_response.split()) * 2,
            time_ms=10,
            finish_reason="MOCK"
        )


# Singleton instance
_gemini_client: Optional[GeminiClient] = None


def get_gemini_client() -> GeminiClient:
    """Get or create Gemini client singleton."""
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = GeminiClient()
    return _gemini_client


async def initialize_gemini() -> bool:
    """Initialize the Gemini client."""
    client = get_gemini_client()
    return await client.initialize()
