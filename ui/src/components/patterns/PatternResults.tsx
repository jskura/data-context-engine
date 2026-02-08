import DataTable, { type Column } from '../shared/DataTable.tsx';
import LayerBadge from '../shared/LayerBadge.tsx';
import type { PatternMatch } from '../../api/types.ts';

interface PatternResultsProps {
  matches: PatternMatch[];
  onEntityClick: (id: string) => void;
}

export default function PatternResults({ matches, onEntityClick }: PatternResultsProps) {
  const columns: Column[] = [
    {
      key: 'name',
      label: 'Name',
      render: (_, row) => {
        const id = row.entity_id as string;
        return id ? (
          <button
            onClick={(e) => { e.stopPropagation(); onEntityClick(id); }}
            className="font-mono text-xs text-blue-500 hover:underline"
          >
            {String(row.name || id)}
          </button>
        ) : (
          <span className="text-[var(--text-muted)]">{String(row.name || '—')}</span>
        );
      },
    },
    {
      key: 'entity_type',
      label: 'Type',
      render: (val) => val ? <LayerBadge entityType={String(val)} /> : <span className="text-[var(--text-muted)]">—</span>,
    },
    {
      key: 'properties',
      label: 'Properties',
      render: (val) => {
        const props = val as Record<string, unknown>;
        if (!props || Object.keys(props).length === 0) return <span className="text-[var(--text-muted)]">—</span>;
        return (
          <div className="text-xs text-[var(--text-secondary)] font-mono max-w-xs truncate">
            {Object.entries(props).slice(0, 3).map(([k, v]) => `${k}: ${String(v)}`).join(', ')}
          </div>
        );
      },
    },
  ];

  const tableData = matches.map(m => ({
    entity_id: m.entity_id,
    name: m.name,
    entity_type: m.entity_type,
    properties: m.properties,
  }));

  return <DataTable columns={columns} data={tableData} />;
}
