import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  CartesianGrid, Legend,
} from 'recharts';
import type { CategoryStats } from '../../api/types.ts';

interface CategoryBreakdownProps {
  data: Record<string, CategoryStats>;
}

const STATUS_COLORS = {
  success: '#10B981',
  clarification: '#F59E0B',
  error: '#EF4444',
};

export default function CategoryBreakdown({ data }: CategoryBreakdownProps) {
  const chartData = Object.entries(data)
    .map(([category, stats]) => ({
      category: category.replace(/_/g, ' '),
      success: +(stats.success_rate * 100).toFixed(1),
      clarification: +(stats.clarification_rate * 100).toFixed(1),
      error: +(stats.error_rate * 100).toFixed(1),
      total: stats.total,
    }))
    .sort((a, b) => b.success - a.success);

  if (chartData.length === 0) {
    return (
      <div className="text-sm text-[var(--text-muted)] text-center py-8">
        No category data available
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">By Category</h3>
      <ResponsiveContainer width="100%" height={Math.max(200, chartData.length * 36 + 40)}>
        <BarChart data={chartData} layout="vertical" margin={{ left: 20, right: 20 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
          <XAxis
            type="number"
            domain={[0, 100]}
            tick={{ fontSize: 10, fill: 'var(--text-muted)' }}
            tickFormatter={(v: number) => `${v}%`}
          />
          <YAxis
            dataKey="category"
            type="category"
            tick={{ fontSize: 11, fill: 'var(--text-secondary)' }}
            width={140}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--bg-surface)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              fontSize: 12,
            }}
            formatter={(value, name) => [`${Number(value ?? 0).toFixed(1)}%`, String(name)]}
          />
          <Legend
            wrapperStyle={{ fontSize: 11 }}
            iconType="square"
            iconSize={10}
          />
          <Bar dataKey="success" stackId="status" fill={STATUS_COLORS.success} name="Success" radius={[0, 0, 0, 0]} />
          <Bar dataKey="clarification" stackId="status" fill={STATUS_COLORS.clarification} name="Clarification" />
          <Bar dataKey="error" stackId="status" fill={STATUS_COLORS.error} name="Error" radius={[0, 4, 4, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
