import { ChevronDown, ChevronRight, Eye } from 'lucide-react';
import { useState } from 'react';
import type { ContextEntity } from '../../api/types.ts';
import LayerBadge from '../shared/LayerBadge.tsx';

interface ContextCategorySectionProps {
  title: string;
  color: string;
  entities?: ContextEntity[];
  data?: Record<string, unknown> | null;
  tags?: Array<{ key: string; value: string }>;
  defaultOpen?: boolean;
  onEntityClick?: (entityId: string) => void;
  onHighlightEntity?: (entityId: string) => void;
  graphEntityIds?: Set<string>;
}

export default function ContextCategorySection({
  title,
  color,
  entities,
  data,
  tags,
  defaultOpen = false,
  onEntityClick,
  onHighlightEntity,
  graphEntityIds,
}: ContextCategorySectionProps) {
  const [open, setOpen] = useState(defaultOpen);

  const itemCount = entities?.length ?? tags?.length ?? (data ? Object.keys(data).length : 0);

  return (
    <div className="border-b border-[var(--border)] last:border-b-0">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-2 px-4 py-2.5 text-left hover:bg-[var(--bg-card)] transition-colors"
      >
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <span
          className="w-2 h-2 rounded-full flex-shrink-0"
          style={{ backgroundColor: color }}
        />
        <span className="text-sm font-medium text-[var(--text-primary)] flex-1">{title}</span>
        <span className="text-xs text-[var(--text-muted)]">
          {itemCount > 0 ? `(${itemCount})` : '(0)'}
        </span>
      </button>

      {open && (
        <div className="px-4 pb-3 space-y-1">
          {/* Entity list */}
          {entities && entities.map((entity, i) => {
            const inGraph = graphEntityIds ? graphEntityIds.has(entity.entity_id) : true;
            return (
              <div key={entity.entity_id || i} className="flex items-center gap-2 py-1.5 pl-6">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => entity.entity_id && onEntityClick?.(entity.entity_id)}
                      className="text-sm text-blue-400 hover:underline truncate"
                      disabled={!entity.entity_id}
                    >
                      {entity.name || entity.entity_id}
                    </button>
                    <LayerBadge entityType={entity.entity_type} />
                    {!inGraph && (
                      <span className="text-[10px] text-[var(--text-muted)] italic">(not in view)</span>
                    )}
                  </div>
                  <p className="text-xs text-[var(--text-muted)] truncate">{entity.contribution}</p>
                </div>
                {entity.entity_id && inGraph && onHighlightEntity && (
                  <button
                    onClick={() => onHighlightEntity(entity.entity_id)}
                    className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
                    title="Highlight in graph"
                  >
                    <Eye size={12} />
                  </button>
                )}
              </div>
            );
          })}

          {/* Data (usage_stats, quality_info) */}
          {data && (
            <div className="pl-6 space-y-1">
              {Object.entries(data).map(([key, value]) => (
                <div key={key} className="flex gap-2 text-sm">
                  <span className="text-[var(--text-muted)] min-w-[120px]">{key}</span>
                  <span className="text-[var(--text-primary)] font-mono text-xs">
                    {Array.isArray(value) ? value.join(', ') : String(value ?? '—')}
                  </span>
                </div>
              ))}
            </div>
          )}

          {/* Tags */}
          {tags && (
            <div className="pl-6 flex flex-wrap gap-1.5">
              {tags.map((tag, i) => (
                <span
                  key={i}
                  className="px-2 py-0.5 text-xs rounded-full bg-[var(--bg-card)] text-[var(--text-secondary)]"
                >
                  {tag.key}: {tag.value}
                </span>
              ))}
            </div>
          )}

          {/* Empty state */}
          {itemCount === 0 && (
            <p className="pl-6 text-xs text-[var(--text-muted)] italic">No data</p>
          )}
        </div>
      )}
    </div>
  );
}
