import { ArrowRight } from 'lucide-react';
import LayerBadge from '../shared/LayerBadge.tsx';
import type { RecommendPathsResponse, PathRecommendation, JoinStep } from '../../api/types.ts';

interface JoinPathResultsProps {
  response: RecommendPathsResponse;
  onNodeClick: (id: string) => void;
}

function JoinStepPath({ step, onNodeClick }: { step: JoinStep; onNodeClick: (id: string) => void }) {
  const nodes = step.nodes;
  const rels = step.relationships;

  if (nodes.length === 0) {
    // Fallback: no full path data, just show from→to
    const shortName = (id: string) => id.split('.').pop() || id;
    return (
      <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
        <button onClick={() => onNodeClick(step.from_table)} className="font-mono text-blue-400 hover:underline">
          {shortName(step.from_table)}
        </button>
        <ArrowRight size={12} />
        <button onClick={() => onNodeClick(step.to_table)} className="font-mono text-blue-400 hover:underline">
          {shortName(step.to_table)}
        </button>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-1 overflow-x-auto py-2">
      {nodes.map((node, i) => (
        <div key={`${node.canonical_id}-${i}`} className="flex items-center gap-1 shrink-0">
          <button
            onClick={() => onNodeClick(node.canonical_id)}
            className="flex flex-col items-center gap-1 px-2 py-1.5 rounded-lg hover:bg-[var(--bg-card)] transition-colors"
          >
            <span className="text-xs font-mono text-blue-400 hover:underline whitespace-nowrap">
              {node.name}
            </span>
            <LayerBadge entityType={node.entity_type} />
          </button>
          {i < nodes.length - 1 && (
            <div className="flex flex-col items-center shrink-0">
              <ArrowRight size={12} className="text-[var(--text-muted)]" />
              {rels[i] && (
                <span className="text-[8px] text-[var(--text-muted)] font-mono max-w-20 truncate">
                  {rels[i].relationship_type}
                </span>
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

function RecommendationCard({
  rec,
  index,
  onNodeClick,
}: {
  rec: PathRecommendation;
  index: number;
  onNodeClick: (id: string) => void;
}) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] p-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-[var(--text-primary)]">
          Recommendation #{index + 1}
        </span>
        <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
          <span>Score: <span className="font-mono text-[var(--text-secondary)]">{rec.composite_score.toFixed(2)}</span></span>
          <span>{rec.total_hops} hops</span>
        </div>
      </div>

      <div className="space-y-2">
        {rec.join_sequence.map((step, i) => (
          <div key={i} className="space-y-1">
            <div className="flex items-center gap-2 text-xs">
              <span className="px-1.5 py-0.5 rounded bg-[var(--bg-secondary)] text-[var(--text-muted)] uppercase text-[10px]">
                {step.join_type}
              </span>
              <span className="text-[var(--text-muted)]">
                score {step.score.toFixed(2)}
              </span>
            </div>
            <JoinStepPath step={step} onNodeClick={onNodeClick} />
          </div>
        ))}
      </div>

      {rec.notes.length > 0 && (
        <ul className="text-xs text-[var(--text-muted)] list-disc list-inside">
          {rec.notes.map((note, i) => (
            <li key={i}>{note}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function JoinPathResults({ response, onNodeClick }: JoinPathResultsProps) {
  if (response.recommendations.length === 0) {
    return (
      <div className="text-center py-8 text-[var(--text-muted)] text-sm">
        No join path recommendations found for the selected tables
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="text-sm text-[var(--text-muted)]">
        {response.recommendations.length} recommendation{response.recommendations.length !== 1 ? 's' : ''} ({response.took_ms}ms)
      </div>
      {response.warnings.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-amber-400">
          {response.warnings.join('; ')}
        </div>
      )}
      {response.recommendations.map((rec, i) => (
        <RecommendationCard key={rec.recommendation_id} rec={rec} index={i} onNodeClick={onNodeClick} />
      ))}
    </div>
  );
}
