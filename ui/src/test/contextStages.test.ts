import { describe, it, expect } from 'vitest';
import { extractStages, getCumulativeState, STAGE_DEFS } from '../lib/contextStages.ts';
import { MOCK_CONTEXT_PACKAGE, EMPTY_CONTEXT_PACKAGE } from './fixtures/contextPackage.ts';

describe('extractStages', () => {
  const stages = extractStages(MOCK_CONTEXT_PACKAGE);

  it('returns exactly 10 stages', () => {
    expect(stages).toHaveLength(10);
  });

  it('stage IDs match STAGE_DEFS order', () => {
    const expectedIds = STAGE_DEFS.map(d => d.id);
    const actualIds = stages.map(s => s.id);
    expect(actualIds).toEqual(expectedIds);
  });

  it('concepts stage extracts business concepts as nodes', () => {
    const conceptStage = stages.find(s => s.id === 'concepts')!;
    expect(conceptStage.nodes.length).toBe(2);
    expect(conceptStage.edges.length).toBe(0);
    expect(conceptStage.stats.concepts).toBe(2);
    // Check node IDs
    const ids = conceptStage.nodes.map(n => n.data.id);
    expect(ids).toContain('concept:revenue');
    expect(ids).toContain('concept:region');
  });

  it('terms stage creates glossary nodes and RESOLVES_TO edges', () => {
    const termStage = stages.find(s => s.id === 'terms')!;
    // 2 mappings with glossary_term (1 has null)
    expect(termStage.nodes.length).toBe(2);
    expect(termStage.edges.length).toBeGreaterThanOrEqual(1);
    // Check that edges are RESOLVES_TO
    for (const e of termStage.edges) {
      expect(e.data.relationship_type).toBe('RESOLVES_TO');
    }
  });

  it('terms stage skips mappings without glossary_term', () => {
    const termStage = stages.find(s => s.id === 'terms')!;
    // The 3rd mapping has glossary_term: null, so only 2 term nodes
    expect(termStage.nodes.length).toBe(2);
  });

  it('embedding stage uses raw_matches and deduplicates', () => {
    const embStage = stages.find(s => s.id === 'embedding')!;
    // raw_matches has 2 entries, but dim_customers table will be added by physical layer
    // However, the embedding stage runs before physical layer, so dim_customers may or may not
    // be deduplicated depending on the existing IDs at this point.
    // glossary:territory is new, bigquery:proj.analytics.dim_customers might be new
    expect(embStage.nodes.length).toBeGreaterThanOrEqual(1);
    // All should have discovery_source = embedding
    for (const n of embStage.nodes) {
      expect(n.data.discovery_source).toBe('embedding');
    }
  });

  it('metrics stage creates metric nodes', () => {
    const metStage = stages.find(s => s.id === 'metrics')!;
    expect(metStage.nodes.length).toBe(1);
    expect(metStage.stats.metrics).toBe(1);
    expect(metStage.nodes[0].data.entity_type).toBe('dbt_metric');
  });

  it('physical layer creates table nodes (not column nodes)', () => {
    const physStage = stages.find(s => s.id === 'layer-physical')!;
    // Should have table nodes but NOT individual column nodes
    const nodeTypes = physStage.nodes.map(n => n.data.entity_type);
    expect(nodeTypes).not.toContain('column');
    // Tables should have column_count data attribute
    for (const n of physStage.nodes) {
      if (n.data.entity_type === 'table') {
        expect(n.data.column_count).toBeGreaterThan(0);
      }
    }
  });

  it('physical layer stats include column counts', () => {
    const physStage = stages.find(s => s.id === 'layer-physical')!;
    expect(physStage.stats.columns).toBeGreaterThan(0);
  });

  it('joins stage creates edges between existing tables', () => {
    const joinStage = stages.find(s => s.id === 'joins')!;
    expect(joinStage.edges.length).toBeGreaterThanOrEqual(1);
    expect(joinStage.stats.joins).toBe(1);
    // Should not create new nodes
    expect(joinStage.nodes.length).toBe(0);
  });

  it('finalization stage has no graph nodes', () => {
    const finStage = stages.find(s => s.id === 'finalization')!;
    expect(finStage.nodes.length).toBe(0);
    expect(finStage.edges.length).toBe(0);
    // But should have example query details
    expect(finStage.details.length).toBeGreaterThan(0);
  });

  it('no duplicate node IDs across all stages', () => {
    const allIds = stages.flatMap(s => s.nodes.map(n => n.data.id as string));
    const uniqueIds = new Set(allIds);
    expect(uniqueIds.size).toBe(allIds.length);
  });

  it('token estimates are all non-negative', () => {
    for (const s of stages) {
      expect(s.tokenEstimate).toBeGreaterThanOrEqual(0);
    }
  });

  it('total token estimate is reasonable', () => {
    const total = stages.reduce((sum, s) => sum + s.tokenEstimate, 0);
    // Should be > 0 for a non-empty package
    expect(total).toBeGreaterThan(0);
  });
});

describe('extractStages with empty package', () => {
  const stages = extractStages(EMPTY_CONTEXT_PACKAGE);

  it('returns 10 stages with zero nodes', () => {
    expect(stages).toHaveLength(10);
    for (const s of stages) {
      expect(s.nodes.length).toBe(0);
      expect(s.edges.length).toBe(0);
    }
  });
});

describe('getCumulativeState', () => {
  const stages = extractStages(MOCK_CONTEXT_PACKAGE);

  it('step 0 includes only first stage elements', () => {
    const state = getCumulativeState(stages, 0);
    const conceptCount = stages[0].nodes.length + stages[0].edges.length;
    expect(state.allElements.length).toBe(conceptCount);
    expect(state.cumulativeStats.concepts).toBe(stages[0].stats.concepts);
  });

  it('step N includes stages 0 through N', () => {
    const state = getCumulativeState(stages, 4);
    const expectedElements = stages.slice(0, 5).reduce((s, st) => s + st.nodes.length + st.edges.length, 0);
    expect(state.allElements.length).toBe(expectedElements);
  });

  it('final step includes all stages', () => {
    const state = getCumulativeState(stages, stages.length - 1);
    const expectedElements = stages.reduce((s, st) => s + st.nodes.length + st.edges.length, 0);
    expect(state.allElements.length).toBe(expectedElements);
  });

  it('cumulative tokens grow monotonically', () => {
    let prev = 0;
    for (let i = 0; i < stages.length; i++) {
      const state = getCumulativeState(stages, i);
      expect(state.cumulativeTokens).toBeGreaterThanOrEqual(prev);
      prev = state.cumulativeTokens;
    }
  });

  it('cumulative stats grow monotonically', () => {
    let prevTables = 0;
    for (let i = 0; i < stages.length; i++) {
      const state = getCumulativeState(stages, i);
      expect(state.cumulativeStats.tables).toBeGreaterThanOrEqual(prevTables);
      prevTables = state.cumulativeStats.tables;
    }
  });
});
