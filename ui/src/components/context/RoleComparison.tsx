import { useState, useCallback } from 'react';
import { ROLES } from '../../lib/constants.ts';
import { generateContext } from '../../api/deep.ts';
import type { UserRole, ContextGenerationResponse } from '../../api/types.ts';
import ConfidenceIndicator from '../shared/ConfidenceIndicator.tsx';

interface RoleComparisonProps {
  question: string;
}

export default function RoleComparison({ question }: RoleComparisonProps) {
  const [roleA, setRoleA] = useState<UserRole>('sales');
  const [roleB, setRoleB] = useState<UserRole>('engineering');
  const [resultA, setResultA] = useState<ContextGenerationResponse | null>(null);
  const [resultB, setResultB] = useState<ContextGenerationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCompare = useCallback(async () => {
    if (!question) return;
    setLoading(true);
    setError(null);
    setResultA(null);
    setResultB(null);
    try {
      const [a, b] = await Promise.allSettled([
        generateContext({ question, user_role: roleA }),
        generateContext({ question, user_role: roleB }),
      ]);
      if (a.status === 'fulfilled') setResultA(a.value);
      if (b.status === 'fulfilled') setResultB(b.value);
      if (a.status === 'rejected' && b.status === 'rejected') {
        setError('Both requests failed');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Comparison failed');
    } finally {
      setLoading(false);
    }
  }, [question, roleA, roleB]);

  // Find shared/unique tables
  const tablesA = new Set((resultA?.context_package.recommended_tables ?? []).map(t => t.name));
  const tablesB = new Set((resultB?.context_package.recommended_tables ?? []).map(t => t.name));
  const shared = [...tablesA].filter(t => tablesB.has(t));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <label className="text-xs text-[var(--text-muted)] block mb-1">Role A</label>
          <select
            value={roleA}
            onChange={e => setRoleA(e.target.value as UserRole)}
            className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] text-sm px-3 py-1.5"
          >
            {ROLES.map(r => (
              <option key={r.value} value={r.value}>{r.label}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs text-[var(--text-muted)] block mb-1">Role B</label>
          <select
            value={roleB}
            onChange={e => setRoleB(e.target.value as UserRole)}
            className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] text-sm px-3 py-1.5"
          >
            {ROLES.map(r => (
              <option key={r.value} value={r.value}>{r.label}</option>
            ))}
          </select>
        </div>
        <button
          onClick={handleCompare}
          disabled={!question || loading || roleA === roleB}
          className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          {loading ? 'Comparing...' : 'Compare'}
        </button>
        {roleA === roleB && (
          <span className="text-xs text-amber-400">Select two different roles</span>
        )}
      </div>

      {!question && (
        <p className="text-sm text-[var(--text-muted)]">Enter a question in the input above first, then compare roles here.</p>
      )}

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{error}</div>
      )}

      {(resultA || resultB) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <RoleColumn label={ROLES.find(r => r.value === roleA)?.label ?? roleA} result={resultA} sharedTables={shared} />
          <RoleColumn label={ROLES.find(r => r.value === roleB)?.label ?? roleB} result={resultB} sharedTables={shared} />
        </div>
      )}
    </div>
  );
}

function RoleColumn({ label, result, sharedTables }: { label: string; result: ContextGenerationResponse | null; sharedTables: string[] }) {
  if (!result) {
    return (
      <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4">
        <h3 className="font-medium text-[var(--text-primary)] mb-2">{label}</h3>
        <p className="text-sm text-red-400">Failed to generate</p>
      </div>
    );
  }

  const pkg = result.context_package;
  const sharedSet = new Set(sharedTables);

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 space-y-3">
      <h3 className="font-medium text-[var(--text-primary)]">{label}</h3>

      <div className="grid grid-cols-2 gap-2 text-center">
        <div className="rounded-lg bg-[var(--bg-card)] p-2">
          <p className="text-lg font-bold text-[var(--text-primary)]">{result.token_estimate.toLocaleString()}</p>
          <p className="text-[10px] text-[var(--text-muted)]">tokens</p>
        </div>
        <div className="rounded-lg bg-[var(--bg-card)] p-2">
          <p className="text-lg font-bold text-[var(--text-primary)]">{result.tables_included}</p>
          <p className="text-[10px] text-[var(--text-muted)]">tables</p>
        </div>
      </div>

      <div>
        <p className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-1">Concepts ({pkg.business_concepts?.length ?? 0})</p>
        <div className="flex flex-wrap gap-1">
          {(pkg.business_concepts ?? []).map((c, i) => (
            <span key={i} className="text-xs px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-400">{c.concept}</span>
          ))}
        </div>
      </div>

      <div>
        <p className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-1">Intents</p>
        <div className="flex flex-wrap gap-1">
          {(pkg.intents ?? []).length > 0 ? pkg.intents.map((intent, i) => (
            <span key={i} className="text-xs px-2 py-0.5 rounded-full bg-purple-500/10 text-purple-400">{intent}</span>
          )) : <span className="text-xs text-[var(--text-muted)]">none</span>}
        </div>
      </div>

      <div>
        <p className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-1">Tables</p>
        <div className="space-y-1">
          {(pkg.recommended_tables ?? []).map((t, i) => (
            <div key={i} className="flex items-center justify-between text-xs">
              <span className={`font-mono ${sharedSet.has(t.name) ? 'text-[var(--text-primary)] font-bold' : 'text-[var(--text-secondary)]'}`}>
                {t.name}
                {!sharedSet.has(t.name) && <span className="ml-1 text-[10px] px-1 rounded bg-amber-500/10 text-amber-400">unique</span>}
              </span>
              <ConfidenceIndicator value={t.relevance_score} size="sm" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
