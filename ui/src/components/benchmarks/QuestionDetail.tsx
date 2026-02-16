import { X, CheckCircle, XCircle, AlertTriangle, Clock, GitBranch } from 'lucide-react';
import type { EvalResultItem, EvalType } from '../../api/types.ts';

// --- Status helpers ---

const STATUS_CONFIG: Record<string, { icon: typeof CheckCircle; color: string }> = {
  SUCCESS: { icon: CheckCircle, color: 'text-emerald-400' },
  CLARIFICATION_NEEDED: { icon: AlertTriangle, color: 'text-amber-400' },
  LOW_CONFIDENCE: { icon: AlertTriangle, color: 'text-amber-400' },
  ERROR: { icon: XCircle, color: 'text-red-400' },
  NOT_FOUND: { icon: XCircle, color: 'text-red-400' },
};

function StatusIcon({ status }: { status: string }) {
  const config = STATUS_CONFIG[status] ?? STATUS_CONFIG.ERROR;
  const Icon = config.icon;
  return <Icon size={16} className={config.color} />;
}

// --- Section component ---

function DetailSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <h4 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide">{title}</h4>
      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
        {children}
      </div>
    </div>
  );
}

// --- Tag list ---

function TagList({ items, color = 'blue' }: { items: string[]; color?: string }) {
  if (items.length === 0) return <span className="text-xs text-[var(--text-muted)] italic">None</span>;
  const colorClasses: Record<string, string> = {
    blue: 'bg-blue-500/10 text-blue-400',
    emerald: 'bg-emerald-500/10 text-emerald-400',
    amber: 'bg-amber-500/10 text-amber-400',
    red: 'bg-red-500/10 text-red-400',
  };
  const cls = colorClasses[color] ?? colorClasses.blue;
  return (
    <div className="flex flex-wrap gap-1">
      {items.map(item => (
        <span key={item} className={`inline-flex items-center px-2 py-0.5 rounded text-xs ${cls}`}>
          {item}
        </span>
      ))}
    </div>
  );
}

// --- NL2SQL detail view ---

function NL2SQLDetail({ result }: { result: EvalResultItem }) {
  return (
    <div className="space-y-4">
      {/* Parse Stage */}
      <DetailSection title="Parse Stage - Concepts Extracted">
        <TagList items={result.concepts_extracted} color="blue" />
      </DetailSection>

      {result.ambiguities_detected.length > 0 && (
        <DetailSection title="Ambiguities Detected">
          <TagList items={result.ambiguities_detected} color="amber" />
          {result.clarification_question && (
            <p className="mt-2 text-xs text-[var(--text-muted)] italic">
              Clarification: &quot;{result.clarification_question}&quot;
            </p>
          )}
        </DetailSection>
      )}

      {/* Traverse Stage */}
      <DetailSection title="Traverse Stage - Tables Selected">
        <TagList items={result.tables_selected} color="emerald" />
        <div className="mt-2 flex items-center gap-4 text-xs text-[var(--text-muted)]">
          <span className="flex items-center gap-1">
            <GitBranch size={12} />
            {result.join_paths_found} join path{result.join_paths_found !== 1 ? 's' : ''} found
          </span>
        </div>
      </DetailSection>

      {/* Validate Stage */}
      <DetailSection title="Validation">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            {result.validation_pass === true ? (
              <CheckCircle size={14} className="text-emerald-400" />
            ) : result.validation_pass === false ? (
              <XCircle size={14} className="text-red-400" />
            ) : (
              <AlertTriangle size={14} className="text-slate-400" />
            )}
            <span className="text-sm text-[var(--text-primary)]">
              {result.validation_pass === true ? 'Passed' : result.validation_pass === false ? 'Failed' : 'Not run'}
            </span>
          </div>
          {result.validation_errors.length > 0 && (
            <div className="space-y-1">
              {result.validation_errors.map((err, i) => (
                <p key={i} className="text-xs text-red-400 font-mono">{err}</p>
              ))}
            </div>
          )}
        </div>
      </DetailSection>

      {/* Evaluation Checks */}
      <DetailSection title="Evaluation Checks">
        <div className="grid grid-cols-2 gap-3 text-sm">
          <div className="flex items-center gap-2">
            {result.table_match === true ? (
              <CheckCircle size={14} className="text-emerald-400" />
            ) : result.table_match === false ? (
              <XCircle size={14} className="text-red-400" />
            ) : (
              <span className="w-3.5 h-3.5 rounded-full bg-slate-600" />
            )}
            <span className="text-[var(--text-primary)]">Table Match</span>
          </div>
          <div className="flex items-center gap-2">
            {result.disambiguation_correct === true ? (
              <CheckCircle size={14} className="text-emerald-400" />
            ) : result.disambiguation_correct === false ? (
              <XCircle size={14} className="text-red-400" />
            ) : (
              <span className="w-3.5 h-3.5 rounded-full bg-slate-600" />
            )}
            <span className="text-[var(--text-primary)]">Disambiguation Correct</span>
          </div>
        </div>
      </DetailSection>

      {/* Error */}
      {result.error_message && (
        <DetailSection title="Error">
          <p className="text-xs text-red-400 font-mono whitespace-pre-wrap">{result.error_message}</p>
        </DetailSection>
      )}
    </div>
  );
}

// --- Graph Traversal detail view ---

