import { Lightbulb, BookOpen, Sparkles, BarChart2, Briefcase, Diamond, Layers, Database, GitMerge, Package, PanelRightOpen } from 'lucide-react';
import type { PipelineStage } from '../../lib/contextStages.ts';

const ICON_MAP: Record<string, React.ComponentType<{ size?: number; className?: string }>> = {
  Lightbulb, BookOpen, Sparkles, BarChart2, Briefcase, Diamond, Layers, Database, GitMerge, Package,
};

interface StageTimelineProps {
  stages: PipelineStage[];
  currentStep: number;
  onJump: (step: number) => void;
  onToggleDetail: () => void;
}

export default function StageTimeline({ stages, currentStep, onJump, onToggleDetail }: StageTimelineProps) {
  return (
    <div className="w-[140px] shrink-0 border-r border-[var(--border)] bg-[var(--bg-surface)] flex flex-col">
      <div className="px-3 py-2 border-b border-[var(--border)] flex items-center justify-between">
        <span className="text-[10px] font-semibold uppercase tracking-widest text-[var(--text-muted)]">
          Pipeline
        </span>
        <button
          onClick={onToggleDetail}
          className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
          title="Toggle detail panel"
        >
          <PanelRightOpen size={12} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto py-1">
        {stages.map((stage, i) => {
          const isCompleted = i < currentStep;
          const isCurrent = i === currentStep;
          const isFuture = i > currentStep;
          const Icon = ICON_MAP[stage.icon] || Package;
          const nodeCount = stage.nodes.length;

          return (
            <button
              key={stage.id}
              onClick={() => !isFuture && onJump(i)}
              disabled={isFuture}
              className={`w-full flex items-center gap-2 px-3 py-1.5 text-left transition-all duration-200 relative
                ${isCurrent ? 'bg-[var(--bg-card)]' : 'hover:bg-[var(--bg-card)]/50'}
                ${isFuture ? 'opacity-30 cursor-default' : 'cursor-pointer'}
              `}
            >
              {/* Vertical connector line */}
              {i > 0 && (
                <div
                  className="absolute left-[21px] -top-[2px] w-px h-[6px]"
                  style={{ backgroundColor: isCompleted || isCurrent ? stages[i - 1].color : 'var(--border)' }}
                />
              )}
              {i < stages.length - 1 && (
                <div
                  className="absolute left-[21px] bottom-[-2px] w-px h-[6px]"
                  style={{ backgroundColor: isCompleted ? stage.color : 'var(--border)' }}
                />
              )}

              {/* Stage dot */}
              <div
                className={`w-4 h-4 rounded-full flex items-center justify-center shrink-0 transition-all duration-300 ${
                  isCurrent ? 'ring-2 ring-offset-1 ring-offset-[var(--bg-surface)]' : ''
                }`}
                style={{
                  backgroundColor: isCompleted || isCurrent ? stage.color : 'transparent',
                  borderColor: stage.color,
                  borderWidth: isFuture ? 1.5 : 0,
                  // ring color set via ring-2 class + custom border
                }}
              >
                <Icon size={9} className={isCompleted || isCurrent ? 'text-white' : 'text-[var(--text-muted)]'} />
              </div>

              {/* Stage name + count */}
              <div className="min-w-0 flex-1">
                <div className={`text-[11px] truncate ${
                  isCurrent ? 'font-semibold text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                }`}>
                  {stage.name}
                </div>
                {(isCompleted || isCurrent) && nodeCount > 0 && (
                  <div className="text-[9px] text-[var(--text-muted)]">
                    {nodeCount} node{nodeCount !== 1 ? 's' : ''}
                  </div>
                )}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
