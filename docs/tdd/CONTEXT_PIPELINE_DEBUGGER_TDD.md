# Context Pipeline Debugger ("Package Builder") — Technical Design Document

**Version**: 1.1 (post-critical analysis)
**Date**: 2026-03-27
**Status**: Planning
**Priority**: HIGH
**Effort**: ~30–38 hours
**Tech Stack**: React 19.2, TypeScript 5.9, Cytoscape.js 3.33, Tailwind CSS 4.1, Recharts 3.7
**Depends on**: Phase 22.5+ (Context Assembly Visualizer) ✅, GraphCanvas component ✅
**PRD**: `docs/design/GRAPH_EXPLORER_UI_PRD.md` (v1.1, features F76–F85, section 5.11a)

---

## Table of Contents

1. [Context](#1-context)
2. [Stage Data Extraction Engine](#2-stage-data-extraction-engine)
3. [PipelineStage Type System](#3-pipelinestage-type-system)
4. [PackageBuilder Component](#4-packagebuilder-component)
5. [StageStepperBar Component](#5-stagestepperbar-component)
6. [Stage-Aware GraphCanvas Integration](#6-stage-aware-graphcanvas-integration)
7. [TokenBudgetBar Component](#7-tokenbudgetbar-component)
8. [StageDetailPanel Component](#8-stagedetailpanel-component)
9. [RunningStatsBar Component](#9-runningstatsbar-component)
10. [Context Page Integration](#10-context-page-integration)
11. [Testing Strategy](#11-testing-strategy)
12. [Design Decisions](#12-design-decisions)
13. [Implementation Sequence](#13-implementation-sequence)

---

## 1. Context

### 1.1 Problem Statement

The context assembly pipeline produces packages of 30K–80K tokens, but there is no way to understand *why* a particular package is so large or *which stage* contributes the most bulk. The current "Graph" tab on the Context page shows a static snapshot of the final package with no stage breakdown. Engineers cannot diagnose whether the bloat comes from too many tables, irrelevant columns, noisy embedding matches, or excessive join paths.

### 1.2 What We Are Building

- **Package Builder tab**: Replaces the static "Graph" tab with an interactive stage-by-stage graph debugger
- **12-step stepper**: Manual Next/Prev navigation through the pipeline. Graph Traversal exploded into 4 sub-steps.
- **Progressive graph growth**: Graph starts empty, entities appear and glow as each stage is stepped
- **Cumulative token bar**: Stacked bar showing per-stage token contribution (Physical Layer typically dominates at 60-70%)
- **Stage detail panel**: Shows *what* was found and *why* — confidence, discovery source, relevance reasons
- **Running stats counters**: Tables/Columns/Concepts/Joins/Metrics/Tokens that update per step

### 1.3 Key Constraints

- **No backend changes.** All data reconstructed client-side from existing `ContextPackage` response.
- **No editing.** Inspect only. Tuning happens via pipeline parameters (max_tables, embedding strategy, role).
- **Replaces existing Graph tab.** `ContextGraph.tsx` is retired. Tab renamed from "Graph" to "Package Builder".
- **Reuses `GraphCanvas`.** Same shared Cytoscape component used by Graph page, Lineage, etc.

### 1.4 Critical Analysis Fixes (v1.2)

| Problem | Fix |
|---------|-----|
| **"Start empty, grow" loses spatial context** — User can't see what was NOT selected. No sense of the full graph topology. | **Full graph always visible, all dimmed.** Pipeline stages highlight matching nodes. User sees selections IN CONTEXT of the full knowledge graph. |
| **87 column nodes destroy the graph** — Physical Layer would add 400+ nodes. Unreadable. | Columns are NOT individual nodes. Tables show a column-count badge. Columns listed in detail panel. Token bar still shows Physical Layer dominance. |
| **12-step horizontal stepper won't fit** — 12 items × 100px = 1200px, overflows 1184px content. | Vertical timeline on the left side of the graph. Compact dots + short labels. Pipeline flows downward. |
| **No layout re-runs needed** — Full graph loads once, positions are stable. Highlighting is class-based, no re-layout. | Graph loads once from `/export/cytoscape`. Stages only toggle CSS classes on existing elements. Zero position changes. |
| **Empty stages (Examples, Personalization, Assembly)** — User clicks Next 3× with zero graph change. | Merge into single "Finalization" step. 12 → 10 steps. |
| **Detail panel should always show full list** — User wants to see ALL highlighted entities and why, not just current stage. | Right panel is always visible (280px). Lists all highlighted entities grouped by stage, with reasons. Scrolls independently. |

### 1.5 Global Design Decisions

| Decision | Detail |
|----------|--------|
| Full graph visible | Load full graph from `/export/cytoscape` (200 nodes, 550+ edges). All dimmed. Stages highlight matching nodes via CSS classes. |
| Two API calls | `/export/cytoscape` for the full graph + `/deep/context/generate` for the context package. Both are existing endpoints. |
| Token estimation | `(JSON.stringify(stageData).length / 4)` per stage. Rough but directionally correct. |
| Graph layout | `cose-bilkent` for initial layout (same as Graph page). No re-layout — highlighting is class-only. |
| Node glow | CSS class-based. Active = bright glow (current stage). Settled = medium glow (prior stage). Dimmed = 8% opacity (not in package). |
| Highlight matching | Stage extraction produces node IDs. PackageBuilder cross-references IDs against the full graph's Cytoscape element IDs. Matching nodes get highlighted. |
| Step jumping | User can click any completed step to jump back. Forward only via Next. |
| Columns as data, not nodes | Tables carry column metadata. Column count shown as badge. Full column list in detail panel. |
| 10 steps (not 12) | Examples + Personalization + Assembly merged into "Finalization". |
| Detail panel always visible | 280px right panel lists ALL highlighted entities grouped by stage with reasons. |

---

## 2. Stage Data Extraction Engine

**Component**: `ui/src/lib/contextStages.ts` (new file)
**Status**: Planning
**Effort**: 5 hours

### 2.1 Overview

A pure-function module that takes a `ContextPackage` and returns an array of `PipelineStage` objects, each containing:
- The Cytoscape elements (nodes + edges) that stage contributes
- A token estimate for those elements
- Metadata for the stage detail panel (entities found, reasons, confidence scores)

This is the core logic that decouples the visualization from the data structure.

### 2.2 Stage Definitions

```typescript
export const STAGE_DEFS = [
  { id: 'concepts',        name: 'Concept Extraction',    icon: 'Lightbulb',   color: '#C4A46C' },
  { id: 'terms',           name: 'Term Resolution',       icon: 'BookOpen',    color: '#8F7EB8' },
  { id: 'embedding',       name: 'Semantic Discovery',    icon: 'Sparkles',    color: '#9B6FE0' },
  { id: 'metrics',         name: 'Metric Resolution',     icon: 'BarChart2',   color: '#6FA585' },
  { id: 'layer-business',  name: 'Business Layer',        icon: 'Briefcase',   color: '#B8A080' },
  { id: 'layer-semantic',  name: 'Semantic Layer',        icon: 'Diamond',     color: '#C4A46C' },
  { id: 'layer-logical',   name: 'Logical Layer',         icon: 'Layers',      color: '#8CAA8F' },
  { id: 'layer-physical',  name: 'Physical Layer',        icon: 'Database',    color: '#6E8FA5' },
  { id: 'joins',           name: 'Join Path Discovery',   icon: 'GitMerge',    color: '#7E8A9A' },
  { id: 'examples',        name: 'Example Matching',      icon: 'FileSearch',  color: '#A08070' },
  { id: 'personalization', name: 'Role Personalization',   icon: 'Users',       color: '#80A0B8' },
  { id: 'assembly',        name: 'Package Assembly',      icon: 'Package',     color: '#7E8A9A' },
] as const;

export type StageId = typeof STAGE_DEFS[number]['id'];
```

### 2.3 Extraction Function

```typescript
export interface PipelineStage {
  id: StageId;
  name: string;
  icon: string;
  color: string;
  nodes: cytoscape.ElementDefinition[];
  edges: cytoscape.ElementDefinition[];
  tokenEstimate: number;
  details: StageDetail[];
  stats: {
    tables: number;
    columns: number;
    concepts: number;
    joins: number;
    metrics: number;
  };
}

export interface StageDetail {
  entityId: string;
  entityName: string;
  entityType: string;
  confidence: number;
  discoverySource?: string;     // keyword | embedding | hybrid
  reason?: string;              // relevance_reason or match_type
  tokenContribution?: number;   // approximate tokens this entity adds
}

export function extractStages(pkg: ContextPackage): PipelineStage[] {
  // Returns 12 PipelineStage objects, one per STAGE_DEFS entry
}
```

### 2.4 Per-Stage Extraction Logic

**Stage 1: `concepts`**
```typescript
// Nodes: one per business concept
const nodes = pkg.business_concepts.map(c => ({
  group: 'nodes' as const,
  data: {
    id: `concept:${c.concept}`,
    label: c.concept,
    entity_type: c.type || 'dimension',   // maps to semantic layer shape
    source_system: 'context',
    stage: 'concepts',
  },
}));
// Edges: none (concepts have no connections yet)
// Token estimate: JSON.stringify(pkg.business_concepts).length / 4
```

**Stage 2: `terms`**
```typescript
// Nodes: glossary terms from semantic_mappings that have glossary_term
const termNodes = pkg.semantic_mappings
  .filter(m => m.glossary_term != null)
  .map(m => ({
    group: 'nodes' as const,
    data: {
      id: `term:${m.glossary_term!.term_id}`,
      label: m.glossary_term!.term_name,
      entity_type: 'glossary_term',       // maps to business layer shape
      source_system: 'glossary',
      stage: 'terms',
    },
  }));
// Edges: concept → term (RESOLVES_TO)
const termEdges = pkg.semantic_mappings
  .filter(m => m.glossary_term != null)
  .map(m => ({
    group: 'edges' as const,
    data: {
      id: `concept:${m.concept.concept}-term:${m.glossary_term!.term_id}-RESOLVES_TO`,
      source: `concept:${m.concept.concept}`,
      target: `term:${m.glossary_term!.term_id}`,
      relationship_type: 'RESOLVES_TO',
      confidence: m.glossary_term!.match_confidence,
      stage: 'terms',
    },
  }));
```

**Stage 3: `embedding`**
```typescript
// Nodes: raw embedding matches NOT already present from stages 1-2
// Source: pkg.metadata?.embedding_discovery?.raw_matches
const rawMatches = pkg.metadata?.embedding_discovery?.raw_matches ?? [];
const existingIds = new Set(/* IDs from stages 1-2 */);
const embeddingNodes = rawMatches
  .filter(m => !existingIds.has(m.entity_id))
  .map(m => ({
    group: 'nodes' as const,
    data: {
      id: m.entity_id,
      label: m.name,
      entity_type: m.entity_type,
      source_system: 'embedding',
      stage: 'embedding',
      discovery_source: 'embedding',
    },
  }));
// No edges for raw embedding matches (no structural relationship known)
```

**Stage 4: `metrics`**
```typescript
// Nodes: metric definitions
const metricNodes = (pkg.metric_definitions ?? []).map(m => ({
  group: 'nodes' as const,
  data: {
    id: `metric:${m.name}`,
    label: m.label || m.name,
    entity_type: 'dbt_metric',       // hexagon shape (business layer)
    source_system: 'semantic',
    stage: 'metrics',
  },
}));
// Edges: concept → metric (if matching concept exists)
```

**Stages 5-8: `layer-business`, `layer-semantic`, `layer-logical`, `layer-physical`**

These stages filter `recommended_tables` by entity type:
```typescript
const LAYER_ENTITY_TYPES: Record<string, string[]> = {
  'layer-business': ['glossary_category', 'business_term'],
  'layer-semantic': ['dbt_metric', 'dbt_exposure', 'semantic_model'],
  'layer-logical': ['dbt_model', 'dbt_source', 'dataform_table'],
  'layer-physical': ['table', 'view', 'column'],
};
```

For Physical Layer (stage 8), tables bring their columns:
```typescript
// For each table in recommended_tables where entity_type is 'table' or 'view':
// - Add table node
// - Add column nodes (one per column in table.columns)
// - Add table → column HAS_COLUMN edges
// Token estimate: sum of all column descriptions + table description
```

**Stage 9: `joins`**
```typescript
// No new nodes
// Edges: join paths between existing table nodes
const joinEdges = (pkg.join_paths ?? []).flatMap((jp, jpIdx) => {
  const edges: cytoscape.ElementDefinition[] = [];
  for (let i = 0; i < jp.tables.length - 1; i++) {
    edges.push({
      group: 'edges' as const,
      data: {
        id: `join-${jpIdx}-${i}`,
        source: jp.tables[i],
        target: jp.tables[i + 1],
        relationship_type: 'JOINS',
        confidence: jp.path_confidence,
        stage: 'joins',
      },
    });
  }
  return edges;
});
```

**Stage 10: `examples`**
```typescript
// No nodes or edges added to graph
// Token estimate: JSON.stringify(pkg.example_queries).length / 4
// Details: list example queries with similarity scores
```

**Stage 11: `personalization`**
```typescript
// No new nodes or edges
// Token estimate: 0 (reranking doesn't add tokens)
// Details: show role-based score adjustments (if available in metadata)
```

**Stage 12: `assembly`**
```typescript
// No new nodes or edges
// Token estimate: remaining overhead (intents, warnings, prompt_context header/footer)
// Stats: final totals
```

### 2.5 Edge Deferred Resolution

Edges between nodes from different stages appear at the **later** stage. For example:
- concept → table edges appear at whichever stage adds the table (stages 5-8)
- Implemented by scanning `semantic_mappings[].model_references` and `column_references` at each layer stage

### 2.6 Token Estimation

```typescript
function estimateTokens(data: unknown): number {
  return Math.ceil(JSON.stringify(data).length / 4);
}
```

Per-stage token contribution is computed from the raw data that stage contributes to the `prompt_context`. This is approximate — the actual `prompt_context` includes markdown formatting, headers, etc. But directionally correct for identifying bloat.

### 2.7 Success Criteria

- [ ] `extractStages()` returns 12 stages from any valid `ContextPackage`
- [ ] No duplicate node IDs across stages
- [ ] Edge endpoints always reference nodes that exist in the current or prior stages
- [ ] Token estimates sum to roughly the API's `token_estimate` (within 30%)
- [ ] Empty fields (no metrics, no join paths) produce stages with 0 nodes

---

## 3. PipelineStage Type System

**Component**: `ui/src/lib/contextStages.ts` (same file as Section 2)
**Effort**: Included in Section 2

### 3.1 Complete Type Definitions

```typescript
import type cytoscape from 'cytoscape';
import type { ContextPackage } from '../api/types.ts';

export const STAGE_DEFS = [
  { id: 'concepts',        name: 'Concept Extraction',    icon: 'Lightbulb',   color: '#C4A46C' },
  { id: 'terms',           name: 'Term Resolution',       icon: 'BookOpen',    color: '#8F7EB8' },
  { id: 'embedding',       name: 'Semantic Discovery',    icon: 'Sparkles',    color: '#9B6FE0' },
  { id: 'metrics',         name: 'Metric Resolution',     icon: 'BarChart2',   color: '#6FA585' },
  { id: 'layer-business',  name: 'Business Layer',        icon: 'Briefcase',   color: '#B8A080' },
  { id: 'layer-semantic',  name: 'Semantic Layer',        icon: 'Diamond',     color: '#C4A46C' },
  { id: 'layer-logical',   name: 'Logical Layer',         icon: 'Layers',      color: '#8CAA8F' },
  { id: 'layer-physical',  name: 'Physical Layer',        icon: 'Database',    color: '#6E8FA5' },
  { id: 'joins',           name: 'Join Path Discovery',   icon: 'GitMerge',    color: '#7E8A9A' },
  { id: 'examples',        name: 'Example Matching',      icon: 'FileSearch',  color: '#A08070' },
  { id: 'personalization', name: 'Role Personalization',   icon: 'Users',       color: '#80A0B8' },
  { id: 'assembly',        name: 'Package Assembly',      icon: 'Package',     color: '#7E8A9A' },
] as const;

export type StageId = typeof STAGE_DEFS[number]['id'];

export interface StageDetail {
  entityId: string;
  entityName: string;
  entityType: string;
  confidence: number;
  discoverySource?: string;
  reason?: string;
  tokenContribution?: number;
}

export interface StageStats {
  tables: number;
  columns: number;
  concepts: number;
  joins: number;
  metrics: number;
}

export interface PipelineStage {
  id: StageId;
  name: string;
  icon: string;
  color: string;
  nodes: cytoscape.ElementDefinition[];
  edges: cytoscape.ElementDefinition[];
  tokenEstimate: number;
  details: StageDetail[];
  stats: StageStats;
}

export interface CumulativeState {
  allElements: cytoscape.ElementDefinition[];
  allNodeIds: Set<string>;
  cumulativeTokens: number;
  cumulativeStats: StageStats;
}

export function extractStages(pkg: ContextPackage): PipelineStage[];

/** Compute cumulative state up to and including step `index`. */
export function getCumulativeState(stages: PipelineStage[], index: number): CumulativeState;
```

---

## 4. PackageBuilder Component

**Component**: `ui/src/components/context/PackageBuilder.tsx` (new file, replaces ContextGraph.tsx)
**Status**: Planning
**Effort**: 8 hours
**PRD Ref**: F76

### 4.1 Props Interface

```typescript
interface PackageBuilderProps {
  contextPackage: ContextPackage;
  tokenEstimate: number;       // from ContextGenerationResponse.token_estimate
}
```

### 4.2 Internal State

```typescript
const [currentStep, setCurrentStep] = useState(0);
const stages = useMemo(() => extractStages(contextPackage), [contextPackage]);
const cumulative = useMemo(() => getCumulativeState(stages, currentStep), [stages, currentStep]);
const cyRef = useRef<cytoscape.Core | null>(null);
```

### 4.3 Layout

```
┌─────────────────────────────────────────────────────────────────┐
│ ○ Concepts → ○ Terms → ● Semantic → ○ Metrics → ...  [◀][▶]   │  ← StageStepperBar
├────────────────────────────────────────────┬────────────────────┤
│                                            │ Stage Detail       │
│         GraphCanvas                        │ - What was found   │
│         (grows per step)                   │ - Why (reasons)    │
│                                            │ - Confidence       │
│                                            │ - Discovery source │
│                                            │                    │
├────────────────────────────────────────────┴────────────────────┤
│ Tables: 4  Columns: 87  Concepts: 3  Joins: 2  Tokens: ~31K   │  ← RunningStatsBar
├────────────────────────────────────────────────────────────────┤
│ ██ Concepts ███ Terms ██ Embed ████████████████ Physical ██    │  ← TokenBudgetBar
└────────────────────────────────────────────────────────────────┘
```

### 4.4 Component JSX Structure

```tsx
export default function PackageBuilder({ contextPackage, tokenEstimate }: PackageBuilderProps) {
  const [currentStep, setCurrentStep] = useState(0);
  const stages = useMemo(() => extractStages(contextPackage), [contextPackage]);
  const cumulative = useMemo(() => getCumulativeState(stages, currentStep), [stages, currentStep]);
  const cyRef = useRef<cytoscape.Core | null>(null);

  const handleNext = useCallback(() => {
    if (currentStep < stages.length - 1) setCurrentStep(s => s + 1);
  }, [currentStep, stages.length]);

  const handlePrev = useCallback(() => {
    if (currentStep > 0) setCurrentStep(s => s - 1);
  }, [currentStep]);

  const handleJump = useCallback((step: number) => {
    if (step <= currentStep) setCurrentStep(step);
  }, [currentStep]);

  return (
    <div className="flex flex-col h-full gap-2">
      <StageStepperBar
        stages={stages}
        currentStep={currentStep}
        onNext={handleNext}
        onPrev={handlePrev}
        onJump={handleJump}
      />

      <div className="flex-1 flex gap-3 min-h-0">
        {/* Graph */}
        <div className="flex-1 min-w-0">
          <GraphCanvas
            elements={cumulative.allElements}
            layout="dagre"
            onInit={(cy) => { cyRef.current = cy; }}
            className="h-full"
          />
        </div>

        {/* Stage detail panel */}
        <StageDetailPanel
          stage={stages[currentStep]}
          isActive={true}
        />
      </div>

      <RunningStatsBar stats={cumulative.cumulativeStats} tokens={cumulative.cumulativeTokens} />
      <TokenBudgetBar stages={stages} currentStep={currentStep} totalTokenEstimate={tokenEstimate} />
    </div>
  );
}
```

### 4.5 Node Glow via `stage` Data Attribute

Each node carries `data.stage` (the stage ID that created it). The GraphCanvas styles use this for glow:

- Nodes where `data.stage === currentStage.id` → `stage-active` class (bright glow)
- Nodes where `data.stage !== currentStage.id` and stage already visited → `stage-settled` class (dim glow)

This is applied via a `useEffect` that runs when `currentStep` changes:

```typescript
useEffect(() => {
  const cy = cyRef.current;
  if (!cy) return;

  const activeStageId = stages[currentStep].id;
  cy.nodes().forEach(node => {
    const nodeStage = node.data('stage') as string;
    node.removeClass('stage-active stage-settled');
    if (nodeStage === activeStageId) {
      node.addClass('stage-active');
    } else {
      node.addClass('stage-settled');
    }
  });
  cy.edges().forEach(edge => {
    const edgeStage = edge.data('stage') as string;
    edge.removeClass('stage-active stage-settled');
    if (edgeStage === activeStageId) {
      edge.addClass('stage-active');
    } else {
      edge.addClass('stage-settled');
    }
  });
}, [currentStep, stages]);
```

### 4.6 GraphCanvas Styles for Stage Glow

These styles are added to `GraphCanvas.tsx` (conditional on a new `stageMode?: boolean` prop):

```typescript
// --- Stage active: bright pulsing glow ---
{
  selector: 'node.stage-active',
  style: {
    'border-width': 3.5,
    'border-opacity': 1,
    'background-opacity': 0.3,
    'text-opacity': 1,
    'overlay-color': (el: cytoscape.NodeSingular) => getLayerColor(el),
    'overlay-opacity': 0.15,
    'overlay-padding': 6,
    'z-index': 999,
  } as cytoscape.Css.Node,
},
// --- Stage settled: dim steady ring ---
{
  selector: 'node.stage-settled',
  style: {
    'border-opacity': 0.4,
    'background-opacity': 0.08,
    'text-opacity': 0.7,
    'z-index': 10,
  } as cytoscape.Css.Node,
},
// --- Stage active edge ---
{
  selector: 'edge.stage-active',
  style: {
    opacity: 0.8,
    width: 2,
    'z-index': 999,
  } as cytoscape.Css.Edge,
},
// --- Stage settled edge ---
{
  selector: 'edge.stage-settled',
  style: {
    opacity: 0.25,
    'z-index': 10,
  } as cytoscape.Css.Edge,
},
```

### 4.7 Success Criteria

- [ ] Graph starts empty (step 0 shows concept nodes only)
- [ ] Each Next click adds nodes/edges from the next stage
- [ ] Prev click removes the current stage's elements
- [ ] Active stage nodes glow brightly, settled nodes are dim
- [ ] Token bar, stats, and detail panel update on each step
- [ ] Layout re-runs incrementally on element addition

---

## 5. StageStepperBar Component

**Component**: `ui/src/components/context/StageStepperBar.tsx` (new file)
**Effort**: 3 hours
**PRD Ref**: F77

### 5.1 Props Interface

```typescript
interface StageStepperBarProps {
  stages: PipelineStage[];
  currentStep: number;
  onNext: () => void;
  onPrev: () => void;
  onJump: (step: number) => void;
}
```

### 5.2 Visual Design

```
[◀ Prev]  ● Concepts → ● Terms → ◉ Semantic → ○ Metrics → ○ Business → ...  [Next ▶]
           ✓  2          ✓  4      ●  3         ○  0         ○              Step 3/12
```

- Completed steps: filled circle with checkmark, entity count badge
- Current step: pulsing filled circle with stage accent color
- Future steps: hollow circle, muted text
- Click any completed step to jump back
- Next button disabled at last step, Prev at first

### 5.3 JSX Structure

```tsx
<div className="flex items-center gap-1 px-3 py-2 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-x-auto">
  <button onClick={onPrev} disabled={currentStep === 0}
    className="shrink-0 px-2 py-1 rounded text-xs ...">
    ◀ Prev
  </button>

  {stages.map((stage, i) => {
    const isCompleted = i < currentStep;
    const isCurrent = i === currentStep;
    const isFuture = i > currentStep;
    return (
      <Fragment key={stage.id}>
        <button
          onClick={() => isCompleted && onJump(i)}
          disabled={isFuture}
          className={`shrink-0 flex items-center gap-1 px-2 py-1 rounded text-xs transition-colors
            ${isCurrent ? 'text-[var(--text-primary)] font-medium' : ''}
            ${isCompleted ? 'text-[var(--text-secondary)] cursor-pointer hover:bg-[var(--bg-card)]' : ''}
            ${isFuture ? 'text-[var(--text-muted)] opacity-40' : ''}
          `}
        >
          {/* Step indicator dot */}
          <span
            className={`w-2.5 h-2.5 rounded-full border-2 shrink-0 ${
              isCurrent ? 'border-current bg-current animate-pulse' : ''
            } ${isCompleted ? 'border-current bg-current' : ''} ${
              isFuture ? 'border-[var(--text-muted)]' : ''
            }`}
            style={{ borderColor: isCompleted || isCurrent ? stage.color : undefined,
                     backgroundColor: isCompleted || isCurrent ? stage.color : undefined }}
          />
          {/* Stage name (truncated for space) */}
          <span className="truncate max-w-[80px]">{stage.name}</span>
          {/* Entity count badge */}
          {(isCompleted || isCurrent) && stage.nodes.length > 0 && (
            <span className="text-[10px] px-1 rounded-full bg-[var(--bg-card)] text-[var(--text-muted)]">
              {stage.nodes.length}
            </span>
          )}
        </button>
        {/* Connector arrow */}
        {i < stages.length - 1 && (
          <span className="text-[var(--text-muted)] text-[10px] shrink-0">→</span>
        )}
      </Fragment>
    );
  })}

  <button onClick={onNext} disabled={currentStep >= stages.length - 1}
    className="shrink-0 px-2 py-1 rounded text-xs ...">
    Next ▶
  </button>
  <span className="shrink-0 text-[10px] text-[var(--text-muted)] ml-1">
    Step {currentStep + 1}/{stages.length}
  </span>
</div>
```

### 5.4 Success Criteria

- [ ] All 12 steps visible (scrollable if needed)
- [ ] Completed steps show filled dot + count badge
- [ ] Current step pulses with stage accent color
- [ ] Future steps are muted and not clickable
- [ ] Clicking a completed step jumps back to it
- [ ] Next/Prev buttons respect bounds

---

## 6. Stage-Aware GraphCanvas Integration

**Component**: `ui/src/components/graph/GraphCanvas.tsx` (extend)
**Effort**: 2 hours
**PRD Ref**: F78, F82

### 6.1 New Optional Prop

```typescript
// Add to GraphCanvasProps:
stageMode?: boolean;  // default false — enables stage-active/stage-settled styles
```

### 6.2 Conditional Style Rules

When `stageMode === true`, add the 4 stage glow styles from Section 4.6 to the stylesheet array. These are orthogonal to path highlight styles — both can coexist but PackageBuilder doesn't use pathfinding.

### 6.3 Backward Compatibility

`stageMode` defaults to `false`. All existing consumers unchanged. Only `PackageBuilder` passes `stageMode={true}`.

### 6.4 Success Criteria

- [ ] `stageMode=false` renders identically to current behavior
- [ ] `stageMode=true` enables stage-active/stage-settled classes
- [ ] Existing path highlight classes still work when stageMode is false

---

## 7. TokenBudgetBar Component

**Component**: `ui/src/components/context/TokenBudgetBar.tsx` (new file)
**Effort**: 3 hours
**PRD Ref**: F79

### 7.1 Props Interface

```typescript
interface TokenBudgetBarProps {
  stages: PipelineStage[];
  currentStep: number;
  totalTokenEstimate: number;   // from API response
}
```

### 7.2 Visual Design

A horizontal stacked bar where each completed stage is a colored segment. Width proportional to token contribution. Hover for tooltip.

```tsx
<div className="rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] px-3 py-2">
  <div className="flex items-center justify-between mb-1">
    <span className="text-[10px] font-medium text-[var(--text-muted)] uppercase tracking-wider">
      Token Budget
    </span>
    <span className="text-xs font-mono text-[var(--text-secondary)]">
      ~{Math.round(cumulativeTokens / 1000)}K / ~{Math.round(totalTokenEstimate / 1000)}K
    </span>
  </div>
  <div className="flex h-4 rounded-full overflow-hidden bg-[var(--bg-card)]">
    {stages.slice(0, currentStep + 1).map((stage, i) => {
      const pct = totalTokenEstimate > 0
        ? (stage.tokenEstimate / totalTokenEstimate) * 100
        : 0;
      if (pct < 0.5) return null; // skip tiny segments
      return (
        <div
          key={stage.id}
          className="relative group transition-all duration-300"
          style={{
            width: `${pct}%`,
            backgroundColor: stage.color,
            opacity: i === currentStep ? 1 : 0.7,
          }}
        >
          {/* Hover tooltip */}
          <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 hidden group-hover:block z-30">
            <div className="bg-[var(--bg-surface)] border border-[var(--border)] rounded px-2 py-1 text-[10px] whitespace-nowrap shadow-lg">
              <div className="font-medium">{stage.name}</div>
              <div className="text-[var(--text-muted)]">
                ~{Math.round(stage.tokenEstimate / 1000)}K tokens ({Math.round(pct)}%)
              </div>
            </div>
          </div>
        </div>
      );
    })}
  </div>
</div>
```

### 7.3 Success Criteria

- [ ] Bar grows as steps are advanced
- [ ] Bar shrinks when stepping back
- [ ] Segment widths are proportional to token estimate
- [ ] Physical Layer segment dominates visually (~60-70%)
- [ ] Hover shows stage name + token count + percentage
- [ ] Total matches API `token_estimate` approximately

---

## 8. StageDetailPanel Component

**Component**: `ui/src/components/context/StageDetailPanel.tsx` (new file)
**Effort**: 4 hours
**PRD Ref**: F80

### 8.1 Props Interface

```typescript
interface StageDetailPanelProps {
  stage: PipelineStage;
  isActive: boolean;
}
```

### 8.2 Content

A right-side panel (280px wide) showing what the current stage found:

```tsx
<div className="w-[280px] shrink-0 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-y-auto">
  {/* Header */}
  <div className="px-3 py-2.5 border-b border-[var(--border)]">
    <div className="flex items-center gap-2">
      <StageIcon icon={stage.icon} color={stage.color} />
      <div>
        <div className="text-sm font-medium text-[var(--text-primary)]">{stage.name}</div>
        <div className="text-[10px] text-[var(--text-muted)]">
          {stage.nodes.length} entities &middot; ~{Math.round(stage.tokenEstimate / 1000)}K tokens
        </div>
      </div>
    </div>
  </div>

  {/* Entity list */}
  <div className="px-3 py-2 space-y-1.5">
    {stage.details.length === 0 ? (
      <div className="text-xs text-[var(--text-muted)] py-4 text-center">
        No entities added at this stage
      </div>
    ) : (
      stage.details.map(detail => (
        <div key={detail.entityId} className="rounded-lg bg-[var(--bg-card)] px-2.5 py-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono text-[var(--text-primary)] truncate max-w-[180px]">
              {detail.entityName}
            </span>
            {detail.discoverySource && (
              <DiscoveryBadge source={detail.discoverySource} />
            )}
          </div>
          <div className="text-[10px] text-[var(--text-muted)] mt-0.5">
            {detail.entityType}
            {detail.confidence > 0 && ` · ${(detail.confidence * 100).toFixed(0)}% confidence`}
          </div>
          {detail.reason && (
            <div className="text-[10px] text-[var(--text-secondary)] mt-0.5 italic">
              {detail.reason}
            </div>
          )}
          {detail.tokenContribution != null && detail.tokenContribution > 100 && (
            <div className="text-[10px] text-[var(--text-muted)] mt-0.5">
              ~{Math.round(detail.tokenContribution / 1000)}K tokens
            </div>
          )}
        </div>
      ))
    )}
  </div>
</div>
```

### 8.3 DiscoveryBadge Sub-Component

```tsx
function DiscoveryBadge({ source }: { source: string }) {
  const colors: Record<string, string> = {
    keyword: 'text-blue-400 bg-blue-500/10',
    embedding: 'text-purple-400 bg-purple-500/10',
    hybrid: 'text-green-400 bg-green-500/10',
  };
  return (
    <span className={`text-[9px] font-medium px-1.5 py-0.5 rounded ${colors[source] ?? 'text-[var(--text-muted)]'}`}>
      {source}
    </span>
  );
}
```

### 8.4 Success Criteria

- [ ] Panel shows stage name, icon, entity count, token estimate
- [ ] Each entity shows name, type, confidence, discovery source badge
- [ ] Relevance reasons displayed (from `relevance_reason` field)
- [ ] Token contribution shown for entities > 100 tokens
- [ ] Empty stages show "No entities added" message
- [ ] Panel scrolls vertically for stages with many entities

---

## 9. RunningStatsBar Component

**Component**: `ui/src/components/context/RunningStatsBar.tsx` (new file)
**Effort**: 1.5 hours
**PRD Ref**: F85

### 9.1 Props Interface

```typescript
interface RunningStatsBarProps {
  stats: StageStats;
  tokens: number;
}
```

### 9.2 JSX

```tsx
<div className="flex items-center gap-4 px-3 py-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-xs">
  <StatItem label="Tables" value={stats.tables} icon="Table2" />
  <StatItem label="Columns" value={stats.columns} icon="Columns" />
  <StatItem label="Concepts" value={stats.concepts} icon="Lightbulb" />
  <StatItem label="Joins" value={stats.joins} icon="GitMerge" />
  <StatItem label="Metrics" value={stats.metrics} icon="BarChart2" />
  <div className="ml-auto font-mono text-[var(--text-secondary)]">
    ~{Math.round(tokens / 1000)}K tokens
  </div>
</div>

function StatItem({ label, value, icon }: { label: string; value: number; icon: string }) {
  return (
    <div className="flex items-center gap-1 text-[var(--text-muted)]">
      <LucideIcon name={icon} size={12} />
      <span className="text-[var(--text-secondary)] font-mono">{value}</span>
      <span>{label}</span>
    </div>
  );
}
```

### 9.3 Success Criteria

- [ ] All 5 stat categories displayed
- [ ] Values update on each step change
- [ ] Token estimate shown in right-aligned mono font

---

## 10. Context Page Integration

**Component**: `ui/src/pages/Context.tsx` (modify)
**Effort**: 2 hours
**PRD Ref**: F76

### 10.1 Tab Change

```typescript
// Before:
type Tab = 'pipeline' | 'graph' | 'output' | 'compare';
const tabs = [
  { key: 'pipeline', label: 'Pipeline' },
  { key: 'graph', label: 'Graph' },
  { key: 'output', label: 'Output' },
  { key: 'compare', label: 'Compare' },
];

// After:
type Tab = 'pipeline' | 'builder' | 'output' | 'compare';
const tabs = [
  { key: 'pipeline', label: 'Pipeline' },
  { key: 'builder', label: 'Package Builder' },
  { key: 'output', label: 'Output' },
  { key: 'compare', label: 'Compare' },
];
```

### 10.2 Tab Content

```tsx
// Before:
{tab === 'graph' && result && (
  <ContextGraph contextPackage={result.context_package} />
)}

// After:
{tab === 'builder' && result && (
  <div className="h-[600px]">
    <PackageBuilder
      contextPackage={result.context_package}
      tokenEstimate={result.token_estimate}
    />
  </div>
)}
```

### 10.3 Import Changes

```typescript
// Remove:
import ContextGraph from '../components/context/ContextGraph.tsx';

// Add:
import PackageBuilder from '../components/context/PackageBuilder.tsx';
```

### 10.4 Success Criteria

- [ ] Tab reads "Package Builder" instead of "Graph"
- [ ] PackageBuilder receives contextPackage and tokenEstimate
- [ ] ContextGraph.tsx no longer imported
- [ ] Other tabs (Pipeline, Output, Compare) unchanged

---

## 11. Testing Strategy

### 11.1 Unit Tests — Stage Extraction (`contextStages.test.ts`)

| Test | What |
|------|------|
| `extractStages returns 12 stages` | Array length is 12, IDs match STAGE_DEFS |
| `concepts stage extracts business concepts` | 2 concepts → 2 nodes, 0 edges |
| `terms stage creates glossary nodes and RESOLVES_TO edges` | Mapping with glossary_term → 1 node + 1 edge |
| `terms stage skips mappings without glossary_term` | Mapping with null glossary_term → 0 nodes |
| `embedding stage uses raw_matches` | 3 raw matches → 3 nodes with discovery_source=embedding |
| `embedding stage deduplicates against prior stages` | Raw match with same ID as concept → skipped |
| `metrics stage creates metric nodes` | 2 metrics → 2 nodes with entity_type=dbt_metric |
| `physical layer stage creates table + column nodes` | 1 table with 5 columns → 6 nodes + 5 HAS_COLUMN edges |
| `physical layer dominates token estimate` | Physical layer tokenEstimate > 50% of total |
| `joins stage creates edges between existing tables` | 1 join path with 3 tables → 2 JOINS edges |
| `empty context package produces 12 stages with 0 nodes` | All stages valid, all node arrays empty |
| `no duplicate node IDs across stages` | Set of all node IDs has same size as sum of stage node counts |
| `getCumulativeState at step 0 includes only stage 0` | 2 nodes from concepts only |
| `getCumulativeState at step 7 includes stages 0-7` | All concept + term + metric + layer nodes |
| `token estimates sum within 30% of total` | `sum(stages.tokenEstimate)` ≈ `token_estimate` (±30%) |

### 11.2 Component Tests

| Test | Type | What |
|------|------|------|
| `PackageBuilder renders with stepper + graph + stats` | Component | All 4 sub-components visible |
| `PackageBuilder Next advances step` | Component | Click Next → currentStep increments |
| `PackageBuilder Prev decrements step` | Component | Click Prev → currentStep decrements |
| `StageStepperBar shows 12 steps` | Component | All 12 stage names visible |
| `StageStepperBar disables Next at last step` | Component | Next button disabled at step 11 |
| `StageStepperBar disables Prev at first step` | Component | Prev button disabled at step 0 |
| `StageStepperBar jump to completed step` | Component | Click step 2 at step 5 → jumps to 2 |
| `StageStepperBar cannot jump to future step` | Component | Click step 8 at step 5 → no change |
| `TokenBudgetBar grows with steps` | Component | Step 0 → small bar, step 7 → large bar |
| `TokenBudgetBar physical layer segment largest` | Component | Physical segment width > 50% |
| `StageDetailPanel shows entities` | Component | 3 entities → 3 detail cards visible |
| `StageDetailPanel shows discovery badges` | Component | Entity with embedding source → purple badge |
| `StageDetailPanel empty stage message` | Component | Stage with 0 details → "No entities" message |
| `RunningStatsBar displays all stats` | Component | Tables, Columns, Concepts, Joins, Metrics visible |
| `Context page shows Package Builder tab` | Component | "Package Builder" tab button visible |

### 11.3 Integration Tests

| Test | Type | What |
|------|------|------|
| `Full pipeline walkthrough` | Integration | Step through all 12 stages, verify graph grows, stats update |
| `Physical layer token jump visible` | Integration | Token bar at step 7 shows >50% jump |
| `Context page tab switch` | Integration | Switch to Package Builder → component renders |

### 11.4 Test Fixtures

Create a test fixture with a realistic `ContextPackage` containing:
- 3 business concepts
- 2 semantic mappings (1 with glossary term, 1 without)
- 2 metrics
- 4 recommended tables (1 table, 1 view, 1 dbt_model, 1 dbt_source)
- Table with 20 columns
- 1 join path
- 2 example queries

Location: `ui/src/test/fixtures/contextPackage.ts`

---

## 12. Design Decisions

| Decision | Rationale |
|----------|-----------|
| Client-side stage reconstruction | No backend changes needed. All data in existing `ContextPackage`. Avoids API versioning complexity. |
| Token estimation by JSON length / 4 | Directionally correct for identifying bloat. Exact token counts would require backend tiktoken which is overkill for a diagnostic tool. |
| dagre layout for graph | Hierarchical left-to-right flow matches the conceptual pipeline: concepts → terms → tables → columns. cose-bilkent would cluster randomly. |
| 12 steps (not 8) | Exploding Graph Traversal into 4 layers is critical for diagnosing which layer contributes bloat. The Physical Layer step is almost always the biggest. |
| No editing / exclude | Inspect-only keeps the tool simple and avoids complex state management. Changes happen by tuning pipeline params. |
| Replace Graph tab (not add) | The old ContextGraph showed the same data but without stages. Having both would confuse users. The Package Builder is strictly better. |
| Cumulative bar (not pie chart) | Left-to-right accumulation matches the pipeline metaphor. Pie charts don't show progression. |

---

## 13. Implementation Sequence

| Step | Task | Hours | Depends On |
|------|------|-------|------------|
| 1 | Stage extraction engine (`contextStages.ts`) | 5 | — |
| 2 | Test fixture (`contextPackage.ts`) | 1 | — |
| 3 | Unit tests for stage extraction | 3 | Steps 1-2 |
| 4 | StageStepperBar component | 3 | Step 1 |
| 5 | GraphCanvas: `stageMode` prop + glow styles | 2 | — |
| 6 | TokenBudgetBar component | 3 | Step 1 |
| 7 | RunningStatsBar component | 1.5 | Step 1 |
| 8 | StageDetailPanel component | 4 | Step 1 |
| 9 | PackageBuilder component (assembles 4-8) | 4 | Steps 4-8 |
| 10 | Context page integration (tab swap) | 2 | Step 9 |
| 11 | Component tests | 3 | Steps 4-10 |
| 12 | Integration tests | 2 | Steps 10-11 |
| **Total** | | **~34 hours** | |

Steps 1, 2, and 5 can be parallelized (no dependencies).
Steps 4, 6, 7, 8 can be parallelized after step 1 completes.

---

*Created: 2026-03-27*
*Feature: Context Pipeline Debugger / Package Builder*
*PRD: docs/design/GRAPH_EXPLORER_UI_PRD.md (v1.1, F76–F85, section 5.11a)*
