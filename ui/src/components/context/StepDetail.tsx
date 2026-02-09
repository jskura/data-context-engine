import ConfidenceIndicator from '../shared/ConfidenceIndicator.tsx';
import type {
  BusinessConcept,
  DiscoverySource,
  EmbeddingDiscoveryStats,
  SemanticMapping,
  TableRecommendation,
  JoinPath,
  ExampleQuery,
  MetricDefinition,
} from '../../api/types.ts';

const CONCEPT_TYPE_COLORS: Record<string, string> = {
  metric: 'bg-blue-500/15 text-blue-400',
  dimension: 'bg-purple-500/15 text-purple-400',
  entity: 'bg-emerald-500/15 text-emerald-400',
  filter: 'bg-amber-500/15 text-amber-400',
  temporal: 'bg-cyan-500/15 text-cyan-400',
};

const DISCOVERY_BADGE_STYLES: Record<string, string> = {
  embedding: 'bg-purple-500/15 text-purple-400 border-purple-500/30',
  hybrid: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  keyword: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
};

export function DiscoveryBadge({ source }: { source?: DiscoverySource }) {
  if (!source || source === 'keyword') return null;
  return (
    <span className={`text-[10px] px-1.5 py-0.5 rounded border ${DISCOVERY_BADGE_STYLES[source] || ''}`}>
      {source}
    </span>
  );
}

export function SemanticDiscoveryDetail({ stats }: { stats?: EmbeddingDiscoveryStats }) {
  if (!stats) {
    return <p className="text-sm text-[var(--text-muted)]">Embedding discovery not available</p>;
  }
  return (
    <div className="text-sm text-[var(--text-muted)] space-y-1">
      <div className="flex items-center gap-4">
        <span>Glossary: <span className="font-mono text-[var(--text-primary)]">{stats.glossary_matches_count}</span></span>
        <span>Tables: <span className="font-mono text-[var(--text-primary)]">{stats.table_matches_count}</span></span>
        <span>Total: <span className="font-mono text-[var(--text-primary)]">{stats.raw_matches_count}</span></span>
      </div>
      <div className="flex items-center gap-4">
        <span>Search time: <span className="font-mono text-[var(--text-primary)]">{stats.search_time_ms.toFixed(0)}ms</span></span>
        <span>Candidates: <span className="font-mono text-[var(--text-primary)]">{stats.total_candidates}</span></span>
        <span>Min similarity: <span className="font-mono text-[var(--text-primary)]">{stats.min_similarity_used}</span></span>
      </div>
    </div>
  );
}

