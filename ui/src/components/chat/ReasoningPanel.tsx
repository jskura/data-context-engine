import { useState } from 'react';
import { ChevronDown, ChevronRight, Brain } from 'lucide-react';

interface Props {
  steps: string[];
}

export default function ReasoningPanel({ steps }: Props) {
  const [expanded, setExpanded] = useState(false);

  if (!steps.length) return null;

  return (
    <div className="rounded-lg border border-amber-500/30 bg-amber-500/5">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-2 w-full px-3 py-2 text-sm text-amber-400 hover:bg-amber-500/10 transition-colors"
      >
        {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <Brain size={14} />
        <span className="font-medium">Reasoning</span>
        <span className="text-xs text-amber-500/60">({steps.length} steps)</span>
      </button>
      {expanded && (
        <div className="px-3 pb-3 space-y-1.5">
          {steps.map((step, i) => (
            <div key={i} className="flex gap-2 text-xs text-amber-300/80">
              <span className="text-amber-500/50 font-mono shrink-0">{i + 1}.</span>
              <span>{step}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
