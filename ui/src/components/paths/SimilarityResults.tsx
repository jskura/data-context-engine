import LayerBadge from '../shared/LayerBadge.tsx';
import type { SimilarEntity } from '../../api/types.ts';

interface SimilarityResultsProps {
  results: SimilarEntity[];
  onSelect: (id: string) => void;
}

export default function SimilarityResults({ results, onSelect }: SimilarityResultsProps) {
  if (results.length === 0) {
    return <div className="text-center py-8 text-[var(--text-muted)]">No similar entities found</div>;
  }

  return (
    <div className="space-y-2">
      {results.map(r => (
        <button
          key={r.entity.canonical_id}
          onClick={() => onSelect(r.entity.canonical_id)}
          className="w-full flex items-center gap-3 p-3 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] hover:bg-[var(--bg-card)] transition-colors text-left"
        >
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm text-blue-500 truncate">{r.entity.name}</span>
              <LayerBadge entityType={r.entity.entity_type} />
            </div>
            <div className="text-xs text-[var(--text-muted)] mt-0.5">{r.entity.source_system}</div>
          </div>
          <div className="flex flex-col items-end shrink-0">
            <span className="text-lg font-bold font-mono text-[var(--text-primary)]">
              {(r.similarity_score * 100).toFixed(0)}%
            </span>
            <div className="w-16 h-1.5 rounded-full bg-[var(--bg-card)] overflow-hidden mt-1">
              <div
                className="h-full rounded-full bg-blue-500"
                style={{ width: `${r.similarity_score * 100}%` }}
              />
            </div>
          </div>
          {r.components && Object.keys(r.components).length > 0 && (
            <div className="hidden md:flex flex-col gap-0.5 text-[10px] text-[var(--text-muted)]">
              {Object.entries(r.components).slice(0, 3).map(([k, v]) => (
                <span key={k}>{k}: {(v * 100).toFixed(0)}%</span>
              ))}
            </div>
          )}
        </button>
      ))}
    </div>
  );
}
