import { useState, useMemo, Fragment } from 'react';
import { ChevronDown, ChevronRight, Search, Filter } from 'lucide-react';
import RoleResultGrid from './RoleResultGrid.tsx';
import type { EvalResultItem, EvalType } from '../../api/types.ts';

// --- Status color helpers ---

type PipelineStatus = EvalResultItem['pipeline_status'];

const STATUS_COLORS: Record<string, { bg: string; text: string; label: string }> = {
  SUCCESS: { bg: 'bg-emerald-500/10', text: 'text-emerald-400', label: 'Success' },
  CLARIFICATION_NEEDED: { bg: 'bg-amber-500/10', text: 'text-amber-400', label: 'Clarification' },
  LOW_CONFIDENCE: { bg: 'bg-amber-500/10', text: 'text-amber-400', label: 'Low Confidence' },
  ERROR: { bg: 'bg-red-500/10', text: 'text-red-400', label: 'Error' },
  NOT_FOUND: { bg: 'bg-red-500/10', text: 'text-red-400', label: 'Not Found' },
};

function StatusBadge({ status }: { status: string }) {
  const colors = STATUS_COLORS[status] ?? { bg: 'bg-slate-500/10', text: 'text-slate-400', label: status };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${colors.bg} ${colors.text}`}>
      {colors.label}
    </span>
  );
}

// --- Grouped question type ---

interface QuestionGroup {
  questionId: string;
  questionText: string;
  category: string;
  results: EvalResultItem[];
  latestStatus: PipelineStatus;
  latestConfidence: number | null;
  successCount: number;
  errorCount: number;
}

// --- Props ---

interface QuestionsTableProps {
  results: EvalResultItem[];
  evalType: EvalType;
  loading: boolean;
  onQuestionClick: (questionId: string) => void;
}

// --- Unique values extractor ---

function uniqueValues(items: EvalResultItem[], key: keyof EvalResultItem): string[] {
  const set = new Set<string>();
  for (const item of items) {
    const val = item[key];
    if (typeof val === 'string') set.add(val);
  }
  return Array.from(set).sort();
}

// --- Component ---

export default function QuestionsTable({ results, evalType, loading, onQuestionClick }: QuestionsTableProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [filterCategory, setFilterCategory] = useState<string>('');
  const [filterStatus, setFilterStatus] = useState<string>('');
  const [searchText, setSearchText] = useState<string>('');
  const [sortField, setSortField] = useState<'questionId' | 'category' | 'latestStatus' | 'latestConfidence'>('questionId');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');

  // Available filter values
  const categories = useMemo(() => uniqueValues(results, 'category'), [results]);
  const statuses = useMemo(() => uniqueValues(results, 'pipeline_status'), [results]);

  // Group results by question_id
  const questionGroups = useMemo<QuestionGroup[]>(() => {
    const map = new Map<string, EvalResultItem[]>();
    for (const r of results) {
      const existing = map.get(r.question_id) ?? [];
      existing.push(r);
      map.set(r.question_id, existing);
    }

    return Array.from(map.entries()).map(([questionId, items]) => {
      const first = items[0];
      const successCount = items.filter(i => i.pipeline_status === 'SUCCESS').length;
      const errorCount = items.filter(i => i.pipeline_status === 'ERROR').length;

      // Latest status: pick the most informative single status
      // Priority: ERROR > CLARIFICATION_NEEDED > LOW_CONFIDENCE > SUCCESS
      let latestStatus: PipelineStatus = 'SUCCESS';
      if (errorCount > 0) latestStatus = 'ERROR';
      else if (items.some(i => i.pipeline_status === 'CLARIFICATION_NEEDED')) latestStatus = 'CLARIFICATION_NEEDED';
      else if (items.some(i => i.pipeline_status === 'LOW_CONFIDENCE')) latestStatus = 'LOW_CONFIDENCE';

      // Latest confidence: average across non-null
      const confs = items.map(i => i.confidence).filter((c): c is number => c !== null);
      const latestConfidence = confs.length > 0 ? confs.reduce((a, b) => a + b, 0) / confs.length : null;

      return {
        questionId,
        questionText: first.question_text,
        category: first.category,
        results: items,
        latestStatus,
        latestConfidence,
        successCount,
        errorCount,
      };
    });
  }, [results]);

  // Filter
  const filtered = useMemo(() => {
    return questionGroups.filter(q => {
      if (filterCategory && q.category !== filterCategory) return false;
      if (filterStatus && q.latestStatus !== filterStatus) return false;
      if (searchText) {
        const lower = searchText.toLowerCase();
        if (
          !q.questionId.toLowerCase().includes(lower) &&
          !q.questionText.toLowerCase().includes(lower)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [questionGroups, filterCategory, filterStatus, searchText]);

  // Sort
  const sorted = useMemo(() => {
    return [...filtered].sort((a, b) => {
      let cmp = 0;
      switch (sortField) {
        case 'questionId':
          cmp = a.questionId.localeCompare(b.questionId, undefined, { numeric: true });
          break;
        case 'category':
          cmp = a.category.localeCompare(b.category);
          break;
        case 'latestStatus':
          cmp = a.latestStatus.localeCompare(b.latestStatus);
          break;
        case 'latestConfidence': {
          const aConf = a.latestConfidence ?? -1;
          const bConf = b.latestConfidence ?? -1;
          cmp = aConf - bConf;
          break;
        }
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
  }, [filtered, sortField, sortDir]);

  const handleSort = (field: typeof sortField) => {
    if (sortField === field) {
      setSortDir(d => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir('asc');
    }
  };

  const toggleExpand = (id: string) => {
    setExpandedId(prev => (prev === id ? null : id));
  };

  const SortIcon = ({ field }: { field: typeof sortField }) => {
    if (sortField !== field) return null;
    return <span className="ml-1 text-xs">{sortDir === 'asc' ? '\u2191' : '\u2193'}</span>;
  };

  if (loading) {
    return (
      <div className="space-y-3">
        {[1, 2, 3, 4, 5].map(i => (
          <div key={i} className="h-12 bg-[var(--bg-card)] animate-pulse rounded-lg" />
        ))}
      </div>
    );
  }

  if (results.length === 0) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-8 text-center">
        <p className="text-sm text-[var(--text-muted)]">No results found. Run an evaluation first.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Filter bar */}
      <div className="flex flex-wrap items-center gap-3">
        {/* Search */}
        <div className="relative flex-1 min-w-[200px]">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            placeholder="Search questions..."
            value={searchText}
            onChange={e => setSearchText(e.target.value)}
            className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>

        {/* Category filter */}
        <div className="flex items-center gap-1">
          <Filter size={14} className="text-[var(--text-muted)]" />
          <select
            value={filterCategory}
            onChange={e => setFilterCategory(e.target.value)}
            className="text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-2 py-2 focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            <option value="">All Categories</option>
            {categories.map(c => (
              <option key={c} value={c}>{c.replace(/_/g, ' ')}</option>
            ))}
          </select>
        </div>

        {/* Status filter */}
        <select
          value={filterStatus}
          onChange={e => setFilterStatus(e.target.value)}
          className="text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-2 py-2 focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="">All Statuses</option>
          {statuses.map(s => (
            <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
          ))}
        </select>

        {/* Count */}
        <span className="text-xs text-[var(--text-muted)]">
          {sorted.length} of {questionGroups.length} questions
        </span>
      </div>

      {/* Table */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] bg-[var(--bg-card)]">
              <th className="w-8 px-3 py-3" />
              <th
                className="px-3 py-3 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
                onClick={() => handleSort('questionId')}
              >
                ID <SortIcon field="questionId" />
              </th>
              <th className="px-3 py-3 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide">
                Question
              </th>
              <th
                className="px-3 py-3 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
                onClick={() => handleSort('category')}
              >
                Category <SortIcon field="category" />
              </th>
              <th
                className="px-3 py-3 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
                onClick={() => handleSort('latestStatus')}
              >
                Status <SortIcon field="latestStatus" />
              </th>
              <th
                className="px-3 py-3 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
                onClick={() => handleSort('latestConfidence')}
              >
                Confidence <SortIcon field="latestConfidence" />
              </th>
              <th className="px-3 py-3 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide">
                Pass / Total
              </th>
            </tr>
          </thead>
          <tbody>
            {sorted.map(q => (
              <Fragment key={q.questionId}>
                <tr
                  className="border-b border-[var(--border)] hover:bg-[var(--bg-card)] cursor-pointer transition-colors"
                  onClick={() => toggleExpand(q.questionId)}
                >
                  <td className="px-3 py-3">
                    {expandedId === q.questionId
                      ? <ChevronDown size={14} className="text-[var(--text-muted)]" />
                      : <ChevronRight size={14} className="text-[var(--text-muted)]" />
                    }
                  </td>
                  <td className="px-3 py-3 font-mono text-xs text-[var(--text-muted)]">
                    {q.questionId}
                  </td>
                  <td className="px-3 py-3 text-[var(--text-primary)] max-w-md">
                    <button
                      className="text-left hover:text-blue-400 transition-colors"
                      onClick={e => { e.stopPropagation(); onQuestionClick(q.questionId); }}
                    >
                      {q.questionText}
                    </button>
                  </td>
                  <td className="px-3 py-3">
                    <span className="inline-flex items-center px-2 py-0.5 rounded text-xs bg-[var(--bg-card)] text-[var(--text-muted)]">
                      {q.category.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-3 py-3">
                    <StatusBadge status={q.latestStatus} />
                  </td>
                  <td className="px-3 py-3 text-right font-mono text-xs text-[var(--text-primary)]">
                    {q.latestConfidence !== null ? q.latestConfidence.toFixed(2) : '--'}
                  </td>
                  <td className="px-3 py-3 text-right font-mono text-xs">
                    <span className="text-emerald-400">{q.successCount}</span>
                    <span className="text-[var(--text-muted)]"> / {q.results.length}</span>
                  </td>
                </tr>
                {expandedId === q.questionId && (
                  <tr key={`${q.questionId}-expanded`} className="border-b border-[var(--border)]">
                    <td colSpan={7} className="px-6 py-4 bg-[var(--bg-card)]">
                      <RoleResultGrid
                        results={q.results}
                        evalType={evalType}
                        onDetailClick={(questionId) => onQuestionClick(questionId)}
                      />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
