import { useState } from 'react';
import { ChevronDown, ChevronRight, Brain, Database, BookOpen, Code2, Table2 } from 'lucide-react';
import SQLViewer from './SQLViewer.tsx';
import DataTable from './DataTable.tsx';
import type { ChatEvent, ContextSnapshotData } from '../../api/conversationalAnalytics.ts';

interface Props {
  role: 'user' | 'assistant';
  text?: string;
  events?: ChatEvent[];
  loading?: boolean;
  context_snapshot?: ContextSnapshotData | null;
}

// ── Agent Thinking panel ───────────────────────────────────────────

function AgentThinkingPanel({ steps }: { steps: string[] }) {
  const [open, setOpen] = useState(false);
  if (!steps.length) return null;

  return (
    <div className="rounded-lg border border-violet-500/25 bg-violet-500/5">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 w-full px-3 py-2 text-sm text-violet-400 hover:bg-violet-500/10 transition-colors rounded-lg"
      >
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <Brain size={14} />
        <span className="font-medium">Show agent thinking</span>
        <span className="ml-auto text-xs text-violet-500/50">{steps.length} step{steps.length !== 1 ? 's' : ''}</span>
      </button>
      {open && (
        <div className="px-3 pb-3 space-y-2 border-t border-violet-500/15 pt-2">
          {steps.map((step, i) => (
            <div key={i} className="flex gap-2 text-xs text-violet-300/80">
              <span className="text-violet-500/50 font-mono shrink-0 pt-0.5">{i + 1}.</span>
              <span className="leading-relaxed">{step}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Provided Context panel ─────────────────────────────────────────

function ContextPanel({ snapshot }: { snapshot: ContextSnapshotData }) {
  const [open, setOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<'tables' | 'glossary' | 'system'>('tables');

  const stats = snapshot.stats || {};
  const tableCount = snapshot.tables?.length ?? 0;
  const glossaryCount = snapshot.glossary?.length ?? 0;
  const columnCount = stats.column_count ?? snapshot.tables?.reduce((n, t) => n + (t.columns?.length ?? 0), 0) ?? 0;

  return (
    <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/5">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 w-full px-3 py-2 text-sm text-emerald-400 hover:bg-emerald-500/10 transition-colors rounded-lg"
      >
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <Database size={14} />
        <span className="font-medium">Show provided context</span>
        <div className="ml-auto flex items-center gap-2 text-xs text-emerald-500/60">
          {tableCount > 0 && <span>{tableCount} table{tableCount !== 1 ? 's' : ''}</span>}
          {columnCount > 0 && <span>· {columnCount} columns</span>}
          {glossaryCount > 0 && <span>· {glossaryCount} terms</span>}
          {snapshot.role && <span>· {snapshot.role}</span>}
        </div>
      </button>

      {open && (
        <div className="border-t border-emerald-500/15">
          {/* Tabs */}
          <div className="flex gap-0.5 px-3 pt-2 pb-1">
            {[
              { id: 'tables' as const, label: 'Tables', icon: Table2, show: tableCount > 0 },
              { id: 'glossary' as const, label: 'Glossary', icon: BookOpen, show: glossaryCount > 0 },
              { id: 'system' as const, label: 'System instruction', icon: Code2, show: !!snapshot.system_instruction },
            ].filter(t => t.show).map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                  activeTab === tab.id
                    ? 'bg-emerald-500/20 text-emerald-300'
                    : 'text-emerald-500/50 hover:text-emerald-400 hover:bg-emerald-500/10'
                }`}
              >
                <tab.icon size={11} />
                {tab.label}
              </button>
            ))}
          </div>

          {/* Tables tab */}
          {activeTab === 'tables' && (
            <div className="px-3 pb-3 space-y-2 max-h-72 overflow-y-auto">
              {snapshot.tables?.map((table, i) => (
                <div key={i} className="rounded-md border border-emerald-500/15 bg-[var(--bg-card)] overflow-hidden">
                  {/* Table header */}
                  <div className="flex items-start gap-2 px-3 py-2 border-b border-emerald-500/10">
                    <Table2 size={12} className="text-emerald-400 shrink-0 mt-0.5" />
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-emerald-300 font-mono truncate">
                        {table.dataset_id ? `${table.dataset_id}.${table.table_id || table.name}` : table.name}
                      </div>
                      {table.description && (
                        <div className="text-xs text-[var(--text-muted)] mt-0.5 leading-relaxed">
                          {table.description}
                        </div>
                      )}
                    </div>
                    {table.columns?.length > 0 && (
                      <span className="ml-auto text-[10px] text-emerald-500/50 shrink-0">
                        {table.columns.length} col{table.columns.length !== 1 ? 's' : ''}
                      </span>
                    )}
                  </div>
                  {/* Columns */}
                  {table.columns?.length > 0 && (
                    <div className="px-3 py-2 space-y-1">
                      {table.columns.map((col, j) => (
                        <div key={j} className="flex items-baseline gap-2">
                          <span className="text-[11px] font-mono text-[var(--text-secondary)] shrink-0">{col.name}</span>
                          {col.description && (
                            <span className="text-[10px] text-[var(--text-muted)] truncate">{col.description}</span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                  {/* Tags */}
                  {table.tags?.length > 0 && (
                    <div className="flex flex-wrap gap-1 px-3 pb-2">
                      {table.tags.map((tag, j) => (
                        <span key={j} className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Glossary tab */}
          {activeTab === 'glossary' && (
            <div className="px-3 pb-3 space-y-1.5 max-h-64 overflow-y-auto">
              {snapshot.glossary?.map((term, i) => (
                <div key={i} className="rounded-md border border-emerald-500/15 bg-[var(--bg-card)] px-3 py-2">
                  <div className="text-xs font-semibold text-emerald-300">{term.term}</div>
                  {term.definition && (
                    <div className="text-xs text-[var(--text-muted)] mt-0.5 leading-relaxed">{term.definition}</div>
                  )}
                  {term.synonyms?.length > 0 && (
                    <div className="text-[10px] text-emerald-500/50 mt-1">
                      also: {term.synonyms.join(', ')}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* System instruction tab */}
          {activeTab === 'system' && (
            <div className="px-3 pb-3">
              <pre className="text-[11px] text-[var(--text-secondary)] font-mono bg-[var(--bg-card)] rounded-md border border-[var(--border)] p-3 overflow-x-auto max-h-64 leading-relaxed whitespace-pre-wrap">
                {snapshot.system_instruction}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Main ChatMessage component ─────────────────────────────────────

export default function ChatMessage({ role, text, events, loading, context_snapshot }: Props) {
  if (role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] px-4 py-2.5 rounded-2xl rounded-tr-sm bg-blue-600 text-white text-sm">
          {text}
        </div>
      </div>
    );
  }

  // Assistant message — compose from events
  const thoughts: string[] = [];
  const texts: string[] = [];
  let sql: string | undefined;
  let data: { columns: string[]; rows: Record<string, unknown>[] } | undefined;
  let chartBase64: string | undefined;
  let totalTimeMs: number | undefined;
  let errorMsg: string | undefined;

  for (const ev of events || []) {
    switch (ev.event_type) {
      case 'thought':
      case 'progress':
        if (ev.text) thoughts.push(ev.text);
        break;
      case 'text':
        if (ev.text) texts.push(ev.text);
        break;
      case 'sql':
        if (ev.sql) sql = ev.sql;
        break;
      case 'data':
        if (ev.data) data = ev.data;
        break;
      case 'chart':
        if (ev.chart) chartBase64 = ev.chart;
        break;
      case 'done':
        if (ev.total_time_ms) totalTimeMs = ev.total_time_ms;
        break;
      case 'error':
        if (ev.error) errorMsg = ev.error;
        break;
    }
  }

  const isDone = !loading;

  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] space-y-2">
        {loading && !events?.length && (
          <div className="flex items-center gap-2 text-sm text-[var(--text-muted)]">
            <div className="w-1.5 h-1.5 rounded-full bg-blue-500 animate-pulse" />
            Thinking...
          </div>
        )}

        {texts.length > 0 && (
          <div className="px-4 py-2.5 rounded-2xl rounded-tl-sm bg-[var(--bg-card)] border border-[var(--border)] text-sm text-[var(--text-primary)] whitespace-pre-wrap">
            {texts.join('\n')}
          </div>
        )}

        {sql && <SQLViewer sql={sql} />}

        {data && <DataTable columns={data.columns} rows={data.rows} />}

        {chartBase64 && (
          <div className="rounded-lg border border-[var(--border)] overflow-hidden">
            <img src={`data:image/png;base64,${chartBase64}`} alt="Chart" className="max-w-full" />
          </div>
        )}

        {errorMsg && (
          <div className="px-4 py-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-sm text-red-400">
            {errorMsg}
          </div>
        )}

        {/* Disclosure panels — shown after response is complete */}
        {isDone && (
          <div className="space-y-1.5 pt-0.5">
            {thoughts.length > 0 && <AgentThinkingPanel steps={thoughts} />}
            {context_snapshot && <ContextPanel snapshot={context_snapshot} />}
          </div>
        )}

        {totalTimeMs !== undefined && (
          <div className="text-[10px] text-[var(--text-muted)]">
            {(totalTimeMs / 1000).toFixed(1)}s
          </div>
        )}
      </div>
    </div>
  );
}
