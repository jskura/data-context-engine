# LLM Integration for NL2SQL - Technical Design Document

**Status**: Ready for Implementation
**Created**: 2026-01-11
**Phase**: 2.2
**Estimated Effort**: 25-30 hours
**Dependencies**: Existing Context Generator (completed), LLM API keys
**Critical Analysis**: See `PHASE_2_REAL_DATA_CRITICAL_ANALYSIS.md`

---

## 1. Overview

### 1.1 Purpose
Integrate actual LLM (Large Language Model) calls into the NL2SQL pipeline to generate real SQL queries from natural language questions, using our existing context packaging system.

### 1.2 Current State
- Context Generator packages rich context for LLM consumption
- Formatters exist for Google CA, OpenAI, and Anthropic formats
- Demo mode uses hardcoded SQL based on keyword matching
- **No actual LLM calls are made**

### 1.3 Target State
- NL2SQL endpoint can call real LLMs (OpenAI, Anthropic, Google)
- Generated SQL is validated and executable
- Cost controls and rate limiting are enforced
- Graceful fallback to demo mode when needed

### 1.4 Objectives
1. Implement multi-provider LLM client abstraction
2. Add SQL generation prompts optimized per provider
3. Implement SQL validation layer
4. Add cost tracking and rate limiting
5. Enable streaming responses for better UX
6. Maintain demo mode for offline/cost-free scenarios

---

## 2. Requirements

### 2.1 Functional Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| FR1 | Support OpenAI (GPT-4, GPT-3.5-turbo) | P1 |
| FR2 | Support Anthropic (Claude 3.5 Sonnet, Claude 3 Haiku) | P1 |
| FR3 | Support Google (Gemini Pro) | P2 |
| FR4 | Validate generated SQL before returning | P1 |
| FR5 | Track token usage and cost per request | P1 |
| FR6 | Rate limit by session/user | P1 |
| FR7 | Stream SQL generation for UX | P2 |
| FR8 | Cache identical queries | P1 |
| FR9 | Fallback to demo mode on API failure | P1 |
| FR10 | Log all generations for analysis | P1 |

### 2.2 Non-Functional Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| NFR1 | LLM response time | < 5 seconds (P95) |
| NFR2 | Total request time (incl context) | < 8 seconds (P95) |
| NFR3 | SQL validation accuracy | > 95% |
| NFR4 | Monthly cost cap | Configurable (default $100) |
| NFR5 | Cache hit rate | > 30% |
| NFR6 | Uptime (considering API deps) | 99% |

### 2.3 Constraints
- Must use existing context generation pipeline
- Cannot store API keys in code (environment variables)
- Must support offline/demo mode
- SQL must be BigQuery-compatible

---

## 3. Architecture

### 3.1 Component Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│                         API Layer                                 │
│  POST /api/v1/context/generate?with_sql=true                     │
└────────────────────────────┬─────────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                     Context Generator                             │
│  (existing - packages context for LLM)                           │
└────────────────────────────┬─────────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                     LLM Orchestrator (NEW)                        │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────┐           │
│  │ RateLimiter │  │ Cost Tracker │  │ Query Cache   │           │
│  └─────────────┘  └──────────────┘  └───────────────┘           │
└────────────────────────────┬─────────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                     LLM Client Factory (NEW)                      │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────┐           │
│  │ OpenAI      │  │ Anthropic    │  │ Google Gemini │           │
│  │ Client      │  │ Client       │  │ Client        │           │
│  └─────────────┘  └──────────────┘  └───────────────┘           │
└────────────────────────────┬─────────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                     SQL Validator (NEW)                           │
│  - Syntax validation (sqlglot)                                   │
│  - Table/column existence check                                  │
│  - SQL injection detection                                       │
└──────────────────────────────────────────────────────────────────┘
```

### 3.2 Component Descriptions

#### 3.2.1 LLM Orchestrator
Coordinates the LLM generation process:
- Checks rate limits before calling LLM
- Queries cache for duplicate questions
- Tracks cost after successful generation
- Handles provider fallback on errors

#### 3.2.2 LLM Client Factory
Abstract factory for creating LLM clients:
- Configures provider-specific settings
- Manages API key injection
- Handles streaming vs non-streaming modes

#### 3.2.3 SQL Validator
Post-processes and validates generated SQL:
- Parses SQL to verify syntax
- Checks referenced tables/columns exist in graph
- Detects and rejects potentially dangerous SQL

---

## 4. Detailed Design

### 4.1 Data Models

```python
# knowledge_extraction/llm/models.py

from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

