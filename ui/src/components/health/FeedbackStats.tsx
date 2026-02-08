import { MessageSquare, Users, GitFork, Layers } from 'lucide-react';
import type { FeedbackStats as FeedbackStatsType } from '../../api/types.ts';

interface FeedbackStatsProps {
  stats: FeedbackStatsType;
}

export default function FeedbackStats({ stats }: FeedbackStatsProps) {
  const items = [
    { icon: MessageSquare, label: 'Total Feedback', value: stats.total_feedback },
    { icon: Users, label: 'Unique Users', value: stats.unique_users },
    { icon: GitFork, label: 'Rels Adjusted', value: stats.relationships_adjusted },
    { icon: Layers, label: 'Patterns Created', value: stats.patterns_created },
  ];

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      {items.map(item => (
        <div key={item.label} className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
          <div className="flex items-center gap-2 mb-2">
            <item.icon size={16} className="text-[var(--text-muted)]" />
            <span className="text-xs text-[var(--text-muted)] uppercase tracking-wide">{item.label}</span>
          </div>
          <div className="text-2xl font-bold text-[var(--text-primary)] font-mono">{item.value.toLocaleString()}</div>
        </div>
      ))}
    </div>
  );
}
