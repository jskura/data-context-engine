import PathVisualizer from './PathVisualizer.tsx';
import type { RecommendPathsResponse, PathResult } from '../../api/types.ts';

interface JoinPathResultsProps {
  response: RecommendPathsResponse;
  onNodeClick: (id: string) => void;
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
    <div className="space-y-4">
      <div className="text-sm text-[var(--text-muted)]">
        {response.recommendations.length} recommendation{response.recommendations.length !== 1 ? 's' : ''} ({response.took_ms}ms)
      </div>
      {response.warnings.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-amber-400">
          {response.warnings.join('; ')}
        </div>
      )}
      {response.recommendations.map((rec, ri) => (
        <div key={rec.recommendation_id} className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-[var(--text-primary)]">
              Recommendation #{ri + 1}
            </span>
            <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
              <span>Score: <span className="font-mono text-[var(--text-secondary)]">{rec.composite_score.toFixed(2)}</span></span>
              <span>{rec.total_hops} hops</span>
            </div>
          </div>
          {rec.join_sequence.map((step, si) => {
            const asPath: PathResult = {
              path_id: `${rec.recommendation_id}_step_${si}`,
              nodes: step.nodes,
              relationships: step.relationships,
              hop_count: step.nodes.length > 0 ? step.nodes.length - 1 : 0,
            };
            return <PathVisualizer key={si} path={asPath} onNodeClick={onNodeClick} />;
          })}
          {rec.notes.length > 0 && (
            <ul className="text-xs text-[var(--text-muted)] list-disc list-inside">
              {rec.notes.map((note, i) => (
                <li key={i}>{note}</li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}
