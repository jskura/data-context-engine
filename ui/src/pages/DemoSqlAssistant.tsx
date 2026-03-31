import { useState, useCallback, useRef, useEffect, useMemo } from 'react';
import { useRole } from '../hooks/useRole.ts';
import { useReactiveAnalysis } from '../hooks/useReactiveAnalysis.ts';
import { useQueryExecution } from '../hooks/useQueryExecution.ts';
import SqlEditor from '../components/demos/sql-assistant/SqlEditor.tsx';
import RecommendationStack from '../components/demos/sql-assistant/RecommendationStack.tsx';
import QueryResultsPanel from '../components/demos/sql-assistant/QueryResultsPanel.tsx';
import FeedbackBar from '../components/demos/shared/FeedbackBar.tsx';
import { createReasoningEvent, emitEvents } from '../components/demos/shared/ReasoningEmitter.ts';
import { insertTable, insertJoin, insertMetric, applySecurityFix, applyTermReplacement } from '../lib/queryRewriter.ts';
import type { RewriteResult } from '../lib/queryRewriter.ts';
import { fetchAllTables } from '../api/graphSchema.ts';
import { schemaCache } from '../lib/schemaCache.ts';
import type {
  TableSuggestion as TableSuggestionType,
  JoinSuggestion as JoinSuggestionType,
  SecurityWarning as SecurityWarningType,
  PerformanceWarning as PerformanceWarningType,
  TermDisambiguation,
  MetricSuggestion as MetricSuggestionType,
} from '../api/types.ts';

const EXAMPLE_SQLS = [
  `SELECT\n  c.segment,\n  SUM(m.mrr_amount) as total_mrr\nFROM fct_mrr m\nJOIN dim_customers c ON m.customer_id = c.customer_id\nGROUP BY c.segment`,
  `SELECT\n  a.industry,\n  COUNT(*) as opps,\n  AVG(CASE WHEN is_won THEN 1 ELSE 0 END) as win_rate\nFROM dim_accounts a\nJOIN stg_sfdc__opportunities o ON o.account_id = a.account_id\nGROUP BY a.industry`,
  `SELECT\n  email,\n  health_score,\n  risk_category\nFROM fct_customer_health\nWHERE risk_category = 'Critical'`,
];

const SUPPRESSION_TTL_MS = 5000;

