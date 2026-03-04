import type { RecommendPathsResponse, PathRecommendation } from '../../api/types.ts';

interface JoinPathResultsProps {
  response: RecommendPathsResponse;
  onNodeClick: (id: string) => void;
}

function shortName(id: string): string {
  return id.split('.').pop() || id;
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
          <div key={i} className="flex items-center gap-2 text-xs">
            <button
              onClick={() => onNodeClick(step.from_table)}
              className="font-mono text-blue-400 hover:underline"
            >
              {shortName(step.from_table)}
            </button>
            <span className="text-[var(--text-muted)]">&rarr;</span>
            <button
              onClick={() => onNodeClick(step.to_table)}
              className="font-mono text-blue-400 hover:underline"
            >
              {shortName(step.to_table)}
            </button>
            <span className="px-1.5 py-0.5 rounded bg-[var(--bg-secondary)] text-[var(--text-muted)] uppercase text-[10px]">
              {step.join_type}
            </span>
            <span className="text-[var(--text-muted)]">
              score {step.score.toFixed(2)}
            </span>
            {step.via_path.length > 0 && (
              <span className="text-[var(--text-muted)] italic">
                via {step.via_path.map(shortName).join(' → ')}
              </span>
            )}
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
