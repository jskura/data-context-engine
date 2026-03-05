# UX Specification: BigQuery SQL Context Side Panel

**Status:** V1 Implemented (2026-03-05)
**Parent PRD:** `docs/design/CHROME_PLUGIN_PRD.md`
**Parent TDD:** `docs/tdd/CHROME_PLUGIN_TDD.md`
**Date:** 2026-03-04
**Implementation:** 10 React components in `chrome-plugin/src/sidepanel/components/`

---

## 1. Design Constraints

| Constraint | Value | Source |
|-----------|-------|--------|
| Panel default width | **320px** | Chrome side panel default; resizable by user |
| Minimum usable width | 280px | Below this, cards collapse unreadably |
| Maximum expected width | 480px | User-resized; rare |
| Target latency to first content | <500ms | 300ms debounce + API call |
| Background color match | BQ Console uses `#f8f9fa` (gray-50) | Visual continuity |

**Key implication:** We're designing for a **mobile-width** panel embedded in a desktop context. Every pixel matters. Use [progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/) -- show the minimum useful information at each level, with affordances to go deeper.

---

## 2. Design Principles

### 2.1 Scannable, Not Readable

Users glance at the panel while writing SQL. They don't stop and read paragraphs. Design for **2-second scans**:
- Table name + confidence badge = enough to confirm "right table"
- Join condition in monospace + [Insert] button = enough to act
- Red warning banner = enough to stop and investigate

### 2.2 Three-Tier Progressive Disclosure

```
Tier 1: GLANCE (always visible)
  Table name, confidence dot, 1-line description
  ↓ click to expand

Tier 2: SCAN (expanded card)
  Columns (key/measure/dimension), join suggestions, quality score
  ↓ click "Deep Dive"

Tier 3: DIVE (slide-over panel)
  Full lineage, all columns with stats, example queries, glossary terms
```

