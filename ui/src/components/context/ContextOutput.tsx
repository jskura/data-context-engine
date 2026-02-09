import { useState } from 'react';
import type { ContextGenerationResponse, MetricDefinition, SavedQueryInfo, SqlGuidance, ColumnRole } from '../../api/types.ts';

const ROLE_STYLES: Record<ColumnRole, string> = {
  measure: 'text-blue-400',
  dimension: 'text-purple-400',
  key: 'text-amber-400',
  temporal: 'text-cyan-400',
  attribute: 'text-[var(--text-muted)]',
};

interface ContextOutputProps {
  result: ContextGenerationResponse;
}

export default function ContextOutput({ result }: ContextOutputProps) {
  const [showJson, setShowJson] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(JSON.stringify(result.context_package, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const pkg = result.context_package;
  const metrics = pkg.metric_definitions ?? [];
  const savedQueries = pkg.saved_queries ?? [];
  const guidance = pkg.sql_guidance;

  return (
    <div className="space-y-4">
      {/* Stats bar */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
        <StatCard label="Token Estimate" value={result.token_estimate.toLocaleString()} />
        <StatCard label="Tables" value={result.tables_included.toString()} />
        <StatCard label="Columns" value={result.columns_included.toString()} />
        <StatCard label="Examples" value={result.examples_included.toString()} />
        <StatCard
          label="Metrics"
          value={metrics.length.toString()}
          accent={metrics.length > 0 ? 'blue' : undefined}
        />
        <StatCard
          label="Semantic Matches"
          value={(pkg.metadata?.embedding_discovery?.raw_matches_count ?? 0).toString()}
          accent={pkg.metadata?.embedding_discovery ? 'purple' : undefined}
        />
      </div>

      <div className="flex items-center justify-between">
        <span className="text-xs text-[var(--text-muted)]">
          Processed in {result.took_ms}ms
        </span>
        <div className="flex gap-2">
          <button
            onClick={handleCopy}
            className="px-3 py-1 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors"
          >
            {copied ? 'Copied!' : 'Copy JSON'}
          </button>
          <button
            onClick={() => setShowJson(!showJson)}
            className="px-3 py-1 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors"
          >
            {showJson ? 'Hide JSON' : 'Show JSON'}
          </button>
        </div>
      </div>

      {/* Metric Definitions */}
      {metrics.length > 0 && (
        <Section title="Metric Definitions">
          <div className="grid gap-2">
            {metrics.map((m, i) => (
              <MetricCard key={i} metric={m} />
            ))}
          </div>
        </Section>
      )}

      {/* SQL Guidance */}
      {guidance && Object.values(guidance).some(v => Array.isArray(v) ? v.length > 0 : Object.keys(v).length > 0) && (
        <Section title="SQL Generation Guidance">
          <GuidancePanel guidance={guidance} />
        </Section>
      )}

      {/* Saved Queries */}
      {savedQueries.length > 0 && (
        <Section title="Query Templates">
          <div className="grid gap-2">
            {savedQueries.map((sq, i) => (
              <SavedQueryCard key={i} query={sq} />
            ))}
          </div>
        </Section>
      )}

      {/* Tables with Column Roles */}
      {pkg.recommended_tables?.length > 0 && (
        <Section title="Tables & Column Roles">
          <div className="grid gap-2">
            {pkg.recommended_tables.map((t, i) => (
              <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
                <p className="font-mono text-sm text-[var(--text-primary)] mb-1">{t.name}</p>
                <div className="flex flex-wrap gap-1">
                  {t.columns.map((c, j) => {
                    const role = (c.role || 'attribute') as ColumnRole;
                    return (
                      <span
                        key={j}
                        className={`text-[10px] font-mono px-1.5 py-0.5 rounded bg-[var(--bg-surface)] ${ROLE_STYLES[role]}`}
                        title={`${c.data_type}${c.measure_agg ? ` (${c.measure_agg})` : ''}`}
                      >
                        {c.name}
                        {role !== 'attribute' && (
                          <span className="opacity-60 ml-0.5">[{role}]</span>
                        )}
                      </span>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </Section>
      )}

      {/* Prompt context preview */}
      {pkg.prompt_context && (
        <Section title="Prompt Context Preview">
          <pre className="text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-card)] border border-[var(--border)] rounded-xl p-4 max-h-64 overflow-auto whitespace-pre-wrap">
            {pkg.prompt_context.slice(0, 2000)}
            {pkg.prompt_context.length > 2000 && '\n\n... truncated ...'}
          </pre>
        </Section>
      )}

      {/* Full JSON tree */}
      {showJson && (
        <Section title="Full Response">
          <pre className="text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-card)] border border-[var(--border)] rounded-xl p-4 max-h-96 overflow-auto whitespace-pre-wrap">
            {JSON.stringify(pkg, null, 2)}
          </pre>
        </Section>
      )}

      {/* Explanation */}
      {result.explanation && (
        <Section title="Explanation">
          <pre className="text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-card)] border border-[var(--border)] rounded-xl p-4 max-h-48 overflow-auto whitespace-pre-wrap">
            {JSON.stringify(result.explanation, null, 2)}
          </pre>
        </Section>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-2">{title}</p>
      {children}
    </div>
  );
}

function StatCard({ label, value, accent }: { label: string; value: string; accent?: string }) {
  const accentMap: Record<string, string> = { purple: 'text-purple-400', blue: 'text-blue-400' };
  const accentClass = accent ? (accentMap[accent] ?? 'text-[var(--text-primary)]') : 'text-[var(--text-primary)]';
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-center">
      <p className={`text-lg font-bold ${accentClass}`}>{value}</p>
      <p className="text-xs text-[var(--text-muted)]">{label}</p>
    </div>
  );
}

function MetricCard({ metric }: { metric: MetricDefinition }) {
  const typeColors: Record<string, string> = {
    simple: 'bg-blue-500/15 text-blue-400',
    derived: 'bg-purple-500/15 text-purple-400',
    cumulative: 'bg-cyan-500/15 text-cyan-400',
    ratio: 'bg-amber-500/15 text-amber-400',
  };
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
      <div className="flex items-center gap-2 mb-1">
        <span className="font-mono text-sm text-[var(--text-primary)]">{metric.name}</span>
        <span className={`text-[10px] px-1.5 py-0.5 rounded ${typeColors[metric.metric_type] || 'bg-gray-500/15 text-gray-400'}`}>
          {metric.metric_type}
        </span>
        {metric.label && metric.label !== metric.name && (
          <span className="text-xs text-[var(--text-muted)]">{metric.label}</span>
        )}
      </div>
      {metric.sql_snippet && (
        <pre className="text-xs font-mono text-emerald-400 bg-[var(--bg-surface)] rounded px-2 py-1 overflow-x-auto">
          {metric.sql_snippet}
        </pre>
      )}
      {metric.dimensions.length > 0 && (
        <p className="text-[10px] text-[var(--text-muted)] mt-1">
          Dimensions: <span className="font-mono">{metric.dimensions.join(', ')}</span>
        </p>
      )}
    </div>
  );
}

function SavedQueryCard({ query }: { query: SavedQueryInfo }) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
      <p className="font-mono text-sm text-[var(--text-primary)]">{query.name}</p>
      {query.description && <p className="text-xs text-[var(--text-muted)] mt-0.5">{query.description}</p>}
      <div className="mt-1.5 space-y-0.5">
        <p className="text-[10px] text-[var(--text-muted)]">
          Metrics: <span className="font-mono text-blue-400">{query.metrics.join(', ')}</span>
        </p>
        {query.group_by.length > 0 && (
          <p className="text-[10px] text-[var(--text-muted)]">
            Group by: <span className="font-mono text-purple-400">{query.group_by.join(', ')}</span>
          </p>
        )}
      </div>
    </div>
  );
}

function GuidancePanel({ guidance }: { guidance: SqlGuidance }) {
  return (
    <div className="space-y-2">
      {Object.keys(guidance.metric_expressions).length > 0 && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
          <p className="text-xs font-medium text-[var(--text-secondary)] mb-1">Metric Expressions</p>
          {Object.entries(guidance.metric_expressions).map(([name, expr]) => (
            <div key={name} className="flex items-center gap-2 text-xs">
              <span className="font-mono text-[var(--text-primary)]">{name}</span>
              <span className="text-[var(--text-muted)]">=</span>
              <span className="font-mono text-emerald-400">{expr}</span>
            </div>
          ))}
        </div>
      )}
      {guidance.business_rules.length > 0 && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
          <p className="text-xs font-medium text-[var(--text-secondary)] mb-1">Business Rules</p>
          {guidance.business_rules.map((rule, i) => (
            <p key={i} className="text-xs text-[var(--text-muted)]">{rule}</p>
          ))}
        </div>
      )}
      {guidance.recommended_filters.length > 0 && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
          <p className="text-xs font-medium text-[var(--text-secondary)] mb-1">Recommended Filters</p>
          {guidance.recommended_filters.map((f, i) => (
            <p key={i} className="text-xs font-mono text-amber-400">
              {f.table ? `${f.table}: ` : ''}{f.condition}
            </p>
          ))}
        </div>
      )}
      {guidance.grain_hints.length > 0 && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
          <p className="text-xs font-medium text-[var(--text-secondary)] mb-1">Table Grain</p>
          {guidance.grain_hints.map((g, i) => (
            <p key={i} className="text-xs text-[var(--text-muted)]">
              <span className="font-mono text-[var(--text-primary)]">{g.table}</span>: {g.grain}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
