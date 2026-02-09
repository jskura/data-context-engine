import { Check } from 'lucide-react';

export type PipelinePhase = 'parse' | 'traverse' | 'context' | 'generate' | 'validate';
export type PhaseStatus = 'pending' | 'active' | 'complete' | 'error';

interface PipelineStepperProps {
  phases: { key: PipelinePhase; label: string; status: PhaseStatus }[];
  onPhaseClick?: (phase: PipelinePhase) => void;
  activePhase?: PipelinePhase;
}

const PHASE_ORDER: PipelinePhase[] = ['parse', 'traverse', 'context', 'generate', 'validate'];

export default function PipelineStepper({ phases, onPhaseClick, activePhase }: PipelineStepperProps) {
  return (
    <div className="flex items-center gap-1">
      {PHASE_ORDER.map((key, i) => {
        const phase = phases.find(p => p.key === key);
        if (!phase) return null;
        const isActive = phase.status === 'active' || activePhase === key;
        const isComplete = phase.status === 'complete';
        const isError = phase.status === 'error';

        return (
          <div key={key} className="flex items-center">
            <button
              onClick={() => onPhaseClick?.(key)}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-sm font-medium transition-colors ${
                isComplete
                  ? 'bg-green-500/10 text-green-400'
                  : isActive
                    ? 'bg-blue-500/10 text-blue-400 ring-1 ring-blue-500/30'
                    : isError
                      ? 'bg-red-500/10 text-red-400'
                      : 'bg-[var(--bg-card)] text-[var(--text-muted)]'
              }`}
            >
              {isComplete ? (
                <Check size={14} />
              ) : isActive ? (
                <svg className="animate-spin h-3.5 w-3.5" viewBox="0 0 24 24" fill="none">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                </svg>
              ) : (
                <span className="w-3.5 h-3.5 rounded-full border border-current flex items-center justify-center text-[10px]">
                  {i + 1}
                </span>
              )}
              {phase.label}
            </button>
            {i < PHASE_ORDER.length - 1 && (
              <div className={`w-6 h-px mx-1 ${isComplete ? 'bg-green-500/40' : 'bg-[var(--border)]'}`} />
            )}
          </div>
        );
      })}
    </div>
  );
}