This follows [Nielsen Norman's progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/) principle: "Initially display only the few most important options. Offer a larger set of specialized options upon request. Disclose information progressively."

### 2.3 Context-Adaptive Sections

The panel shows different sections based on what's in the SQL:

| SQL state | What panel shows |
|-----------|-----------------|
| Empty editor | Search box + role-based "suggested tables" + recently used |
| Has tables, no JOINs | Table cards + **promoted** join suggestions |
| Has tables + JOINs | Table cards + column suggestions + metrics |
| User searching | Search results (tables, terms, columns mixed) |
| Deep dive open | Full metadata slide-over (covers main panel) |

### 2.4 Action-First Design

The primary user action is **inserting SQL**. Every suggestion should have a clear, one-click action:
- [+ JOIN] button on join suggestions
- [Copy SQL] on metric expressions
- Click table name → insert fully-qualified reference
- Click column → insert `alias.column` reference

---

## 3. Visual Language

### 3.1 Color System

Derived from BQ Console's own palette for visual continuity:

```
Background:      #f8f9fa (gray-50)     -- matches BQ Console background
Card background: #ffffff (white)        -- cards float above
Card border:     #e5e7eb (gray-200)     -- subtle separation
Card hover:      #dbeafe (blue-50)      -- interactive affordance

Confidence dots:
  High (≥0.9):   #16a34a (green-600)   -- "trust this"
  Medium (0.7-0.9): #ca8a04 (yellow-600)  -- "probably right"
  Low (<0.7):    #9ca3af (gray-400)     -- "use with caution"

Quality scores:
  Good (≥0.8):   #16a34a (green-600)
  Fair (0.5-0.8): #ca8a04 (yellow-600)
  Poor (<0.5):   #dc2626 (red-600)

Source badges:
  Foreign key:   #dbeafe bg, #1d4ed8 text (blue)
  Usage pattern: #fef3c7 bg, #92400e text (amber)
  Similarity:    #f3e8ff bg, #7c3aed text (purple)
  Embedding:     #ecfdf5 bg, #065f46 text (emerald)

Column roles:
  Key (PK/FK):   #dbeafe bg, #1d4ed8 text (blue)
  Measure:       #dcfce7 bg, #166534 text (green)
  Dimension:     #fef9c3 bg, #854d0e text (yellow)
  Attribute:     #f3f4f6 bg, #4b5563 text (gray)

Warnings:
  PII detected:  #fef2f2 bg, #dc2626 text (red)
  Stale data:    #fffbeb bg, #d97706 text (amber)

Status indicator:
  Online:        #16a34a (green-600)
  Stale cache:   #ca8a04 (yellow-600)
  Offline:       #dc2626 (red-600)
```

### 3.2 Typography

```
Font family:    system-ui, -apple-system, sans-serif  (matches Chrome/BQ)
Code font:      ui-monospace, 'SF Mono', monospace

Header:         14px semibold (panel title)
Section header: 11px medium uppercase tracking-wide (category labels)
Card title:     13px medium (table/term names)
Card body:      12px regular (descriptions, conditions)
Code/SQL:       11px monospace (join conditions, SQL expressions)
Badge text:     10px medium (confidence, source, role chips)
```

### 3.3 Spacing

```
Panel padding:     12px (px-3)
Card padding:      10px (p-2.5)
Card gap:          8px (space-y-2)
Section gap:       12px (space-y-3)
Badge padding:     2px 6px (px-1.5 py-0.5)
Icon size:         14px (w-3.5 h-3.5)
```

### 3.4 Iconography

Minimal icons, text-first. Use icons only where they save space or add clarity:

| Element | Icon | Purpose |
|---------|------|---------|
| Table | `⊞` or no icon | Table card header |
| Column key | `🔑` (or Key SVG) | Primary/foreign key indicator |
| Warning | `▲` | PII, quality, freshness warnings |
| Quality | `◆` filled/hollow | Quality score indicator |
| External link | `↗` | "View in Graph Explorer" link |
| Copy | clipboard icon | Copy SQL to clipboard |
| Expand/collapse | `▸` / `▾` | Disclosure triangles on cards |

---

## 4. Panel States & Wireframes

### 4.1 Empty State (No SQL Detected)

Shows when the editor is empty or the plugin just loaded.

```
┌──────────────────────────────────┐
│ ● SQL Context        [Data ▾]   │  ← status dot + role selector
├──────────────────────────────────┤
│ ┌──────────────────────────────┐ │
│ │ 🔍 Search tables, terms...  │ │  ← search box (always visible)
│ └──────────────────────────────┘ │
│                                  │
│ SUGGESTED FOR YOU                │  ← role-based suggestions
│ ┌──────────────────────────────┐ │
│ │ fct_orders          ● 0.95  │ │  ← top tables for role
│ │ Revenue fact table           │ │
│ ├──────────────────────────────┤ │
│ │ dim_customers       ● 0.92  │ │
│ │ Customer dimension           │ │
│ ├──────────────────────────────┤ │
│ │ fct_mrr             ● 0.88  │ │
│ │ Monthly recurring revenue    │ │
│ └──────────────────────────────┘ │
│                                  │
│ RECENTLY USED                    │
│ ┌──────────────────────────────┐ │
│ │ stg_orders                   │ │
│ │ Used 2 hours ago             │ │
│ └──────────────────────────────┘ │
│                                  │
│  Start typing SQL to see         │
│  table context and suggestions   │
│                                  │
└──────────────────────────────────┘
```

### 4.2 Active State (Tables Detected in SQL)

The primary state. Tables from the SQL are shown with joins and columns.

```
┌──────────────────────────────────┐
│ ● SQL Context        [Sales ▾]  │
├──────────────────────────────────┤
│ ┌──────────────────────────────┐ │
│ │ 🔍 Search tables, terms...  │ │
│ └──────────────────────────────┘ │
│                                  │
│ ACTIVE TABLES (2)                │
│ ┌──────────────────────────────┐ │
│ │ ▾ customers         ● 0.95  │ │  ← expanded by default
│ │   Customer master data       │ │
│ │   1.2M rows · Quality 94%   │ │
│ │ ┌────────────────────┐      │ │
│ │ │ Key  customer_id   │      │ │  ← top 3 columns
│ │ │ Dim  name          │      │ │     with role badges
│ │ │ Dim  segment       │      │ │
│ │ │ +8 more columns    │      │ │
│ │ └────────────────────┘      │ │
│ │ [Deep Dive ↗]               │ │
│ ├──────────────────────────────┤ │
│ │ ▸ orders            ● 0.92  │ │  ← collapsed
│ │   5.4M rows · Quality 91%   │ │
│ └──────────────────────────────┘ │
│                                  │
│ SUGGESTED JOINS                  │  ← highest-value section
│ ┌──────────────────────────────┐ │
│ │ products           95%  FK  │ │
│ │ orders.product_id =         │ │
│ │ products.id                 │ │
│ │                    [+ JOIN] │ │  ← primary action button
│ ├──────────────────────────────┤ │
│ │ subscriptions      72% USG  │ │
│ │ customers.id =              │ │
│ │ subscriptions.customer_id   │ │
│ │                    [+ JOIN] │ │
│ └──────────────────────────────┘ │
│                                  │
│ METRICS                          │
│ ┌──────────────────────────────┐ │
│ │ "revenue"          Governed │ │
│ │ SUM(orders.amount)          │ │
│ │ WHERE status='completed'    │ │
│ │               [Copy SQL 📋] │ │
│ └──────────────────────────────┘ │
│                                  │
│ ▲ orders.customer_email has PII  │  ← warning banner
│                                  │
└──────────────────────────────────┘
```

### 4.3 Loading State (Skeleton)

When a new table is detected and the API is being called. Shows structure immediately, data fills in.

```
┌──────────────────────────────────┐
│ ● SQL Context        [Sales ▾]  │
├──────────────────────────────────┤
│ ┌──────────────────────────────┐ │
│ │ 🔍 Search tables, terms...  │ │
│ └──────────────────────────────┘ │
│                                  │
│ ACTIVE TABLES (1)                │
│ ┌──────────────────────────────┐ │
│ │ ▾ customers         ● 0.95  │ │  ← real data (cached)
│ │   Customer master data       │ │
│ │   1.2M rows · Quality 94%   │ │
│ ├──────────────────────────────┤ │
│ │ ▸ ████████████      ●       │ │  ← skeleton (loading)
│ │   ████████ ████ · ████ ██%  │ │
│ └──────────────────────────────┘ │
│                                  │
│ SUGGESTED JOINS                  │
│ ┌──────────────────────────────┐ │
│ │ ████████████   ██%  ███     │ │  ← skeleton
│ │ ██████████████████████      │ │
│ │                    [+ JOIN] │ │  ← button visible but disabled
│ └──────────────────────────────┘ │
│                                  │
│ ⟳ Fetching context for orders... │
│                                  │
└──────────────────────────────────┘
```

### 4.4 Search Results State

When the user types in the search box.

```
┌──────────────────────────────────┐
│ ● SQL Context        [Sales ▾]  │
├──────────────────────────────────┤
│ ┌──────────────────────────────┐ │
│ │ revenue                   ✕ │ │  ← active search
│ └──────────────────────────────┘ │
│                                  │
│ GLOSSARY TERMS (2)               │
│ ┌──────────────────────────────┐ │
│ │ Revenue             ● 1.00  │ │
│ │ = SUM(orders.amount)        │ │
│ │   WHERE status='completed'  │ │
│ │ Finance · Governed          │ │
│ │               [Copy SQL 📋] │ │
│ ├──────────────────────────────┤ │
│ │ Gross Revenue       ● 0.85  │ │
│ │ = SUM(orders.amount)        │ │
│ │ Finance                     │ │
│ │               [Copy SQL 📋] │ │
│ └──────────────────────────────┘ │
│                                  │
│ TABLES (3)                       │
│ ┌──────────────────────────────┐ │
│ │ fct_revenue         ● 0.88  │ │
│ │ Revenue fact table, daily    │ │
│ │ 2.1M rows · Quality 96%     │ │
│ ├──────────────────────────────┤ │
│ │ mart_revenue_summary ● 0.72 │ │
│ │ Weekly revenue rollup        │ │
│ │ 12K rows · Quality 89%      │ │
│ ├──────────────────────────────┤ │
│ │ stg_revenue_raw     ● 0.65  │ │
│ │ Raw revenue staging          │ │
│ │ 8.3M rows · Quality 78%     │ │
│ └──────────────────────────────┘ │
│                                  │
│ 5 results in 89ms                │
└──────────────────────────────────┘
```

### 4.5 Deep Dive State (Slide-Over)

Full metadata view. Slides in from the right, covering the main panel. Back arrow to return.

```
┌──────────────────────────────────┐
│ ← Back          customers       │
├──────────────────────────────────┤
│                                  │
│ Customer master data             │
│ 1,234,567 rows · Updated 2h ago │
│ Quality: 94% ◆◆◆◆◇              │
│                                  │
│ ──────────────────────────────── │
│                                  │
│ COLUMNS (12)                     │
│ ┌──────────────────────────────┐ │
│ │ 🔑 customer_id    INT64     │ │
│ │    Primary key               │ │
│ ├──────────────────────────────┤ │
│ │ 🔑 segment_id     INT64     │ │
│ │    → segments.id   FK       │ │
│ ├──────────────────────────────┤ │
│ │ Msr lifetime_value FLOAT64  │ │
│ │    "Customer Lifetime Value" │ │
│ │    SUM, avg: $1,247          │ │
│ ├──────────────────────────────┤ │
│ │ Dim name           STRING   │ │
│ │    1.2M distinct             │ │
│ ├──────────────────────────────┤ │
│ │ Dim segment        STRING   │ │
│ │    Enterprise, SMB, Startup  │ │
│ ├──────────────────────────────┤ │
│ │ Dim region         STRING   │ │
│ │    AMER, EMEA, APAC          │ │
│ ├──────────────────────────────┤ │
│ │ ▲ email           STRING    │ │
│ │    PII detected              │ │
│ │    ... +5 more               │ │
│ └──────────────────────────────┘ │
│                                  │
│ LINEAGE                          │
│ stg_customers                    │
│   └→ int_customers_enriched      │
│       └→ customers  ← you are   │
│           └→ mart_customer_360   │
│                                  │
│ BUSINESS TERMS                   │
│ ┌──────────────────────────────┐ │
│ │ Customer Lifetime Value      │ │
│ │ → lifetime_value column      │ │
│ ├──────────────────────────────┤ │
│ │ Customer Segment             │ │
│ │ → segment column             │ │
│ └──────────────────────────────┘ │
│                                  │
│ EXAMPLE QUERIES                  │
│ ┌──────────────────────────────┐ │
│ │ Revenue by segment           │ │
│ │ SELECT segment,              │ │
│ │   SUM(lifetime_value)        │ │
│ │ FROM customers               │ │
│ │ GROUP BY segment             │ │
│ │              [Insert Query]  │ │
│ └──────────────────────────────┘ │
│                                  │
│ [View in Graph Explorer ↗]      │
│                                  │
└──────────────────────────────────┘
```

### 4.6 Offline / Degraded State

```
┌──────────────────────────────────┐
│ ◉ SQL Context (cached) [Data ▾] │  ← yellow dot + "cached" label
├──────────────────────────────────┤
│ ┌──────────────────────────────┐ │
│ │ 🔍 Search tables, terms...  │ │
│ └──────────────────────────────┘ │
│                                  │
│ ┌──────────────────────────────┐ │
│ │ ⚠ Graph API unreachable.    │ │  ← warning banner
│ │ Showing cached data from     │ │
│ │ 5 minutes ago.               │ │
│ │               [Retry Now]    │ │
│ └──────────────────────────────┘ │
│                                  │
│ ACTIVE TABLES (2)                │  ← cached data still shows
│ ┌──────────────────────────────┐ │
│ │ ▾ customers         ● 0.95  │ │
│ │   Customer master data       │ │
│ │   1.2M rows · Quality 94%   │ │
│ └──────────────────────────────┘ │
│                                  │
│ SUGGESTED JOINS                  │
│ ┌──────────────────────────────┐ │
│ │ products           95%  FK  │ │
│ │ orders.product_id =         │ │
│ │ products.id                 │ │
│ │                    [+ JOIN] │ │  ← still works (inserts SQL)
│ └──────────────────────────────┘ │
│                                  │
└──────────────────────────────────┘
```

---

## 5. Component Specifications

### 5.1 Table Card (Collapsed)

The most frequently seen element. Must convey identity + trust at a glance.

```
┌──────────────────────────────────────┐
│ ▸ customers               ● 0.95    │  ← name + confidence dot
│   Customer master data               │  ← 1-line description (truncated)
│   1.2M rows · Quality 94%            │  ← key stats as chips
└──────────────────────────────────────┘
```

| Element | Spec |
|---------|------|
| Disclosure triangle | `▸` collapsed, `▾` expanded; 14px; gray-400 |
| Table name | 13px semibold; gray-900; truncate with ellipsis |
| Confidence dot | 8px circle; color per 3.1; tooltip "Confidence: 0.95" |
| Description | 12px regular; gray-500; max 1 line; truncate |
| Stats line | 11px regular; gray-400; `{row_count} · Quality {score}%` |
| Card | white bg; gray-200 border; 2px border-radius; 10px padding |
| Hover | border-blue-300; cursor pointer |

### 5.2 Table Card (Expanded)

Shows columns grouped by role, sorted: keys first, then measures, then dimensions.

```
┌──────────────────────────────────────┐
│ ▾ customers               ● 0.95    │
│   Customer master data               │
│   1.2M rows · Quality 94% · Fresh   │
│ ┌──────────────────────────────────┐ │
│ │ Key  customer_id      INT64     │ │  ← blue badge + name + type
│ │ Key  segment_id → segments FK   │ │  ← FK shown as arrow
│ │ Msr  lifetime_value   FLOAT64   │ │  ← green badge
│ │ Dim  name             STRING    │ │  ← yellow badge
│ │ Dim  segment          STRING    │ │
│ │ Dim  region           STRING    │ │
│ │ +6 more columns                 │ │  ← expandable
│ └──────────────────────────────────┘ │
│ [Deep Dive ↗]                       │
└──────────────────────────────────────┘
```

| Element | Spec |
|---------|------|
| Column role badge | 10px medium; role colors per 3.1; 2px radius; fixed 24px width |
| Column name | 11px monospace; gray-900 |
| Data type | 11px monospace; gray-400; right-aligned |
| FK indicator | `→ target_table` in gray-500 + "FK" blue badge |
| "+N more" link | 11px; blue-600; underline on hover |
| Deep Dive link | 12px; blue-600; right-aligned; `↗` suffix |

### 5.3 Join Suggestion Card

The highest-value interactive element. Optimized for one-click insertion.

```
┌──────────────────────────────────────┐
│ products             95%   FK       │
│ orders.product_id = products.id      │  ← monospace, gray-600
│                              [+ JOIN]│  ← blue button, right-aligned
└──────────────────────────────────────┘
```

| Element | Spec |
|---------|------|
| Target table name | 13px medium; gray-900 |
| Confidence | 11px monospace; color per confidence tier |
| Source badge | 10px; source colors per 3.1; "FK" / "USG" / "SIM" |
| Join condition | 11px monospace; gray-500; max 2 lines; truncate |
| [+ JOIN] button | 12px medium; blue-700 on blue-50; 4px radius; 24px height |
| Button hover | blue-100 bg |
| Card hover | border-blue-300 |

### 5.4 Metric Card

Shows governed business term definitions with copyable SQL.

```
┌──────────────────────────────────────┐
│ "Revenue"               ● Governed  │
│ SUM(orders.amount)                   │  ← monospace SQL
│ WHERE status = 'completed'           │
│ Finance domain                       │
│                          [Copy 📋]  │
└──────────────────────────────────────┘
```

| Element | Spec |
|---------|------|
| Term name | 13px medium; gray-900; wrapped in quotes |
| Governed badge | 10px; green-600 on green-50; "Governed" text |
| SQL expression | 11px monospace; gray-700; bg gray-50; 4px padding |
| Domain | 11px regular; gray-400 |
| [Copy] button | icon + text; gray-600 on gray-50; tooltip "Copied!" on click |

### 5.5 Warning Banner

Persistent banner for data quality issues. Cannot be dismissed (information is important).

```
┌──────────────────────────────────────┐
│ ▲ orders.customer_email has PII      │
└──────────────────────────────────────┘
```

| Variant | Background | Icon | Text color |
|---------|-----------|------|-----------|
| PII detected | red-50 | `▲` red-600 | red-700 |
| Stale data (>24h) | amber-50 | `▲` amber-600 | amber-700 |
| Low quality (<50%) | amber-50 | `▲` amber-600 | amber-700 |
| Info (freshness) | blue-50 | `ℹ` blue-600 | blue-700 |

### 5.6 Skeleton Loading Card

Shown while API response is pending. Matches exact layout of real card.

```
┌──────────────────────────────────────┐
│ ▸ ████████████            ●         │
│   ████████ ████████ ██████          │
│   ████ ████ · ████████ ██%          │
└──────────────────────────────────────┘
```

| Element | Spec |
|---------|------|
| Skeleton bars | bg gray-200; rounded-sm; animate-pulse |
| Bar widths | Title: 60%; Description: 80%; Stats: 50% |
| Bar height | 10px (matching text height) |
| Animation | Tailwind `animate-pulse` (opacity 0.5 → 1.0, 2s) |

---

## 6. Interaction Patterns

### 6.1 Table Detection → Card Appearance

```
User types "FROM customers" in BQ editor
  ↓ (300ms debounce)
Panel shows skeleton card for "customers"
  ↓ (API responds ~170ms)
Skeleton replaced with real TableCard (expanded)
  ↓
User types "JOIN orders"
  ↓ (300ms debounce)
Second skeleton card appears below customers
First card collapses to make room
  ↓ (API responds)
orders card appears; Join suggestions section populates
```

**Animation:** Cards enter with `transition-all duration-200 ease-in-out`. No jarring layout shifts -- skeleton occupies the same space as the real card.

### 6.2 Join Insertion Flow

```
User sees:  products  95%  FK
            orders.product_id = products.id
                                    [+ JOIN]
  ↓
User clicks [+ JOIN]
  ↓
Button shows ✓ for 1 second, then reverts
SQL inserted at cursor in BQ editor:
  JOIN `project.dataset.products` p
    ON orders.product_id = p.id
  ↓
Panel detects new table "products" → fetches context
products card appears in Active Tables
Join suggestions update (remove the inserted join, show new ones)
```

### 6.3 Search Flow

```
User clicks search box (or Ctrl+K)
  ↓
Search box expands, cursor focused
  ↓
User types "revenue"
  ↓ (300ms debounce)
Results appear grouped: GLOSSARY TERMS first, then TABLES
  ↓
User clicks term "Revenue"
  ↓
SQL expression copied to clipboard
Toast: "Copied: SUM(orders.amount) WHERE status='completed'"
  ↓ (or)
User clicks table "fct_revenue"
  ↓
Table name inserted into editor, card appears in panel
```

### 6.4 Role Switching

```
User clicks role dropdown [Sales ▾]
  ↓
Dropdown shows: Sales ✓, Marketing, Finance, Engineering, Data, Executive
  ↓
User selects "Finance"
  ↓
Panel flashes loading skeleton
All API calls re-sent with user_role=finance
  ↓
Tables reranked (billing tables rise, CRM tables sink)
Metrics change (revenue → net revenue)
Join suggestions reordered
  ↓
Role saved to chrome.storage.sync (persists across sessions)
```

---

## 7. Responsive Behavior

| Panel width | Behavior |
|------------|----------|
| 280-320px | Compact mode (default): single-line descriptions, abbreviated badges ("FK" not "Foreign Key"), column types hidden |
| 320-400px | Standard mode: full descriptions, full badge text, column types visible |
| 400-480px | Wide mode: two-column layout for columns (name + type side by side), join suggestions show full condition |

Detection via CSS container queries or `ResizeObserver` on the panel root.

---

## 8. Accessibility

| Requirement | Implementation |
|------------|---------------|
| Keyboard navigation | Tab through cards → Enter to expand; Tab to [+ JOIN] → Enter to insert |
| Screen reader | `aria-label` on confidence dots ("Confidence: 95%"); `role="button"` on action elements |
| Color contrast | All text meets WCAG AA (4.5:1 ratio) against backgrounds |
| Reduced motion | Respect `prefers-reduced-motion`: disable skeleton pulse, card transitions |
| Focus indicators | Blue outline ring (2px) on focused interactive elements |

---

## 9. Design Rationale

### Why Cards, Not a Tree?

Data catalog tools (Atlan, DataHub) use tree/hierarchy navigation. We use **flat cards** because:
- Our panel is contextual (shows only what's in the SQL), not exploratory
- Trees require expanding 3+ levels to reach useful info; cards show it immediately
- At 320px width, tree indentation wastes 30%+ of horizontal space
- Cards map directly to SQL concepts (table → card, join → card, metric → card)

### Why Not Tabs?

Atlan uses tabs (Overview, Columns, Lineage, etc.) per asset. We don't because:
- Tabs hide information that should be co-visible (e.g., columns AND joins for the same table)
- Our panel shows **multiple** tables simultaneously, not one asset in isolation
- The Deep Dive slide-over handles the "full asset view" use case when needed

### Why Confidence Dots, Not Numbers?

- At 320px, badge space is precious. A colored dot conveys the same signal as "0.95" in 8px instead of 40px
- Users learn the color mapping quickly: green = trust, yellow = check, gray = caution
- Exact numbers available on hover (tooltip) for users who want precision

### Why [+ JOIN] Is Always Visible?

- It's the #1 action users take (inserting JOINs is the core value proposition)
- Progressive disclosure says: "always show the most important action" at the top level
- Making users expand a card to find the insert button would break the 2-second scan principle

Sources:
- [Progressive Disclosure (NN/g)](https://www.nngroup.com/articles/progressive-disclosure/)
- [Chrome Side Panel UX](https://developer.chrome.com/blog/extension-side-panel-launch)
- [Badge Design (GitLab Pajamas)](https://design.gitlab.com/components/badge/)
- [Data Table UX Patterns (Pencil & Paper)](https://www.pencilandpaper.io/articles/ux-pattern-analysis-enterprise-data-tables)
- [Skeleton Loading (Carbon Design)](https://carbondesignsystem.com/patterns/loading-pattern/)
- [Side Panel Width Discussion (Chromium)](https://groups.google.com/a/chromium.org/g/chromium-extensions/c/xuk4ZuWTsBk)
