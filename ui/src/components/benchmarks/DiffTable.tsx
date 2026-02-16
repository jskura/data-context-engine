import { useState, useMemo } from 'react';
import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

// --- Delta bar for visual representation ---

function DeltaBar({ delta }: { delta: number }) {
  const absPercent = Math.min(Math.abs(delta * 100), 30); // Cap at 30% for visual
  const width = `${(absPercent / 30) * 100}%`;

  if (Math.abs(delta) < 0.001) {
    return <Minus size={12} className="text-slate-400" />;
  }

  return (
    <div className="flex items-center gap-2 min-w-[120px]">
      {delta > 0 ? (
        <>
          <div className="flex-1 h-2 rounded-full bg-[var(--bg-card)] overflow-hidden">
            <div className="h-full rounded-full bg-blue-500" style={{ width }} />
          </div>
          <TrendingUp size={12} className="text-blue-400 shrink-0" />
        </>
      ) : (
        <>
          <div className="flex-1 h-2 rounded-full bg-[var(--bg-card)] overflow-hidden flex justify-end">
            <div className="h-full rounded-full bg-red-500" style={{ width }} />
          </div>
          <TrendingDown size={12} className="text-red-400 shrink-0" />
        </>
      )}
    </div>
  );
}

// --- Props ---

interface DiffTableProps {
  data: Record<string, { run_a: number; run_b: number; delta: number }>;
  labelHeader: string;
  formatLabel?: (key: string) => string;
}

export default function DiffTable({ data, labelHeader, formatLabel }: DiffTableProps) {
  const [sortField, setSortField] = useState<'label' | 'run_a' | 'run_b' | 'delta'>('label');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');

  const entries = useMemo(() => {
    const items = Object.entries(data).map(([key, val]) => ({
      key,
      label: formatLabel ? formatLabel(key) : key,
      ...val,
    }));

    return items.sort((a, b) => {
      let cmp = 0;
      switch (sortField) {
        case 'label': cmp = a.label.localeCompare(b.label); break;
        case 'run_a': cmp = a.run_a - b.run_a; break;
        case 'run_b': cmp = a.run_b - b.run_b; break;
        case 'delta': cmp = a.delta - b.delta; break;
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
  }, [data, formatLabel, sortField, sortDir]);

  const handleSort = (field: typeof sortField) => {
    if (sortField === field) {
      setSortDir(d => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir(field === 'delta' ? 'desc' : 'asc');
    }
  };

  const SortIcon = ({ field }: { field: typeof sortField }) => {
    if (sortField !== field) return null;
    return <span className="ml-1">{sortDir === 'asc' ? '\u2191' : '\u2193'}</span>;
  };

  if (entries.length === 0) {
    return <p className="text-sm text-[var(--text-muted)] italic">No data available.</p>;
  }

  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-[var(--border)]">
          <th
            className="px-3 py-2 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
            onClick={() => handleSort('label')}
          >
            {labelHeader} <SortIcon field="label" />
          </th>
          <th
            className="px-3 py-2 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
            onClick={() => handleSort('run_a')}
          >
            Run A <SortIcon field="run_a" />
          </th>
          <th
            className="px-3 py-2 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
            onClick={() => handleSort('run_b')}
          >
            Run B <SortIcon field="run_b" />
          </th>
          <th
            className="px-3 py-2 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
            onClick={() => handleSort('delta')}
          >
            Delta <SortIcon field="delta" />
          </th>
          <th className="px-3 py-2 text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide w-36">
            Change
          </th>
        </tr>
      </thead>
      <tbody>
        {entries.map(entry => (
          <tr
            key={entry.key}
            className="border-b border-[var(--border)] hover:bg-[var(--bg-card)] transition-colors"
          >
            <td className="px-3 py-2 text-[var(--text-primary)] capitalize">{entry.label}</td>
            <td className="px-3 py-2 text-right font-mono text-[var(--text-muted)]">
              {(entry.run_a * 100).toFixed(1)}%
            </td>
            <td className="px-3 py-2 text-right font-mono text-[var(--text-primary)]">
              {(entry.run_b * 100).toFixed(1)}%
            </td>
            <td className={`px-3 py-2 text-right font-mono ${
              entry.delta > 0 ? 'text-blue-400' : entry.delta < 0 ? 'text-red-400' : 'text-slate-400'
            }`}>
              {entry.delta > 0 ? '+' : ''}{(entry.delta * 100).toFixed(1)}%
            </td>
            <td className="px-3 py-2">
              <DeltaBar delta={entry.delta} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
