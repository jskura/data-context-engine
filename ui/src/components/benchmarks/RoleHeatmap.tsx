import { useMemo } from 'react';
import type { EvalRunDetail } from '../../api/types.ts';

interface RoleHeatmapProps {
  runDetail: EvalRunDetail | null;
}

function getHeatmapColor(rate: number): string {
  const pct = rate * 100;
  if (pct >= 90) return '#10B981';  // emerald-500
  if (pct >= 70) return '#6EE7B7';  // emerald-300
  if (pct >= 50) return '#FBBF24';  // amber-400
  if (pct >= 30) return '#FB923C';  // orange-400
  return '#EF4444';                  // red-500
}

function getTextColor(rate: number): string {
  const pct = rate * 100;
  if (pct >= 70) return '#064E3B';   // dark text on light green
  if (pct >= 50) return '#78350F';   // dark text on amber
  return '#FFFFFF';                   // white text on dark bg
}

export default function RoleHeatmap({ runDetail }: RoleHeatmapProps) {
  const { roles, categories, matrix } = useMemo(() => {
    if (!runDetail?.results || runDetail.results.length === 0) {
      return { roles: [], categories: [], matrix: {} as Record<string, Record<string, { success: number; total: number }>> };
    }

    const roleSet = new Set<string>();
    const catSet = new Set<string>();
    const m: Record<string, Record<string, { success: number; total: number }>> = {};

    for (const r of runDetail.results) {
      roleSet.add(r.role);
      catSet.add(r.category);
      if (!m[r.role]) m[r.role] = {};
      if (!m[r.role][r.category]) m[r.role][r.category] = { success: 0, total: 0 };
      m[r.role][r.category].total++;
      if (r.pipeline_status === 'SUCCESS') m[r.role][r.category].success++;
    }

    return {
      roles: Array.from(roleSet).sort(),
      categories: Array.from(catSet).sort(),
      matrix: m,
    };
  }, [runDetail]);

  if (roles.length === 0 || categories.length === 0) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">By Role</h3>
        <div className="text-sm text-[var(--text-muted)] text-center py-8">
          No role breakdown data available. Run detail needed.
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-[var(--text-muted)]">By Role (Heatmap)</h3>
        <div className="flex items-center gap-2 text-[10px] text-[var(--text-muted)]">
          <span>0%</span>
          <div className="flex h-3">
            {['#EF4444', '#FB923C', '#FBBF24', '#6EE7B7', '#10B981'].map(c => (
              <div key={c} className="w-5 h-3" style={{ backgroundColor: c }} />
            ))}
          </div>
          <span>100%</span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr>
              <th className="text-left px-2 py-1 text-[var(--text-muted)] font-medium sticky left-0 bg-[var(--bg-surface)]">
                Role
              </th>
              {categories.map(cat => (
                <th
                  key={cat}
                  className="text-center px-2 py-1 text-[var(--text-muted)] font-medium"
                  title={cat}
                >
                  {cat.replace(/_/g, ' ').slice(0, 12)}
                </th>
              ))}
              <th className="text-center px-2 py-1 text-[var(--text-muted)] font-medium">Avg</th>
            </tr>
          </thead>
          <tbody>
            {roles.map(role => {
              const cells = categories.map(cat => {
                const cell = matrix[role]?.[cat];
                if (!cell || cell.total === 0) return null;
                return cell.success / cell.total;
              });
              const validCells = cells.filter((c): c is number => c !== null);
              const avg = validCells.length > 0
                ? validCells.reduce((a, b) => a + b, 0) / validCells.length
                : 0;

              return (
                <tr key={role}>
                  <td className="px-2 py-1 text-[var(--text-primary)] font-medium capitalize sticky left-0 bg-[var(--bg-surface)]">
                    {role.toLowerCase()}
                  </td>
                  {cells.map((rate, i) => (
                    <td key={categories[i]} className="px-1 py-1 text-center">
                      {rate !== null ? (
                        <div
                          className="rounded px-2 py-1 font-mono font-medium"
                          style={{
                            backgroundColor: getHeatmapColor(rate),
                            color: getTextColor(rate),
                          }}
                          title={`${role} / ${categories[i]}: ${(rate * 100).toFixed(0)}%`}
                        >
                          {(rate * 100).toFixed(0)}%
                        </div>
                      ) : (
                        <div className="text-[var(--text-muted)]">-</div>
                      )}
                    </td>
                  ))}
                  <td className="px-1 py-1 text-center">
                    <div
                      className="rounded px-2 py-1 font-mono font-bold"
                      style={{
                        backgroundColor: getHeatmapColor(avg),
                        color: getTextColor(avg),
                      }}
                    >
                      {(avg * 100).toFixed(0)}%
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
