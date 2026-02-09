import { useState, useCallback, useRef } from 'react';
import { useRole } from '../hooks/useRole.ts';
import SqlEditor from '../components/demos/sql-assistant/SqlEditor.tsx';
import TableSuggestions from '../components/demos/sql-assistant/TableSuggestions.tsx';
import JoinSuggestions from '../components/demos/sql-assistant/JoinSuggestions.tsx';
import SecurityWarnings from '../components/demos/sql-assistant/SecurityWarnings.tsx';
import PerformanceWarnings from '../components/demos/sql-assistant/PerformanceWarnings.tsx';
import DisambiguationPanel from '../components/demos/sql-assistant/DisambiguationPanel.tsx';
import AnalysisControls from '../components/demos/sql-assistant/AnalysisControls.tsx';
import FeedbackBar from '../components/demos/shared/FeedbackBar.tsx';
import { createReasoningEvent, emitEvents } from '../components/demos/shared/ReasoningEmitter.ts';
import { analyzeSql } from '../api/sqlAssistant.ts';
import type { AnalysisComponent } from '../api/sqlAssistant.ts';
import type {
  SqlAnalysisResponse,
  TableSuggestion as TableSuggestionType,
  JoinSuggestion as JoinSuggestionType,
  SecurityWarning as SecurityWarningType,
  TermDisambiguation,
} from '../api/types.ts';

type AnalysisTab = 'tables' | 'joins' | 'security' | 'performance' | 'terms';

const EXAMPLE_SQLS = [
  `SELECT\n  c.segment,\n  SUM(m.mrr_amount) as total_mrr\nFROM fct_mrr m\nJOIN dim_customers c ON m.customer_id = c.customer_id\nGROUP BY c.segment`,
  `SELECT\n  a.industry,\n  COUNT(*) as opps,\n  AVG(CASE WHEN is_won THEN 1 ELSE 0 END) as win_rate\nFROM dim_accounts a\nJOIN stg_sfdc__opportunities o ON o.account_id = a.account_id\nGROUP BY a.industry`,
  `SELECT\n  email,\n  health_score,\n  risk_category\nFROM fct_customer_health\nWHERE risk_category = 'Critical'`,
];

export default function DemoSqlAssistant() {
  const { role } = useRole();
  const sessionId = useRef(crypto.randomUUID());

  const [sql, setSql] = useState('');
  const [components, setComponents] = useState<AnalysisComponent[]>(['tables', 'joins', 'security', 'performance', 'disambiguation']);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SqlAnalysisResponse | null>(null);
  const [activeTab, setActiveTab] = useState<AnalysisTab>('tables');

  const handleAnalyze = useCallback(async () => {
    if (!sql.trim()) return;
    setLoading(true);
    setError(null);

    try {
      const data = await analyzeSql(sql, role, components);
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Analysis failed');
    } finally {
      setLoading(false);
    }
  }, [sql, role, components]);

  const handleAcceptTable = (accepted: TableSuggestionType) => {
    // Insert table reference into SQL
    const tableRef = accepted.name;
    setSql(prev => {
      if (prev.includes(tableRef)) return prev;
      // Append JOIN or FROM clause
      if (prev.toUpperCase().includes('FROM')) {
        return `${prev}\nJOIN ${tableRef}`;
      }
      return `${prev}\nFROM ${tableRef}`;
    });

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
  };

  const handleAcceptJoin = (accepted: JoinSuggestionType) => {
    setSql(prev => `${prev}\n${accepted.sql_snippet}`);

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
  };

  const handleApplySecurityFix = (warning: SecurityWarningType) => {
    if (!warning.auto_fix_sql) return;
    setSql(prev => prev.replace(
      new RegExp(`\\b${warning.column}\\b`, 'g'),
      warning.auto_fix_sql!,
    ));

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
  };

  const handleDisambiguationSelect = (term: string, interp: TermDisambiguation['interpretations'][0]) => {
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
  };

  const tabs: { key: AnalysisTab; label: string; count?: number }[] = [
    { key: 'tables', label: 'Tables', count: result?.tables?.length },
    { key: 'joins', label: 'Joins', count: result?.joins?.length },
    { key: 'security', label: 'Security', count: result?.security?.length },
    { key: 'performance', label: 'Performance', count: result?.performance?.length },
    { key: 'terms', label: 'Terms', count: result?.disambiguation?.length },
  ];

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

      {/* Split pane: editor + analysis */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: SQL Editor */}
        <div>
          <SqlEditor
            value={sql}
            onChange={setSql}
            placeholder="Write your SQL query here..."
          />
        </div>

        {/* Right: Analysis Results */}
        <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
          {/* Tab bar */}
          <div className="flex border-b border-[var(--border)]">
            {tabs.map(t => (
              <button
                key={t.key}
                onClick={() => setActiveTab(t.key)}
                className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
                  activeTab === t.key
                    ? 'border-blue-500 text-blue-500'
                    : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                }`}
              >
                {t.label}
                {t.count != null && t.count > 0 && (
                  <span className="px-1.5 py-0.5 rounded-full bg-[var(--bg-card)] text-[10px] font-mono">
                    {t.count}
                  </span>
                )}
              </button>
            ))}
          </div>

          {/* Panel content */}
          <div className="p-4 min-h-[300px] max-h-[500px] overflow-auto">
            {!result && !loading && (
              <div className="text-center py-12 text-[var(--text-muted)]">
                <p className="text-sm">Write SQL and click Analyze to get suggestions</p>
              </div>
            )}

            {error && (
              <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3 text-sm text-red-400 mb-3">
                {error}
              </div>
            )}

            {activeTab === 'tables' && result?.tables && (
              <TableSuggestions suggestions={result.tables} onAccept={handleAcceptTable} />
            )}

            {activeTab === 'joins' && result?.joins && (
              <JoinSuggestions suggestions={result.joins} onAccept={handleAcceptJoin} />
            )}

            {activeTab === 'security' && result?.security && (
              <SecurityWarnings warnings={result.security} onApplyFix={handleApplySecurityFix} />
            )}

            {activeTab === 'performance' && result?.performance && (
              <PerformanceWarnings warnings={result.performance} />
            )}

            {activeTab === 'terms' && result?.disambiguation && (
              <DisambiguationPanel disambiguations={result.disambiguation} onSelect={handleDisambiguationSelect} />
            )}
          </div>
        </div>
      </div>

      {/* Analysis controls */}
      <AnalysisControls
        components={components}
        onChange={setComponents}
        onAnalyze={handleAnalyze}
        loading={loading}
        disabled={!sql.trim()}
      />

      {/* Feedback bar */}
      {result && (
        <FeedbackBar
          agentId="demo_sql_assistant_v1"
          sessionId={sessionId.current}
          role={role}
          entityIds={result.tables?.map(t => t.entity_id) ?? []}
          originalSql={sql}
          contextSnapshot={{ sql, components }}
        />
      )}
    </div>
  );
}
