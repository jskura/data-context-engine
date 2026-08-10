import { useState } from 'react';
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
  ReferenceLine, CartesianGrid,
} from 'recharts';
import type { TrendDataPoint, BaselineScores } from '../../api/types.ts';

interface ScoreTrendChartProps {
  data: TrendDataPoint[];
  baselines: BaselineScores | null;
  days: number;
  onDaysChange: (days: number) => void;
}

const SERIES = [
  { key: 'success_rate', label: 'Success Rate', color: '#10B981', format: 'pct' },
  { key: 'avg_confidence', label: 'Confidence', color: '#3B82F6', format: 'dec' },
  { key: 'validation_pass_rate', label: 'Validation', color: '#8B5CF6', format: 'pct' },
  { key: 'table_match_rate', label: 'Table Match', color: '#F59E0B', format: 'pct' },
  { key: 'avg_latency_ms', label: 'Latency (ms)', color: '#EF4444', format: 'ms' },
] as const;

const DAY_OPTIONS = [30, 60, 90];

export default function ScoreTrendChart({ data, baselines, days, onDaysChange }: ScoreTrendChartProps) {
  const [enabled, setEnabled] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(SERIES.map(s => [s.key, s.key !== 'avg_latency_ms']))
  );

  const toggle = (key: string) => {
    setEnabled(prev => ({ ...prev, [key]: !prev[key] }));
  };

  const chartData = data.map(d => ({
    date: d.timestamp.slice(5, 10),
    commit: d.git_commit.slice(0, 7),
    ...Object.fromEntries(
      SERIES.map(s => [s.key, s.format === 'pct' ? (d[s.key as keyof TrendDataPoint] as number) * 100 : d[s.key as keyof TrendDataPoint]])
    ),
  }));

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-[var(--text-muted)]">Score Trends</h3>
        <div className="flex gap-1">
          {DAY_OPTIONS.map(d => (
            <button
              key={d}
              onClick={() => onDaysChange(d)}
              className={`px-2 py-1 rounded text-xs font-medium transition-colors ${
                days === d
                  ? 'bg-blue-500/20 text-blue-500'
                  : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
              }`}
            >
              {d}d
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mb-3">
        {SERIES.map(s => (
          <button
            key={s.key}
            onClick={() => toggle(s.key)}
            className={`px-2 py-1 rounded text-xs font-medium transition-colors ${
              enabled[s.key] ? 'text-white' : 'opacity-40 text-[var(--text-muted)]'
            }`}
            style={{
              backgroundColor: enabled[s.key] ? s.color : 'transparent',
              borderColor: s.color,
              borderWidth: 1,
            }}
          >
            {s.label}
          </button>
        ))}
      </div>

      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 10, fill: 'var(--text-muted)' }}
          />
          <YAxis
            tick={{ fontSize: 10, fill: 'var(--text-muted)' }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--bg-surface)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              fontSize: 12,
            }}
            labelFormatter={(label, payload) => {
              const commit = payload?.[0]?.payload?.commit;
              return commit ? `${label} (${commit})` : String(label);
            }}
            formatter={(value, name) => {
              const num = Number(value ?? 0);
              const series = SERIES.find(s => s.key === name);
              if (!series) return [num, String(name)];
              if (series.format === 'pct') return [`${num.toFixed(1)}%`, series.label];
              if (series.format === 'ms') return [`${num.toFixed(0)}ms`, series.label];
              return [num.toFixed(2), series.label];
            }}
          />

          {/* Baseline reference lines */}
          {baselines && SERIES.filter(s => enabled[s.key] && s.key !== 'avg_latency_ms').map(s => {
            const baselineValue = baselines[s.key as keyof BaselineScores];
            if (typeof baselineValue !== 'number') return null;
            const displayValue = s.format === 'pct' ? baselineValue * 100 : baselineValue;
            return (
              <ReferenceLine
                key={`baseline-${s.key}`}
                y={displayValue}
                stroke={s.color}
                strokeDasharray="5 5"
                strokeOpacity={0.5}
                label={{
                  value: `baseline`,
                  position: 'right',
                  fill: s.color,
                  fontSize: 9,
                  opacity: 0.7,
                }}
              />
            );
          })}

          {SERIES.filter(s => enabled[s.key]).map(s => (
            <Line
              key={s.key}
              type="monotone"
              dataKey={s.key}
              stroke={s.color}
              strokeWidth={2}
              dot={false}
              name={s.key}
              activeDot={{ r: 4 }}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
