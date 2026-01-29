# SQL Assistant API - Technical Design Document

**Component**: Real-Time SQL Assistant API
**Author**: Knowledge Extraction Team
**Date**: 2026-01-29
**Status**: Draft
**Version**: 1.1
**Phase**: 20 (SQL Assistant - Intelligence Layer)
**Dependencies**: Ontology Editor (Phase 21), NL2SQL Service (Phase 14+)

---

## Executive Summary

Build a **Real-Time SQL Assistant API** that powers interactive SQL editing experiences with intelligent suggestions, disambiguation, and warnings. This API bridges the gap between the demos' simulated capabilities and production-ready features.

**Problem Statement:**
The SQL Assistant demos (`demo-sql-assistant.html`) simulate sophisticated features entirely client-side with mock data:
- Table suggestions based on SQL context
- PII/security warnings for sensitive columns
- Performance warnings for expensive queries
- Role-aware business term disambiguation
- Intelligent join path discovery

These capabilities need dedicated API endpoints backed by the knowledge graph to function in production.

**Solution:**
A comprehensive API layer that provides real-time SQL analysis, context-aware suggestions, and intelligent warnings. The API integrates with the existing knowledge graph infrastructure and extends the NL2SQL service.

**Key Design Decisions:**
| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Deployment** | Extend NL2SQL service | SQL-focused, reuses session management, Gemini client |
| **Response Time** | 200-500ms | Standard REST acceptable, enables moderate processing |
| **Role Management** | Session/workspace-scoped | Set once per session, stateful but flexible |
| **Data Prerequisites** | Assume data exists | Extraction plugins populate metadata |
| **LLM Usage** | Hybrid (rules + LLM for disambiguation) | Fast defaults, intelligent when needed |

---

## Table of Contents

