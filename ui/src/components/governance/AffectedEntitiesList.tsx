import DataTable, { type Column } from '../shared/DataTable.tsx';
import LayerBadge from '../shared/LayerBadge.tsx';
import ConfidenceIndicator from '../shared/ConfidenceIndicator.tsx';
import TagBadge from '../shared/TagBadge.tsx';
import type { ImpactedEntity } from '../../api/types.ts';

interface AffectedEntitiesListProps {
  entities: ImpactedEntity[];
  onEntityClick: (id: string) => void;
}

export default function AffectedEntitiesList({ entities, onEntityClick }: AffectedEntitiesListProps) {
  const columns: Column[] = [
    {
      key: 'name',
      label: 'Name',
      render: (_, row) => (
        <button
          onClick={(e) => { e.stopPropagation(); onEntityClick(String(row.entity_id)); }}
          className="font-mono text-xs text-blue-500 hover:underline"
        >
          {String(row.name || row.entity_id)}
        </button>
      ),
    },
    {
      key: 'entity_type',
      label: 'Type',
      render: (val) => val ? <LayerBadge entityType={String(val)} /> : <span className="text-[var(--text-muted)]">—</span>,
    },
    {
      key: 'depth',
      label: 'Depth',
      sortable: true,
      render: (val) => <span className="font-mono text-[var(--text-secondary)]">{String(val)}</span>,
    },
    {
      key: 'path_confidence',
      label: 'Confidence',
      render: (val) => <ConfidenceIndicator value={val as number} size="sm" />,
    },
    {
      key: 'tags',
      label: 'Tags',
      render: (_, row) => {
        const tags = row.tags as string[];
        return (
          <div className="flex flex-wrap gap-1">
            {tags?.map((t: string) => <TagBadge key={t} tag={t} variant="outline" />)}
          </div>
        );
      },
    },
  ];

  const tableData = entities.map(e => ({
    entity_id: e.entity_id,
    name: e.name,
    entity_type: e.entity_type,
    depth: e.depth,
    path_confidence: e.path_confidence,
    tags: e.tags,
  }));

  return <DataTable columns={columns} data={tableData} />;
}
