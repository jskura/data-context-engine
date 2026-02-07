interface StackedBarProps {
  data: { label: string; value: number; color: string }[];
}

export default function StackedBar({ data }: StackedBarProps) {
  const total = data.reduce((s, d) => s + d.value, 0);
  if (total === 0) return <div className="text-sm text-[var(--text-muted)]">No data</div>;

  return (
    <div>
      <div className="flex h-6 rounded-lg overflow-hidden">
        {data.map((d, i) => (
          <div
            key={i}
            style={{ width: `${(d.value / total) * 100}%`, backgroundColor: d.color }}
            className="transition-all"
            title={`${d.label}: ${d.value}`}
          />
        ))}
      </div>
      <div className="flex flex-wrap gap-3 mt-2">
        {data.map((d, i) => (
          <div key={i} className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
            <span className="w-2.5 h-2.5 rounded-sm" style={{ backgroundColor: d.color }} />
            {d.label} ({d.value})
          </div>
        ))}
      </div>
    </div>
  );
}
