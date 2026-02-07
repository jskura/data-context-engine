import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { RoleProvider } from '../context/RoleContext.tsx';
import { EntityDetailProvider, EntityDetailContext } from '../context/EntityDetailContext.tsx';
import EntityDetailPanel from '../components/shared/EntityDetailPanel.tsx';
import { useContext } from 'react';

// Mock API modules
vi.mock('../api/entities.ts', () => ({
  getEntity: vi.fn().mockResolvedValue({
    canonical_id: 'test-id',
    entity_type: 'table',
    name: 'test_table',
    source_system: 'bigquery',
    extracted_at: '2024-01-01T00:00:00Z',
    properties: { description: 'A test table' },
  }),
  getEntityRelationships: vi.fn().mockResolvedValue({
    entity: { canonical_id: 'test-id', entity_type: 'table', name: 'test_table', source_system: 'bigquery', extracted_at: '2024-01-01T00:00:00Z', properties: {} },
    relationships: [],
    total_relationships: 0,
  }),
}));

function TestOpener() {
  const ctx = useContext(EntityDetailContext);
  return <button onClick={() => ctx?.open('test-id')}>Open</button>;
}

function renderPanel() {
  return render(
    <BrowserRouter>
      <RoleProvider>
        <EntityDetailProvider>
          <TestOpener />
          <EntityDetailPanel />
        </EntityDetailProvider>
      </RoleProvider>
    </BrowserRouter>
  );
}

describe('EntityDetailPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders entity data when opened', async () => {
    renderPanel();
    screen.getByText('Open').click();

    await waitFor(() => {
      expect(screen.getByText('test_table')).toBeInTheDocument();
    });

    expect(screen.getByText('bigquery')).toBeInTheDocument();
  });
});
