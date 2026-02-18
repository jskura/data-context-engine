interface Props {
  columns: string[];
  rows: Record<string, unknown>[];
}

export default function DataTable({ columns, rows }: Props) {
  if (!columns.length || !rows.length) return null;

  return (
    <div className="rounded-lg border border-[var(--border)] overflow-hidden">
      <div className="overflow-x-auto max-h-80">
        <table className="w-full text-sm">
          <thead className="bg-[var(--bg-surface)] sticky top-0">
            <tr>
              {columns.map((col) => (
                <th
                  key={col}
                  className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-[var(--text-muted)] border-b border-[var(--border)]"
                >
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {rows.slice(0, 100).map((row, i) => (
              <tr key={i} className="hover:bg-[var(--bg-card)]">
                {columns.map((col) => (
                  <td key={col} className="px-3 py-1.5 text-[var(--text-primary)] whitespace-nowrap">
                    {String(row[col] ?? '')}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > 100 && (
        <div className="px-3 py-1.5 text-xs text-[var(--text-muted)] border-t border-[var(--border)] bg-[var(--bg-surface)]">
          Showing 100 of {rows.length} rows
        </div>
      )}
    </div>
  );
}
