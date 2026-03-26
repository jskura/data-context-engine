import { Fragment } from 'react';
import { Route, ArrowRight, ExternalLink, X } from 'lucide-react';
import type { PathResult } from '../../api/types.ts';

interface PathResultOverlayProps {
  source: string;
  target: string;
  paths: PathResult[];
  currentIndex: number;
  mode: 'full' | 'joins';
  loading?: boolean;
  onNext: () => void;
  onPrev: () => void;
  onClear: () => void;
  onOpenInPaths: () => void;
}

export default function PathResultOverlay({
  source, target, paths, currentIndex, mode,
  loading, onNext, onPrev, onClear, onOpenInPaths,
}: PathResultOverlayProps) {
  const currentPath = paths[currentIndex];

  return (
    <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-20 w-full max-w-lg">
      <div className="mx-4 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]/95 backdrop-blur-sm shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between px-4 pt-3 pb-2">
          <div className="flex items-center gap-2 text-sm font-medium text-[var(--text-primary)] min-w-0">
            <Route size={14} className="shrink-0 text-[#C4A46C]" />
            <span className="truncate max-w-[140px]">{source}</span>
            <ArrowRight size={12} className="shrink-0 text-[var(--text-muted)]" />
            <span className="truncate max-w-[140px]">{target}</span>
          </div>
          <button onClick={onClear} className="shrink-0 p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]">
            <X size={14} />
          </button>
        </div>

        {loading && (
          <div className="px-4 py-6 text-center text-sm text-[var(--text-muted)] animate-pulse">
            Finding paths...
          </div>
        )}

        {!loading && paths.length === 0 && (
          <div className="px-4 py-4 text-center text-sm text-[var(--text-muted)]">
            No path found between {source} and {target} within 5 hops
          </div>
        )}

        {!loading && currentPath && (
          <>
            {/* Stats */}
            <div className="px-4 pb-2 flex items-center gap-3 text-xs text-[var(--text-secondary)]">
              <span>{currentPath.hop_count} hop{currentPath.hop_count !== 1 ? 's' : ''}</span>
              <span className="text-[var(--text-muted)]">&middot;</span>
              <span>Score: {currentPath.scores?.composite?.toFixed(2) ?? '—'}</span>
              <span className="text-[var(--text-muted)]">&middot;</span>
              <span>shortest</span>
            </div>

            {/* Path breadcrumb */}
            <div className="px-4 pb-2 flex items-center gap-1 overflow-x-auto text-xs">
              {currentPath.nodes.map((node, i) => (
                <Fragment key={node.canonical_id}>
                  <span className="shrink-0 font-mono text-[var(--text-primary)]">{node.name}</span>
                  {i < currentPath.relationships.length && (
                    <>
                      <ArrowRight size={10} className="shrink-0 text-[var(--text-muted)]" />
                      <span className="shrink-0 text-[var(--text-muted)] font-mono text-[10px]">
                        {currentPath.relationships[i].relationship_type}
                        {mode === 'joins' && (currentPath.relationships[i].properties as Record<string, unknown>)?.frequency != null && (
                          <span className="ml-1 text-[#C4A46C]">
                            ({((currentPath.relationships[i].properties as Record<string, unknown>).frequency as number).toLocaleString()})
                          </span>
                        )}
                      </span>
                    </>
                  )}
                </Fragment>
              ))}
            </div>

            {/* Footer */}
            <div className="flex items-center justify-between px-4 pb-3 pt-1 border-t border-[var(--border)]">
              <div className="flex items-center gap-2">
                <button
                  onClick={onPrev}
                  disabled={paths.length <= 1}
                  className="px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)] disabled:opacity-30"
                >
                  &#9664; Prev
                </button>
                <span className="text-xs text-[var(--text-muted)]">
                  Path {currentIndex + 1} of {paths.length}
                </span>
                <button
                  onClick={onNext}
                  disabled={paths.length <= 1}
                  className="px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)] disabled:opacity-30"
                >
                  Next &#9654;
                </button>
              </div>
              <button
                onClick={onOpenInPaths}
                className="flex items-center gap-1 px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)]"
              >
                Open in Paths <ExternalLink size={10} />
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
