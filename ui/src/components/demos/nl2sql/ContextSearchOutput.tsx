import { useState } from 'react';
import type { ContextSearchResultData } from '../../../api/types.ts';

interface ContextSearchOutputProps {
  data: ContextSearchResultData;
}

export default function ContextSearchOutput({ data }: ContextSearchOutputProps) {
  const confidenceColor = data.confidence >= 0.8
    ? 'text-green-400'
    : data.confidence >= 0.5
      ? 'text-amber-400'
      : 'text-red-400';

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">Context Search Results</h3>
        <div className="flex items-center gap-3">
          <span className={`text-sm font-mono font-medium ${confidenceColor}`}>
            {(data.confidence * 100).toFixed(0)}% confidence
          </span>
          <span className="text-xs text-[var(--text-muted)]">
            {data.processing_time_ms.toFixed(0)}ms
          </span>
        </div>
      </div>

      {/* Stats row */}
      <div className="flex gap-4">
        <StatPill color="blue" value={data.tables.length} label="Tables" />
        <StatPill color="purple" value={data.joins.length} label="Joins" />
        <StatPill color="amber" value={data.concepts.length} label="Concepts" />
        <StatPill color="emerald" value={data.tool_calls.length} label="Tool Calls" />
      </div>

      {/* Tool calls — inline chips */}
      {data.tool_calls.length > 0 && (
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
            Tools used:
          </span>
          {data.tool_calls.map((tc, i) => (
            <span
              key={i}
              className="inline-flex items-center gap-1 rounded-full bg-blue-500/10 border border-blue-500/20 px-2 py-0.5 text-[10px] font-mono text-blue-400"
              title={JSON.stringify(tc.arguments)}
            >
              <ToolIcon />
              {tc.tool_name}
              {tc.duration_ms > 0 && (
                <span className="text-blue-400/50">{tc.duration_ms.toFixed(0)}ms</span>
              )}
            </span>
          ))}
        </div>
      )}

      {/* Reasoning — formatted */}
      {data.reasoning && <FormattedReasoning text={data.reasoning} />}

      {/* Concepts */}
      {data.concepts.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-[var(--text-muted)] mb-2 uppercase tracking-wider">Resolved Concepts</h4>
          <div className="flex flex-wrap gap-2">
            {data.concepts.map((c, i) => (
              <span key={i} className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/10 px-2.5 py-1 text-xs text-amber-400">
                <span className="font-medium">{c.concept}</span>
                {c.resolved_name && c.resolved_name !== c.concept && (
                  <span className="text-amber-400/60"> → {c.resolved_name}</span>
                )}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Tables */}
      {data.tables.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-[var(--text-muted)] mb-2 uppercase tracking-wider">Discovered Tables</h4>
          <div className="space-y-2">
            {data.tables.map((t, i) => (
              <TableCard key={i} table={t} />
            ))}
          </div>
        </div>
      )}

      {/* Joins */}
      {data.joins.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-[var(--text-muted)] mb-2 uppercase tracking-wider">Join Paths</h4>
          <div className="space-y-1">
            {data.joins.map((j, i) => (
              <div key={i} className="text-xs font-mono text-[var(--text-secondary)]">
                <span className="text-purple-400">{j.from_table}</span>
                <span className="text-[var(--text-muted)]"> ↔ </span>
                <span className="text-purple-400">{j.to_table}</span>
                <span className="text-[var(--text-muted)] ml-2">{j.join_condition}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* SQL guidance */}
      {data.sql_guidance && Object.keys(data.sql_guidance).length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-[var(--text-muted)] mb-2 uppercase tracking-wider">SQL Guidance</h4>
          <div className="space-y-2">
            {Object.entries(data.sql_guidance).map(([key, value]) => (
              <div key={key} className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-3">
                <span className="text-xs font-medium text-[var(--text-primary)]">{key}:</span>
                <p className="text-xs text-[var(--text-secondary)] mt-0.5">{value}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}


// =============================================================================
// Formatted Reasoning
// =============================================================================

type SegmentType = 'thinking' | 'sql' | 'result';

interface Segment {
  type: SegmentType;
  text: string;
}

const SQL_KEYWORDS = /^\s*(SELECT|WITH|FROM|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|MERGE|EXPLAIN)\b/i;
const SQL_FENCE = /^```(sql|bq|bigquery)?$/i;
const THINKING_PATTERNS = /^(I found|I see|looking at|searching|comparing|the question|based on|let me|checking|examining|it (seems|appears|looks)|this (table|column|metric)|after reviewing|the user|note that|however|alternatively|since|because|notice that)/i;
const RESULT_PATTERNS = /^(recommended|selected|the best|using table|for this question|in summary|therefore|the answer|to answer|result:|conclusion|final|overall|here are the)/i;

function classifyParagraph(text: string): SegmentType {
  const trimmed = text.trim();
  if (RESULT_PATTERNS.test(trimmed)) return 'result';
  if (THINKING_PATTERNS.test(trimmed)) return 'thinking';
  if (trimmed.startsWith('- ') || trimmed.startsWith('* ') || trimmed.startsWith('• ')) return 'result';
  return 'thinking';
}

function parseReasoning(text: string): Segment[] {
  const segments: Segment[] = [];
  const lines = text.split('\n');
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Fenced SQL block
    if (SQL_FENCE.test(line.trim())) {
      i++;
      const sqlLines: string[] = [];
      while (i < lines.length && !line.trim().startsWith('```')) {
        if (/^```/.test(lines[i].trim())) { i++; break; }
        sqlLines.push(lines[i]);
        i++;
      }
      if (sqlLines.length > 0) {
        segments.push({ type: 'sql', text: sqlLines.join('\n') });
      }
      continue;
    }

    // Bare SQL statement (multi-line: collect until blank line or non-SQL)
    if (SQL_KEYWORDS.test(line)) {
      const sqlLines: string[] = [line];
      i++;
      while (i < lines.length) {
        const next = lines[i].trim();
        if (next === '') break;
        sqlLines.push(lines[i]);
        i++;
      }
      segments.push({ type: 'sql', text: sqlLines.join('\n') });
      continue;
    }

    // Blank line — skip
    if (line.trim() === '') {
      i++;
      continue;
    }

    // Text paragraph — collect until blank line or SQL
    const paraLines: string[] = [line];
    i++;
    while (i < lines.length) {
      const next = lines[i];
      if (next.trim() === '' || SQL_KEYWORDS.test(next) || SQL_FENCE.test(next.trim())) break;
      paraLines.push(next);
      i++;
    }
    const paraText = paraLines.join('\n');
    segments.push({ type: classifyParagraph(paraText), text: paraText });
  }

  return segments;
}

function FormattedReasoning({ text }: { text: string }) {
  const segments = parseReasoning(text);

  if (segments.length === 0) return null;

  return (
    <div className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] overflow-hidden">
      <div className="px-3 py-2 border-b border-[var(--border)] bg-[var(--bg-surface)]">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
          Agent Reasoning
        </span>
      </div>
      <div className="p-3 space-y-2">
        {segments.map((seg, i) => (
          <ReasoningSegment key={i} segment={seg} />
        ))}
      </div>
    </div>
  );
}

function ReasoningSegment({ segment }: { segment: Segment }) {
  if (segment.type === 'sql') {
    return (
      <div className="relative rounded-md bg-[var(--bg-surface)] border border-[var(--border)] overflow-hidden">
        <div className="absolute top-1.5 right-2">
          <span className="text-[9px] font-semibold uppercase tracking-wider bg-blue-500/20 text-blue-400 px-1.5 py-0.5 rounded">
            SQL
          </span>
        </div>
        <pre className="p-3 pr-14 text-xs font-mono text-[var(--text-primary)] whitespace-pre-wrap overflow-auto">
          {segment.text}
        </pre>
      </div>
    );
  }

  if (segment.type === 'result') {
    return (
      <div className="flex gap-2 border-l-2 border-emerald-500/40 pl-3 py-1">
        <CheckIcon />
        <p className="text-sm text-[var(--text-primary)] whitespace-pre-wrap leading-relaxed flex-1">
          {segment.text}
        </p>
      </div>
    );
  }

  // thinking
  return (
    <div className="flex gap-2 border-l-2 border-blue-500/20 pl-3 py-1">
      <ThinkIcon />
      <p className="text-sm text-[var(--text-secondary)] italic whitespace-pre-wrap leading-relaxed flex-1">
        {segment.text}
      </p>
    </div>
  );
}


// =============================================================================
// Sub-components
// =============================================================================

function StatPill({ color, value, label }: { color: string; value: number; label: string }) {
  const colors: Record<string, string> = {
    blue: 'bg-blue-500/5 border-blue-500/20 text-blue-400',
    purple: 'bg-purple-500/5 border-purple-500/20 text-purple-400',
    amber: 'bg-amber-500/5 border-amber-500/20 text-amber-400',
    emerald: 'bg-emerald-500/5 border-emerald-500/20 text-emerald-400',
  };
  return (
    <div className={`rounded-lg border px-3 py-2 text-center ${colors[color]}`}>
      <div className="text-lg font-bold">{value}</div>
      <div className="text-xs text-[var(--text-muted)]">{label}</div>
    </div>
  );
}

function TableCard({ table }: { table: ContextSearchResultData['tables'][0] }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div
      className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-3 cursor-pointer hover:border-blue-500/30 transition-colors"
      onClick={() => setExpanded(!expanded)}
    >
      <div className="flex items-center justify-between mb-1">
        <span className="text-sm font-mono font-medium text-blue-400">
          {table.dataset ? `${table.dataset}.${table.name}` : table.name}
        </span>
        <span className="text-xs font-mono text-[var(--text-muted)]">
          {(table.confidence * 100).toFixed(0)}%
        </span>
      </div>
      {table.description && (
        <p className="text-xs text-[var(--text-muted)] mb-1">{table.description}</p>
      )}
      {table.relevance_reasoning && (
        <p className="text-xs text-[var(--text-secondary)] italic mb-1">{table.relevance_reasoning}</p>
      )}
      {(expanded || table.columns.length <= 10) && table.columns.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-1">
          {table.columns.map((col, j) => (
            <span
              key={j}
              className={`rounded px-1.5 py-0.5 text-[10px] font-mono ${
                col.is_key
                  ? 'bg-amber-500/10 text-amber-400'
                  : col.relevance === 'measure'
                    ? 'bg-green-500/10 text-green-400'
                    : 'bg-[var(--bg-surface)] text-[var(--text-muted)]'
              }`}
              title={[col.data_type, col.description].filter(Boolean).join(' — ')}
            >
              {col.name}
              {col.is_key && <span className="text-amber-400 ml-0.5">*</span>}
            </span>
          ))}
        </div>
      )}
      {!expanded && table.columns.length > 10 && (
        <div className="flex flex-wrap gap-1 mt-1">
          {table.columns.slice(0, 10).map((col, j) => (
            <span key={j} className="rounded bg-[var(--bg-surface)] px-1.5 py-0.5 text-[10px] font-mono text-[var(--text-muted)]">
              {col.name}
              {col.is_key && <span className="text-amber-400 ml-0.5">*</span>}
            </span>
          ))}
          <span className="text-[10px] text-[var(--text-muted)]">+{table.columns.length - 10} more</span>
        </div>
      )}
    </div>
  );
}

function ToolIcon() {
  return (
    <svg className="w-2.5 h-2.5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
    </svg>
  );
}

function ThinkIcon() {
  return (
    <svg className="w-3.5 h-3.5 text-blue-400/50 shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
    </svg>
  );
}