function GraphTraversalDetail({ result }: { result: EvalResultItem }) {
  return (
    <div className="space-y-4">
      <DetailSection title="Search Results">
        <div className="grid grid-cols-2 gap-4 text-sm">
          <div>
            <span className="text-xs text-[var(--text-muted)]">Tables/Entities Selected</span>
            <TagList items={result.tables_selected} color="emerald" />
          </div>
          <div>
            <span className="text-xs text-[var(--text-muted)]">Concepts Extracted</span>
            <TagList items={result.concepts_extracted} color="blue" />
          </div>
        </div>
      </DetailSection>

      <DetailSection title="Status">
        <div className="flex items-center gap-2">
          <StatusIcon status={result.pipeline_status} />
          <span className="text-sm text-[var(--text-primary)]">{result.pipeline_status}</span>
          {result.confidence !== null && (
            <span className="ml-4 text-xs text-[var(--text-muted)]">
              Confidence: {result.confidence.toFixed(2)}
            </span>
          )}
        </div>
      </DetailSection>

      {result.error_message && (
        <DetailSection title="Error">
          <p className="text-xs text-red-400 font-mono whitespace-pre-wrap">{result.error_message}</p>
        </DetailSection>
      )}
    </div>
  );
}

// --- Context Assembly detail view ---

function ContextAssemblyDetail({ result }: { result: EvalResultItem }) {
  return (
    <div className="space-y-4">
      <DetailSection title="Context Package">
        <div className="space-y-3">
          <div>
            <span className="text-xs text-[var(--text-muted)]">Tables in Context</span>
            <TagList items={result.tables_selected} color="emerald" />
          </div>
          <div>
            <span className="text-xs text-[var(--text-muted)]">Concepts</span>
            <TagList items={result.concepts_extracted} color="blue" />
          </div>
        </div>
      </DetailSection>

      <DetailSection title="Timing">
        <div className="flex items-center gap-2 text-sm text-[var(--text-primary)]">
          <Clock size={14} className="text-[var(--text-muted)]" />
          {result.total_time_ms}ms
        </div>
      </DetailSection>

      {result.error_message && (
        <DetailSection title="Error">
          <p className="text-xs text-red-400 font-mono whitespace-pre-wrap">{result.error_message}</p>
        </DetailSection>
      )}
    </div>
  );
}

// --- Main Component ---

interface QuestionDetailProps {
  questionId: string;
  results: EvalResultItem[];
  evalType: EvalType;
  onClose: () => void;
}

export default function QuestionDetail({ questionId, results, evalType, onClose }: QuestionDetailProps) {
  const questionResults = results.filter(r => r.question_id === questionId);

  if (questionResults.length === 0) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6">
        <p className="text-sm text-[var(--text-muted)]">No results found for question {questionId}.</p>
      </div>
    );
  }

  const first = questionResults[0];

  // Choose detail renderer based on eval type
  const renderDetail = (result: EvalResultItem) => {
    switch (evalType) {
      case 'graph_traversal':
        return <GraphTraversalDetail result={result} />;
      case 'context_assembly':
        return <ContextAssemblyDetail result={result} />;
      default:
        return <NL2SQLDetail result={result} />;
    }
  };

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6 space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-[var(--text-muted)]">{first.question_id}</span>
            <span className="inline-flex items-center px-2 py-0.5 rounded text-xs bg-[var(--bg-card)] text-[var(--text-muted)]">
              {first.category.replace(/_/g, ' ')}
            </span>
          </div>
          <h3 className="text-lg font-semibold text-[var(--text-primary)] mt-1">
            &quot;{first.question_text}&quot;
          </h3>
        </div>
        <button
          onClick={onClose}
          className="p-1 rounded-lg hover:bg-[var(--bg-card)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors"
          aria-label="Close detail"
        >
          <X size={18} />
        </button>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-4 gap-3">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 text-center">
          <div className="text-lg font-bold font-mono text-emerald-400">
            {questionResults.filter(r => r.pipeline_status === 'SUCCESS').length}
          </div>
          <div className="text-xs text-[var(--text-muted)]">Success</div>
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 text-center">
          <div className="text-lg font-bold font-mono text-amber-400">
            {questionResults.filter(r => r.pipeline_status === 'CLARIFICATION_NEEDED' || r.pipeline_status === 'LOW_CONFIDENCE').length}
          </div>
          <div className="text-xs text-[var(--text-muted)]">Clarification</div>
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 text-center">
          <div className="text-lg font-bold font-mono text-red-400">
            {questionResults.filter(r => r.pipeline_status === 'ERROR').length}
          </div>
          <div className="text-xs text-[var(--text-muted)]">Errors</div>
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 text-center">
          <div className="text-lg font-bold font-mono text-[var(--text-primary)]">
            {(() => {
              const confs = questionResults.map(r => r.confidence).filter((c): c is number => c !== null);
              return confs.length > 0 ? (confs.reduce((a, b) => a + b, 0) / confs.length).toFixed(2) : '--';
            })()}
          </div>
          <div className="text-xs text-[var(--text-muted)]">Avg Confidence</div>
        </div>
      </div>

      {/* Per-role detail */}
      <div className="space-y-4">
        <h4 className="text-sm font-medium text-[var(--text-muted)]">Results by Role</h4>
        {questionResults.map(result => (
          <div key={`${result.question_id}-${result.role}`} className="space-y-3">
            <div className="flex items-center gap-3">
              <span className="text-sm font-medium text-[var(--text-primary)] w-24">{result.role}</span>
              <StatusIcon status={result.pipeline_status} />
              <span className="text-xs text-[var(--text-muted)]">{result.pipeline_status}</span>
              {result.confidence !== null && (
                <span className="ml-auto text-xs font-mono text-[var(--text-muted)]">
                  conf: {result.confidence.toFixed(2)}
                </span>
              )}
              <span className="text-xs font-mono text-[var(--text-muted)]">
                {result.total_time_ms}ms
              </span>
            </div>
            {renderDetail(result)}
            <hr className="border-[var(--border)]" />
          </div>
        ))}
      </div>
    </div>
  );
}
