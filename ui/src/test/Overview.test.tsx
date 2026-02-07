import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { RoleProvider } from '../context/RoleContext.tsx';
import { EntityDetailProvider } from '../context/EntityDetailContext.tsx';
import Overview from '../pages/Overview.tsx';

vi.mock('../api/health.ts', () => ({
  getGraphHealth: vi.fn().mockResolvedValue({
    quality_score: 72,
    total_entities: 1158,
    total_relationships: 191,
    edge_density: 0.33,
    orphan_count: 45,
    confidence_avg: 0.85,
    low_confidence_count: 12,
    cross_layer_percentage: 15,
    tag_coverage_percentage: 60,
    freshness_percentage: 80,
    component_scores: {},
    relationship_type_distribution: {},
    timestamp: '2024-01-01T00:00:00Z',
  }),
  getGraphHealthTrends: vi.fn().mockResolvedValue({
    trends: [
      { date: '2024-01-01', quality_score: 70, edge_density: 0.3, confidence_avg: 0.8, cross_layer_percentage: 10, tag_coverage_percentage: 50, freshness_percentage: 75, total_entities: 1000, total_relationships: 150 },
      { date: '2024-01-02', quality_score: 72, edge_density: 0.33, confidence_avg: 0.85, cross_layer_percentage: 15, tag_coverage_percentage: 60, freshness_percentage: 80, total_entities: 1158, total_relationships: 191 },
    ],
    period_days: 30,
    latest_score: 72,
    score_change: 2,
  }),
}));

vi.mock('../api/statistics.ts', () => ({
  getStatistics: vi.fn().mockResolvedValue({
    total_entities: 1158,
    total_relationships: 191,
    entity_counts: { table: 50, column: 100 },
    relationship_counts: {},
    source_system_counts: { bigquery: 100, dbt: 50 },
  }),
}));

vi.mock('../api/layers.ts', () => ({
  getLayerOverview: vi.fn().mockResolvedValue({
    layers: [
      { layer: 'physical', entity_count: 200, entity_types: { table: 50 } },
      { layer: 'logical', entity_count: 100, entity_types: { dbt_model: 30 } },
    ],
    total_entities: 300,
  }),
}));

function renderOverview() {
  return render(
    <BrowserRouter>
      <RoleProvider>
        <EntityDetailProvider>
          <Overview />
        </EntityDetailProvider>
      </RoleProvider>
    </BrowserRouter>
  );
}

describe('Overview', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders metric cards with data from API', async () => {
    renderOverview();

    await waitFor(() => {
      expect(screen.getByText('1,158')).toBeInTheDocument();
    });

    expect(screen.getByText('191')).toBeInTheDocument();
  });

  it('renders the page title', () => {
    renderOverview();
    expect(screen.getByText('Graph Overview')).toBeInTheDocument();
  });
});
