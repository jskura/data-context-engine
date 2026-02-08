import { useState } from 'react';
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import type { GraphHealthTrend } from '../../api/types.ts';

interface TrendChartProps {
  trends: GraphHealthTrend[];
}

const SERIES = [
  { key: 'quality_score', label: 'Quality', color: '#3B82F6' },
  { key: 'edge_density', label: 'Density', color: '#10B981' },
  { key: 'confidence_avg', label: 'Confidence', color: '#F59E0B' },
  { key: 'cross_layer_percentage', label: 'Cross-Layer', color: '#8B5CF6' },
  { key: 'freshness_percentage', label: 'Freshness', color: '#EF4444' },
] as const;

export default function TrendChart({ trends }: TrendChartProps) {
  const [enabled, setEnabled] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(SERIES.map(s => [s.key, true]))
  );

  const toggle = (key: string) => {
    setEnabled(prev => ({ ...prev, [key]: !prev[key] }));
  };

  const data = trends.map(t => ({
    date: t.date.slice(5),
    ...Object.fromEntries(SERIES.map(s => [s.key, t[s.key]])),
  }));

  return (
    <div>
      <div className="flex flex-wrap gap-2 mb-3">
        {SERIES.map(s => (
          <button
            key={s.key}
            onClick={() => toggle(s.key)}
            className={`px-2 py-1 rounded text-xs font-medium transition-colors ${
              enabled[s.key] ? 'text-white' : 'opacity-40 text-[var(--text-muted)]'
            }`}
            style={{ backgroundColor: enabled[s.key] ? s.color : 'transparent', borderColor: s.color, borderWidth: 1 }}
          >
            {s.label}
          </button>
        ))}
      </div>
      <ResponsiveContainer width="100%" height={250}>
        <LineChart data={data}>
          <XAxis dataKey="date" tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
          <YAxis tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--bg-surface)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              fontSize: 12,
            }}
          />
          {SERIES.filter(s => enabled[s.key]).map(s => (
            <Line
              key={s.key}
              type="monotone"
              dataKey={s.key}
              stroke={s.color}
              strokeWidth={2}
              dot={false}
              name={s.label}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
