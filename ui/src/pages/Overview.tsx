import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Database, GitFork, Activity, AlertTriangle, Search, HeartPulse, Shield, Layers } from 'lucide-react';
import { getGraphHealth } from '../api/health.ts';
import { getGraphHealthTrends } from '../api/health.ts';
import { getStatistics } from '../api/statistics.ts';
import { getLayerOverview } from '../api/layers.ts';
import QualityGauge from '../components/charts/QualityGauge.tsx';
import StackedBar from '../components/charts/StackedBar.tsx';
import Donut from '../components/charts/Donut.tsx';
import Sparkline from '../components/charts/Sparkline.tsx';
import { LAYER_COLORS, SOURCE_COLORS } from '../lib/colors.ts';
import type { GraphHealth, GraphHealthTrends, GraphStats, LayerOverview } from '../api/types.ts';

interface SectionProps {
  title?: string;
  children: React.ReactNode;
  error?: string | null;
  loading?: boolean;
}

function Section({ title, children, error, loading }: SectionProps) {
  if (error) {
    return (
      <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4">
        <p className="text-sm text-red-400">{error}</p>
      </div>
    );
  }
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      {title && <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">{title}</h3>}
      {loading ? (
        <div className="animate-pulse space-y-2">
          <div className="h-4 bg-[var(--bg-card)] rounded w-3/4" />
          <div className="h-4 bg-[var(--bg-card)] rounded w-1/2" />
        </div>
      ) : children}
    </div>
  );
}

function MetricCard({ icon: Icon, label, value, subtitle }: {
  icon: React.ComponentType<{ size?: number; className?: string }>;
  label: string;
  value: React.ReactNode;
  subtitle?: string;
}) {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <div className="flex items-center gap-2 mb-2">
        <Icon size={16} className="text-[var(--text-muted)]" />
        <span className="text-xs text-[var(--text-muted)] uppercase tracking-wide">{label}</span>
      </div>
      <div className="text-2xl font-bold text-[var(--text-primary)] font-mono">{value}</div>
      {subtitle && <div className="text-xs text-[var(--text-muted)] mt-1">{subtitle}</div>}
    </div>
  );
}

export default function Overview() {
  const navigate = useNavigate();
  const [health, setHealth] = useState<GraphHealth | null>(null);
  const [trends, setTrends] = useState<GraphHealthTrends | null>(null);
  const [stats, setStats] = useState<GraphStats | null>(null);
  const [layers, setLayers] = useState<LayerOverview | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const errs: Record<string, string> = {};

    Promise.allSettled([
      getGraphHealth(),
      getGraphHealthTrends(30),
      getStatistics(),
      getLayerOverview(),
    ]).then(([healthR, trendsR, statsR, layersR]) => {
      if (healthR.status === 'fulfilled') setHealth(healthR.value);
      else errs.health = healthR.reason?.message || 'Failed to load health';

      if (trendsR.status === 'fulfilled') setTrends(trendsR.value);
      else errs.trends = trendsR.reason?.message || 'Failed to load trends';

      if (statsR.status === 'fulfilled') setStats(statsR.value);
      else errs.stats = statsR.reason?.message || 'Failed to load statistics';

      if (layersR.status === 'fulfilled') setLayers(layersR.value);
      else errs.layers = layersR.reason?.message || 'Failed to load layers';

      setErrors(errs);
      setLoading(false);
    });
  }, []);

  const layerBarData = layers
    ? Object.values(layers.layers).map(l => ({
        label: l.layer,
        value: l.entity_count,
        color: LAYER_COLORS[l.layer] || '#64748B',
      }))
    : [];

  const sourceDonutData = stats
    ? Object.entries(stats.source_system_counts).map(([k, v]) => ({
        label: k,
        value: v,
        color: SOURCE_COLORS[k] || '#94A3B8',
      }))
    : [];

  const trendScores = trends?.trends.map(t => t.quality_score) || [];

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">Graph Overview</h1>

      {/* Hero Metrics */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <MetricCard
          icon={Database}
          label="Entities"
          value={loading ? '...' : (health?.total_entities ?? stats?.total_entities ?? 0).toLocaleString()}
        />
        <MetricCard
          icon={GitFork}
          label="Relationships"
          value={loading ? '...' : (health?.total_relationships ?? stats?.total_relationships ?? 0).toLocaleString()}
        />
        <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 flex flex-col items-center justify-center">
          {loading ? (
            <div className="h-16 w-16 bg-[var(--bg-card)] animate-pulse rounded-full" />
          ) : (
            <QualityGauge value={health?.quality_score ?? 0} size={80} />
          )}
          <span className="text-xs text-[var(--text-muted)] mt-1">Quality</span>
        </div>
        <MetricCard
          icon={Activity}
          label="Edge Density"
          value={loading ? '...' : (health?.edge_density ?? 0).toFixed(2)}
        />
        <MetricCard
          icon={AlertTriangle}
          label="Orphans"
          value={loading ? '...' : (health?.orphan_count ?? stats?.isolated_nodes ?? 0).toLocaleString()}
        />
      </div>

      {/* Two-column: Layers + Sources */}
      <div className="grid md:grid-cols-2 gap-4">
        <Section title="Layer Composition" error={errors.layers} loading={loading}>
          <StackedBar data={layerBarData} />
        </Section>
        <Section title="Source Breakdown" error={errors.stats} loading={loading}>
          <Donut data={sourceDonutData} />
        </Section>
      </div>

      {/* Health Trend */}
      <Section title="Quality Trend (30 days)" error={errors.trends} loading={loading}>
        <Sparkline data={trendScores} color="#3B82F6" height={80} />
        {trends && (
          <div className="flex items-center gap-4 mt-2 text-sm">
            <span className="text-[var(--text-secondary)]">Latest: <strong>{trends.latest_score.toFixed(1)}</strong></span>
            <span className={trends.score_change >= 0 ? 'text-green-500' : 'text-red-500'}>
              {trends.score_change >= 0 ? '+' : ''}{trends.score_change.toFixed(1)} change
            </span>
          </div>
        )}
      </Section>

      {/* Quick Actions */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Explore Entities', icon: Search, path: '/explore', enabled: true },
          { label: 'View Health', icon: HeartPulse, path: '/health', enabled: true },
          { label: 'Run Patterns', icon: Layers, path: '/patterns', enabled: true },
          { label: 'Governance', icon: Shield, path: '/governance', enabled: true },
        ].map(action => (
          <button
            key={action.label}
            onClick={() => action.enabled && navigate(action.path)}
            disabled={!action.enabled}
            className="flex items-center gap-2 p-4 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-card)] hover:text-[var(--text-primary)] transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
          >
            <action.icon size={18} />
            {action.label}
          </button>
        ))}
      </div>
    </div>
  );
}