1. [Requirements](#1-requirements)
2. [Architecture](#2-architecture)
3. [API Specifications](#3-api-specifications)
4. [Data Models](#4-data-models)
5. [Service Layer Design](#5-service-layer-design)
6. [Graph Queries](#6-graph-queries)
7. [Testing Strategy](#7-testing-strategy)
8. [Success Criteria](#8-success-criteria)
9. [Implementation Plan](#9-implementation-plan)
10. [Assumptions](#10-assumptions)
11. [Decisions](#11-decisions)
12. [Appendices](#12-appendices)

---

## 1. Requirements

### 1.1 Functional Requirements

#### Gap 1: SQL Query Analysis API
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-1.1 | Parse SQL to extract referenced tables | P0 |
| FR-1.2 | Extract column references from SQL | P0 |
| FR-1.3 | Identify incomplete clauses (partial FROM, JOIN without ON) | P1 |
| FR-1.4 | Detect ambiguous business terms in SQL | P1 |
| FR-1.5 | Validate SQL syntax and report errors | P1 |
| FR-1.6 | Support cursor position for context-aware analysis | P2 |

#### Gap 2: Table Suggestion API
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-2.1 | Suggest tables based on partial SQL context | P0 |
| FR-2.2 | Provide confidence scores for each suggestion | P0 |
| FR-2.3 | Include reasons for each suggestion | P0 |
| FR-2.4 | Consider role-based preferences | P1 |
| FR-2.5 | Factor in query frequency from usage statistics | P1 |
| FR-2.6 | Boost tables already referenced in query | P1 |
| FR-2.7 | Return relevant columns for each suggested table | P2 |

#### Gap 3: Join Suggestion API
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-3.1 | Suggest join conditions between detected tables | P0 |
| FR-3.2 | Provide ready-to-insert SQL snippets | P0 |
| FR-3.3 | Indicate join source (foreign key, usage pattern, inferred) | P1 |
| FR-3.4 | Support SQL dialect-specific syntax | P2 |

#### Gap 4: PII/Security Warning API
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-4.1 | Detect PII columns in referenced tables | P0 |
| FR-4.2 | Classify sensitivity level (high/medium/low) | P1 |
| FR-4.3 | Provide remediation suggestions (e.g., HASH, mask) | P1 |
| FR-4.4 | Generate auto-fix SQL when possible | P2 |

#### Gap 5: Performance Warning API
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-5.1 | Warn about full table scans on large tables | P0 |
| FR-5.2 | Detect missing partition filters | P1 |
| FR-5.3 | Estimate query cost (bytes, approximate USD) | P1 |
| FR-5.4 | Suggest partition/cluster key usage | P2 |

#### Gap 6: Role-Aware Disambiguation API
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-6.1 | Return all interpretations for ambiguous terms | P0 |
| FR-6.2 | Indicate role-based default selection | P0 |
| FR-6.3 | Provide SQL expression for each interpretation | P0 |
| FR-6.4 | Include confidence scores | P1 |
| FR-6.5 | Support LLM-enhanced context-aware selection | P2 |

#### Gap 7: Unified SQL Assistant API
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-7.1 | Single endpoint combining all analysis capabilities | P0 |
| FR-7.2 | Configurable analysis components via `include` parameter | P0 |
| FR-7.3 | Response time < 500ms for typical queries | P0 |
| FR-7.4 | Support incremental analysis (only changed portions) | P2 |

### 1.2 Non-Functional Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| NFR-1 | Response time (P95) | < 500ms |
| NFR-2 | Response time (P99) | < 1000ms |
| NFR-3 | Availability | 99.5% |
| NFR-4 | Concurrent users | 100+ |
| NFR-5 | SQL dialects supported | BigQuery (primary), ANSI SQL |
| NFR-6 | Max SQL length | 100KB |
| NFR-7 | Cache TTL for static data | 5 minutes |

### 1.3 Constraints

| Constraint | Description |
|------------|-------------|
| C-1 | Must integrate with existing NL2SQL service architecture |
| C-2 | Must use existing session management infrastructure |
| C-3 | PII detection depends on column metadata being tagged in graph |
| C-4 | Performance warnings require table statistics in graph |
| C-5 | Role defaults require role-term mappings (stored in config or session) |
| C-6 | Must not duplicate existing `/paths/recommend` functionality |
| C-7 | Must integrate with Ontology Editor API for term lookups |
| C-8 | SQL expressions derived from DEFINES relationships + column metadata |

---

## 2. Architecture

### 2.1 System Context

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         SQL Assistant Clients                                │
│                                                                              │
│  ┌────────────────┐  ┌────────────────┐  ┌────────────────┐                 │
│  │  Web Demo      │  │  VS Code Ext   │  │  BigQuery UI   │                 │
│  │  (Browser)     │  │  (Future)      │  │  Plugin (Fut)  │                 │
│  └───────┬────────┘  └───────┬────────┘  └───────┬────────┘                 │
│          │                   │                   │                          │
└──────────┼───────────────────┼───────────────────┼──────────────────────────┘
           │                   │                   │
           ▼                   ▼                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      NL2SQL Service (port 8001)                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │                   SQL ASSISTANT API (NEW)                                ││
│  │  /api/v1/sql-assistant/*                                                 ││
│  │                                                                          ││
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐      ││
│  │  │ /analyze │ │/suggest/ │ │/suggest/ │ │ /analyze │ │ /analyze │      ││
│  │  │  (SQL)   │ │ tables   │ │  joins   │ │ security │ │  perf    │      ││
│  │  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘      ││
│  │       │            │            │            │            │             ││
│  │       ▼            ▼            ▼            ▼            ▼             ││
│  │  ┌──────────────────────────────────────────────────────────────────┐  ││
│  │  │                    SQL Assistant Service                          │  ││
│  │  │         (Orchestrates all analysis components)                    │  ││
│  │  └──────────────────────────────────────────────────────────────────┘  ││
│  │                                │                                        ││
│  └────────────────────────────────┼────────────────────────────────────────┘│
│                                   │                                         │
│  ┌─────────────┐  ┌──────────────┴──────────────┐  ┌─────────────────────┐ │
│  │   Session   │  │    Existing NL2SQL          │  │   Existing Clients  │ │
│  │   Manager   │  │    Infrastructure           │  │ (Gemini, BigQuery)  │ │
│  └─────────────┘  └─────────────────────────────┘  └─────────────────────┘ │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    Knowledge Graph API (port 8000)                           │
│                                                                              │
│  /api/v1/entities    /api/v1/glossary    /api/v1/paths    /api/v1/usage     │
│  /api/v1/search      /api/v1/lineage     /api/v1/layers   /api/v1/similarity│
│                                                                              │
│  /api/v1/ontology/*  ← Ontology Editor API (Phase 21)                        │
│    - GET /ontology/terms/{id}           - Term lookup with relationships     │
│    - GET /ontology/terms/{id}/synonyms  - Synonym relationships              │
│    - GET /ontology/glossaries/{id}/terms - Search/list terms                 │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
                                    ▼
                          ┌─────────────────┐
                          │     Neo4j       │
                          │ Knowledge Graph │
                          └─────────────────┘
```

### 2.2 Component Architecture

```
nl2sql_service/
├── api/
│   ├── routers/
│   │   ├── __init__.py          # Add sql_assistant router
│   │   ├── sql_assistant.py     # NEW: Unified endpoint router
│   │   ├── sql_analysis.py      # NEW: SQL parsing router
│   │   ├── table_suggest.py     # NEW: Table suggestions router
│   │   ├── join_suggest.py      # NEW: Join suggestions router
│   │   ├── security_analyze.py  # NEW: PII/security router
│   │   ├── perf_analyze.py      # NEW: Performance router
│   │   └── disambiguate.py      # NEW: Disambiguation router
│   │   └── ... (existing routers)
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── sql_assistant/       # NEW: SQL Assistant models
│   │   │   ├── __init__.py
│   │   │   ├── requests.py      # Request models
│   │   │   ├── responses.py     # Response models
│   │   │   └── common.py        # Shared enums and types
│   │   └── ... (existing models)
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── sql_assistant/       # NEW: SQL Assistant services
│   │   │   ├── __init__.py
│   │   │   ├── orchestrator.py  # Main orchestration service
│   │   │   ├── sql_parser.py    # SQL parsing service
│   │   │   ├── table_scorer.py  # Table suggestion scoring
│   │   │   ├── join_finder.py   # Join path discovery
│   │   │   ├── security_checker.py  # PII/security checks
│   │   │   ├── perf_analyzer.py     # Performance analysis
│   │   │   ├── disambiguator.py     # Term disambiguation
│   │   │   └── ontology_adapter.py  # NEW: Adapter for Ontology API
│   │   └── ... (existing services)
│   │
│   └── dependencies.py          # Add new dependency providers
│
└── config.py                    # Add SQL Assistant config
```

### 2.3 Data Flow

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                          POST /api/v1/sql-assistant/analyze                   │
│                                                                               │
│  Input: { sql, role, include: ["tables", "joins", "security", "perf"] }      │
└──────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          1. SQL PARSING (SqlParserService)                    │
│                                                                               │
│  • Parse SQL with sqlglot                                                     │
│  • Extract: tables, columns, joins, filters, aggregations                    │
│  • Identify: incomplete clauses, syntax errors                               │
│  • Detect: ambiguous business terms via pattern matching                     │
│                                                                               │
│  Output: SqlAnalysisResult { tables, columns, ambiguous_terms, errors }      │
└──────────────────────────────────────────────────────────────────────────────┘
                                        │
                    ┌───────────────────┼───────────────────┐
                    │                   │                   │
                    ▼                   ▼                   ▼
┌────────────────────────┐ ┌────────────────────────┐ ┌────────────────────────┐
│  2a. TABLE SUGGESTIONS │ │ 2b. SECURITY ANALYSIS  │ │ 2c. PERF ANALYSIS      │
│  (TableScorerService)  │ │ (SecurityCheckerSvc)   │ │ (PerfAnalyzerService)  │
│                        │ │                        │ │                        │
│  • Query graph for     │ │  • Lookup PII tags for │ │  • Get table stats     │
│    candidate tables    │ │    referenced columns  │ │  • Check for WHERE     │
│  • Score by:           │ │  • Check access        │ │    clause on large     │
│    - Name match        │ │    restrictions        │ │    tables              │
│    - Column overlap    │ │  • Generate warnings   │ │  • Check partition     │
│    - Query frequency   │ │    with remediation    │ │    filter usage        │
│    - Role preference   │ │                        │ │  • Estimate cost       │
│  • Rank and return     │ │                        │ │                        │
└────────────────────────┘ └────────────────────────┘ └────────────────────────┘
                    │                   │                   │
                    └───────────────────┼───────────────────┘
                                        │
                                        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          3. JOIN SUGGESTIONS (JoinFinderService)              │
│                                                                               │
│  • For each pair of detected tables:                                         │
│    - Check FOREIGN_KEY relationships in graph                                │
│    - Check QUERIED_TOGETHER patterns from usage                              │
│    - Infer joins via shared column names/types                               │
│  • Generate SQL snippets for each join                                       │
└──────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          4. DISAMBIGUATION (DisambiguatorService)             │
│                               via OntologyGlossaryAdapter                     │
│                                                                               │
│  • For each ambiguous term:                                                  │
│    - Query Ontology API for matching terms (GET /ontology/terms)             │
│    - Follow DEFINES relationships to get table/column mappings               │
│    - Look up role preferences from config/session                            │
│    - Infer SQL expression from column metadata or explicit mapping           │
│    - Optionally call LLM for context-aware selection                         │
│  • Return interpretations with SQL expressions                               │
└──────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          5. RESPONSE ASSEMBLY (OrchestratorService)           │
│                                                                               │
│  Combine all results into unified SqlAssistantResponse:                      │
│  {                                                                           │
│    sql_analysis: { tables, columns, errors },                                │
│    table_suggestions: [ { table, confidence, reasons } ],                    │
│    join_suggestions: [ { from, to, condition, snippet } ],                   │
│    security_warnings: [ { column, type, severity, suggestion } ],            │
│    performance_warnings: [ { type, severity, suggestion } ],                 │
│    disambiguations: [ { term, interpretations, role_default } ]              │
│  }                                                                           │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. API Specifications

### 3.1 Unified SQL Assistant Endpoint

**POST `/api/v1/sql-assistant/analyze`**

The primary endpoint that combines all analysis capabilities in a single request.

**Request:**
```json
{
  "sql": "SELECT c.name, SUM(revenue) FROM orders o JOIN customers c ON",
  "role": "SALES",
  "cursor_position": 58,
  "include": ["tables", "joins", "security", "performance", "disambiguation"],
  "dialect": "bigquery",
  "options": {
    "max_table_suggestions": 10,
    "max_join_suggestions": 5,
    "include_columns": true,
    "use_llm_disambiguation": false
  }
}
```

**Response:**
```json
{
  "request_id": "req_abc123",
  "processing_time_ms": 245,
  "sql_analysis": {
    "detected_tables": [
      { "name": "orders", "alias": "o", "fully_qualified": null },
      { "name": "customers", "alias": "c", "fully_qualified": null }
    ],
    "detected_columns": [
      { "name": "name", "table_ref": "c", "resolved_table": "customers" },
      { "name": "revenue", "table_ref": null, "resolved_table": null }
    ],
    "incomplete_clauses": [
      { "type": "JOIN_ON", "position": 54, "context": "JOIN customers c ON" }
    ],
    "ambiguous_terms": ["revenue"],
    "syntax_errors": [],
    "is_valid": true
  },
  "table_suggestions": [
    {
      "table_id": "bigquery:acme.analytics.orders",
      "table_name": "orders",
      "fully_qualified_name": "acme.analytics.orders",
      "confidence": 95,
      "reasons": [
        "Exact name match in query",
        "High query frequency (2,340/month)",
        "Contains 'revenue' column"
      ],
      "columns": [
        { "name": "order_id", "type": "STRING", "is_pii": false },
        { "name": "customer_id", "type": "STRING", "is_pii": false },
        { "name": "revenue", "type": "FLOAT64", "is_pii": false },
        { "name": "order_date", "type": "DATE", "is_pii": false }
      ],
      "metadata": {
        "row_count": 1250000,
        "last_modified": "2026-01-28T10:30:00Z",
        "quality_score": 0.92
      }
    },
    {
      "table_id": "bigquery:acme.analytics.customers",
      "table_name": "customers",
      "fully_qualified_name": "acme.analytics.customers",
      "confidence": 92,
      "reasons": [
        "Exact name match in query",
        "Frequently queried with orders (co-occurrence: 78%)"
      ],
      "columns": [
        { "name": "customer_id", "type": "STRING", "is_pii": false },
        { "name": "name", "type": "STRING", "is_pii": true },
        { "name": "email", "type": "STRING", "is_pii": true }
      ],
      "metadata": {
        "row_count": 50000,
        "last_modified": "2026-01-27T15:00:00Z",
        "quality_score": 0.88
      }
    }
  ],
  "join_suggestions": [
    {
      "from_table": "orders",
      "from_alias": "o",
      "to_table": "customers",
      "to_alias": "c",
      "join_condition": "o.customer_id = c.customer_id",
      "confidence": 98,
      "source": "foreign_key",
      "snippet": "o.customer_id = c.customer_id",
      "explanation": "Foreign key relationship: orders.customer_id -> customers.customer_id"
    }
  ],
  "security_warnings": [
    {
      "type": "PII",
      "severity": "high",
      "table": "customers",
      "column": "name",
      "message": "Column 'name' contains PII (Personal Name)",
      "suggestion": "Consider masking or hashing this column",
      "auto_fix_sql": "SUBSTR(c.name, 1, 1) || '***' AS name_masked"
    },
    {
      "type": "PII",
      "severity": "high",
      "table": "customers",
      "column": "email",
      "message": "Column 'email' contains PII (Email Address)",
      "suggestion": "Consider hashing this column",
      "auto_fix_sql": "SHA256(c.email) AS email_hash"
    }
  ],
  "performance_warnings": [
    {
      "type": "large_table_scan",
      "severity": "medium",
      "table": "orders",
      "estimated_rows": 1250000,
      "message": "Query may scan 1.25M rows without filtering",
      "suggestions": [
        {
          "description": "Add date filter to reduce scan",
          "example_sql": "WHERE o.order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)"
        },
        {
          "description": "Use partition column if available",
          "example_sql": "WHERE o._PARTITIONDATE >= '2026-01-01'"
        }
      ],
      "estimated_cost": {
        "bytes_processed": 125000000,
        "estimated_usd": 0.63
      }
    }
  ],
  "disambiguations": [
    {
      "term": "revenue",
      "requires_disambiguation": true,
      "interpretations": [
        {
          "id": "gross_revenue",
          "label": "Gross Revenue",
          "description": "Total revenue before any deductions",
          "table": "orders",
          "column": "revenue",
          "sql_expression": "SUM(o.revenue)",
          "confidence": 0.85,
          "is_role_default": true,
          "preferred_by_roles": ["SALES", "MARKETING"]
        },
        {
          "id": "net_revenue",
          "label": "Net Revenue",
          "description": "Revenue after refunds and discounts",
          "table": "orders",
          "column": "net_revenue",
          "sql_expression": "SUM(o.revenue - o.refunds - o.discounts)",
          "confidence": 0.75,
          "is_role_default": false,
          "preferred_by_roles": ["FINANCE", "ACCOUNTING"]
        },
        {
          "id": "arr",
          "label": "Annual Recurring Revenue",
          "description": "Normalized annual subscription revenue",
          "table": "subscriptions",
          "column": "arr",
          "sql_expression": "SUM(s.mrr * 12)",
          "confidence": 0.60,
          "is_role_default": false,
          "preferred_by_roles": ["SALES", "EXECUTIVE"]
        }
      ],
      "role_default": {
        "interpretation_id": "gross_revenue",
        "reason": "Sales role typically uses Gross Revenue for revenue metrics"
      }
    }
  ]
}
```

### 3.2 Individual Endpoints

For clients that need granular control or are building their own orchestration.

#### 3.2.1 SQL Analysis

**POST `/api/v1/sql-assistant/analyze/sql`**

```json
// Request
{
  "sql": "SELECT * FROM orders WHERE",
  "dialect": "bigquery",
  "cursor_position": 27
}

// Response
{
  "detected_tables": [...],
  "detected_columns": [...],
  "incomplete_clauses": [
    { "type": "WHERE", "position": 21, "context": "WHERE <incomplete>" }
  ],
  "ambiguous_terms": [],
  "syntax_errors": [],
  "is_valid": false
}
```

#### 3.2.2 Table Suggestions

**POST `/api/v1/sql-assistant/suggest/tables`**

```json
// Request
{
  "sql_fragment": "SELECT c.name FROM customers c WHERE c.",
  "role": "SALES",
  "cursor_context": "column_after_dot",
  "limit": 10
}

// Response
{
  "suggestions": [
    {
      "table_id": "bigquery:acme.analytics.customers",
      "table_name": "customers",
      "confidence": 95,
      "reasons": ["Already in query", "Role preference"],
      "columns": [...],
      "metadata": {...}
    }
  ]
}
```

#### 3.2.3 Join Suggestions

**POST `/api/v1/sql-assistant/suggest/joins`**

```json
// Request
{
  "tables": ["orders", "customers"],
  "sql_context": "SELECT * FROM orders o JOIN customers c ON",
  "role": "SALES"
}

// Response
{
  "join_paths": [
    {
      "from_table": "orders",
      "to_table": "customers",
      "join_condition": "o.customer_id = c.customer_id",
      "confidence": 98,
      "source": "foreign_key",
      "snippet": "o.customer_id = c.customer_id"
    }
  ]
}
```

#### 3.2.4 Security Analysis

**POST `/api/v1/sql-assistant/analyze/security`**

```json
// Request
{
  "sql": "SELECT name, email FROM customers",
  "tables": ["customers"]
}

// Response
{
  "warnings": [
    {
      "type": "PII",
      "severity": "high",
      "column": "name",
      "table": "customers",
      "message": "Contains PII (Personal Name)",
      "suggestion": "Consider masking",
      "auto_fix_sql": "SUBSTR(name, 1, 1) || '***' AS name_masked"
    }
  ]
}
```

#### 3.2.5 Performance Analysis

**POST `/api/v1/sql-assistant/analyze/performance`**

```json
// Request
{
  "sql": "SELECT * FROM orders",
  "tables": ["orders"]
}

// Response
{
  "warnings": [
    {
      "type": "full_scan",
      "severity": "high",
      "table": "orders",
      "estimated_rows": 1250000,
      "message": "Full table scan on 1.25M rows",
      "suggestions": [...]
    }
  ],
  "estimated_cost": {
    "bytes_processed": 125000000,
    "cost_usd": 0.63
  }
}
```

#### 3.2.6 Disambiguation

**POST `/api/v1/sql-assistant/disambiguate`**

```json
// Request
{
  "term": "revenue",
  "role": "SALES",
  "sql_context": "SELECT SUM(revenue) FROM orders",
  "use_llm": false
}

// Response
{
  "term": "revenue",
  "requires_disambiguation": true,
  "interpretations": [...],
  "role_default": {
    "interpretation_id": "gross_revenue",
    "reason": "Sales role typically uses Gross Revenue"
  }
}
```

### 3.3 Session Management

The SQL Assistant uses the existing NL2SQL session infrastructure.

**Session Context Structure:**
```json
{
  "session_id": "sess_abc123",
  "workspace_id": "ws_xyz789",
  "role": "SALES",
  "preferences": {
    "default_dialect": "bigquery",
    "include_pii_warnings": true,
    "include_perf_warnings": true,
    "auto_suggest_joins": true
  },
  "context": {
    "recent_tables": ["orders", "customers"],
    "recent_columns": ["revenue", "customer_id"],
    "recent_queries": [...]
  }
}
```

**Setting Session Role:**

**POST `/api/v1/sql-assistant/session/role`**
```json
// Request
{ "role": "FINANCE" }

// Response
{ "session_id": "sess_abc123", "role": "FINANCE", "updated_at": "..." }
```

---

## 4. Data Models

### 4.1 Request Models

```python
# nl2sql_service/api/models/sql_assistant/requests.py

from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class SqlDialect(str, Enum):
    BIGQUERY = "bigquery"
    ANSI = "ansi"
    POSTGRES = "postgres"
    MYSQL = "mysql"

class UserRole(str, Enum):
    SALES = "SALES"
    MARKETING = "MARKETING"
    FINANCE = "FINANCE"
    OPERATIONS = "OPERATIONS"
    PRODUCT = "PRODUCT"
    ENGINEERING = "ENGINEERING"
    EXECUTIVE = "EXECUTIVE"
    ANALYST = "ANALYST"

class AnalysisComponent(str, Enum):
    TABLES = "tables"
    JOINS = "joins"
    SECURITY = "security"
    PERFORMANCE = "performance"
    DISAMBIGUATION = "disambiguation"

class SqlAssistantOptions(BaseModel):
    """Options for SQL Assistant analysis."""
    max_table_suggestions: int = Field(default=10, ge=1, le=50)
    max_join_suggestions: int = Field(default=5, ge=1, le=20)
    include_columns: bool = Field(default=True)
    use_llm_disambiguation: bool = Field(default=False)
    perf_warning_row_threshold: int = Field(default=100000)

class SqlAssistantRequest(BaseModel):
    """Unified SQL Assistant analysis request."""
    sql: str = Field(..., min_length=1, max_length=100000, description="SQL query to analyze")
    role: Optional[UserRole] = Field(default=None, description="User role for context")
    cursor_position: Optional[int] = Field(default=None, ge=0, description="Cursor position in SQL")
    include: List[AnalysisComponent] = Field(
        default=[c for c in AnalysisComponent],
        description="Analysis components to include"
    )
    dialect: SqlDialect = Field(default=SqlDialect.BIGQUERY)
    options: SqlAssistantOptions = Field(default_factory=SqlAssistantOptions)

class SqlAnalysisRequest(BaseModel):
    """Request for SQL parsing only."""
    sql: str = Field(..., min_length=1, max_length=100000)
    dialect: SqlDialect = Field(default=SqlDialect.BIGQUERY)
    cursor_position: Optional[int] = Field(default=None, ge=0)

class TableSuggestionRequest(BaseModel):
    """Request for table suggestions."""
    sql_fragment: str = Field(..., min_length=1, max_length=100000)
    role: Optional[UserRole] = Field(default=None)
    limit: int = Field(default=10, ge=1, le=50)

class JoinSuggestionRequest(BaseModel):
    """Request for join suggestions."""
    tables: List[str] = Field(..., min_items=2, max_items=10)
    sql_context: Optional[str] = Field(default=None)
    role: Optional[UserRole] = Field(default=None)

class SecurityAnalysisRequest(BaseModel):
    """Request for security/PII analysis."""
    sql: str = Field(..., min_length=1, max_length=100000)
    tables: Optional[List[str]] = Field(default=None)

class PerformanceAnalysisRequest(BaseModel):
    """Request for performance analysis."""
    sql: str = Field(..., min_length=1, max_length=100000)
    tables: Optional[List[str]] = Field(default=None)

class DisambiguationRequest(BaseModel):
    """Request for term disambiguation."""
    term: str = Field(..., min_length=1, max_length=200)
    role: Optional[UserRole] = Field(default=None)
    sql_context: Optional[str] = Field(default=None)
    use_llm: bool = Field(default=False)

class SessionRoleRequest(BaseModel):
    """Request to set session role."""
    role: UserRole
```

### 4.2 Response Models

```python
# nl2sql_service/api/models/sql_assistant/responses.py

from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime

# --- SQL Analysis ---

class DetectedTable(BaseModel):
    """A table detected in the SQL."""
    name: str
    alias: Optional[str] = None
    fully_qualified: Optional[str] = None
    schema: Optional[str] = None

class DetectedColumn(BaseModel):
    """A column detected in the SQL."""
    name: str
    table_ref: Optional[str] = None  # Alias or table name used in SQL
    resolved_table: Optional[str] = None  # Actual table name

class IncompleteClause(BaseModel):
    """An incomplete SQL clause."""
    type: str  # "SELECT", "FROM", "JOIN_ON", "WHERE", "GROUP_BY", etc.
    position: int
    context: str  # Surrounding SQL text

class SyntaxError(BaseModel):
    """A SQL syntax error."""
    message: str
    position: Optional[int] = None
    line: Optional[int] = None
    column: Optional[int] = None

class SqlAnalysisResult(BaseModel):
    """Result of SQL parsing and analysis."""
    detected_tables: List[DetectedTable]
    detected_columns: List[DetectedColumn]
    incomplete_clauses: List[IncompleteClause]
    ambiguous_terms: List[str]
    syntax_errors: List[SyntaxError]
    is_valid: bool

# --- Table Suggestions ---

class ColumnInfo(BaseModel):
    """Column information for suggestions."""
    name: str
    type: str
    is_pii: bool = False
    is_nullable: bool = True
    description: Optional[str] = None

class TableMetadata(BaseModel):
    """Metadata about a table."""
    row_count: Optional[int] = None
    size_bytes: Optional[int] = None
    last_modified: Optional[datetime] = None
    quality_score: Optional[float] = None
    query_frequency: Optional[int] = None  # Queries per month

class TableSuggestion(BaseModel):
    """A suggested table."""
    table_id: str
    table_name: str
    fully_qualified_name: str
    confidence: int = Field(ge=0, le=100)
    reasons: List[str]
    columns: Optional[List[ColumnInfo]] = None
    metadata: Optional[TableMetadata] = None

# --- Join Suggestions ---

class JoinSource(str, Enum):
    FOREIGN_KEY = "foreign_key"
    USAGE_PATTERN = "usage_pattern"
    INFERRED = "inferred"
    EXPLICIT = "explicit"

class JoinSuggestion(BaseModel):
    """A suggested join condition."""
    from_table: str
    from_alias: Optional[str] = None
    to_table: str
    to_alias: Optional[str] = None
    join_condition: str
    confidence: int = Field(ge=0, le=100)
    source: JoinSource
    snippet: str  # Ready-to-insert SQL
    explanation: Optional[str] = None

# --- Security Warnings ---

class SecuritySeverity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

class SecurityWarningType(str, Enum):
    PII = "PII"
    SENSITIVE = "SENSITIVE"
    RESTRICTED = "RESTRICTED"
    COMPLIANCE = "COMPLIANCE"

class SecurityWarning(BaseModel):
    """A security/PII warning."""
    type: SecurityWarningType
    severity: SecuritySeverity
    table: str
    column: str
    message: str
    suggestion: str
    auto_fix_sql: Optional[str] = None
    compliance_tags: Optional[List[str]] = None  # e.g., ["GDPR", "HIPAA"]

# --- Performance Warnings ---

class PerformanceWarningType(str, Enum):
    FULL_SCAN = "full_scan"
    LARGE_TABLE_SCAN = "large_table_scan"
    MISSING_PARTITION_FILTER = "missing_partition_filter"
    EXPENSIVE_JOIN = "expensive_join"
    MISSING_INDEX = "missing_index"
    SELECT_STAR = "select_star"

class PerformanceSuggestion(BaseModel):
    """A suggestion to improve query performance."""
    description: str
    example_sql: str

class EstimatedCost(BaseModel):
    """Estimated query cost."""
    bytes_processed: int
    cost_usd: float

class PerformanceWarning(BaseModel):
    """A performance warning."""
    type: PerformanceWarningType
    severity: SecuritySeverity  # Reuse severity enum
    table: Optional[str] = None
    estimated_rows: Optional[int] = None
    message: str
    suggestions: List[PerformanceSuggestion]
    estimated_cost: Optional[EstimatedCost] = None

# --- Disambiguation ---

class Interpretation(BaseModel):
    """An interpretation of an ambiguous term."""
    id: str
    label: str
    description: str
    table: str
    column: str
    sql_expression: str
    confidence: float = Field(ge=0.0, le=1.0)
    is_role_default: bool = False
    preferred_by_roles: List[str] = []

class RoleDefault(BaseModel):
    """The role-based default interpretation."""
    interpretation_id: str
    reason: str

class Disambiguation(BaseModel):
    """Disambiguation result for an ambiguous term."""
    term: str
    requires_disambiguation: bool
    interpretations: List[Interpretation]
    role_default: Optional[RoleDefault] = None

# --- Unified Response ---

class SqlAssistantResponse(BaseModel):
    """Unified SQL Assistant response."""
    request_id: str
    processing_time_ms: int
    sql_analysis: SqlAnalysisResult
    table_suggestions: Optional[List[TableSuggestion]] = None
    join_suggestions: Optional[List[JoinSuggestion]] = None
    security_warnings: Optional[List[SecurityWarning]] = None
    performance_warnings: Optional[List[PerformanceWarning]] = None
    disambiguations: Optional[List[Disambiguation]] = None

# --- Session Response ---

class SessionRoleResponse(BaseModel):
    """Response after setting session role."""
    session_id: str
    role: str
    updated_at: datetime
```

---

## 5. Service Layer Design

### 5.1 Orchestrator Service

The main service that coordinates all analysis components.

```python
# nl2sql_service/api/services/sql_assistant/orchestrator.py

from typing import List, Optional
import asyncio
import time
import uuid

from ..models.sql_assistant.requests import (
    SqlAssistantRequest, AnalysisComponent
)
from ..models.sql_assistant.responses import (
    SqlAssistantResponse, SqlAnalysisResult,
    TableSuggestion, JoinSuggestion, SecurityWarning,
    PerformanceWarning, Disambiguation
)
from .sql_parser import SqlParserService
from .table_scorer import TableScorerService
from .join_finder import JoinFinderService
from .security_checker import SecurityCheckerService
from .perf_analyzer import PerfAnalyzerService
from .disambiguator import DisambiguatorService

class SqlAssistantOrchestrator:
    """Orchestrates SQL Assistant analysis components."""

    def __init__(
        self,
        sql_parser: SqlParserService,
        table_scorer: TableScorerService,
        join_finder: JoinFinderService,
        security_checker: SecurityCheckerService,
        perf_analyzer: PerfAnalyzerService,
        disambiguator: DisambiguatorService,
        logger = None
    ):
        self._sql_parser = sql_parser
        self._table_scorer = table_scorer
        self._join_finder = join_finder
        self._security_checker = security_checker
        self._perf_analyzer = perf_analyzer
        self._disambiguator = disambiguator
        self._logger = logger

    async def analyze(
        self,
        request: SqlAssistantRequest,
        session_role: Optional[str] = None
    ) -> SqlAssistantResponse:
        """
        Perform comprehensive SQL analysis.

        Steps:
        1. Parse SQL (always required)
        2. Run requested analysis components in parallel
        3. Assemble and return response
        """
        start_time = time.time()
        request_id = f"req_{uuid.uuid4().hex[:12]}"

        # Step 1: Parse SQL (required for all other components)
        sql_analysis = await self._sql_parser.parse(
            sql=request.sql,
            dialect=request.dialect,
            cursor_position=request.cursor_position
        )

        # Determine effective role (request > session > None)
        role = request.role or session_role

        # Step 2: Run analysis components in parallel based on 'include'
        tasks = {}

        if AnalysisComponent.TABLES in request.include:
            tasks['tables'] = self._table_scorer.suggest(
                sql_analysis=sql_analysis,
                role=role,
                options=request.options
            )

        if AnalysisComponent.JOINS in request.include:
            tasks['joins'] = self._join_finder.find_joins(
                tables=sql_analysis.detected_tables,
                sql_context=request.sql,
                role=role
            )

        if AnalysisComponent.SECURITY in request.include:
            tasks['security'] = self._security_checker.check(
                sql=request.sql,
                tables=sql_analysis.detected_tables
            )

        if AnalysisComponent.PERFORMANCE in request.include:
            tasks['performance'] = self._perf_analyzer.analyze(
                sql=request.sql,
                tables=sql_analysis.detected_tables,
                options=request.options
            )

        if AnalysisComponent.DISAMBIGUATION in request.include:
            tasks['disambiguation'] = self._disambiguator.disambiguate_all(
                terms=sql_analysis.ambiguous_terms,
                role=role,
                sql_context=request.sql,
                use_llm=request.options.use_llm_disambiguation
            )

        # Execute all tasks in parallel
        results = {}
        if tasks:
            task_results = await asyncio.gather(
                *[tasks[key] for key in tasks],
                return_exceptions=True
            )
            for key, result in zip(tasks.keys(), task_results):
                if isinstance(result, Exception):
                    self._logger.error(f"Error in {key} analysis: {result}")
                    results[key] = None
                else:
                    results[key] = result

        # Step 3: Assemble response
        processing_time_ms = int((time.time() - start_time) * 1000)

        return SqlAssistantResponse(
            request_id=request_id,
            processing_time_ms=processing_time_ms,
            sql_analysis=sql_analysis,
            table_suggestions=results.get('tables'),
            join_suggestions=results.get('joins'),
            security_warnings=results.get('security'),
            performance_warnings=results.get('performance'),
            disambiguations=results.get('disambiguation')
        )
```

### 5.2 SQL Parser Service

```python
# nl2sql_service/api/services/sql_assistant/sql_parser.py

from typing import Optional, List, Set
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from ..models.sql_assistant.requests import SqlDialect
from ..models.sql_assistant.responses import (
    SqlAnalysisResult, DetectedTable, DetectedColumn,
    IncompleteClause, SyntaxError
)

# Map our dialect enum to sqlglot dialects
DIALECT_MAP = {
    SqlDialect.BIGQUERY: "bigquery",
    SqlDialect.ANSI: None,  # Default
    SqlDialect.POSTGRES: "postgres",
    SqlDialect.MYSQL: "mysql",
}

# Business terms that might need disambiguation
AMBIGUOUS_TERMS = {
    "revenue", "sales", "profit", "margin", "cost",
    "customer", "user", "account", "client",
    "order", "transaction", "purchase",
    "active", "churned", "new", "returning"
}

class SqlParserService:
    """Service for parsing and analyzing SQL queries."""

    def __init__(self, glossary_client = None, logger = None):
        self._glossary_client = glossary_client  # For checking ambiguous terms
        self._logger = logger

    async def parse(
        self,
        sql: str,
        dialect: SqlDialect = SqlDialect.BIGQUERY,
        cursor_position: Optional[int] = None
    ) -> SqlAnalysisResult:
        """
        Parse SQL and extract structural information.

        Extracts:
        - Tables and their aliases
        - Columns and their table references
        - Incomplete clauses (for autocomplete context)
        - Ambiguous business terms
        - Syntax errors
        """
        detected_tables: List[DetectedTable] = []
        detected_columns: List[DetectedColumn] = []
        incomplete_clauses: List[IncompleteClause] = []
        syntax_errors: List[SyntaxError] = []
        ambiguous_terms: Set[str] = set()

        sqlglot_dialect = DIALECT_MAP.get(dialect)

        try:
            # Attempt to parse SQL
            parsed = sqlglot.parse(sql, read=sqlglot_dialect)

            for statement in parsed:
                if statement is None:
                    continue

                # Extract tables
                for table in statement.find_all(exp.Table):
                    detected_tables.append(DetectedTable(
                        name=table.name,
                        alias=table.alias if hasattr(table, 'alias') else None,
                        schema=table.db if hasattr(table, 'db') else None
                    ))

                # Extract columns
                for column in statement.find_all(exp.Column):
                    table_ref = None
                    if hasattr(column, 'table') and column.table:
                        table_ref = column.table

                    detected_columns.append(DetectedColumn(
                        name=column.name,
                        table_ref=table_ref,
                        resolved_table=self._resolve_table(table_ref, detected_tables)
                    ))

                    # Check for ambiguous terms
                    col_lower = column.name.lower()
                    if col_lower in AMBIGUOUS_TERMS:
                        ambiguous_terms.add(col_lower)

            is_valid = True

        except ParseError as e:
            syntax_errors.append(SyntaxError(
                message=str(e),
                position=self._extract_position(e)
            ))
            is_valid = False

            # Try partial parsing for incomplete SQL
            partial_result = self._parse_partial(sql, dialect)
            detected_tables = partial_result.get('tables', [])
            detected_columns = partial_result.get('columns', [])

        # Detect incomplete clauses
        incomplete_clauses = self._detect_incomplete_clauses(sql, cursor_position)

        # Check for additional ambiguous terms in the raw SQL
        ambiguous_terms.update(self._find_ambiguous_terms_in_text(sql))

        return SqlAnalysisResult(
            detected_tables=detected_tables,
            detected_columns=detected_columns,
            incomplete_clauses=incomplete_clauses,
            ambiguous_terms=list(ambiguous_terms),
            syntax_errors=syntax_errors,
            is_valid=is_valid
        )

    def _resolve_table(
        self,
        table_ref: Optional[str],
        tables: List[DetectedTable]
    ) -> Optional[str]:
        """Resolve table reference (alias) to actual table name."""
        if not table_ref:
            return None

        for table in tables:
            if table.alias == table_ref or table.name == table_ref:
                return table.name

        return None

    def _detect_incomplete_clauses(
        self,
        sql: str,
        cursor_position: Optional[int]
    ) -> List[IncompleteClause]:
        """Detect incomplete SQL clauses."""
        incomplete = []
        sql_upper = sql.upper()

        # Pattern: "JOIN ... ON" without condition
        if "JOIN" in sql_upper and sql_upper.rstrip().endswith("ON"):
            incomplete.append(IncompleteClause(
                type="JOIN_ON",
                position=sql.rfind("ON"),
                context=sql[-30:] if len(sql) > 30 else sql
            ))

        # Pattern: "WHERE" without condition
        if sql_upper.rstrip().endswith("WHERE"):
            incomplete.append(IncompleteClause(
                type="WHERE",
                position=len(sql) - 5,
                context="WHERE <incomplete>"
            ))

        # Pattern: "SELECT" without columns
        if sql_upper.strip() == "SELECT":
            incomplete.append(IncompleteClause(
                type="SELECT",
                position=0,
                context="SELECT <incomplete>"
            ))

        # Pattern: Column reference ending with dot (e.g., "c.")
        if sql.rstrip().endswith("."):
            incomplete.append(IncompleteClause(
                type="COLUMN_REF",
                position=len(sql) - 1,
                context=sql[-20:] if len(sql) > 20 else sql
            ))

        return incomplete

    def _parse_partial(self, sql: str, dialect: SqlDialect) -> dict:
        """Attempt partial parsing for incomplete SQL."""
        result = {'tables': [], 'columns': []}

        # Use regex fallback for basic extraction
        import re

        # Extract table references: FROM table, JOIN table
        table_pattern = r'(?:FROM|JOIN)\s+(\w+(?:\.\w+)*)\s*(?:AS\s+)?(\w+)?'
        for match in re.finditer(table_pattern, sql, re.IGNORECASE):
            result['tables'].append(DetectedTable(
                name=match.group(1).split('.')[-1],
                alias=match.group(2),
                fully_qualified=match.group(1) if '.' in match.group(1) else None
            ))

        return result

    def _find_ambiguous_terms_in_text(self, sql: str) -> Set[str]:
        """Find ambiguous business terms in raw SQL text."""
        found = set()
        sql_lower = sql.lower()

        for term in AMBIGUOUS_TERMS:
            if term in sql_lower:
                found.add(term)

        return found

    def _extract_position(self, error: ParseError) -> Optional[int]:
        """Extract position from parse error if available."""
        # Implementation depends on sqlglot error format
        return None
```

### 5.3 Table Scorer Service

```python
# nl2sql_service/api/services/sql_assistant/table_scorer.py

from typing import List, Optional, Dict
from dataclasses import dataclass

from ..models.sql_assistant.requests import SqlAssistantOptions, UserRole
from ..models.sql_assistant.responses import (
    SqlAnalysisResult, TableSuggestion, ColumnInfo, TableMetadata
)

@dataclass
class ScoringWeights:
    """Configurable weights for table scoring."""
    name_match: int = 40       # Table name appears in query
    column_match: int = 10     # Per matching column
    query_frequency: int = 15  # High usage frequency
    already_in_query: int = 30 # Already referenced
    role_preference: int = 15  # Role-based boost
    co_occurrence: int = 10    # Often queried with current tables

class TableScorerService:
    """Service for scoring and ranking table suggestions."""

    def __init__(
        self,
        graph_client,  # Client for Knowledge Graph API
        usage_client,  # Client for usage statistics
        logger = None
    ):
        self._graph_client = graph_client
        self._usage_client = usage_client
        self._logger = logger
        self._weights = ScoringWeights()

    async def suggest(
        self,
        sql_analysis: SqlAnalysisResult,
        role: Optional[UserRole],
        options: SqlAssistantOptions
    ) -> List[TableSuggestion]:
        """
        Generate ranked table suggestions based on SQL context.

        Scoring factors:
        1. Name match (40 pts) - Table name appears in query
        2. Column match (10 pts each) - Columns match query references
        3. Query frequency (15 pts) - High usage in query logs
        4. Already in query (30 pts) - Already referenced
        5. Role preference (15 pts) - Preferred by user's role
        6. Co-occurrence (10 pts) - Often queried together
        """
        # Get candidate tables from graph
        candidates = await self._get_candidate_tables(
            sql_analysis=sql_analysis,
            limit=options.max_table_suggestions * 3  # Fetch more, then rank
        )

        # Get current tables for co-occurrence scoring
        current_table_names = {t.name.lower() for t in sql_analysis.detected_tables}

        # Get role preferences if role specified
        role_preferred_tables = set()
        if role:
            role_preferred_tables = await self._get_role_preferred_tables(role)

        # Score each candidate
        scored_suggestions = []
        for candidate in candidates:
            score, reasons = await self._score_table(
                candidate=candidate,
                sql_analysis=sql_analysis,
                current_tables=current_table_names,
                role_preferred=candidate['table_name'].lower() in role_preferred_tables
            )

            scored_suggestions.append({
                'candidate': candidate,
                'score': score,
                'reasons': reasons
            })

        # Sort by score descending
        scored_suggestions.sort(key=lambda x: x['score'], reverse=True)

        # Convert to response format
        suggestions = []
        for item in scored_suggestions[:options.max_table_suggestions]:
            suggestion = await self._build_suggestion(
                candidate=item['candidate'],
                score=item['score'],
                reasons=item['reasons'],
                include_columns=options.include_columns
            )
            suggestions.append(suggestion)

        return suggestions

    async def _get_candidate_tables(
        self,
        sql_analysis: SqlAnalysisResult,
        limit: int
    ) -> List[Dict]:
        """Get candidate tables from the knowledge graph."""
        # Search by referenced table names
        table_names = [t.name for t in sql_analysis.detected_tables]

        # Search by column names for tables containing those columns
        column_names = [c.name for c in sql_analysis.detected_columns]

        # Call graph API to search for tables
        candidates = await self._graph_client.search_tables(
            table_names=table_names,
            column_names=column_names,
            limit=limit
        )

        return candidates

    async def _score_table(
        self,
        candidate: Dict,
        sql_analysis: SqlAnalysisResult,
        current_tables: set,
        role_preferred: bool
    ) -> tuple[int, List[str]]:
        """Calculate score and reasons for a table."""
        score = 50  # Base score
        reasons = []

        table_name_lower = candidate['table_name'].lower()

        # Name match
        query_table_names = {t.name.lower() for t in sql_analysis.detected_tables}
        if table_name_lower in query_table_names:
            score += self._weights.name_match
            reasons.append("Exact name match in query")

        # Column match
        query_column_names = {c.name.lower() for c in sql_analysis.detected_columns}
        candidate_columns = {c.lower() for c in candidate.get('columns', [])}
        matching_columns = query_column_names & candidate_columns
        if matching_columns:
            score += len(matching_columns) * self._weights.column_match
            reasons.append(f"Contains columns: {', '.join(matching_columns)}")

        # Query frequency
        query_count = candidate.get('query_frequency', 0)
        if query_count > 1000:
            score += self._weights.query_frequency
            reasons.append(f"High query frequency ({query_count:,}/month)")
        elif query_count > 100:
            score += self._weights.query_frequency // 2
            reasons.append(f"Moderate query frequency ({query_count:,}/month)")

        # Already in query
        if table_name_lower in current_tables:
            score += self._weights.already_in_query
            reasons.append("Already referenced in query")

        # Role preference
        if role_preferred:
            score += self._weights.role_preference
            reasons.append("Preferred for your role")

        # Co-occurrence with current tables
        co_occurrence = await self._get_co_occurrence(
            table_name_lower, current_tables
        )
        if co_occurrence > 0.5:
            score += self._weights.co_occurrence
            reasons.append(f"Frequently queried together ({int(co_occurrence*100)}%)")

        return min(score, 100), reasons  # Cap at 100

    async def _get_role_preferred_tables(self, role: UserRole) -> set:
        """Get tables preferred by a specific role."""
        # Query graph for role-table preferences
        preferences = await self._graph_client.get_role_preferences(role.value)
        return {p['table_name'].lower() for p in preferences}

    async def _get_co_occurrence(self, table: str, current_tables: set) -> float:
        """Get co-occurrence score between table and current tables."""
        if not current_tables:
            return 0.0

        # Query usage statistics for co-occurrence
        co_occurrence = await self._usage_client.get_co_occurrence(
            table, list(current_tables)
        )
        return co_occurrence

    async def _build_suggestion(
        self,
        candidate: Dict,
        score: int,
        reasons: List[str],
        include_columns: bool
    ) -> TableSuggestion:
        """Build a TableSuggestion response object."""
        columns = None
        if include_columns:
            columns = [
                ColumnInfo(
                    name=c['name'],
                    type=c['type'],
                    is_pii=c.get('is_pii', False),
                    description=c.get('description')
                )
                for c in candidate.get('columns_detail', [])
            ]

        return TableSuggestion(
            table_id=candidate['table_id'],
            table_name=candidate['table_name'],
            fully_qualified_name=candidate.get('fully_qualified_name', candidate['table_name']),
            confidence=score,
            reasons=reasons,
            columns=columns,
            metadata=TableMetadata(
                row_count=candidate.get('row_count'),
                last_modified=candidate.get('last_modified'),
                quality_score=candidate.get('quality_score'),
                query_frequency=candidate.get('query_frequency')
            )
        )
```

### 5.4 Security Checker Service

```python
# nl2sql_service/api/services/sql_assistant/security_checker.py

from typing import List, Dict, Optional

from ..models.sql_assistant.responses import (
    DetectedTable, SecurityWarning, SecurityWarningType, SecuritySeverity
)

# PII auto-fix templates
AUTO_FIX_TEMPLATES = {
    "PERSONAL_NAME": "SUBSTR({col}, 1, 1) || '***' AS {col}_masked",
    "EMAIL": "SHA256({col}) AS {col}_hash",
    "PHONE": "CONCAT('***-***-', RIGHT({col}, 4)) AS {col}_masked",
    "SSN": "'***-**-' || RIGHT({col}, 4) AS {col}_masked",
    "ADDRESS": "CONCAT(SPLIT({col}, ',')[0], ', ***') AS {col}_masked",
    "CREDIT_CARD": "CONCAT('****-****-****-', RIGHT({col}, 4)) AS {col}_masked",
    "DATE_OF_BIRTH": "DATE_TRUNC({col}, YEAR) AS {col}_year_only",
}

class SecurityCheckerService:
    """Service for checking PII and security concerns in queries."""

    def __init__(self, graph_client, logger = None):
        self._graph_client = graph_client
        self._logger = logger

    async def check(
        self,
        sql: str,
        tables: List[DetectedTable]
    ) -> List[SecurityWarning]:
        """
        Check for PII and security issues in the query.

        Checks:
        1. PII columns being selected
        2. Sensitive columns without masking
        3. Compliance-restricted columns
        """
        warnings = []

        # Get column metadata for all referenced tables
        table_names = [t.name for t in tables]
        columns_metadata = await self._get_columns_metadata(table_names)

        # Check each table's columns
        for table in tables:
            table_columns = columns_metadata.get(table.name, [])

            for column in table_columns:
                if self._is_column_in_query(column['name'], table, sql):
                    warning = self._check_column(column, table.name, table.alias)
                    if warning:
                        warnings.append(warning)

        return warnings

    async def _get_columns_metadata(self, table_names: List[str]) -> Dict:
        """Get column metadata including PII tags from graph."""
        result = {}

        for table_name in table_names:
            columns = await self._graph_client.get_table_columns(
                table_name,
                include_tags=True
            )
            result[table_name] = columns

        return result

    def _is_column_in_query(
        self,
        column_name: str,
        table: DetectedTable,
        sql: str
    ) -> bool:
        """Check if a column is referenced in the query."""
        sql_lower = sql.lower()
        col_lower = column_name.lower()

        # Check for direct reference
        if col_lower in sql_lower:
            return True

        # Check for SELECT * (all columns exposed)
        if "select *" in sql_lower or "select  *" in sql_lower:
            return True

        # Check for qualified reference (table.column or alias.column)
        table_ref = table.alias or table.name
        qualified = f"{table_ref.lower()}.{col_lower}"
        if qualified in sql_lower:
            return True

        return False

    def _check_column(
        self,
        column: Dict,
        table_name: str,
        table_alias: Optional[str]
    ) -> Optional[SecurityWarning]:
        """Check a single column for security issues."""
        tags = column.get('tags', [])
        pii_type = column.get('pii_type')

        # Check for PII
        if pii_type or 'PII' in tags:
            col_ref = f"{table_alias}.{column['name']}" if table_alias else column['name']
            auto_fix = None

            if pii_type and pii_type in AUTO_FIX_TEMPLATES:
                auto_fix = AUTO_FIX_TEMPLATES[pii_type].format(col=col_ref)

            return SecurityWarning(
                type=SecurityWarningType.PII,
                severity=SecuritySeverity.HIGH,
                table=table_name,
                column=column['name'],
                message=f"Column '{column['name']}' contains PII ({pii_type or 'unspecified'})",
                suggestion="Consider masking or hashing this column",
                auto_fix_sql=auto_fix,
                compliance_tags=self._get_compliance_tags(tags)
            )

        # Check for SENSITIVE tag
        if 'SENSITIVE' in tags:
            return SecurityWarning(
                type=SecurityWarningType.SENSITIVE,
                severity=SecuritySeverity.MEDIUM,
                table=table_name,
                column=column['name'],
                message=f"Column '{column['name']}' is marked as sensitive",
                suggestion="Review access permissions before sharing query results"
            )

        # Check for RESTRICTED tag
        if 'RESTRICTED' in tags:
            return SecurityWarning(
                type=SecurityWarningType.RESTRICTED,
                severity=SecuritySeverity.HIGH,
                table=table_name,
                column=column['name'],
                message=f"Column '{column['name']}' has restricted access",
                suggestion="Ensure you have appropriate authorization"
            )

        return None

    def _get_compliance_tags(self, tags: List[str]) -> Optional[List[str]]:
        """Extract compliance-related tags."""
        compliance_tags = [t for t in tags if t in ['GDPR', 'HIPAA', 'SOX', 'PCI', 'CCPA']]
        return compliance_tags if compliance_tags else None
```

### 5.5 Performance Analyzer Service

```python
# nl2sql_service/api/services/sql_assistant/perf_analyzer.py

from typing import List, Optional

from ..models.sql_assistant.requests import SqlAssistantOptions
from ..models.sql_assistant.responses import (
    DetectedTable, PerformanceWarning, PerformanceWarningType,
    PerformanceSuggestion, EstimatedCost, SecuritySeverity
)

# BigQuery pricing: $5 per TB processed
BIGQUERY_PRICE_PER_BYTE = 5.0 / (1024 ** 4)

class PerfAnalyzerService:
    """Service for analyzing query performance implications."""

    def __init__(self, graph_client, logger = None):
        self._graph_client = graph_client
        self._logger = logger

    async def analyze(
        self,
        sql: str,
        tables: List[DetectedTable],
        options: SqlAssistantOptions
    ) -> List[PerformanceWarning]:
        """
        Analyze query for performance issues.

        Checks:
        1. Large table scans without filters
        2. Missing partition filters
        3. SELECT * usage
        4. Expensive join patterns
        """
        warnings = []
        sql_upper = sql.upper()

        # Get table statistics
        table_stats = await self._get_table_stats([t.name for t in tables])

        for table in tables:
            stats = table_stats.get(table.name, {})
            row_count = stats.get('row_count', 0)

            # Check 1: Large table without WHERE clause
            if row_count > options.perf_warning_row_threshold:
                if not self._has_filter_for_table(sql, table):
                    warnings.append(self._create_large_scan_warning(
                        table, row_count, stats
                    ))

            # Check 2: Missing partition filter
            partition_column = stats.get('partition_column')
            if partition_column:
                if not self._has_partition_filter(sql, table, partition_column):
                    warnings.append(self._create_partition_warning(
                        table, partition_column
                    ))

        # Check 3: SELECT *
        if "SELECT *" in sql_upper:
            total_columns = sum(
                len(table_stats.get(t.name, {}).get('columns', []))
                for t in tables
            )
            if total_columns > 20:
                warnings.append(PerformanceWarning(
                    type=PerformanceWarningType.SELECT_STAR,
                    severity=SecuritySeverity.LOW,
                    message=f"SELECT * retrieves all {total_columns} columns",
                    suggestions=[
                        PerformanceSuggestion(
                            description="Select only needed columns",
                            example_sql="SELECT col1, col2, col3 FROM ..."
                        )
                    ]
                ))

        return warnings

    async def _get_table_stats(self, table_names: List[str]) -> dict:
        """Get table statistics from graph."""
        stats = {}
        for name in table_names:
            table_stats = await self._graph_client.get_table_stats(name)
            if table_stats:
                stats[name] = table_stats
        return stats

    def _has_filter_for_table(self, sql: str, table: DetectedTable) -> bool:
        """Check if query has WHERE clause filtering the table."""
        sql_upper = sql.upper()

        if "WHERE" not in sql_upper:
            return False

        # Simple heuristic: check if table alias or name appears after WHERE
        where_pos = sql_upper.find("WHERE")
        after_where = sql[where_pos:].lower()

        table_ref = (table.alias or table.name).lower()
        return f"{table_ref}." in after_where or f" {table_ref}" in after_where

    def _has_partition_filter(
        self,
        sql: str,
        table: DetectedTable,
        partition_column: str
    ) -> bool:
        """Check if query filters on partition column."""
        sql_lower = sql.lower()
        table_ref = (table.alias or table.name).lower()

        # Check for partition column in WHERE clause
        patterns = [
            f"{table_ref}.{partition_column.lower()}",
            f" {partition_column.lower()} ",
            f"_{partition_column.lower()}"  # For _PARTITIONDATE etc.
        ]

        return any(p in sql_lower for p in patterns)

    def _create_large_scan_warning(
        self,
        table: DetectedTable,
        row_count: int,
        stats: dict
    ) -> PerformanceWarning:
        """Create warning for large table scan."""
        size_bytes = stats.get('size_bytes', 0)
        cost_usd = size_bytes * BIGQUERY_PRICE_PER_BYTE

        suggestions = [
            PerformanceSuggestion(
                description="Add a date filter to reduce scan",
                example_sql=f"WHERE {table.alias or table.name}.created_at >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)"
            )
        ]

        if stats.get('partition_column'):
            suggestions.insert(0, PerformanceSuggestion(
                description=f"Filter on partition column '{stats['partition_column']}'",
                example_sql=f"WHERE {table.alias or table.name}.{stats['partition_column']} >= '2026-01-01'"
            ))

        return PerformanceWarning(
            type=PerformanceWarningType.LARGE_TABLE_SCAN,
            severity=SecuritySeverity.MEDIUM if row_count < 1000000 else SecuritySeverity.HIGH,
            table=table.name,
            estimated_rows=row_count,
            message=f"Query may scan {row_count:,} rows without filtering",
            suggestions=suggestions,
            estimated_cost=EstimatedCost(
                bytes_processed=size_bytes,
                cost_usd=round(cost_usd, 2)
            ) if size_bytes else None
        )

    def _create_partition_warning(
        self,
        table: DetectedTable,
        partition_column: str
    ) -> PerformanceWarning:
        """Create warning for missing partition filter."""
        return PerformanceWarning(
            type=PerformanceWarningType.MISSING_PARTITION_FILTER,
            severity=SecuritySeverity.MEDIUM,
            table=table.name,
            message=f"Table '{table.name}' is partitioned but query doesn't filter on '{partition_column}'",
            suggestions=[
                PerformanceSuggestion(
                    description=f"Add filter on partition column",
                    example_sql=f"WHERE {table.alias or table.name}.{partition_column} >= '2026-01-01'"
                )
            ]
        )
```

### 5.6 Ontology Glossary Adapter

The adapter bridges the Ontology Editor API to the SQL Assistant's expected interpretation format.

```python
# nl2sql_service/api/services/sql_assistant/ontology_adapter.py

from typing import List, Optional, Dict, Any
from dataclasses import dataclass

@dataclass
class TermInterpretation:
    """An interpretation of a business term with SQL mapping."""
    id: str
    label: str
    description: str
    table: Optional[str]
    column: Optional[str]
    sql_expression: Optional[str]
    confidence: float
    preferred_by_roles: List[str]

class OntologyGlossaryAdapter:
    """
    Adapter that transforms Ontology Editor data into SQL Assistant format.

    The Ontology Editor provides:
    - OntologyTerm: id, display_name, description, glossary_id, category_id
    - DEFINES relationships: term -> physical column/table
    - SYNONYM_OF relationships: term -> related terms

    SQL Assistant needs:
    - Interpretations with: table, column, sql_expression, preferred_by_roles

    This adapter bridges the gap by:
    1. Querying OntologyTerm from Ontology API
    2. Following DEFINES relationships to get physical mappings
    3. Inferring SQL expressions from column metadata
    4. Looking up role preferences from configuration
    """

    def __init__(
        self,
        ontology_client,     # Client for /api/v1/ontology/* endpoints
        graph_client,        # Client for graph queries (DEFINES relationships)
        role_preferences: Dict[str, Dict[str, str]] = None,
        logger = None
    ):
        self._ontology_client = ontology_client
        self._graph_client = graph_client
        self._role_preferences = role_preferences or ROLE_PREFERENCES
        self._logger = logger

    async def get_term_interpretations(self, term: str) -> List[TermInterpretation]:
        """
        Get all interpretations for a business term.

        Steps:
        1. Search Ontology API for matching terms
        2. For each term, get DEFINES relationships
        3. Build interpretation with table/column from DEFINES target
        4. Infer SQL expression from column type
        5. Add role preferences from config
        """
        interpretations = []

        # Step 1: Search for matching terms in Ontology API
        matching_terms = await self._search_terms(term)

        for ont_term in matching_terms:
            # Step 2: Get DEFINES relationships (term -> physical asset)
            definitions = await self._get_term_definitions(ont_term['id'])

            if definitions:
                # Create interpretation for each definition
                for defn in definitions:
                    interp = await self._build_interpretation(ont_term, defn)
                    interpretations.append(interp)
            else:
                # Term exists but no physical mapping - still include it
                interpretations.append(TermInterpretation(
                    id=ont_term['id'],
                    label=ont_term['display_name'],
                    description=ont_term['description'],
                    table=None,
                    column=None,
                    sql_expression=None,
                    confidence=0.5,  # Lower confidence without mapping
                    preferred_by_roles=self._get_role_prefs_for_term(ont_term['id'])
                ))

        return interpretations

    async def _search_terms(self, term: str) -> List[Dict[str, Any]]:
        """Search Ontology API for terms matching the search string."""
        # Call GET /ontology/glossaries/{id}/terms?name_contains={term}
        # Or search across all glossaries
        try:
            response = await self._ontology_client.search_terms(
                name_contains=term,
                limit=20
            )
            return response.get('items', [])
        except Exception as e:
            self._logger.warning(f"Failed to search ontology terms: {e}")
            return []

    async def _get_term_definitions(self, term_id: str) -> List[Dict[str, Any]]:
        """Get DEFINES relationships for a term (what physical assets it maps to)."""
        # Query graph for: (term)-[:DEFINES]->(column/table)
        query = """
        MATCH (term:Entity {canonical_id: $term_id})-[:DEFINES]->(asset:Entity)
        WHERE asset.entity_type IN ['column', 'table']
        OPTIONAL MATCH (asset)<-[:HAS_COLUMN]-(parent:Entity)
        RETURN asset.canonical_id AS asset_id,
               asset.name AS asset_name,
               asset.entity_type AS asset_type,
               asset.properties AS properties,
               parent.name AS parent_table
        """
        try:
            results = await self._graph_client.execute_query(
                query, {"term_id": term_id}
            )
            return results
        except Exception as e:
            self._logger.warning(f"Failed to get term definitions: {e}")
            return []

    async def _build_interpretation(
        self,
        ont_term: Dict[str, Any],
        definition: Dict[str, Any]
    ) -> TermInterpretation:
        """Build an interpretation from term and its definition."""
        asset_type = definition.get('asset_type', 'column')
        props = definition.get('properties', {})

        # Determine table and column
        if asset_type == 'column':
            table = definition.get('parent_table')
            column = definition.get('asset_name')
        else:
            table = definition.get('asset_name')
            column = None

        # Infer SQL expression from column data type
        sql_expression = self._infer_sql_expression(
            column_name=column,
            data_type=props.get('data_type'),
            term_name=ont_term['display_name']
        )

        # Create unique ID combining term and asset
        interp_id = f"{ont_term['id']}:{definition.get('asset_id', 'unknown')}"

        return TermInterpretation(
            id=interp_id,
            label=ont_term['display_name'],
            description=ont_term.get('description', ''),
            table=table,
            column=column,
            sql_expression=sql_expression,
            confidence=0.8,
            preferred_by_roles=self._get_role_prefs_for_term(ont_term['id'])
        )

    def _infer_sql_expression(
        self,
        column_name: Optional[str],
        data_type: Optional[str],
        term_name: str
    ) -> Optional[str]:
        """
        Infer SQL expression based on column type and term semantics.

        Rules:
        - Numeric columns with metric-like names -> SUM(column)
        - Count-related terms -> COUNT(DISTINCT column)
        - String columns -> column (no aggregation)
        - Date columns -> column or DATE_TRUNC
        """
        if not column_name:
            return None

        term_lower = term_name.lower()

        # Check for explicit metric patterns
        if any(word in term_lower for word in ['revenue', 'sales', 'amount', 'total', 'sum']):
            return f"SUM({column_name})"

        if any(word in term_lower for word in ['count', 'number of', 'quantity']):
            return f"COUNT(DISTINCT {column_name})"

        if any(word in term_lower for word in ['average', 'avg', 'mean']):
            return f"AVG({column_name})"

        # Default: just return column name
        return column_name

    def _get_role_prefs_for_term(self, term_id: str) -> List[str]:
        """Get list of roles that prefer this term interpretation."""
        roles = []
        term_key = term_id.lower().split(':')[-1]  # Extract base term name

        for role, prefs in self._role_preferences.items():
            if term_key in prefs.values():
                roles.append(role)

        return roles


# Default role preferences (can be overridden via config)
ROLE_PREFERENCES = {
    "SALES": {
        "revenue": "gross_revenue",
        "customer": "active_customer",
        "profit": "gross_profit"
    },
    "FINANCE": {
        "revenue": "net_revenue",
        "customer": "paying_customer",
        "profit": "net_profit"
    },
    "MARKETING": {
        "revenue": "attributed_revenue",
        "customer": "acquired_customer",
        "profit": "campaign_roi"
    },
    "OPERATIONS": {
        "revenue": "fulfilled_revenue",
        "customer": "serviced_customer"
    },
    "PRODUCT": {
        "revenue": "product_revenue",
        "customer": "active_user"
    }
}
```

### 5.7 Disambiguator Service

```python
# nl2sql_service/api/services/sql_assistant/disambiguator.py

from typing import List, Optional

from ..models.sql_assistant.requests import UserRole
from ..models.sql_assistant.responses import (
    Disambiguation, Interpretation, RoleDefault
)
from .ontology_adapter import OntologyGlossaryAdapter, ROLE_PREFERENCES

class DisambiguatorService:
    """Service for disambiguating business terms using Ontology Editor data."""

    def __init__(
        self,
        ontology_adapter: OntologyGlossaryAdapter,  # Uses adapter instead of direct client
        gemini_client = None,  # For LLM-enhanced disambiguation
        logger = None
    ):
        self._ontology_adapter = ontology_adapter
        self._gemini_client = gemini_client
        self._logger = logger

    async def disambiguate_all(
        self,
        terms: List[str],
        role: Optional[UserRole],
        sql_context: Optional[str],
        use_llm: bool = False
    ) -> List[Disambiguation]:
        """Disambiguate all ambiguous terms."""
        results = []

        for term in terms:
            disambiguation = await self.disambiguate(
                term=term,
                role=role,
                sql_context=sql_context,
                use_llm=use_llm
            )
            results.append(disambiguation)

        return results

    async def disambiguate(
        self,
        term: str,
        role: Optional[UserRole],
        sql_context: Optional[str] = None,
        use_llm: bool = False
    ) -> Disambiguation:
        """
        Disambiguate a single business term.

        Steps:
        1. Query Ontology API via adapter for all interpretations
        2. Determine role-based default from config
        3. Optionally use LLM for context-aware selection
        """
        # Get all interpretations from Ontology API via adapter
        term_interpretations = await self._ontology_adapter.get_term_interpretations(term)

        interpretations = []
        for entry in term_interpretations:
            interpretations.append(Interpretation(
                id=entry.id,
                label=entry.label,
                description=entry.description,
                table=entry.table,
                column=entry.column,
                sql_expression=entry.sql_expression,
                confidence=entry.confidence,
                is_role_default=False,
                preferred_by_roles=entry.preferred_by_roles
            ))

        # If no interpretations found, return empty result
        if not interpretations:
            return Disambiguation(
                term=term,
                requires_disambiguation=False,
                interpretations=[],
                role_default=None
            )

        # Determine role default
        role_default = None
        if role:
            role_default = self._get_role_default(
                term, role, interpretations
            )

            # Mark the default interpretation
            for interp in interpretations:
                if role_default and interp.id == role_default.interpretation_id:
                    interp.is_role_default = True

        # LLM-enhanced disambiguation (optional)
        if use_llm and self._gemini_client and sql_context:
            llm_suggestion = await self._get_llm_suggestion(
                term, interpretations, sql_context, role
            )
            if llm_suggestion:
                # Adjust confidence scores based on LLM suggestion
                for interp in interpretations:
                    if interp.id == llm_suggestion:
                        interp.confidence = min(interp.confidence + 0.15, 1.0)

        # Sort by confidence descending
        interpretations.sort(key=lambda x: x.confidence, reverse=True)

        return Disambiguation(
            term=term,
            requires_disambiguation=len(interpretations) > 1,
            interpretations=interpretations,
            role_default=role_default
        )

    def _get_role_default(
        self,
        term: str,
        role: UserRole,
        interpretations: List[Interpretation]
    ) -> Optional[RoleDefault]:
        """Get the role-based default interpretation."""
        role_prefs = ROLE_PREFERENCES.get(role.value, {})
        preferred_id = role_prefs.get(term.lower())

        if preferred_id:
            # Find matching interpretation
            for interp in interpretations:
                if interp.id == preferred_id:
                    return RoleDefault(
                        interpretation_id=preferred_id,
                        reason=f"{role.value} role typically uses {interp.label} for '{term}'"
                    )

        # Fallback: check which interpretation is preferred by the role
        for interp in interpretations:
            if role.value in interp.preferred_by_roles:
                return RoleDefault(
                    interpretation_id=interp.id,
                    reason=f"{interp.label} is preferred by {role.value} role"
                )

        return None

    async def _get_llm_suggestion(
        self,
        term: str,
        interpretations: List[Interpretation],
        sql_context: str,
        role: Optional[UserRole]
    ) -> Optional[str]:
        """Use LLM to suggest best interpretation based on context."""
        if not self._gemini_client:
            return None

        prompt = f"""Given the SQL context and user role, which interpretation of "{term}" is most appropriate?

SQL Context:
{sql_context}

User Role: {role.value if role else "Unknown"}

Interpretations:
{chr(10).join(f"- {i.id}: {i.label} - {i.description}" for i in interpretations)}

Respond with only the interpretation ID that best fits the context."""

        try:
            response = await self._gemini_client.generate(prompt)
            suggested_id = response.strip()

            # Validate the response is a valid interpretation ID
            valid_ids = {i.id for i in interpretations}
            if suggested_id in valid_ids:
                return suggested_id
        except Exception as e:
            self._logger.warning(f"LLM disambiguation failed: {e}")

        return None
```

---

## 6. Graph Queries

### 6.1 Table Search Query

```cypher
// Search for tables by name or column match
MATCH (t:Entity)
WHERE t.entity_type = 'table'
  AND (
    toLower(t.name) CONTAINS toLower($search_term)
    OR EXISTS {
      MATCH (t)-[:HAS_COLUMN]->(c:Entity)
      WHERE toLower(c.name) CONTAINS toLower($search_term)
    }
  )
OPTIONAL MATCH (t)-[:HAS_COLUMN]->(col:Entity)
WITH t, collect(col.name) AS columns
RETURN t.canonical_id AS table_id,
       t.name AS table_name,
       t.properties.fully_qualified_name AS fully_qualified_name,
       t.properties.row_count AS row_count,
       t.properties.last_modified AS last_modified,
       columns
ORDER BY t.properties.query_frequency DESC NULLS LAST
LIMIT $limit
```

### 6.2 PII Column Query

```cypher
// Get PII-tagged columns for tables
MATCH (t:Entity)-[:HAS_COLUMN]->(c:Entity)
WHERE t.entity_type = 'table'
  AND t.name IN $table_names
  AND (
    c.properties.is_pii = true
    OR ANY(tag IN c.properties.tags WHERE tag IN ['PII', 'SENSITIVE', 'RESTRICTED'])
  )
RETURN t.name AS table_name,
       c.name AS column_name,
       c.properties.pii_type AS pii_type,
       c.properties.tags AS tags,
       c.properties.data_type AS data_type
```

### 6.3 Join Path Discovery Query

```cypher
// Find join paths between tables via foreign keys
MATCH (t1:Entity {entity_type: 'table'})-[:HAS_COLUMN]->(c1:Entity)
MATCH (t2:Entity {entity_type: 'table'})-[:HAS_COLUMN]->(c2:Entity)
WHERE t1.name = $table1 AND t2.name = $table2
  AND (
    // Foreign key relationship
    (c1)-[:REFERENCES]->(c2)
    OR (c2)-[:REFERENCES]->(c1)
    // Same name/type columns (inferred join)
    OR (c1.name = c2.name AND c1.properties.data_type = c2.properties.data_type)
  )
RETURN t1.name AS from_table,
       c1.name AS from_column,
       t2.name AS to_table,
       c2.name AS to_column,
       CASE
         WHEN (c1)-[:REFERENCES]->(c2) THEN 'foreign_key'
         WHEN (c2)-[:REFERENCES]->(c1) THEN 'foreign_key'
         ELSE 'inferred'
       END AS join_source
```

### 6.4 Table Statistics Query

```cypher
// Get table statistics for performance analysis
MATCH (t:Entity {entity_type: 'table'})
WHERE t.name = $table_name
OPTIONAL MATCH (t)-[:HAS_COLUMN]->(c:Entity)
RETURN t.name AS table_name,
       t.properties.row_count AS row_count,
       t.properties.size_bytes AS size_bytes,
       t.properties.partition_column AS partition_column,
       t.properties.cluster_columns AS cluster_columns,
       t.properties.last_modified AS last_modified,
       count(c) AS column_count
```

### 6.5 Glossary Term Interpretations Query

```cypher
// Get all interpretations for a business term
MATCH (term:Entity {entity_type: 'glossary_term'})
WHERE toLower(term.name) = toLower($term)
   OR toLower($term) IN [x IN term.properties.synonyms | toLower(x)]
OPTIONAL MATCH (term)-[:DEFINES|MAPS_TO]->(target:Entity)
RETURN term.canonical_id AS id,
       term.name AS label,
       term.properties.description AS description,
       target.properties.table_name AS table,
       target.name AS column,
       term.properties.sql_expression AS sql_expression,
       term.properties.confidence AS confidence,
       term.properties.preferred_by_roles AS preferred_by_roles
```

### 6.6 Co-occurrence Query

```cypher
// Get co-occurrence score between tables from usage
MATCH (t1:Entity {entity_type: 'table', name: $table1})
MATCH (t2:Entity {entity_type: 'table', name: $table2})
OPTIONAL MATCH (t1)-[r:QUERIED_TOGETHER]-(t2)
RETURN CASE
  WHEN r IS NOT NULL THEN r.co_occurrence_ratio
  ELSE 0.0
END AS co_occurrence
```

---

## 7. Testing Strategy

### 7.1 Unit Tests

**Test Coverage Target:** 90%+

#### SQL Parser Tests
```python
# tests/unit/api/services/sql_assistant/test_sql_parser.py

class TestSqlParserService:
    """Unit tests for SQL parsing."""

    async def test_parse_simple_select(self):
        """Test parsing a simple SELECT statement."""
        service = SqlParserService()
        result = await service.parse("SELECT * FROM users")

        assert len(result.detected_tables) == 1
        assert result.detected_tables[0].name == "users"
        assert result.is_valid

    async def test_parse_with_aliases(self):
        """Test parsing with table aliases."""
        service = SqlParserService()
        result = await service.parse("SELECT u.name FROM users u")

        assert result.detected_tables[0].alias == "u"
        assert result.detected_columns[0].table_ref == "u"

    async def test_detect_incomplete_join(self):
        """Test detection of incomplete JOIN ON clause."""
        service = SqlParserService()
        result = await service.parse("SELECT * FROM orders o JOIN customers c ON")

        assert len(result.incomplete_clauses) == 1
        assert result.incomplete_clauses[0].type == "JOIN_ON"

    async def test_detect_ambiguous_terms(self):
        """Test detection of ambiguous business terms."""
        service = SqlParserService()
        result = await service.parse("SELECT SUM(revenue) FROM orders")

        assert "revenue" in result.ambiguous_terms

    async def test_syntax_error_detection(self):
        """Test detection of syntax errors."""
        service = SqlParserService()
        result = await service.parse("SELEC * FROM users")  # Typo

        assert not result.is_valid
        assert len(result.syntax_errors) > 0
```

#### Table Scorer Tests
```python
# tests/unit/api/services/sql_assistant/test_table_scorer.py

class TestTableScorerService:
    """Unit tests for table scoring."""

    @pytest.fixture
    def mock_graph_client(self):
        client = MagicMock()
        client.search_tables = AsyncMock(return_value=[
            {"table_id": "t1", "table_name": "orders", "columns": ["id", "revenue"]},
            {"table_id": "t2", "table_name": "customers", "columns": ["id", "name"]}
        ])
        return client

    async def test_score_name_match(self, mock_graph_client):
        """Test scoring boost for name match."""
        service = TableScorerService(mock_graph_client, MagicMock())

        sql_analysis = SqlAnalysisResult(
            detected_tables=[DetectedTable(name="orders")],
            detected_columns=[],
            incomplete_clauses=[],
            ambiguous_terms=[],
            syntax_errors=[],
            is_valid=True
        )

        suggestions = await service.suggest(sql_analysis, None, SqlAssistantOptions())

        # Orders should be ranked first due to name match
        assert suggestions[0].table_name == "orders"
        assert "Exact name match" in suggestions[0].reasons[0]

    async def test_role_preference_boost(self, mock_graph_client):
        """Test scoring boost for role preference."""
        mock_graph_client.get_role_preferences = AsyncMock(return_value=[
            {"table_name": "customers"}
        ])

        service = TableScorerService(mock_graph_client, MagicMock())
        # ... test role-based scoring
```

#### Disambiguator Tests
```python
# tests/unit/api/services/sql_assistant/test_disambiguator.py

class TestDisambiguatorService:
    """Unit tests for term disambiguation."""

    @pytest.fixture
    def mock_glossary_client(self):
        client = MagicMock()
        client.get_term_interpretations = AsyncMock(return_value=[
            {
                "id": "gross_revenue",
                "label": "Gross Revenue",
                "description": "Total revenue before deductions",
                "table": "orders",
                "column": "revenue",
                "sql_expression": "SUM(revenue)",
                "preferred_by_roles": ["SALES"]
            },
            {
                "id": "net_revenue",
                "label": "Net Revenue",
                "description": "Revenue after refunds",
                "table": "orders",
                "column": "net_revenue",
                "sql_expression": "SUM(revenue - refunds)",
                "preferred_by_roles": ["FINANCE"]
            }
        ])
        return client

    async def test_disambiguate_with_role(self, mock_glossary_client):
        """Test disambiguation with role preference."""
        service = DisambiguatorService(mock_glossary_client)

        result = await service.disambiguate("revenue", UserRole.SALES)

        assert result.requires_disambiguation
        assert len(result.interpretations) == 2
        assert result.role_default.interpretation_id == "gross_revenue"

    async def test_disambiguate_marks_role_default(self, mock_glossary_client):
        """Test that role default is marked in interpretations."""
        service = DisambiguatorService(mock_glossary_client)

        result = await service.disambiguate("revenue", UserRole.FINANCE)

        finance_interp = next(i for i in result.interpretations if i.id == "net_revenue")
        assert finance_interp.is_role_default
```

### 7.2 Integration Tests

```python
# tests/integration/api/test_sql_assistant_api.py

class TestSqlAssistantAPI:
    """Integration tests for SQL Assistant API endpoints."""

    @pytest.fixture
    def client(self):
        """Create test client with real dependencies."""
        from nl2sql_service.main import app
        return TestClient(app)

    def test_analyze_endpoint_full_response(self, client):
        """Test unified analyze endpoint returns all components."""
        response = client.post("/api/v1/sql-assistant/analyze", json={
            "sql": "SELECT c.name, SUM(revenue) FROM orders o JOIN customers c ON",
            "role": "SALES",
            "include": ["tables", "joins", "security", "performance", "disambiguation"]
        })

        assert response.status_code == 200
        data = response.json()

        assert "sql_analysis" in data
        assert "table_suggestions" in data
        assert "join_suggestions" in data
        assert "security_warnings" in data
        assert "performance_warnings" in data
        assert "disambiguations" in data

    def test_analyze_endpoint_selective_include(self, client):
        """Test that include parameter filters response."""
        response = client.post("/api/v1/sql-assistant/analyze", json={
            "sql": "SELECT * FROM orders",
            "include": ["tables"]
        })

        data = response.json()
        assert data["table_suggestions"] is not None
        assert data["security_warnings"] is None  # Not requested

    def test_disambiguate_endpoint(self, client):
        """Test standalone disambiguation endpoint."""
        response = client.post("/api/v1/sql-assistant/disambiguate", json={
            "term": "revenue",
            "role": "FINANCE"
        })

        assert response.status_code == 200
        data = response.json()
        assert data["term"] == "revenue"
        assert len(data["interpretations"]) > 0

    def test_response_time_under_500ms(self, client):
        """Test that response time is acceptable."""
        import time

        start = time.time()
        response = client.post("/api/v1/sql-assistant/analyze", json={
            "sql": "SELECT * FROM orders o JOIN customers c ON o.customer_id = c.id",
            "include": ["tables", "joins", "security", "performance"]
        })
        elapsed = (time.time() - start) * 1000

        assert response.status_code == 200
        assert elapsed < 500, f"Response took {elapsed}ms, expected < 500ms"
```

### 7.3 Test Data Requirements

**Graph Test Data:**
- 10+ tables with metadata (row_count, columns, PII tags)
- 5+ glossary terms with multiple interpretations
- Foreign key relationships between tables
- Usage statistics with co-occurrence data
- Role preferences configuration

**Test Fixtures Location:** `tests/fixtures/sql_assistant/`

---

## 8. Success Criteria

### 8.1 Functional Criteria

| Criterion | Target | Validation Method |
|-----------|--------|-------------------|
| SQL parsing accuracy | 95%+ for valid SQL | Unit tests with 50+ SQL samples |
| Table suggestion relevance | 80%+ of top-3 are relevant | Manual review of 20 scenarios |
| Join suggestion accuracy | 90%+ for FK-based joins | Integration tests |
| PII detection recall | 95%+ (no missed PII) | Test with known PII columns |
| Disambiguation coverage | 90%+ of business terms | Glossary integration tests |

### 8.2 Performance Criteria

| Criterion | Target | Validation Method |
|-----------|--------|-------------------|
| P50 response time | < 200ms | Load test with 100 requests |
| P95 response time | < 500ms | Load test with 100 requests |
| P99 response time | < 1000ms | Load test with 100 requests |
| Concurrent users | 100+ without degradation | Load test |
| Memory usage | < 500MB per instance | Monitoring under load |

### 8.3 Quality Criteria

| Criterion | Target | Validation Method |
|-----------|--------|-------------------|
| Unit test coverage | 90%+ | pytest-cov report |
| Integration test coverage | 100% of endpoints | API test suite |
| Zero critical bugs | 0 P0/P1 bugs at launch | Bug triage |
| Documentation | 100% endpoint coverage | OpenAPI spec review |

---

## 9. Implementation Plan

### 9.1 Phase Breakdown

| Phase | Scope | Deliverables |
|-------|-------|--------------|
| **Phase A** (Days 1-3) | Foundation | Models, router structure, SQL parser service |
| **Phase B** (Days 4-6) | Core Suggestions | Table scorer, join finder services |
| **Phase C** (Days 7-8) | Warnings | Security checker, performance analyzer |
| **Phase D** (Days 9-10) | Intelligence | Disambiguator with LLM integration |
| **Phase E** (Days 11-12) | Integration | Orchestrator, unified endpoint, session |
| **Phase F** (Days 13-15) | Polish | Testing, documentation, demo integration |

### 9.2 Detailed Tasks

#### Phase A: Foundation (Days 1-3)
- [ ] Create `nl2sql_service/api/models/sql_assistant/` directory structure
- [ ] Implement request models (`requests.py`)
- [ ] Implement response models (`responses.py`)
- [ ] Create router stubs for all endpoints
- [ ] Implement `SqlParserService` with sqlglot
- [ ] Write unit tests for SQL parser
- [ ] Register routers in main app

#### Phase B: Core Suggestions (Days 4-6)
- [ ] Implement `TableScorerService`
- [ ] Create graph client methods for table search
- [ ] Implement scoring algorithm with weights
- [ ] Implement `JoinFinderService`
- [ ] Create graph queries for join path discovery
- [ ] Write unit tests for scoring and joins
- [ ] Integration test for table suggestions

#### Phase C: Warnings (Days 7-8)
- [ ] Implement `SecurityCheckerService`
- [ ] Create graph queries for PII column lookup
- [ ] Implement auto-fix SQL generation
- [ ] Implement `PerfAnalyzerService`
- [ ] Create graph queries for table statistics
- [ ] Write unit tests for warnings
- [ ] Integration test for security/perf warnings

#### Phase D: Intelligence (Days 9-10)
- [ ] Implement `DisambiguatorService`
- [ ] Create graph queries for glossary lookup
- [ ] Implement role preference logic
- [ ] Add optional LLM integration for context-aware selection
- [ ] Write unit tests for disambiguation
- [ ] Integration test for disambiguation API

#### Phase E: Integration (Days 11-12)
- [ ] Implement `SqlAssistantOrchestrator`
- [ ] Create unified `/analyze` endpoint
- [ ] Implement parallel execution of components
- [ ] Add session role management
- [ ] Implement request/response logging
- [ ] End-to-end integration tests

#### Phase F: Polish (Days 13-15)
- [ ] Performance optimization (caching, query tuning)
- [ ] Load testing and bottleneck fixes
- [ ] Update demo to use new APIs
- [ ] API documentation (OpenAPI descriptions)
- [ ] Create ADR for key decisions
- [ ] Final review and bug fixes

### 9.3 Dependencies

```
Phase A ──┬── Phase B ──┬── Phase E ── Phase F
          │             │
          └── Phase C ──┤
          │             │
          └── Phase D ──┘
```

- Phase B, C, D can run in parallel after Phase A
- Phase E requires B, C, D completion
- Phase F requires Phase E completion

---

## 10. Assumptions

### 10.1 Data Assumptions

| ID | Assumption | Impact if False |
|----|------------|-----------------|
| A-1 | Tables in graph have `row_count` property | Performance warnings won't work; need to add table stats extraction |
| A-2 | Columns have `is_pii` or PII-related tags | Security warnings won't work; need PII tagging process |
| A-3 | **UPDATED:** Glossary terms exist in Ontology Editor with DEFINES relationships to physical columns | Disambiguation returns terms without SQL mappings; fallback to column name only |
| A-4 | Foreign key relationships exist in graph | Join suggestions limited to inference; need FK extraction |
| A-5 | Usage statistics (query_frequency, co_occurrence) available | Suggestions less accurate; need usage extractor |
| A-6 | **UPDATED:** Role preferences are defined in ROLE_PREFERENCES config (can be overridden via config file or session) | Role-based defaults fall back to first match |

**Note on A-3 (Ontology Integration):**
The Ontology Editor (`/api/v1/ontology/*`) provides term definitions but does NOT store:
- `sql_expression` - Inferred by `OntologyGlossaryAdapter` from column data type
- `preferred_by_roles` - Stored in `ROLE_PREFERENCES` config, not in OntologyTerm

The `OntologyGlossaryAdapter` bridges this gap by:
1. Querying `OntologyTerm` entities from Ontology API
2. Following `DEFINES` relationships to get physical column/table mappings
3. Inferring SQL expressions based on column type and term semantics
4. Looking up role preferences from configuration

### 10.2 Technical Assumptions

| ID | Assumption | Impact if False |
|----|------------|-----------------|
| A-7 | sqlglot supports BigQuery dialect adequately | May need custom parser or different library |
| A-8 | Graph API response time < 100ms for most queries | May need caching layer or query optimization |
| A-9 | Gemini API available for LLM disambiguation | LLM features disabled; rule-based only |
| A-10 | Session management infrastructure exists | Need to build session handling from scratch |
| A-11 | **NEW:** Ontology Editor API (`/api/v1/ontology/*`) is deployed and accessible | Disambiguation falls back to legacy glossary API or returns empty results |
| A-12 | **NEW:** DEFINES relationships exist between OntologyTerms and physical columns | SQL expressions cannot be inferred; return term without mapping |

### 10.3 User Assumptions

| ID | Assumption | Impact if False |
|----|------------|-----------------|
| A-13 | Users have a defined role in their session | Role-based features require explicit role passing |
| A-14 | Users write SQL in supported dialects | May see parsing errors for unsupported syntax |
| A-15 | Users expect < 500ms response time | May need aggressive optimization or async patterns |

---

## 11. Decisions

### 11.1 Key Architectural Decisions

#### D-1: Extend NL2SQL Service vs New Microservice

**Decision:** Extend NL2SQL service with new routers

**Context:**
- Options: (a) New microservice, (b) Extend NL2SQL, (c) Extend Knowledge Graph API

**Rationale:**
- NL2SQL already has SQL-focused infrastructure (Gemini client, BigQuery validation)
- Session management already implemented
- Avoids new deployment complexity
- Shares config and dependency injection patterns

**Consequences:**
- (+) Faster implementation, code reuse
- (+) Single service for all SQL assistance
- (-) NL2SQL service grows larger
- (-) May need to split later if it grows too large

#### D-2: Individual Endpoints + Unified Endpoint

**Decision:** Provide both individual endpoints and a unified `/analyze` endpoint

**Context:**
- Options: (a) Unified only, (b) Individual only, (c) Both

**Rationale:**
- Unified endpoint optimizes for common case (single request for all analysis)
- Individual endpoints allow granular control and custom orchestration
- Different clients have different needs

**Consequences:**
- (+) Flexibility for different use cases
- (+) Easier testing of individual components
- (-) More endpoints to maintain
- (-) Slight code duplication in routers

#### D-3: sqlglot for SQL Parsing

**Decision:** Use sqlglot library for SQL parsing

**Context:**
- Options: (a) sqlglot, (b) sqlparse, (c) Custom regex, (d) LLM-based

**Rationale:**
- sqlglot supports multiple dialects including BigQuery
- Provides AST for structured analysis
- Well-maintained, active community
- Faster than LLM-based parsing

**Consequences:**
- (+) Reliable parsing for valid SQL
- (+) Sub-millisecond parsing time
- (-) May not handle all edge cases
- (-) Incomplete SQL requires fallback logic

#### D-4: Hybrid LLM Strategy for Disambiguation

**Decision:** Rule-based disambiguation by default, LLM optional via flag

**Context:**
- Options: (a) Always LLM, (b) Never LLM, (c) Hybrid

**Rationale:**
- Rule-based is fast and predictable (< 50ms)
- LLM adds 1-2 seconds latency
- Role-based rules handle 80%+ of cases
- LLM valuable for complex context

**Consequences:**
- (+) Fast default experience
- (+) LLM available when needed
- (-) Two code paths to maintain
- (-) LLM results may differ from rule-based

#### D-5: Session-Scoped Role Management

**Decision:** Role is set per session/workspace, not per request

**Context:**
- User preference from requirements gathering

**Rationale:**
- Users don't want to specify role on every request
- Role typically doesn't change within a session
- Reduces request payload size
- Allows role inheritance in UI

**Consequences:**
- (+) Simpler API for common case
- (+) Role persists across requests
- (-) Requires session state management
- (-) Role switch requires explicit action

---

## 12. Appendices

### 12.1 SQL Dialect Support Matrix

| Feature | BigQuery | ANSI SQL | PostgreSQL | MySQL |
|---------|----------|----------|------------|-------|
| Basic SELECT | ✅ | ✅ | ✅ | ✅ |
| Aliases | ✅ | ✅ | ✅ | ✅ |
| JOINs | ✅ | ✅ | ✅ | ✅ |
| CTEs | ✅ | ✅ | ✅ | ✅ |
| Window functions | ✅ | ✅ | ✅ | ✅ |
| STRUCT/ARRAY | ✅ | ❌ | ❌ | ❌ |
| UNNEST | ✅ | ❌ | ❌ | ❌ |

### 12.2 PII Type Mappings

| PII Type | Detection Pattern | Auto-Fix Template |
|----------|-------------------|-------------------|
| PERSONAL_NAME | `name`, `full_name`, `first_name`, `last_name` | `SUBSTR(col, 1, 1) \|\| '***'` |
| EMAIL | `email`, `email_address` | `SHA256(col)` |
| PHONE | `phone`, `phone_number`, `mobile` | `'***-***-' \|\| RIGHT(col, 4)` |
| SSN | `ssn`, `social_security` | `'***-**-' \|\| RIGHT(col, 4)` |
| ADDRESS | `address`, `street_address` | `SPLIT(col, ',')[0] \|\| ', ***'` |
| CREDIT_CARD | `credit_card`, `card_number` | `'****-****-****-' \|\| RIGHT(col, 4)` |
| DATE_OF_BIRTH | `dob`, `date_of_birth`, `birth_date` | `DATE_TRUNC(col, YEAR)` |

### 12.3 Role Preference Defaults

| Term | SALES | FINANCE | MARKETING | OPERATIONS | PRODUCT |
|------|-------|---------|-----------|------------|---------|
| revenue | Gross Revenue | Net Revenue | Attributed Revenue | Fulfilled Revenue | Product Revenue |
| customer | Active Customer | Paying Customer | Acquired Customer | Serviced Customer | Active User |
| profit | Gross Profit | Net Profit | Campaign ROI | - | - |
| cost | COGS | Operating Cost | CAC | Fulfillment Cost | Development Cost |
| active | Active (30d) | Active (paying) | Active (engaged) | Active (orders) | DAU |

### 12.4 Error Codes

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `INVALID_SQL` | 400 | SQL could not be parsed |
| `INVALID_DIALECT` | 400 | Unsupported SQL dialect |
| `ROLE_NOT_SET` | 400 | Role required but not provided |
| `SESSION_NOT_FOUND` | 404 | Session ID not found |
| `TABLE_NOT_FOUND` | 404 | Referenced table not in graph |
| `GLOSSARY_EMPTY` | 404 | No glossary entries for term |
| `GRAPH_ERROR` | 500 | Knowledge Graph API error |
| `LLM_ERROR` | 500 | Gemini API error |
| `TIMEOUT` | 504 | Request exceeded timeout |

### 12.5 OpenAPI Specification Reference

Full OpenAPI spec will be auto-generated from Pydantic models. Key documentation points:

- All endpoints under `/api/v1/sql-assistant/`
- Request/response examples for each endpoint
- Error response schemas
- Authentication requirements (if applicable)

---

## Revision History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-01-29 | Knowledge Extraction Team | Initial TDD |
| 1.1 | 2026-01-29 | Knowledge Extraction Team | Ontology Editor integration: Added OntologyGlossaryAdapter, updated DisambiguatorService to use adapter pattern, clarified assumptions A-3 and A-6, added constraints C-7 and C-8 |

---

*End of Technical Design Document*
