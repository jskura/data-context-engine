import { ArrowRight } from 'lucide-react';
import LayerBadge from '../shared/LayerBadge.tsx';
import type { PathResult } from '../../api/types.ts';

interface PathVisualizerProps {
  path: PathResult;
  onNodeClick: (id: string) => void;
}

export default function PathVisualizer({ path, onNodeClick }: PathVisualizerProps) {
  return (
    <div className="flex items-center gap-1 overflow-x-auto p-3 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
      {path.nodes.map((node, i) => (
        <div key={node.canonical_id} className="flex items-center gap-1 shrink-0">
          <button
            onClick={() => onNodeClick(node.canonical_id)}
            className="flex flex-col items-center gap-1 px-3 py-2 rounded-lg hover:bg-[var(--bg-card)] transition-colors"
          >
            <span className="text-xs font-mono text-blue-500 hover:underline whitespace-nowrap">
              {node.name}
            </span>
            <LayerBadge entityType={node.entity_type} />
          </button>
          {i < path.nodes.length - 1 && (
            <div className="flex flex-col items-center shrink-0">
              <ArrowRight size={14} className="text-[var(--text-muted)]" />
              {path.relationships[i] && (
                <span className="text-[8px] text-[var(--text-muted)] font-mono max-w-16 truncate">
                  {path.relationships[i].relationship_type}
                </span>
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