class LLMProvider(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    DEMO = "demo"  # Fallback mode

class LLMModel(str, Enum):
    # OpenAI
    GPT4 = "gpt-4"
    GPT4_TURBO = "gpt-4-turbo"
    GPT35_TURBO = "gpt-3.5-turbo"
    # Anthropic
    CLAUDE_35_SONNET = "claude-3-5-sonnet-20241022"
    CLAUDE_3_HAIKU = "claude-3-haiku-20240307"
    # Google
    GEMINI_PRO = "gemini-pro"
    GEMINI_FLASH = "gemini-flash"
    # Demo
    DEMO_MODE = "demo"

class SQLGenerationRequest(BaseModel):
    """Request to generate SQL from natural language."""
    question: str
    context_package: Dict[str, Any]  # From context generator
    provider: LLMProvider = LLMProvider.ANTHROPIC
    model: Optional[LLMModel] = None  # Auto-select if None
    max_tokens: int = 2000
    temperature: float = 0.1
    validate_sql: bool = True
    stream: bool = False
    session_id: Optional[str] = None  # For rate limiting

class SQLGenerationResponse(BaseModel):
    """Response containing generated SQL."""
    sql: str
    provider: LLMProvider
    model: LLMModel
    confidence: float = Field(ge=0, le=1)
    explanation: str
    tokens_used: int
    estimated_cost_usd: float
    latency_ms: int
    cached: bool = False
    validation_result: Optional["SQLValidationResult"] = None

class SQLValidationResult(BaseModel):
    """Result of SQL validation."""
    is_valid: bool
    syntax_ok: bool
    tables_exist: bool
    columns_exist: bool
    is_safe: bool  # No SQL injection
    warnings: List[str] = []
    errors: List[str] = []

class CostRecord(BaseModel):
    """Record of LLM cost for tracking."""
    timestamp: datetime
    provider: LLMProvider
    model: LLMModel
    input_tokens: int
    output_tokens: int
    cost_usd: float
    session_id: Optional[str] = None
    question_hash: str  # For deduplication

class RateLimitStatus(BaseModel):
    """Current rate limit status."""
    requests_remaining: int
    tokens_remaining: int
    reset_time: datetime
    budget_remaining_usd: float
```

### 4.2 LLM Client Interface

```python
# knowledge_extraction/llm/client.py

from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional
from .models import (
    SQLGenerationRequest, SQLGenerationResponse,
    LLMProvider, LLMModel
)

class BaseLLMClient(ABC):
    """Abstract base class for LLM clients."""

    provider: LLMProvider

    @abstractmethod
    async def generate_sql(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate SQL from the request."""
        pass

    @abstractmethod
    async def generate_sql_stream(
        self,
        request: SQLGenerationRequest
    ) -> AsyncIterator[str]:
        """Generate SQL with streaming response."""
        pass

    @abstractmethod
    def get_cost_per_token(self, model: LLMModel) -> tuple[float, float]:
        """Return (input_cost, output_cost) per 1K tokens."""
        pass

    @abstractmethod
    def get_default_model(self) -> LLMModel:
        """Return the default model for this provider."""
        pass


class LLMClientFactory:
    """Factory for creating LLM clients."""

    _clients: dict[LLMProvider, type[BaseLLMClient]] = {}

    @classmethod
    def register(cls, provider: LLMProvider):
        """Decorator to register a client class."""
        def wrapper(client_class: type[BaseLLMClient]):
            cls._clients[provider] = client_class
            return client_class
        return wrapper

    @classmethod
    def create(cls, provider: LLMProvider) -> BaseLLMClient:
        """Create a client for the given provider."""
        if provider == LLMProvider.DEMO:
            return DemoLLMClient()

        if provider not in cls._clients:
            raise ValueError(f"Unknown provider: {provider}")

        return cls._clients[provider]()
```

### 4.3 Provider Implementations

```python
# knowledge_extraction/llm/providers/anthropic.py

import os
from anthropic import AsyncAnthropic
from ..client import BaseLLMClient, LLMClientFactory
from ..models import (
    SQLGenerationRequest, SQLGenerationResponse,
    LLMProvider, LLMModel
)
from ..prompts import SQL_GENERATION_PROMPT

@LLMClientFactory.register(LLMProvider.ANTHROPIC)
class AnthropicClient(BaseLLMClient):
    """Anthropic Claude client for SQL generation."""

    provider = LLMProvider.ANTHROPIC

    # Cost per 1K tokens (as of 2026-01)
    COSTS = {
        LLMModel.CLAUDE_35_SONNET: (0.003, 0.015),
        LLMModel.CLAUDE_3_HAIKU: (0.00025, 0.00125),
    }

    def __init__(self):
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY not set")
        self.client = AsyncAnthropic(api_key=api_key)

    async def generate_sql(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        import time
        start = time.perf_counter()

        model = request.model or self.get_default_model()

        # Build the prompt
        prompt = SQL_GENERATION_PROMPT.format(
            question=request.question,
            context=self._format_context(request.context_package),
            dialect="BigQuery"
        )

        response = await self.client.messages.create(
            model=model.value,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        latency_ms = int((time.perf_counter() - start) * 1000)

        # Parse the response
        sql, explanation, confidence = self._parse_response(
            response.content[0].text
        )

        # Calculate cost
        input_cost, output_cost = self.get_cost_per_token(model)
        cost = (
            response.usage.input_tokens * input_cost / 1000 +
            response.usage.output_tokens * output_cost / 1000
        )

        return SQLGenerationResponse(
            sql=sql,
            provider=self.provider,
            model=model,
            confidence=confidence,
            explanation=explanation,
            tokens_used=response.usage.input_tokens + response.usage.output_tokens,
            estimated_cost_usd=cost,
            latency_ms=latency_ms
        )

    async def generate_sql_stream(
        self,
        request: SQLGenerationRequest
    ) -> AsyncIterator[str]:
        model = request.model or self.get_default_model()

        prompt = SQL_GENERATION_PROMPT.format(
            question=request.question,
            context=self._format_context(request.context_package),
            dialect="BigQuery"
        )

        async with self.client.messages.stream(
            model=model.value,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            messages=[{"role": "user", "content": prompt}]
        ) as stream:
            async for text in stream.text_stream:
                yield text

    def get_cost_per_token(self, model: LLMModel) -> tuple[float, float]:
        return self.COSTS.get(model, (0.003, 0.015))

    def get_default_model(self) -> LLMModel:
        return LLMModel.CLAUDE_35_SONNET

    def _format_context(self, context: dict) -> str:
        """Format context package for the prompt."""
        lines = []

        # Tables
        if "recommended_tables" in context:
            lines.append("## Available Tables")
            for table in context["recommended_tables"][:10]:
                lines.append(f"- {table['name']}: {table.get('description', '')}")
                if "columns" in table:
                    for col in table["columns"][:20]:
                        lines.append(f"  - {col['name']}: {col['data_type']}")

        # Join paths
        if "join_paths" in context:
            lines.append("\n## Join Paths")
            for path in context["join_paths"][:5]:
                lines.append(f"- {' -> '.join(path['tables'])}")
                if "condition" in path:
                    lines.append(f"  ON: {path['condition']}")

        # Business terms
        if "semantic_mappings" in context:
            lines.append("\n## Business Term Definitions")
            for mapping in context["semantic_mappings"][:10]:
                lines.append(f"- {mapping['term']}: {mapping.get('sql_expression', '')}")

        return "\n".join(lines)

    def _parse_response(self, text: str) -> tuple[str, str, float]:
        """Parse SQL, explanation, and confidence from response."""
        import re

        # Extract SQL from code block
        sql_match = re.search(r"```sql\n(.*?)\n```", text, re.DOTALL)
        sql = sql_match.group(1).strip() if sql_match else text.strip()

        # Extract explanation
        explanation = text.replace(f"```sql\n{sql}\n```", "").strip()

        # Extract confidence if present
        confidence_match = re.search(r"confidence[:\s]*(\d+(?:\.\d+)?)", text.lower())
        confidence = float(confidence_match.group(1)) if confidence_match else 0.8
        if confidence > 1:
            confidence = confidence / 100  # Convert percentage

        return sql, explanation, confidence
```

### 4.4 SQL Prompts

```python
# knowledge_extraction/llm/prompts.py

SQL_GENERATION_PROMPT = """You are an expert SQL analyst. Generate a {dialect} SQL query to answer the user's question.

## User Question
{question}

## Available Context
{context}

## Instructions
1. Use ONLY the tables and columns provided in the context
2. Follow {dialect} syntax exactly
3. Include appropriate JOINs based on the join paths provided
4. Use business term definitions for calculated fields
5. Add comments explaining complex logic
6. Return results that directly answer the question

## Response Format
Provide your response in this exact format:

```sql
-- Your SQL query here
SELECT ...
```

**Explanation:** [Brief explanation of your approach]

**Confidence:** [0.0-1.0 based on how well the context matches the question]

**Caveats:** [Any assumptions or limitations]
"""

SQL_VALIDATION_PROMPT = """Analyze this SQL query for potential issues:

```sql
{sql}
```

Available tables: {tables}

Check for:
1. Syntax errors
2. References to non-existent tables/columns
3. SQL injection patterns
4. Performance issues (missing WHERE, CROSS JOIN, etc.)

Respond with JSON:
{{
  "is_valid": true/false,
  "issues": ["issue1", "issue2"],
  "suggestions": ["suggestion1"]
}}
"""
```

### 4.5 SQL Validator

```python
# knowledge_extraction/llm/validator.py

import sqlglot
from sqlglot import exp
from typing import Set
from .models import SQLValidationResult

class SQLValidator:
    """Validates generated SQL queries."""

    # Dangerous patterns
    DANGEROUS_PATTERNS = [
        r";\s*DROP\s+",
        r";\s*DELETE\s+",
        r";\s*TRUNCATE\s+",
        r";\s*UPDATE\s+",
        r";\s*INSERT\s+",
        r"INFORMATION_SCHEMA",
        r"sys\.",
        r"--",  # SQL comments that could hide malicious code
    ]

    def __init__(self, known_tables: Set[str], known_columns: dict[str, Set[str]]):
        self.known_tables = {t.lower() for t in known_tables}
        self.known_columns = {
            t.lower(): {c.lower() for c in cols}
            for t, cols in known_columns.items()
        }

    def validate(self, sql: str, dialect: str = "bigquery") -> SQLValidationResult:
        """Validate SQL query."""
        warnings = []
        errors = []

        # Check for dangerous patterns
        import re
        is_safe = True
        for pattern in self.DANGEROUS_PATTERNS:
            if re.search(pattern, sql, re.IGNORECASE):
                is_safe = False
                errors.append(f"Potentially dangerous pattern detected: {pattern}")

        # Parse SQL
        try:
            parsed = sqlglot.parse_one(sql, dialect=dialect)
            syntax_ok = True
        except Exception as e:
            syntax_ok = False
            errors.append(f"Syntax error: {str(e)}")
            return SQLValidationResult(
                is_valid=False,
                syntax_ok=False,
                tables_exist=False,
                columns_exist=False,
                is_safe=is_safe,
                warnings=warnings,
                errors=errors
            )

        # Extract referenced tables
        tables_in_query = set()
        for table in parsed.find_all(exp.Table):
            tables_in_query.add(table.name.lower())

        # Check tables exist
        unknown_tables = tables_in_query - self.known_tables
        tables_exist = len(unknown_tables) == 0
        if unknown_tables:
            errors.append(f"Unknown tables: {', '.join(unknown_tables)}")

        # Extract referenced columns (simplified)
        columns_in_query = set()
        for column in parsed.find_all(exp.Column):
            if column.table:
                columns_in_query.add((column.table.lower(), column.name.lower()))

        # Check columns exist
        columns_exist = True
        for table, column in columns_in_query:
            if table in self.known_columns:
                if column not in self.known_columns[table]:
                    columns_exist = False
                    errors.append(f"Unknown column: {table}.{column}")

        # Performance warnings
        has_where = parsed.find(exp.Where) is not None
        if not has_where:
            warnings.append("Query has no WHERE clause - may scan entire table")

        has_limit = parsed.find(exp.Limit) is not None
        if not has_limit:
            warnings.append("Query has no LIMIT - may return many rows")

        return SQLValidationResult(
            is_valid=syntax_ok and tables_exist and is_safe,
            syntax_ok=syntax_ok,
            tables_exist=tables_exist,
            columns_exist=columns_exist,
            is_safe=is_safe,
            warnings=warnings,
            errors=errors
        )
```

### 4.6 Rate Limiter & Cost Tracker

```python
# knowledge_extraction/llm/rate_limiter.py

import asyncio
from datetime import datetime, timedelta
from typing import Optional
from collections import defaultdict
from .models import RateLimitStatus, CostRecord

class RateLimiter:
    """Rate limiter with token and cost budgets."""

    def __init__(
        self,
        requests_per_hour: int = 60,
        tokens_per_hour: int = 100000,
        daily_budget_usd: float = 10.0,
        monthly_budget_usd: float = 100.0
    ):
        self.requests_per_hour = requests_per_hour
        self.tokens_per_hour = tokens_per_hour
        self.daily_budget_usd = daily_budget_usd
        self.monthly_budget_usd = monthly_budget_usd

        # Per-session tracking
        self._session_requests: dict[str, list[datetime]] = defaultdict(list)
        self._session_tokens: dict[str, int] = defaultdict(int)

        # Global cost tracking
        self._cost_records: list[CostRecord] = []
        self._lock = asyncio.Lock()

    async def check_limit(self, session_id: str) -> RateLimitStatus:
        """Check if request is allowed within limits."""
        async with self._lock:
            now = datetime.utcnow()
            hour_ago = now - timedelta(hours=1)

            # Clean old requests
            self._session_requests[session_id] = [
                t for t in self._session_requests[session_id]
                if t > hour_ago
            ]

            requests_remaining = self.requests_per_hour - len(
                self._session_requests[session_id]
            )

            # Check daily/monthly budgets
            day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

            daily_cost = sum(
                r.cost_usd for r in self._cost_records
                if r.timestamp >= day_start
            )
            monthly_cost = sum(
                r.cost_usd for r in self._cost_records
                if r.timestamp >= month_start
            )

            budget_remaining = min(
                self.daily_budget_usd - daily_cost,
                self.monthly_budget_usd - monthly_cost
            )

            return RateLimitStatus(
                requests_remaining=max(0, requests_remaining),
                tokens_remaining=max(0, self.tokens_per_hour - self._session_tokens.get(session_id, 0)),
                reset_time=hour_ago + timedelta(hours=1),
                budget_remaining_usd=max(0, budget_remaining)
            )

    async def record_usage(
        self,
        session_id: str,
        cost_record: CostRecord
    ):
        """Record token and cost usage."""
        async with self._lock:
            self._session_requests[session_id].append(datetime.utcnow())
            self._session_tokens[session_id] += cost_record.input_tokens + cost_record.output_tokens
            self._cost_records.append(cost_record)

    def is_allowed(self, status: RateLimitStatus) -> bool:
        """Check if request should be allowed."""
        return (
            status.requests_remaining > 0 and
            status.tokens_remaining > 0 and
            status.budget_remaining_usd > 0
        )
```

### 4.7 Query Cache

```python
# knowledge_extraction/llm/cache.py

import hashlib
import json
from datetime import datetime, timedelta
from typing import Optional
from .models import SQLGenerationResponse

class QueryCache:
    """Cache for SQL generation results."""

    def __init__(self, ttl_hours: int = 24, max_entries: int = 1000):
        self.ttl = timedelta(hours=ttl_hours)
        self.max_entries = max_entries
        self._cache: dict[str, tuple[SQLGenerationResponse, datetime]] = {}

    def _make_key(self, question: str, context_hash: str) -> str:
        """Create cache key from question and context."""
        key_data = f"{question.lower().strip()}:{context_hash}"
        return hashlib.sha256(key_data.encode()).hexdigest()[:32]

    def get(
        self,
        question: str,
        context_package: dict
    ) -> Optional[SQLGenerationResponse]:
        """Get cached response if available."""
        context_hash = hashlib.sha256(
            json.dumps(context_package, sort_keys=True).encode()
        ).hexdigest()[:16]

        key = self._make_key(question, context_hash)

        if key in self._cache:
            response, timestamp = self._cache[key]
            if datetime.utcnow() - timestamp < self.ttl:
                # Mark as cached
                response.cached = True
                return response
            else:
                # Expired
                del self._cache[key]

        return None

    def set(
        self,
        question: str,
        context_package: dict,
        response: SQLGenerationResponse
    ):
        """Cache a response."""
        context_hash = hashlib.sha256(
            json.dumps(context_package, sort_keys=True).encode()
        ).hexdigest()[:16]

        key = self._make_key(question, context_hash)

        # Evict if at capacity
        if len(self._cache) >= self.max_entries:
            oldest_key = min(
                self._cache.keys(),
                key=lambda k: self._cache[k][1]
            )
            del self._cache[oldest_key]

        self._cache[key] = (response, datetime.utcnow())
```

### 4.8 LLM Orchestrator

```python
# knowledge_extraction/llm/orchestrator.py

import logging
from typing import Optional, AsyncIterator
from .client import LLMClientFactory, BaseLLMClient
from .cache import QueryCache
from .rate_limiter import RateLimiter
from .validator import SQLValidator
from .models import (
    SQLGenerationRequest, SQLGenerationResponse,
    LLMProvider, CostRecord, RateLimitStatus
)
from datetime import datetime
import hashlib

logger = logging.getLogger(__name__)

class LLMOrchestrator:
    """Orchestrates LLM SQL generation with caching, rate limiting, and validation."""

    def __init__(
        self,
        rate_limiter: Optional[RateLimiter] = None,
        cache: Optional[QueryCache] = None,
        fallback_provider: LLMProvider = LLMProvider.DEMO
    ):
        self.rate_limiter = rate_limiter or RateLimiter()
        self.cache = cache or QueryCache()
        self.fallback_provider = fallback_provider
        self._clients: dict[LLMProvider, BaseLLMClient] = {}

    def _get_client(self, provider: LLMProvider) -> BaseLLMClient:
        """Get or create client for provider."""
        if provider not in self._clients:
            try:
                self._clients[provider] = LLMClientFactory.create(provider)
            except Exception as e:
                logger.warning(f"Failed to create {provider} client: {e}")
                if provider != self.fallback_provider:
                    return self._get_client(self.fallback_provider)
                raise
        return self._clients[provider]

    async def generate_sql(
        self,
        request: SQLGenerationRequest,
        known_tables: set[str],
        known_columns: dict[str, set[str]]
    ) -> SQLGenerationResponse:
        """Generate SQL with all safeguards."""
        session_id = request.session_id or "anonymous"

        # Check rate limits
        status = await self.rate_limiter.check_limit(session_id)
        if not self.rate_limiter.is_allowed(status):
            logger.warning(f"Rate limit exceeded for session {session_id}")
            # Fall back to demo mode
            return await self._generate_demo(request)

        # Check cache
        cached = self.cache.get(request.question, request.context_package)
        if cached:
            logger.info(f"Cache hit for question: {request.question[:50]}...")
            return cached

        # Generate SQL
        try:
            client = self._get_client(request.provider)
            response = await client.generate_sql(request)
        except Exception as e:
            logger.error(f"LLM generation failed: {e}")
            if request.provider != self.fallback_provider:
                # Try fallback
                request.provider = self.fallback_provider
                return await self.generate_sql(request, known_tables, known_columns)
            raise

        # Validate SQL
        if request.validate_sql:
            validator = SQLValidator(known_tables, known_columns)
            response.validation_result = validator.validate(response.sql)

            if not response.validation_result.is_valid:
                logger.warning(
                    f"Generated SQL validation failed: {response.validation_result.errors}"
                )

        # Record usage
        cost_record = CostRecord(
            timestamp=datetime.utcnow(),
            provider=response.provider,
            model=response.model,
            input_tokens=response.tokens_used // 2,  # Approximate split
            output_tokens=response.tokens_used // 2,
            cost_usd=response.estimated_cost_usd,
            session_id=session_id,
            question_hash=hashlib.sha256(request.question.encode()).hexdigest()[:16]
        )
        await self.rate_limiter.record_usage(session_id, cost_record)

        # Cache result
        self.cache.set(request.question, request.context_package, response)

        return response

    async def generate_sql_stream(
        self,
        request: SQLGenerationRequest
    ) -> AsyncIterator[str]:
        """Generate SQL with streaming response."""
        session_id = request.session_id or "anonymous"

        # Check rate limits
        status = await self.rate_limiter.check_limit(session_id)
        if not self.rate_limiter.is_allowed(status):
            yield "-- Rate limit exceeded, using demo mode\n"
            yield "SELECT * FROM demo_table LIMIT 10;"
            return

        client = self._get_client(request.provider)
        async for chunk in client.generate_sql_stream(request):
            yield chunk

    async def _generate_demo(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate demo SQL without LLM call."""
        from .providers.demo import DemoLLMClient
        client = DemoLLMClient()
        return await client.generate_sql(request)

    async def get_rate_limit_status(
        self,
        session_id: str
    ) -> RateLimitStatus:
        """Get current rate limit status."""
        return await self.rate_limiter.check_limit(session_id)
```

### 4.9 API Router Updates

```python
# knowledge_extraction/api/routers/context.py (updates)

from fastapi import APIRouter, Query, HTTPException
from typing import Optional
from ...llm.orchestrator import LLMOrchestrator
from ...llm.models import (
    SQLGenerationRequest, SQLGenerationResponse,
    LLMProvider, LLMModel
)

router = APIRouter(prefix="/context", tags=["context"])

# Initialize orchestrator (should be dependency-injected in production)
_orchestrator: Optional[LLMOrchestrator] = None

def get_orchestrator() -> LLMOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = LLMOrchestrator()
    return _orchestrator

@router.post("/generate")
async def generate_context(
    request: ContextRequest,
    with_sql: bool = Query(False, description="Also generate SQL using LLM"),
    provider: LLMProvider = Query(LLMProvider.DEMO, description="LLM provider"),
    model: Optional[str] = Query(None, description="Specific model to use"),
    session_id: Optional[str] = Query(None, description="Session ID for rate limiting")
) -> ContextResponse:
    """Generate context package, optionally with LLM-generated SQL."""

    # Existing context generation
    context_package = await context_generator.generate(request.question)

    # Optionally generate SQL
    generated_sql = None
    if with_sql and provider != LLMProvider.DEMO:
        orchestrator = get_orchestrator()

        sql_request = SQLGenerationRequest(
            question=request.question,
            context_package=context_package.model_dump(),
            provider=provider,
            model=LLMModel(model) if model else None,
            session_id=session_id
        )

        # Get known tables/columns from graph
        known_tables = await graph.get_all_table_names()
        known_columns = await graph.get_columns_by_table()

        sql_response = await orchestrator.generate_sql(
            sql_request, known_tables, known_columns
        )
        generated_sql = sql_response

    return ContextResponse(
        context=context_package,
        generated_sql=generated_sql
    )

@router.get("/rate-limit")
async def get_rate_limit(
    session_id: str = Query(..., description="Session ID to check")
) -> RateLimitStatus:
    """Get current rate limit status."""
    orchestrator = get_orchestrator()
    return await orchestrator.get_rate_limit_status(session_id)

@router.post("/sql/generate")
async def generate_sql_only(
    question: str,
    context_package: dict,
    provider: LLMProvider = LLMProvider.ANTHROPIC,
    model: Optional[str] = None,
    session_id: Optional[str] = None,
    validate: bool = True
) -> SQLGenerationResponse:
    """Generate SQL from an existing context package."""
    orchestrator = get_orchestrator()

    sql_request = SQLGenerationRequest(
        question=question,
        context_package=context_package,
        provider=provider,
        model=LLMModel(model) if model else None,
        validate_sql=validate,
        session_id=session_id
    )

    known_tables = await graph.get_all_table_names()
    known_columns = await graph.get_columns_by_table()

    return await orchestrator.generate_sql(sql_request, known_tables, known_columns)
```

---

## 5. Configuration

### 5.1 Environment Variables

```bash
# .env.example (additions)

# LLM Provider API Keys (at least one required for non-demo mode)
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
GOOGLE_API_KEY=...

# LLM Configuration
LLM_DEFAULT_PROVIDER=anthropic  # openai, anthropic, google, demo
LLM_DEFAULT_MODEL=claude-3-5-sonnet-20241022

# Rate Limiting
LLM_REQUESTS_PER_HOUR=60
LLM_TOKENS_PER_HOUR=100000
LLM_DAILY_BUDGET_USD=10.0
LLM_MONTHLY_BUDGET_USD=100.0

# Caching
LLM_CACHE_TTL_HOURS=24
LLM_CACHE_MAX_ENTRIES=1000

# Validation
LLM_VALIDATE_SQL=true
LLM_SQL_DIALECT=bigquery
```

### 5.2 Configuration Loading

```python
# knowledge_extraction/llm/config.py

from pydantic_settings import BaseSettings
from typing import Optional
from .models import LLMProvider, LLMModel

class LLMSettings(BaseSettings):
    """LLM configuration settings."""

    # API Keys
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    google_api_key: Optional[str] = None

    # Defaults
    default_provider: LLMProvider = LLMProvider.DEMO
    default_model: Optional[LLMModel] = None

    # Rate Limiting
    requests_per_hour: int = 60
    tokens_per_hour: int = 100000
    daily_budget_usd: float = 10.0
    monthly_budget_usd: float = 100.0

    # Caching
    cache_ttl_hours: int = 24
    cache_max_entries: int = 1000

    # Validation
    validate_sql: bool = True
    sql_dialect: str = "bigquery"

    class Config:
        env_prefix = "LLM_"
        case_sensitive = False

def get_settings() -> LLMSettings:
    return LLMSettings()
```

---

## 6. Testing Strategy

### 6.1 Unit Tests

```python
# tests/unit/test_llm_integration.py

import pytest
from unittest.mock import AsyncMock, patch
from knowledge_extraction.llm.orchestrator import LLMOrchestrator
from knowledge_extraction.llm.validator import SQLValidator
from knowledge_extraction.llm.cache import QueryCache
from knowledge_extraction.llm.models import (
    SQLGenerationRequest, SQLGenerationResponse,
    LLMProvider, LLMModel
)

class TestSQLValidator:
    """Tests for SQL validation."""

    def test_valid_sql(self):
        validator = SQLValidator(
            known_tables={"orders", "customers"},
            known_columns={
                "orders": {"id", "customer_id", "amount"},
                "customers": {"id", "name"}
            }
        )

        sql = """
        SELECT c.name, SUM(o.amount) as total
        FROM orders o
        JOIN customers c ON o.customer_id = c.id
        GROUP BY c.name
        """

        result = validator.validate(sql)
        assert result.syntax_ok
        assert result.tables_exist
        assert result.is_safe

    def test_unknown_table(self):
        validator = SQLValidator(
            known_tables={"orders"},
            known_columns={"orders": {"id"}}
        )

        sql = "SELECT * FROM unknown_table"
        result = validator.validate(sql)

        assert result.syntax_ok
        assert not result.tables_exist
        assert "unknown_table" in result.errors[0]

    def test_dangerous_sql(self):
        validator = SQLValidator(
            known_tables={"orders"},
            known_columns={"orders": {"id"}}
        )

        sql = "SELECT * FROM orders; DROP TABLE orders;"
        result = validator.validate(sql)

        assert not result.is_safe

class TestQueryCache:
    """Tests for query caching."""

    def test_cache_hit(self):
        cache = QueryCache()
        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.9,
            explanation="test",
            tokens_used=100,
            estimated_cost_usd=0.001,
            latency_ms=100
        )

        cache.set("test question", {"tables": ["t1"]}, response)

        cached = cache.get("test question", {"tables": ["t1"]})
        assert cached is not None
        assert cached.cached

    def test_cache_miss_different_context(self):
        cache = QueryCache()
        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.9,
            explanation="test",
            tokens_used=100,
            estimated_cost_usd=0.001,
            latency_ms=100
        )

        cache.set("test question", {"tables": ["t1"]}, response)

        cached = cache.get("test question", {"tables": ["t2"]})
        assert cached is None

