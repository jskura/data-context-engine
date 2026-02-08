import type { LayerHealth } from '../../api/types.ts';

interface LayerHealthMatrixProps {
  layers: Record<string, LayerHealth>;
}

function StatusDot({ score }: { score: number }) {
  const color = score > 70 ? '#22C55E' : score > 40 ? '#EAB308' : '#EF4444';
  return <span className="inline-block w-2 h-2 rounded-full" style={{ backgroundColor: color }} />;
}

export default function LayerHealthMatrix({ layers }: LayerHealthMatrixProps) {
  const entries = Object.entries(layers);

  if (entries.length === 0) {
    return <div className="text-[var(--text-muted)] text-center py-4">No layer health data</div>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-[var(--border)]">
            <th className="text-left px-3 py-2 text-[var(--text-muted)] font-medium">Layer</th>
            <th className="text-left px-3 py-2 text-[var(--text-muted)] font-medium">Health</th>
            <th className="text-left px-3 py-2 text-[var(--text-muted)] font-medium">Coverage</th>
            <th className="text-left px-3 py-2 text-[var(--text-muted)] font-medium">Docs</th>
            <th className="text-left px-3 py-2 text-[var(--text-muted)] font-medium">Freshness</th>
            <th className="text-left px-3 py-2 text-[var(--text-muted)] font-medium">Completeness</th>
            <th className="text-left px-3 py-2 text-[var(--text-muted)] font-medium">Status</th>
          </tr>
        </thead>
        <tbody>
          {entries.map(([name, layer]) => (
            <tr key={name} className="border-b border-[var(--border)]">
              <td className="px-3 py-2 text-[var(--text-primary)] font-medium capitalize">{name}</td>
              <td className="px-3 py-2 font-mono text-[var(--text-secondary)]">{(layer.health_score).toFixed(0)}%</td>
              <td className="px-3 py-2 font-mono text-[var(--text-secondary)]">{(layer.coverage_score).toFixed(0)}%</td>
              <td className="px-3 py-2 font-mono text-[var(--text-secondary)]">{(layer.documentation_score).toFixed(0)}%</td>
              <td className="px-3 py-2 font-mono text-[var(--text-secondary)]">{(layer.freshness_score).toFixed(0)}%</td>
              <td className="px-3 py-2 font-mono text-[var(--text-secondary)]">{(layer.completeness_score).toFixed(0)}%</td>
              <td className="px-3 py-2"><StatusDot score={layer.health_score} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
