import { ShieldAlert, Table2, GitBranch, Gauge, HelpCircle, BarChart3 } from 'lucide-react';
import RecommendationSection from './RecommendationSection.tsx';
import TableCard from './cards/TableCard.tsx';
import JoinCard from './cards/JoinCard.tsx';
import SecurityCard from './cards/SecurityCard.tsx';
import PerformanceCard from './cards/PerformanceCard.tsx';
import TermCard from './cards/TermCard.tsx';
import MetricCard from './cards/MetricCard.tsx';
import type {
  SqlAnalysisResponse,
  TableSuggestion,
  JoinSuggestion,
  SecurityWarning,
  PerformanceWarning,
  TermDisambiguation,
  MetricSuggestion,
} from '../../../api/types.ts';

interface RecommendationStackProps {
  result: SqlAnalysisResponse | null;
  analyzing: boolean;
  /** Current SQL text — passed to cards for preview diffs. */
  currentSql: string;
  onAcceptTable: (suggestion: TableSuggestion) => void;
  onAcceptJoin: (suggestion: JoinSuggestion) => void;
  onApplySecurityFix: (warning: SecurityWarning) => void;
  onApplyPerfFix: (warning: PerformanceWarning) => void;
  onSelectTerm: (term: string, interpretation: TermDisambiguation['interpretations'][0]) => void;
  onApplyMetric: (metric: MetricSuggestion) => void;
}

export default function RecommendationStack({
  result,
  analyzing,
  currentSql,
  onAcceptTable,
  onAcceptJoin,
  onApplySecurityFix,
  onApplyPerfFix,
  onSelectTerm,
  onApplyMetric,
}: RecommendationStackProps) {
  const security = result?.security ?? [];
  const tables = result?.tables ?? [];
  const joins = result?.joins ?? [];
  const performance = result?.performance ?? [];
  const terms = result?.disambiguation ?? [];
  const metrics = result?.metrics ?? [];

  const hasAnyResults = security.length + tables.length + joins.length + performance.length + terms.length + metrics.length > 0;

  return (
    <div className="h-full flex flex-col">
      {/* Subtle analyzing indicator */}
      <div className="h-0.5 bg-[var(--bg-card)]">
        {analyzing && (
          <div className="h-full bg-blue-500/60 animate-pulse" />
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {!hasAnyResults && !analyzing && (
          <div className="text-center py-12 text-[var(--text-muted)]">
            <p className="text-sm">Start typing to see suggestions</p>
          </div>
        )}

        {/* Priority order: Security -> Tables -> Joins -> Performance -> Terms */}
        {/* Empty sections are not rendered */}

        {security.length > 0 && (
          <RecommendationSection id="security" title="Security Warnings" count={security.length} icon={<ShieldAlert size={14} />}>
            {security.map((w, i) => (
              <SecurityCard key={i} warning={w} currentSql={currentSql} onApply={onApplySecurityFix} />
            ))}
          </RecommendationSection>
        )}

        {tables.length > 0 && (
          <RecommendationSection id="tables" title="Table Suggestions" count={tables.length} icon={<Table2 size={14} />}>
            {tables.map((s, i) => (
              <TableCard key={i} suggestion={s} currentSql={currentSql} onAccept={onAcceptTable} />
            ))}
          </RecommendationSection>
        )}

        {metrics.length > 0 && (
          <RecommendationSection id="metrics" title="Metric Suggestions" count={metrics.length} icon={<BarChart3 size={14} />}>
            {metrics.map((m, i) => (
              <MetricCard key={i} metric={m} currentSql={currentSql} onApply={onApplyMetric} />
            ))}
          </RecommendationSection>
        )}

        {joins.length > 0 && (
          <RecommendationSection id="joins" title="Join Paths" count={joins.length} icon={<GitBranch size={14} />}>
            {joins.map((j, i) => (
              <JoinCard key={i} suggestion={j} currentSql={currentSql} onAccept={onAcceptJoin} />
            ))}
          </RecommendationSection>
        )}

        {performance.length > 0 && (
          <RecommendationSection id="performance" title="Performance" count={performance.length} icon={<Gauge size={14} />}>
            {performance.map((p, i) => (
              <PerformanceCard key={i} warning={p} currentSql={currentSql} onApply={onApplyPerfFix} />
            ))}
          </RecommendationSection>
        )}

        {terms.length > 0 && (
          <RecommendationSection id="terms" title="Disambiguation" count={terms.length} icon={<HelpCircle size={14} />}>
            {terms.map((d, i) => (
              <TermCard key={i} disambiguation={d} currentSql={currentSql} onSelect={onSelectTerm} />
            ))}
          </RecommendationSection>
        )}
      </div>
    </div>
  );
}
