import { useState, useEffect } from 'react';
import { getGraphHealth, getGraphHealthTrends } from '../api/health.ts';
import { getLayersHealth } from '../api/layers.ts';
import { getFeedbackStats } from '../api/feedback.ts';
import QualityGauge from '../components/charts/QualityGauge.tsx';
import ComponentBreakdown from '../components/health/ComponentBreakdown.tsx';
import TrendChart from '../components/health/TrendChart.tsx';
import LayerHealthMatrix from '../components/health/LayerHealthMatrix.tsx';
import FeedbackStatsComponent from '../components/health/FeedbackStats.tsx';
import type { GraphHealth, GraphHealthTrends, AllLayersHealth, FeedbackStats } from '../api/types.ts';

export default function Health() {
  const [health, setHealth] = useState<GraphHealth | null>(null);
  const [trends, setTrends] = useState<GraphHealthTrends | null>(null);
  const [layersHealth, setLayersHealth] = useState<AllLayersHealth | null>(null);
  const [feedbackStats, setFeedbackStats] = useState<FeedbackStats | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const errs: Record<string, string> = {};
    Promise.allSettled([
      getGraphHealth(),
      getGraphHealthTrends(30),
      getLayersHealth(),
      getFeedbackStats(30),
    ]).then(([healthR, trendsR, layersR, feedbackR]) => {
      if (healthR.status === 'fulfilled') setHealth(healthR.value);
      else errs.health = healthR.reason?.message || 'Failed to load health';

      if (trendsR.status === 'fulfilled') setTrends(trendsR.value);
      else errs.trends = trendsR.reason?.message || 'Failed to load trends';

      if (layersR.status === 'fulfilled') setLayersHealth(layersR.value);
      else errs.layers = layersR.reason?.message || 'Failed to load layer health';

      if (feedbackR.status === 'fulfilled') setFeedbackStats(feedbackR.value);
      else errs.feedback = feedbackR.reason?.message || 'Failed to load feedback stats';

      setErrors(errs);
      setLoading(false);
    });
  }, []);

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">Graph Health Dashboard</h1>

      {/* Quality Gauge + Component Breakdown */}
      <div className="grid md:grid-cols-2 gap-4">
        <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6 flex flex-col items-center justify-center">
          {loading ? (
            <div className="h-32 w-32 bg-[var(--bg-card)] animate-pulse rounded-full" />
          ) : errors.health ? (
            <div className="text-sm text-red-400">{errors.health}</div>
          ) : health ? (
            <>
              <QualityGauge value={health.quality_score} size={140} />
              <div className="mt-3 text-sm text-[var(--text-muted)]">Overall Quality Score</div>
              <div className="grid grid-cols-3 gap-4 mt-4 text-center w-full">
                <div>
                  <div className="text-lg font-bold font-mono text-[var(--text-primary)]">{health.total_entities.toLocaleString()}</div>
                  <div className="text-xs text-[var(--text-muted)]">Entities</div>
                </div>
                <div>
                  <div className="text-lg font-bold font-mono text-[var(--text-primary)]">{health.total_relationships.toLocaleString()}</div>
                  <div className="text-xs text-[var(--text-muted)]">Relationships</div>
                </div>
                <div>
                  <div className="text-lg font-bold font-mono text-[var(--text-primary)]">{health.edge_density.toFixed(2)}</div>
                  <div className="text-xs text-[var(--text-muted)]">Density</div>
                </div>
              </div>
            </>
          ) : null}
        </div>
        <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Component Scores</h3>
          {loading ? (
            <div className="animate-pulse space-y-3">
              {[1, 2, 3, 4, 5].map(i => (
                <div key={i} className="h-4 bg-[var(--bg-card)] rounded w-full" />
              ))}
            </div>
          ) : health ? (
            <ComponentBreakdown scores={health.component_scores} />
          ) : null}
        </div>
      </div>

      {/* Trend Chart */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Health Trends (30 days)</h3>
        {loading ? (
          <div className="h-64 bg-[var(--bg-card)] animate-pulse rounded" />
        ) : errors.trends ? (
          <div className="text-sm text-red-400">{errors.trends}</div>
        ) : trends ? (
          <TrendChart trends={trends.trends} />
        ) : null}
      </div>

      {/* Layer Health */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Layer Health</h3>
        {loading ? (
          <div className="animate-pulse space-y-2">
            <div className="h-4 bg-[var(--bg-card)] rounded w-full" />
            <div className="h-4 bg-[var(--bg-card)] rounded w-3/4" />
          </div>
        ) : errors.layers ? (
          <div className="text-sm text-red-400">{errors.layers}</div>
        ) : layersHealth ? (
          <>
            <div className="text-xs text-[var(--text-muted)] mb-2">
              Overall: {layersHealth.overall_health_score.toFixed(0)}%
            </div>
            <LayerHealthMatrix layers={layersHealth.layers} />
          </>
        ) : null}
      </div>

      {/* Feedback Stats */}
      <div>
        <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Feedback & Learning</h3>
        {loading ? (
          <div className="grid grid-cols-4 gap-4">
            {[1, 2, 3, 4].map(i => (
              <div key={i} className="h-20 bg-[var(--bg-card)] animate-pulse rounded-xl" />
            ))}
          </div>
        ) : errors.feedback ? (
          <div className="text-sm text-red-400">{errors.feedback}</div>
        ) : feedbackStats ? (
          <FeedbackStatsComponent stats={feedbackStats} />
        ) : null}
      </div>
    </div>
  );
}