export default function DemoSqlAssistant() {
  const { role } = useRole();
  const sessionId = useRef(crypto.randomUUID());
  const [sql, setSql] = useState('');

  // Reactive analysis replaces manual handleAnalyze (tiered: 300ms fast, 800ms full)
  const { result, analyzing, error } = useReactiveAnalysis(sql, role);

  // SQL execution
  const { result: execResult, executing, execute: executeSql } = useQueryExecution();

  const handleExecute = useCallback(() => {
    executeSql(sql);
  }, [sql, executeSql]);

  // Prefetch all table names for autocomplete on mount
  useEffect(() => {
    if (!schemaCache.initialized) {
      fetchAllTables().then(tables => {
        schemaCache.ingestFromTableList(tables);
      });
    }
  }, []);

  // Undo stack: push pre-rewrite SQL before every apply action
  const [undoStack, setUndoStack] = useState<string[]>([]);

  // Applied ID suppression: entity IDs with timestamps
  const [suppressedIds, setSuppressedIds] = useState<Map<string, number>>(new Map());

  /** Apply a rewrite with undo tracking + suppression. */
  const applyRewrite = useCallback((
    rewrite: RewriteResult,
    entityId?: string,
  ) => {
    if (!rewrite.sql) return;

    // Push current SQL onto undo stack
    setUndoStack(prev => [...prev, sql]);
    setSql(rewrite.sql);

    // Suppress this entity for 5 seconds
    if (entityId) {
      setSuppressedIds(prev => {
        const next = new Map(prev);
        next.set(entityId, Date.now());
        return next;
      });
      setTimeout(() => {
        setSuppressedIds(prev => {
          const next = new Map(prev);
          next.delete(entityId);
          return next;
        });
      }, SUPPRESSION_TTL_MS);
    }
  }, [sql]);

  // Ctrl+Z undo handler
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'z' && undoStack.length > 0) {
        e.preventDefault();
        const prev = undoStack[undoStack.length - 1];
        setUndoStack(stack => stack.slice(0, -1));
        setSql(prev);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [undoStack]);

  // Filter suppressed IDs from results before passing to RecommendationStack
  const filteredResult = useMemo(() => {
    if (!result) return null;
    const now = Date.now();
    const isActive = (id: string) => {
      const ts = suppressedIds.get(id);
      return ts != null && now - ts < SUPPRESSION_TTL_MS;
    };
    return {
      ...result,
      tables: result.tables?.filter(t => !isActive(t.entity_id)),
    };
  }, [result, suppressedIds]);

  const handleAcceptTable = useCallback((accepted: TableSuggestionType) => {
    const rewrite = insertTable(sql, accepted);
    applyRewrite(rewrite, accepted.entity_id);

    emitEvents([
      createReasoningEvent({
        event_type: 'table_selection',
        agent_id: 'demo_sql_assistant_v1',
        session_id: sessionId.current,
        user_role: role,
        chosen_entity_ids: [accepted.entity_id],
        rejected_entity_ids: (result?.tables ?? [])
          .filter(s => s.entity_id !== accepted.entity_id)
          .map(s => s.entity_id),
        confidence: accepted.confidence,
        rationale: `User accepted table suggestion: ${accepted.name}`,
        context_snapshot: { sql, suggestion_count: result?.tables?.length ?? 0 },
      }),
    ]);
  }, [sql, applyRewrite, role, result]);

  const handleAcceptJoin = useCallback((accepted: JoinSuggestionType) => {
    const rewrite = insertJoin(sql, accepted);
    applyRewrite(rewrite);

    emitEvents([
      createReasoningEvent({
        event_type: 'join_path',
        agent_id: 'demo_sql_assistant_v1',
        session_id: sessionId.current,
        user_role: role,
        chosen_entity_ids: [accepted.left_table, accepted.right_table],
        confidence: accepted.confidence,
        rationale: `User accepted join: ${accepted.left_table} → ${accepted.right_table}`,
        context_snapshot: { sql, source: accepted.source },
      }),
    ]);
  }, [sql, applyRewrite, role]);

  const handleApplySecurityFix = useCallback((warning: SecurityWarningType) => {
    const rewrite = applySecurityFix(sql, warning);
    applyRewrite(rewrite);

    emitEvents([
      createReasoningEvent({
        event_type: 'filter_application',
        agent_id: 'demo_sql_assistant_v1',
        session_id: sessionId.current,
        user_role: role,
        confidence: 1.0,
        context_snapshot: {
          column: warning.column,
          table: warning.table,
          tag: warning.tag,
          severity: warning.severity,
        },
      }),
    ]);
  }, [sql, applyRewrite, role]);

  const handleApplyPerfFix = useCallback((_warning: PerformanceWarningType) => {
    // Performance warnings are informational — no auto-fix
  }, []);

  const handleAcceptMetric = useCallback((metric: MetricSuggestionType) => {
    const rewrite = insertMetric(sql, metric);
    applyRewrite(rewrite, metric.metric_id);

    emitEvents([
      createReasoningEvent({
        event_type: 'metric_selection',
        agent_id: 'demo_sql_assistant_v1',
        session_id: sessionId.current,
        user_role: role,
        chosen_entity_ids: [metric.metric_id],
        rejected_entity_ids: (result?.metrics ?? [])
          .filter(m => m.metric_id !== metric.metric_id)
          .map(m => m.metric_id),
        confidence: metric.confidence,
        rationale: `User applied metric: ${metric.label} (${metric.sql_snippet})`,
        context_snapshot: { sql, metric_type: metric.metric_type },
      }),
    ]);
  }, [sql, applyRewrite, role, result]);

  const handleDisambiguationSelect = useCallback((term: string, interp: TermDisambiguation['interpretations'][0]) => {
    const rewrite = applyTermReplacement(sql, term, interp);
    applyRewrite(rewrite);

    emitEvents([
      createReasoningEvent({
        event_type: 'disambiguation',
        agent_id: 'demo_sql_assistant_v1',
        session_id: sessionId.current,
        user_role: role,
        chosen_entity_ids: [interp.entity_id],
        rejected_entity_ids: (result?.disambiguation ?? [])
          .find(d => d.term === term)
          ?.interpretations.filter(i => i.entity_id !== interp.entity_id)
          .map(i => i.entity_id) ?? [],
        confidence: interp.confidence,
        context_snapshot: { term, selected: interp.label },
      }),
    ]);
  }, [sql, applyRewrite, role, result]);

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">SQL Assistant</h1>

      {/* Example chips */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-xs text-[var(--text-muted)]">Examples:</span>
        {EXAMPLE_SQLS.map((ex, i) => (
          <button
            key={i}
            onClick={() => setSql(ex)}
            className="px-2.5 py-1 rounded-full bg-[var(--bg-card)] border border-[var(--border)] text-xs text-[var(--text-secondary)] hover:border-blue-500/50 hover:text-blue-400 transition-colors truncate max-w-[200px]"
          >
            {ex.split('\n')[0]}...
          </button>
        ))}
      </div>

      {/* Split pane: editor + stacked recommendations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div>
          <SqlEditor
            value={sql}
            onChange={setSql}
            placeholder="Write your SQL query here..."
            onExecute={handleExecute}
            executing={executing}
          />
          <QueryResultsPanel result={execResult} executing={executing} />
        </div>

        <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden max-h-[600px]">
          <RecommendationStack
            result={filteredResult}
            analyzing={analyzing}
            currentSql={sql}
            onAcceptTable={handleAcceptTable}
            onAcceptJoin={handleAcceptJoin}
            onApplySecurityFix={handleApplySecurityFix}
            onApplyPerfFix={handleApplyPerfFix}
            onSelectTerm={handleDisambiguationSelect}
            onApplyMetric={handleAcceptMetric}
          />
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-2 text-xs text-red-400">
          {error}
        </div>
      )}

      {/* Feedback bar */}
      {result && (
        <FeedbackBar
          agentId="demo_sql_assistant_v1"
          sessionId={sessionId.current}
          role={role}
          entityIds={result.tables?.map(t => t.entity_id) ?? []}
          originalSql={sql}
          contextSnapshot={{ sql }}
        />
      )}
    </div>
  );
}
