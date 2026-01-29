# ADR-012: SQL Assistant API Architecture

**Status:** Proposed
**Date:** 2026-01-29
**Participants:** Knowledge Extraction Team
**Related TDD:** SQL_ASSISTANT_API_TDD.md

---

## Context

The SQL Assistant demos (`demo-sql-assistant.html`) simulate sophisticated features client-side with mock data:
- Table suggestions based on SQL context
- PII/security warnings
- Performance warnings
- Role-aware business term disambiguation
- Join path discovery

These features need production APIs backed by the knowledge graph. This ADR documents the key architectural decisions for implementing these APIs.

---

## Decision 1: Deployment Location

### Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **A: New Microservice** | Clean separation, independent scaling | New deployment, no code reuse |
| **B: Extend NL2SQL Service** | Code reuse (Gemini, BigQuery, sessions), SQL-focused | Service grows larger |
| **C: Extend Knowledge Graph API** | Direct graph access | Mixing concerns, no LLM access |

### Decision

**Option B: Extend NL2SQL Service**

### Rationale

- NL2SQL already has SQL-focused infrastructure (Gemini client for LLM disambiguation, BigQuery client for validation)
- Session management already implemented
- Reuses dependency injection patterns
- Avoids new deployment complexity
- Natural fit: both are "SQL assistance" features

### Consequences

- (+) Faster implementation through code reuse
- (+) Single service for all SQL assistance capabilities
- (+) Shared session/context management
- (-) NL2SQL service grows larger (monitor for future split)
- (-) Tighter coupling between NL2SQL and SQL Assistant features

---

## Decision 2: API Design - Individual + Unified Endpoints

### Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **A: Unified Only** | Single request, simpler client | No granular control |
| **B: Individual Only** | Maximum flexibility | Multiple round-trips |
| **C: Both Individual + Unified** | Best of both, flexibility | More endpoints to maintain |

### Decision

**Option C: Both Individual and Unified Endpoints**

### Rationale

- Unified endpoint (`/analyze`) optimizes for common case (IDE integration, real-time assistance)
- Individual endpoints (`/suggest/tables`, `/analyze/security`, etc.) allow:
  - Clients to build custom orchestration
  - Easier testing and debugging
  - Selective feature usage
- Different integration patterns need different APIs

### Consequences

- (+) Flexibility for various client needs
- (+) Easier unit testing of components
- (+) Can evolve individual endpoints independently
- (-) More endpoints to document and maintain
- (-) Slight code duplication in router layer

---

## Decision 3: SQL Parsing Library

### Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **A: sqlglot** | Multi-dialect, AST access, active maintenance | May not handle all BigQuery edge cases |
| **B: sqlparse** | Simple, lightweight | No AST, limited dialect support |
| **C: Custom regex** | Full control | Fragile, maintenance burden |
| **D: LLM-based** | Handles any syntax | Slow (1-2s), expensive, non-deterministic |

### Decision

**Option A: sqlglot with regex fallback for incomplete SQL**

### Rationale

- sqlglot supports BigQuery dialect
- Provides proper AST for structured analysis
- Fast (sub-millisecond parsing)
- Well-maintained with active community
- Regex fallback handles typing scenarios where SQL is incomplete

### Consequences

- (+) Reliable parsing for valid SQL
- (+) Fast performance
- (+) Structured access to tables, columns, joins
- (-) May not handle all BigQuery-specific syntax (STRUCT, nested queries)
- (-) Incomplete SQL requires fallback logic

---

## Decision 4: LLM Strategy for Disambiguation

### Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **A: Always LLM** | Most intelligent, context-aware | Slow (1-2s), expensive, unpredictable |
| **B: Never LLM** | Fast, predictable | May miss nuanced context |
| **C: Hybrid (rules default, LLM opt-in)** | Fast default, smart when needed | Two code paths |

### Decision

**Option C: Hybrid - Rule-based by default, LLM opt-in via flag**

### Rationale

- Rule-based role preferences handle 80%+ of cases
- Response time is critical for real-time assistance (< 500ms target)
- LLM adds 1-2 seconds latency
- Users who want smarter disambiguation can opt-in (`use_llm: true`)

### Consequences

- (+) Fast default experience (< 100ms for disambiguation)
- (+) LLM available for complex cases
- (+) Predictable behavior by default
- (-) Two code paths to maintain and test
- (-) LLM results may differ from rule-based (user confusion)

---

## Decision 5: Role Management Scope

### Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **A: Per-request explicit** | Stateless, simple | Verbose, repetitive |
| **B: From user authentication** | Automatic, secure | Requires auth integration |
| **C: Session/workspace scoped** | Set once, persists | Requires session state |

### Decision

**Option C: Session/workspace scoped**

### Rationale

- Based on user requirements gathering
- Users don't want to specify role on every request
- Role typically doesn't change within a working session
- Still allows per-request override if needed

### Consequences

- (+) Simpler API for common case
- (+) Role persists across requests
- (+) Can override per-request when needed
- (-) Requires session state management
- (-) Role switch requires explicit API call

---

## Decision 6: Response Time Target

### Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **A: < 100ms** | Instant feel | Requires aggressive caching, limits features |
| **B: 200-500ms** | Moderate processing OK | Noticeable but acceptable |
| **C: > 500ms** | Full analysis possible | Poor UX for real-time |

### Decision

**Option B: 200-500ms (P95 < 500ms, P99 < 1000ms)**

### Rationale

- Based on user requirements gathering
- Standard REST API latency is acceptable
- Allows moderate server-side processing
- Enables graph queries without aggressive caching
- Still fast enough for real-time autocomplete

### Consequences

- (+) Can perform meaningful analysis
- (+) Standard REST patterns work
- (+) No complex caching required for MVP
- (-) Not instant like local autocomplete
- (-) May need optimization if queries grow complex

---

## Decision 7: Data Prerequisites Strategy

### Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **A: Assume data exists** | Simpler implementation | Silent failures, confusing UX |
| **B: Include admin APIs** | Self-contained, complete | Larger scope, longer timeline |
| **C: Auto-infer + admin** | Smart defaults, configurable | Complex, potential false positives |

### Decision

**Option A: Assume data exists (with validation warnings)**

### Rationale

- Based on user requirements gathering
- Extraction plugins should populate metadata
- Keeps SQL Assistant API focused on its purpose
- Add validation layer to warn when data is missing (per critical analysis)

### Consequences

- (+) Focused scope, faster implementation
- (+) Clear separation of concerns
- (-) Dependent on extraction pipeline quality
- (-) Features fail without prerequisite data
- (Mitigated) Add data readiness validation endpoint

---

## Summary of Decisions

| # | Decision Area | Choice |
|---|---------------|--------|
| 1 | Deployment | Extend NL2SQL Service |
| 2 | API Design | Individual + Unified endpoints |
| 3 | SQL Parsing | sqlglot with regex fallback |
| 4 | LLM Strategy | Hybrid (rules default, LLM opt-in) |
| 5 | Role Management | Session/workspace scoped |
| 6 | Response Time | 200-500ms target |
| 7 | Data Prerequisites | Assume exists + validation warnings |

---

## References

- SQL_ASSISTANT_API_TDD.md - Full technical design
- SQL_ASSISTANT_API_CRITICAL_ANALYSIS.md - Risk analysis
- NL2SQL_MICROSERVICE_TDD.md - Existing NL2SQL architecture

---

*End of ADR*
