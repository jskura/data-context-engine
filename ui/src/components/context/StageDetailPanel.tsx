import { X } from 'lucide-react';
import type { PipelineStage } from '../../lib/contextStages.ts';

interface StageDetailPanelProps {
  stage: PipelineStage;
  onClose: () => void;
}

function DiscoveryBadge({ source }: { source: string }) {
  const styles: Record<string, string> = {
    keyword: 'text-blue-400 bg-blue-500/10',
    embedding: 'text-purple-400 bg-purple-500/10',
    hybrid: 'text-green-400 bg-green-500/10',
  };
  return (
    <span className={`text-[9px] font-medium px-1.5 py-0.5 rounded ${styles[source] ?? 'text-[var(--text-muted)] bg-[var(--bg-card)]'}`}>
      {source}
    </span>
  );
}

export default function StageDetailPanel({ stage, onClose }: StageDetailPanelProps) {
  return (
    <div className="w-[260px] shrink-0 border-l border-[var(--border)] bg-[var(--bg-surface)] flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 border-b border-[var(--border)]">
        <div>
          <div className="text-xs font-semibold text-[var(--text-primary)]" style={{ color: stage.color }}>
            {stage.name}
          </div>
          <div className="text-[10px] text-[var(--text-muted)]">
            {stage.details.length} entit{stage.details.length === 1 ? 'y' : 'ies'} &middot; ~{Math.round(stage.tokenEstimate / 1000)}K tokens
          </div>
        </div>
        <button onClick={onClose} className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]">
          <X size={14} />
        </button>
      </div>

      {/* Entity list */}
      <div className="flex-1 overflow-y-auto px-2 py-2 space-y-1.5">
        {stage.details.length === 0 ? (
          <div className="text-xs text-[var(--text-muted)] py-8 text-center">
            No entities added at this stage
          </div>
        ) : (
          stage.details.map(detail => (
            <div key={detail.entityId} className="rounded-lg bg-[var(--bg-card)] px-2.5 py-2 border border-[var(--border)]/50">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-mono text-[var(--text-primary)] truncate">
                  {detail.entityName}
                </span>
                {detail.discoverySource && <DiscoveryBadge source={detail.discoverySource} />}
              </div>
              <div className="flex items-center gap-2 mt-0.5 text-[10px] text-[var(--text-muted)]">
                <span>{detail.entityType}</span>
                {detail.confidence > 0 && (
                  <>
                    <span>&middot;</span>
                    <span>{(detail.confidence * 100).toFixed(0)}%</span>
                  </>
                )}
                {detail.columnCount != null && detail.columnCount > 0 && (
                  <>
                    <span>&middot;</span>
                    <span>{detail.columnCount} cols</span>
                  </>
                )}
              </div>
              {detail.reason && (
                <div className="text-[10px] text-[var(--text-secondary)] mt-1 leading-tight">
                  {detail.reason}
                </div>
              )}
              {detail.tokenContribution != null && detail.tokenContribution > 200 && (
                <div className="text-[9px] text-[var(--text-muted)] mt-0.5 font-mono">
                  ~{Math.round(detail.tokenContribution / 1000)}K tokens
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
