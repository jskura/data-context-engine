import type { PipelineStage } from '../../lib/contextStages.ts';

interface TokenBudgetBarProps {
  stages: PipelineStage[];
  currentStep: number;
  totalTokenEstimate: number;
}

export default function TokenBudgetBar({ stages, currentStep, totalTokenEstimate }: TokenBudgetBarProps) {
  const total = Math.max(totalTokenEstimate, 1);
  const cumTokens = stages.slice(0, currentStep + 1).reduce((s, st) => s + st.tokenEstimate, 0);

  return (
    <div className="shrink-0 px-3 py-2 border-t border-[var(--border)] bg-[var(--bg-surface)]">
      <div className="flex items-center justify-between mb-1">
        <span className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)]">
          Token Budget
        </span>
        <span className="text-[10px] font-mono text-[var(--text-secondary)]">
          ~{Math.round(cumTokens / 1000)}K / ~{Math.round(total / 1000)}K
        </span>
      </div>
      <div className="flex h-3 rounded-full overflow-hidden bg-[var(--bg-card)] border border-[var(--border)]">
        {stages.slice(0, currentStep + 1).map((stage, i) => {
          const pct = (stage.tokenEstimate / total) * 100;
          if (stage.tokenEstimate === 0) return null;
          return (
            <div
              key={stage.id}
              className="relative group transition-all duration-500 ease-out"
              style={{
                width: `${Math.max(pct, 1.5)}%`,
                backgroundColor: stage.color,
                opacity: i === currentStep ? 1 : 0.65,
              }}
            >
              {/* Tooltip */}
              <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 hidden group-hover:block z-30 pointer-events-none">
                <div className="bg-[var(--bg-surface)] border border-[var(--border)] rounded-lg px-2.5 py-1.5 text-[10px] whitespace-nowrap shadow-xl">
                  <div className="font-medium text-[var(--text-primary)]">{stage.name}</div>
                  <div className="text-[var(--text-muted)]">
                    ~{Math.round(stage.tokenEstimate / 1000)}K tokens ({Math.round(pct)}%)
                  </div>
                  {stage.stats.tables > 0 && (
                    <div className="text-[var(--text-muted)]">{stage.stats.tables} tables, {stage.stats.columns} columns</div>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
