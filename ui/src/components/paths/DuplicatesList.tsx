import DataTable, { type Column } from '../shared/DataTable.tsx';
import LayerBadge from '../shared/LayerBadge.tsx';
import type { DuplicatePair } from '../../api/types.ts';

interface DuplicatesListProps {
  pairs: DuplicatePair[];
  onEntityClick: (id: string) => void;
}

export default function DuplicatesList({ pairs, onEntityClick }: DuplicatesListProps) {
  const columns: Column[] = [
    {
      key: 'entity_a',
      label: 'Entity A',
      render: (_, row) => (
        <button
          onClick={(e) => { e.stopPropagation(); onEntityClick(String(row.entity_a_id)); }}
          className="font-mono text-xs text-blue-500 hover:underline"
        >
          {String(row.entity_a_name)}
        </button>
      ),
    },
    {
      key: 'entity_b',
      label: 'Entity B',
      render: (_, row) => (
        <button
          onClick={(e) => { e.stopPropagation(); onEntityClick(String(row.entity_b_id)); }}
          className="font-mono text-xs text-blue-500 hover:underline"
        >
          {String(row.entity_b_name)}
        </button>
      ),
    },
    {
      key: 'type',
      label: 'Type',
      render: (_, row) => <LayerBadge entityType={String(row.entity_type)} />,
    },
    {
      key: 'score',
      label: 'Similarity',
      sortable: true,
      render: (val) => (
        <span className="font-mono text-[var(--text-primary)]">{((val as number) * 100).toFixed(0)}%</span>
      ),
    },
    {
      key: 'reason',
      label: 'Reason',
      render: (val) => (
        <span className="text-xs text-[var(--text-muted)]">{String(val)}</span>
      ),
    },
  ];

  const tableData = pairs.map(p => ({
    entity_a_id: p.entity_a.canonical_id,
    entity_a_name: p.entity_a.name,
    entity_b_id: p.entity_b.canonical_id,
    entity_b_name: p.entity_b.name,
    entity_type: p.entity_a.entity_type,
    score: p.similarity_score,
    reason: p.reason,
  }));

  return <DataTable columns={columns} data={tableData} />;
}
