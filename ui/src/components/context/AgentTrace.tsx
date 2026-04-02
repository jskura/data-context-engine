import { useState, useRef, useEffect } from 'react';
import type { ContextSearchResultData } from '../../api/types.ts';

// ---------------------------------------------------------------------------
// Types for live trace events
// ---------------------------------------------------------------------------

export interface TraceEvent {
  type: 'tool_call' | 'tool_result' | 'reasoning' | 'result' | 'error';
  data: Record<string, unknown>;
  timestamp: number;
}

// ---------------------------------------------------------------------------
// AgentTrace: shows live timer, tool calls, reasoning, and results
// ---------------------------------------------------------------------------

interface AgentTraceProps {
  events: TraceEvent[];
  result?: ContextSearchResultData | null;
  loading?: boolean;
  processingTimeMs?: number;
  elapsedMs?: number;
}

export default function AgentTrace({ events, result, loading, processingTimeMs, elapsedMs }: AgentTraceProps) {
  const [expandedTools, setExpandedTools] = useState<Set<number>>(new Set());
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom as events arrive
  useEffect(() => {
    if (scrollRef.current && loading) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [events.length, loading]);

  const toggleTool = (idx: number) => {
    setExpandedTools(prev => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  const finalTime = processingTimeMs || elapsedMs || 0;

  // Parse events into a flat list of displayable items
  const items = buildDisplayItems(events);

  return (
    <div className="space-y-4">
      {/* Live timer bar */}
      {(loading || finalTime > 0) && (
        <div className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] px-4 py-3">
          <div className="flex items-center gap-3">
            {loading && (
              <div className="relative flex h-3 w-3">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-3 w-3 bg-blue-500" />
              </div>
            )}
            {!loading && result && (
              <svg className="h-4 w-4 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            )}
            <span className="text-sm text-[var(--text-primary)] font-medium">
              {loading ? 'Agent searching...' : result ? 'Search complete' : 'Done'}
            </span>
          </div>
          <div className="flex items-center gap-4">
            {/* Tool call count */}
            <span className="text-xs text-[var(--text-muted)]">
              {items.filter(i => i.type === 'tool_call').length} tool calls
            </span>
            {/* Timer */}
            <span className="font-mono text-sm tabular-nums text-[var(--text-primary)]">
              {formatTime(loading ? (elapsedMs || 0) : finalTime)}
            </span>
          </div>
        </div>
      )}

      {/* Stats cards (when done) */}
      {result && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <StatCard label="Tables" value={result.tables.length.toString()} />
          <StatCard label="Joins" value={result.joins.length.toString()} />
          <StatCard label="Concepts" value={result.concepts.length.toString()} />
          <StatCard label="Confidence" value={`${(result.confidence * 100).toFixed(0)}%`} />
          <StatCard label="Model" value={result.model_used?.split('/').pop()?.replace('gemini-', '') || '?'} />
        </div>
      )}

      {/* Live event feed */}
      {items.length > 0 && (
        <div
          ref={scrollRef}
          className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden max-h-[60vh] overflow-y-auto"
        >
          <div className="px-3 py-2 border-b border-[var(--border)] bg-[var(--bg-card)] sticky top-0 z-10">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              Agent Activity
            </span>
          </div>
          <div className="divide-y divide-[var(--border)]/50">
            {items.map((item, idx) => (
              <div key={idx}>
                {item.type === 'tool_call' && (
                  <ToolCallItem
                    tool={item.tool!}
                    args={item.args!}
                    durationMs={item.durationMs}
                    expanded={expandedTools.has(idx)}
                    onToggle={() => toggleTool(idx)}
                    offsetMs={item.offsetMs}
                  />
                )}
                {item.type === 'reasoning' && (
                  <div className="px-4 py-2.5 text-xs text-[var(--text-secondary)] leading-relaxed">
                    <div className="flex items-start gap-2">
                      <ThinkIcon />
                      <span className="whitespace-pre-wrap flex-1">{item.text}</span>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
          {/* Loading pulse at bottom */}
          {loading && (
            <div className="px-4 py-3 flex items-center gap-2 text-xs text-[var(--text-muted)]">
              <svg className="animate-spin h-3.5 w-3.5 text-blue-500" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
              </svg>
              Thinking...
            </div>
          )}
        </div>
      )}

      {/* Final result details */}
      {result && <ResultDetails result={result} />}

      {/* Empty state */}
      {!result && !loading && events.length === 0 && (
        <div className="text-center py-16 text-[var(--text-muted)]">
          <p className="text-lg mb-2">Super Search</p>
          <p className="text-sm">Enter a question and click Generate to see the AI agent search the knowledge graph in real-time.</p>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Display item builder
// ---------------------------------------------------------------------------

interface DisplayItem {
  type: 'tool_call' | 'reasoning';
  tool?: string;
  args?: Record<string, unknown>;
  durationMs?: number;
  text?: string;
  offsetMs: number;
}

function buildDisplayItems(events: TraceEvent[]): DisplayItem[] {
  const items: DisplayItem[] = [];
  const firstTs = events[0]?.timestamp || 0;

  for (let i = 0; i < events.length; i++) {
    const ev = events[i];
    const offsetMs = Math.round((ev.timestamp - firstTs) * 1000);

    if (ev.type === 'tool_call') {
      // Look ahead for matching tool_result
      let durationMs = 0;
      for (let j = i + 1; j < events.length && j < i + 20; j++) {
        if (events[j].type === 'tool_result') {
          durationMs = (events[j].data.duration_ms as number) || 0;
          break;
        }
      }
      items.push({
        type: 'tool_call',
        tool: (ev.data.tool as string) || 'unknown',
        args: (ev.data.args as Record<string, unknown>) || {},
        durationMs,
        offsetMs,
      });
    } else if (ev.type === 'reasoning') {
      const text = (ev.data.text as string) || '';
      if (text.trim()) {
        // Merge consecutive reasoning events
        const lastItem = items[items.length - 1];
        if (lastItem?.type === 'reasoning') {
          lastItem.text = (lastItem.text || '') + text;
        } else {
          items.push({ type: 'reasoning', text, offsetMs });
        }
      }
    }
  }

  return items;
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function ToolCallItem({
  tool, args, durationMs, expanded, onToggle, offsetMs,
}: {
  tool: string;
  args: Record<string, unknown>;
  durationMs?: number;
  expanded: boolean;
  onToggle: () => void;
  offsetMs: number;
}) {
  // Summarize args inline
  const argSummary = Object.entries(args)
    .map(([k, v]) => `${k}=${typeof v === 'string' ? `"${v}"` : JSON.stringify(v)}`)
    .join(', ');

  return (
    <div>
      <button
        onClick={onToggle}
        className="w-full flex items-center gap-2 px-4 py-2 text-left hover:bg-[var(--bg-card)] transition-colors"
      >
        <ToolIcon />
        <span className="text-xs font-mono text-blue-400">{tool}</span>
        <span className="text-[10px] text-[var(--text-muted)] truncate flex-1">
          ({argSummary})
        </span>
        <span className="text-[10px] font-mono text-[var(--text-muted)] shrink-0 tabular-nums">
          +{(offsetMs / 1000).toFixed(1)}s
        </span>
        {durationMs != null && durationMs > 0 && (
          <span className="text-[10px] font-mono text-emerald-400 shrink-0">
            {durationMs.toFixed(0)}ms
          </span>
        )}
        <svg className={`w-3 h-3 text-[var(--text-muted)] transition-transform shrink-0 ${expanded ? 'rotate-180' : ''}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>
      {expanded && (
        <div className="px-4 pb-2 border-t border-[var(--border)]/30 ml-8">
          <pre className="text-[10px] font-mono text-[var(--text-secondary)] whitespace-pre-wrap mt-1 max-h-40 overflow-y-auto">
            {JSON.stringify(args, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}

function ResultDetails({ result }: { result: ContextSearchResultData }) {
  const [expanded, setExpanded] = useState<string | null>(null);

  return (
    <div className="space-y-4">
      {/* Reasoning */}
      {result.reasoning && (
        <Section title="Agent Reasoning">
          <p className="text-sm text-[var(--text-secondary)] whitespace-pre-wrap leading-relaxed">{result.reasoning}</p>
        </Section>
      )}

      {/* Tables */}
      {result.tables.length > 0 && (
        <Section title={`Recommended Tables (${result.tables.length})`}>
          <div className="space-y-2">
            {result.tables.map((t, i) => (
              <div
                key={i}
                className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 cursor-pointer hover:border-blue-500/30 transition-colors"
                onClick={() => setExpanded(expanded === t.entity_id ? null : t.entity_id)}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm text-[var(--text-primary)]">{t.name}</span>
                    {t.dataset && <span className="text-[10px] text-[var(--text-muted)]">{t.dataset}</span>}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] text-[var(--text-muted)]">{t.columns.length} cols</span>
                    <span className="text-xs font-mono text-[var(--text-muted)]">{(t.confidence * 100).toFixed(0)}%</span>
                  </div>
                </div>
                {t.description && <p className="text-xs text-[var(--text-muted)] mt-1 line-clamp-2">{t.description}</p>}
                {t.relevance_reasoning && <p className="text-xs text-blue-400 mt-1">{t.relevance_reasoning}</p>}
                {expanded === t.entity_id && t.columns.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-2 pt-2 border-t border-[var(--border)]/30">
                    {t.columns.map((c, j) => (
                      <span
                        key={j}
                        className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                          c.is_key ? 'bg-amber-500/10 text-amber-400' :
                          c.relevance === 'measure' ? 'bg-green-500/10 text-green-400' :
                          'bg-[var(--bg-surface)] text-[var(--text-muted)]'
                        }`}
                        title={[c.data_type, c.description].filter(Boolean).join(' — ')}
                      >
                        {c.name}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </Section>
      )}

      {/* Joins */}
      {result.joins.length > 0 && (
        <Section title={`Join Paths (${result.joins.length})`}>
          <div className="space-y-1">
            {result.joins.map((j, i) => (
              <div key={i} className="flex items-center gap-2 text-xs">
                <span className="font-mono text-[var(--text-primary)]">{j.from_table}</span>
                <span className="text-[var(--text-muted)]">&rarr;</span>
                <span className="font-mono text-[var(--text-primary)]">{j.to_table}</span>
                <span className="text-[10px] text-blue-400 ml-1">{j.join_condition}</span>
              </div>
            ))}
          </div>
        </Section>
      )}

      {/* Concepts */}
      {result.concepts.length > 0 && (
        <Section title={`Resolved Concepts (${result.concepts.length})`}>
          <div className="flex flex-wrap gap-2">
            {result.concepts.map((c, i) => (
              <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] px-3 py-2">
                <span className="text-xs font-medium text-[var(--text-primary)]">{c.concept}</span>
                {c.resolved_name && <span className="text-[10px] text-emerald-400 ml-2">&rarr; {c.resolved_name}</span>}
                {c.definition && <p className="text-[10px] text-[var(--text-muted)] mt-0.5 line-clamp-1">{c.definition}</p>}
              </div>
            ))}
          </div>
        </Section>
      )}

      {/* Error */}
      {result.error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4">
          <p className="text-sm text-red-400">{result.error}</p>
        </div>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <p className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-2">{title}</p>
      {children}
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-center">
      <p className="text-lg font-bold text-[var(--text-primary)]">{value}</p>
      <p className="text-xs text-[var(--text-muted)]">{label}</p>
    </div>
  );
}

function ToolIcon() {
  return (
    <svg className="w-3.5 h-3.5 text-blue-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
    </svg>
  );
}

function ThinkIcon() {
  return (
    <svg className="w-3.5 h-3.5 text-[var(--text-muted)] shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
    </svg>
  );
}

function formatTime(ms: number): string {
  const seconds = ms / 1000;
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  const minutes = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${minutes}:${secs.toFixed(0).padStart(2, '0')}`;
}
