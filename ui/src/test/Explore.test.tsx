import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { BrowserRouter } from 'react-router-dom';
import { RoleProvider } from '../context/RoleContext.tsx';
import { EntityDetailProvider } from '../context/EntityDetailContext.tsx';
import Explore from '../pages/Explore.tsx';

const mockSearch = vi.fn().mockResolvedValue({
  query: 'test',
  results: [
    {
      entity: {
        canonical_id: 'e1',
        entity_type: 'table',
        name: 'orders',
        source_system: 'bigquery',
        extracted_at: '2024-01-01T00:00:00Z',
        properties: {},
      },
      score: 0.95,
      matched_fields: ['name'],
    },
  ],
  total: 1,
  took_ms: 12,
});

vi.mock('../api/search.ts', () => ({
  search: (...args: unknown[]) => mockSearch(...args),
}));

vi.mock('../api/layers.ts', () => ({
  getLayerEntityTypes: vi.fn().mockResolvedValue({
    physical: ['table', 'column'],
    logical: ['dbt_model'],
  }),
}));

vi.mock('../api/statistics.ts', () => ({
  getStatistics: vi.fn().mockResolvedValue({
    total_entities: 500,
    total_relationships: 100,
    entity_counts: {},
    relationship_counts: {},
    source_system_counts: { bigquery: 300 },
  }),
}));

function renderExplore() {
  return render(
    <BrowserRouter>
      <RoleProvider>
        <EntityDetailProvider>
          <Explore />
        </EntityDetailProvider>
      </RoleProvider>
    </BrowserRouter>
  );
}

describe('Explore', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('shows entity count when no search query', async () => {
    renderExplore();

    await waitFor(() => {
      expect(screen.getByText(/500 entities in the graph/)).toBeInTheDocument();
    });
  });

  it('triggers search API with correct params', async () => {
    const user = userEvent.setup();
    renderExplore();

    const input = screen.getByPlaceholderText(/search entities/i);
    await user.type(input, 'orders');

    await waitFor(() => {
      expect(mockSearch).toHaveBeenCalledWith(expect.objectContaining({
        q: 'orders',
        fuzzy: true,
        limit: 25,
        offset: 0,
      }));
    });

    await waitFor(() => {
      expect(screen.getByText('orders')).toBeInTheDocument();
    });
  });
});
