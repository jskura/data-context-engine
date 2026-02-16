import type { WizardStats as WizardStatsType } from '../../api/types.ts';

interface WizardStatsProps {
  stats: WizardStatsType | null;
  loading: boolean;
}

function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <div className="text-xs text-[var(--text-muted)] mb-1">{label}</div>
      <div className="text-2xl font-bold font-mono text-[var(--text-primary)]">{value}</div>
      {sub && <div className="text-xs text-[var(--text-muted)] mt-1">{sub}</div>}
    </div>
  );
}

function SkeletonCard() {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 animate-pulse">
      <div className="h-3 w-20 bg-[var(--bg-card)] rounded mb-2" />
      <div className="h-7 w-16 bg-[var(--bg-card)] rounded" />
    </div>
  );
}

export default function WizardStats({ stats, loading }: WizardStatsProps) {
  if (loading) {
    return (
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[1, 2, 3, 4].map(i => <SkeletonCard key={i} />)}
      </div>
    );
  }

  if (!stats) return null;

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      <StatCard
        label="Total Entities"
        value={stats.total_entities.toLocaleString()}
        sub={`${stats.documented} documented`}
      />
      <StatCard
        label="Coverage"
        value={`${stats.coverage_pct.toFixed(1)}%`}
        sub={`${stats.undocumented} undocumented`}
      />
      <StatCard
        label="Pending Drafts"
        value={stats.drafts_pending.toLocaleString()}
        sub={`${stats.drafts_accepted} accepted`}
      />
      <StatCard
        label="Acceptance Rate"
        value={`${(stats.acceptance_rate * 100).toFixed(0)}%`}
        sub={`Avg confidence: ${(stats.avg_confidence * 100).toFixed(0)}%`}
      />
    </div>
  );
}
