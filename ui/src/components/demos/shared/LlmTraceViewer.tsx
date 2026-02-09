import { useState } from 'react';
import { ChevronRight, ChevronDown, Cpu } from 'lucide-react';
import type { LlmTraceEntry } from '../../../api/types.ts';

interface LlmTraceViewerProps {
  traces: LlmTraceEntry[];
}

export default function LlmTraceViewer({ traces }: LlmTraceViewerProps) {
  const [expanded, setExpanded] = useState(false);
  const [expandedPhase, setExpandedPhase] = useState<string | null>(null);

  if (traces.length === 0) return null;

  const totalTokens = traces.reduce((s, t) => s + t.tokens_prompt + t.tokens_completion, 0);
  const totalLatency = traces.reduce((s, t) => s + t.latency_ms, 0);

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)]">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-2 w-full px-4 py-3 text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
      >
        {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <Cpu size={14} />
        <span className="font-medium">LLM Trace</span>
        <span className="text-xs text-[var(--text-muted)] ml-2">
          {traces.length} calls · {totalTokens.toLocaleString()} tokens · {totalLatency.toLocaleString()}ms
        </span>
      </button>

      {expanded && (
        <div className="border-t border-[var(--border)] divide-y divide-[var(--border)]">
          {traces.map((trace) => {
            const isOpen = expandedPhase === trace.phase;
            return (
              <div key={trace.phase}>
                <button
                  onClick={() => setExpandedPhase(isOpen ? null : trace.phase)}
                  className="flex items-center gap-3 w-full px-4 py-2.5 text-sm hover:bg-[var(--bg-surface)] transition-colors"
                >
                  {isOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                  <span className="font-medium text-[var(--text-primary)]">{trace.phase}</span>
                  <span className="text-xs text-[var(--text-muted)]">{trace.model}</span>
                  <span className="ml-auto text-xs text-[var(--text-muted)]">
                    {trace.tokens_prompt + trace.tokens_completion} tokens · {trace.latency_ms}ms
                  </span>
                </button>

                {isOpen && (
                  <div className="px-4 pb-3 space-y-3">
                    <div>
                      <label className="text-xs font-medium text-[var(--text-muted)] uppercase">Prompt</label>
                      <pre className="mt-1 text-xs text-[var(--text-secondary)] bg-[var(--bg-surface)] rounded p-3 overflow-auto max-h-48 whitespace-pre-wrap">
                        {trace.prompt}
                      </pre>
                    </div>
                    <div>
                      <label className="text-xs font-medium text-[var(--text-muted)] uppercase">Response</label>
                      <pre className="mt-1 text-xs text-[var(--text-secondary)] bg-[var(--bg-surface)] rounded p-3 overflow-auto max-h-48 whitespace-pre-wrap">
                        {trace.response}
                      </pre>
                    </div>
                    <div className="flex gap-4 text-xs text-[var(--text-muted)]">
                      <span>Prompt tokens: {trace.tokens_prompt}</span>
                      <span>Completion tokens: {trace.tokens_completion}</span>
                      <span>Latency: {trace.latency_ms}ms</span>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