class TestLLMOrchestrator:
    """Tests for LLM orchestrator."""

    @pytest.mark.asyncio
    async def test_rate_limit_enforcement(self):
        orchestrator = LLMOrchestrator()

        # Exhaust rate limit
        orchestrator.rate_limiter.requests_per_hour = 1

        request = SQLGenerationRequest(
            question="test",
            context_package={},
            provider=LLMProvider.DEMO,
            session_id="test-session"
        )

        # First request should work
        response1 = await orchestrator.generate_sql(
            request, set(), {}
        )
        assert response1.sql

        # Second should fall back to demo (rate limited)
        response2 = await orchestrator.generate_sql(
            request, set(), {}
        )
        # Still works via demo mode fallback
        assert response2.sql
```

### 6.2 Integration Tests

```python
# tests/integration/test_llm_api.py

import pytest
from httpx import AsyncClient
from knowledge_extraction.api.main import app

@pytest.mark.asyncio
class TestLLMAPI:
    """Integration tests for LLM API endpoints."""

    async def test_generate_context_with_demo_sql(self, client: AsyncClient):
        """Test context generation with demo SQL."""
        response = await client.post(
            "/api/v1/context/generate",
            params={"with_sql": True, "provider": "demo"},
            json={"question": "What are our top customers?"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "generated_sql" in data
        assert data["generated_sql"]["sql"]

    async def test_rate_limit_status(self, client: AsyncClient):
        """Test rate limit status endpoint."""
        response = await client.get(
            "/api/v1/context/rate-limit",
            params={"session_id": "test-session"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "requests_remaining" in data
        assert "budget_remaining_usd" in data
```

---

## 7. File Structure

```
knowledge_extraction/
├── llm/                          # NEW: LLM integration module
│   ├── __init__.py
│   ├── models.py                 # Pydantic models
│   ├── client.py                 # Base client and factory
│   ├── orchestrator.py           # Main orchestration logic
│   ├── validator.py              # SQL validation
│   ├── cache.py                  # Query caching
│   ├── rate_limiter.py           # Rate limiting and cost tracking
│   ├── config.py                 # Configuration
│   ├── prompts.py                # LLM prompts
│   └── providers/                # Provider implementations
│       ├── __init__.py
│       ├── openai.py
│       ├── anthropic.py
│       ├── google.py
│       └── demo.py               # Fallback demo mode
├── api/
│   └── routers/
│       └── context.py            # Updated with LLM endpoints
└── ...

tests/
├── unit/
│   └── test_llm_integration.py   # Unit tests
└── integration/
    └── test_llm_api.py           # API tests
```

---

## 8. Implementation Plan

### Phase 1: Core Infrastructure (10 hours)
- [ ] Create llm/ module structure
- [ ] Implement models.py with all Pydantic models
- [ ] Implement base client interface
- [ ] Implement rate limiter
- [ ] Implement query cache

### Phase 2: Provider Implementations (8 hours)
- [ ] Implement Anthropic client
- [ ] Implement OpenAI client
- [ ] Implement Google client
- [ ] Implement demo fallback client

### Phase 3: Orchestration & Validation (6 hours)
- [ ] Implement SQL validator
- [ ] Implement orchestrator
- [ ] Add provider fallback logic

### Phase 4: API Integration (4 hours)
- [ ] Update context router
- [ ] Add new endpoints
- [ ] Add streaming support

### Phase 5: Testing (4 hours)
- [ ] Unit tests
- [ ] Integration tests
- [ ] Manual testing with real APIs

---

## 9. Success Criteria

| Metric | Target |
|--------|--------|
| LLM response time | < 5s (P95) |
| SQL validation accuracy | > 95% |
| Cache hit rate | > 30% |
| Demo fallback works | 100% |
| Cost tracking accuracy | 100% |
| Unit test coverage | > 90% |

---

## 10. Risks & Mitigations

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| API key exposure | Low | High | Environment variables only |
| Cost overrun | Medium | Medium | Budget caps, alerts |
| Provider outage | Medium | Medium | Multi-provider fallback |
| SQL injection | Low | High | Strict validation |
| Rate limit UX | Medium | Low | Clear user feedback |

---

## 11. Dependencies

### Python Packages
```
anthropic>=0.18.0
openai>=1.12.0
google-generativeai>=0.4.0
sqlglot>=20.0.0
pydantic-settings>=2.0.0
```

### External Services
- Anthropic API (optional)
- OpenAI API (optional)
- Google AI API (optional)
- At least one LLM API key for non-demo mode

---

**Document Status**: Ready for Implementation
**Author**: Claude Code
**Created**: 2026-01-11