export function ConceptsDetail({ concepts }: { concepts: BusinessConcept[] }) {
  if (!concepts.length) return <p className="text-sm text-[var(--text-muted)]">No concepts extracted</p>;
  return (
    <div className="flex flex-wrap gap-2">
      {concepts.map((c, i) => (
        <div key={i} className="flex items-center gap-2">
          <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${CONCEPT_TYPE_COLORS[c.type] || 'bg-gray-500/15 text-gray-400'}`}>
            {c.concept}
          </span>
          <span className="text-[10px] text-[var(--text-muted)]">{c.type}</span>
          <ConfidenceIndicator value={c.confidence} size="sm" />
        </div>
      ))}
    </div>
  );
}

export function MappingsDetail({ mappings }: { mappings: SemanticMapping[] }) {
  if (!mappings.length) return <p className="text-sm text-[var(--text-muted)]">No mappings found</p>;
  return (
    <div className="space-y-2">
      {mappings.map((m, i) => (
        <div key={i} className="flex items-start gap-3 text-sm">
          <span className="font-medium text-[var(--text-primary)] min-w-[100px]">{m.concept.concept}</span>
          <span className="text-[var(--text-muted)]">&rarr;</span>
          {m.glossary_term ? (
            <div className="flex-1">
              <span className="text-emerald-400">{m.glossary_term.term_name}</span>
              <span className="text-[10px] ml-2 text-[var(--text-muted)]">{m.glossary_term.match_type}</span>
              {m.glossary_term.definition && (
                <p className="text-xs text-[var(--text-muted)] mt-0.5 line-clamp-1">{m.glossary_term.definition}</p>
              )}
            </div>
          ) : (
            <span className="text-[var(--text-muted)] italic">no glossary match</span>
          )}
          <ConfidenceIndicator value={m.confidence} size="sm" />
        </div>
      ))}
    </div>
  );
}

export function TablesDetail({ tables }: { tables: TableRecommendation[] }) {
  if (!tables.length) return <p className="text-sm text-[var(--text-muted)]">No tables recommended</p>;
  return (
    <div className="space-y-2">
      {tables.map((t, i) => (
        <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm text-[var(--text-primary)]">{t.name}</span>
              <DiscoveryBadge source={t.discovery_source} />
            </div>
            <div className="flex items-center gap-3">
              <span className="text-xs text-[var(--text-muted)]">{t.columns.length} cols</span>
              <ConfidenceIndicator value={t.relevance_score} size="sm" />
            </div>
          </div>
          {t.description && <p className="text-xs text-[var(--text-muted)] mt-1 line-clamp-1">{t.description}</p>}
          {t.relevance_reason && <p className="text-xs text-blue-400 mt-1">{t.relevance_reason}</p>}
          {t.warnings.length > 0 && (
            <div className="flex gap-1 mt-1">
              {t.warnings.map((w, j) => (
                <span key={j} className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400">{w}</span>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

export function JoinPathsDetail({ paths }: { paths: JoinPath[] }) {
  if (!paths.length) return <p className="text-sm text-[var(--text-muted)]">No join paths discovered</p>;
  return (
    <div className="space-y-3">
      {paths.map((p, i) => (
        <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
          <div className="flex items-center gap-2 flex-wrap">
            {p.table_names.map((name, j) => (
              <span key={j} className="flex items-center gap-2">
                <span className="font-mono text-xs text-[var(--text-primary)] px-2 py-0.5 rounded bg-blue-500/10">{name}</span>
                {j < p.table_names.length - 1 && (
                  <span className="text-[var(--text-muted)]">&rarr;</span>
                )}
              </span>
            ))}
          </div>
          <div className="flex items-center gap-4 mt-2">
            <ConfidenceIndicator value={p.path_confidence} size="sm" />
            <span className="text-xs text-[var(--text-muted)]">{p.path_length} hops</span>
          </div>
          {p.conditions.length > 0 && (
            <div className="mt-2 text-xs text-[var(--text-muted)] space-y-0.5">
              {p.conditions.map((c, j) => (
                <div key={j}>
                  <span className="font-mono">{c.left_column}</span>
                  <span className="mx-1 text-blue-400">{c.join_type}</span>
                  <span className="font-mono">{c.right_column}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

export function ExamplesDetail({ examples }: { examples: ExampleQuery[] }) {
  if (!examples.length) return <p className="text-sm text-[var(--text-muted)]">No example queries matched</p>;
  return (
    <div className="space-y-3">
      {examples.map((e, i) => (
        <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
          <div className="flex items-center justify-between mb-1">
            <p className="text-sm text-[var(--text-primary)]">{e.natural_language}</p>
            <div className="flex items-center gap-2">
              {e.verified && <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400">verified</span>}
              <ConfidenceIndicator value={e.similarity_score} size="sm" />
            </div>
          </div>
          <pre className="text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-surface)] rounded p-2 mt-2 overflow-x-auto">{e.sql}</pre>
        </div>
      ))}
    </div>
  );
}

const METRIC_TYPE_COLORS: Record<string, string> = {
  simple: 'bg-blue-500/15 text-blue-400',
  derived: 'bg-purple-500/15 text-purple-400',
  cumulative: 'bg-cyan-500/15 text-cyan-400',
  ratio: 'bg-amber-500/15 text-amber-400',
};

export function MetricsDetail({ metrics }: { metrics: MetricDefinition[] }) {
  if (!metrics.length) return <p className="text-sm text-[var(--text-muted)]">No metrics resolved from semantic layer</p>;
  return (
    <div className="space-y-2">
      {metrics.map((m, i) => (
        <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm text-[var(--text-primary)]">{m.name}</span>
              <span className={`text-[10px] px-1.5 py-0.5 rounded ${METRIC_TYPE_COLORS[m.metric_type] || 'bg-gray-500/15 text-gray-400'}`}>
                {m.metric_type}
              </span>
            </div>
            <ConfidenceIndicator value={m.relevance_score} size="sm" />
          </div>
          {m.label && m.label !== m.name && (
            <p className="text-xs text-[var(--text-secondary)] mt-0.5">{m.label}</p>
          )}
          {m.sql_snippet && (
            <pre className="text-xs font-mono text-emerald-400 bg-[var(--bg-surface)] rounded px-2 py-1 mt-1.5 overflow-x-auto">
              {m.sql_snippet}
            </pre>
          )}
          {m.dimensions.length > 0 && (
            <div className="flex flex-wrap gap-1 mt-1.5">
              <span className="text-[10px] text-[var(--text-muted)]">dims:</span>
              {m.dimensions.slice(0, 5).map((d, j) => (
                <span key={j} className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-purple-500/10 text-purple-400">{d}</span>
              ))}
              {m.dimensions.length > 5 && (
                <span className="text-[10px] text-[var(--text-muted)]">+{m.dimensions.length - 5}</span>
              )}
            </div>
          )}
          {m.filters.length > 0 && (
            <div className="flex flex-wrap gap-1 mt-1">
              <span className="text-[10px] text-[var(--text-muted)]">filters:</span>
              {m.filters.map((f, j) => (
                <span key={j} className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400">{f}</span>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
