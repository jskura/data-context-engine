import DataTable, { type Column } from '../shared/DataTable.tsx';
import LayerBadge from '../shared/LayerBadge.tsx';
import ConfidenceIndicator from '../shared/ConfidenceIndicator.tsx';
import type { LineageNode, Relationship } from '../../api/types.ts';

interface LineageTableProps {
  nodes: LineageNode[];
  relationships: Relationship[];
  onEntityClick: (id: string) => void;
}

export default function LineageTable({ nodes, relationships, onEntityClick }: LineageTableProps) {
  const columns: Column[] = [
    {
      key: 'name',
      label: 'Name',
      sortable: true,
      render: (_, row) => (
        <span className="font-mono text-blue-500 cursor-pointer hover:underline">
          {String(row.name)}
        </span>
      ),
    },
    {
      key: 'type',
      label: 'Type',
      render: (_, row) => <LayerBadge entityType={String(row.entity_type)} />,
    },
    {
      key: 'depth',
      label: 'Depth',
      sortable: true,
      render: (val) => <span className="font-mono text-[var(--text-secondary)]">{String(val)}</span>,
    },
    {
      key: 'path',
      label: 'Path',
      render: (_, row) => {
        const p = row.path as string[];
        return (
          <span className="text-xs text-[var(--text-muted)] font-mono">
            {p && p.length > 0 ? p.join(' → ') : '—'}
          </span>
        );
      },
    },
    {
      key: 'confidence',
      label: 'Confidence',
      render: (_, row) => {
        const entityId = String(row.canonical_id);
        const rel = relationships.find(r => r.target_id === entityId || r.source_id === entityId);
        return <ConfidenceIndicator value={rel?.confidence ?? 0} size="sm" />;
      },
    },
  ];

  const tableData = nodes.map(n => ({
    canonical_id: n.entity.canonical_id,
    name: n.entity.name,
    entity_type: n.entity.entity_type,
    depth: n.depth,
    path: n.path,
  }));

  return (
    <DataTable
      columns={columns}
      data={tableData}
      onRowClick={(row) => onEntityClick(String(row.canonical_id))}
    />
  );
}
