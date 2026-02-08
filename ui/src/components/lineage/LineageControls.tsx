import { List, Network } from 'lucide-react';

interface LineageControlsProps {
  direction: 'upstream' | 'downstream';
  maxDepth: number;
  minConfidence: number;
  tableView: boolean;
  onDirectionChange: (dir: 'upstream' | 'downstream') => void;
  onMaxDepthChange: (depth: number) => void;
  onMinConfidenceChange: (conf: number) => void;
  onTableViewChange: (table: boolean) => void;
}

export default function LineageControls({
  direction,
  maxDepth,
  minConfidence,
  tableView,
  onDirectionChange,
  onMaxDepthChange,
  onMinConfidenceChange,
  onTableViewChange,
}: LineageControlsProps) {
  return (
    <div className="flex flex-wrap items-center gap-4 p-3 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
      <div className="flex items-center gap-2 text-sm">
        <span className="text-[var(--text-muted)]">Direction:</span>
        <label className="flex items-center gap-1 cursor-pointer">
          <input
            type="radio"
            name="direction"
            checked={direction === 'upstream'}
            onChange={() => onDirectionChange('upstream')}
            className="accent-blue-500"
          />
          <span className="text-[var(--text-secondary)]">Upstream</span>
        </label>
        <label className="flex items-center gap-1 cursor-pointer">
          <input
            type="radio"
            name="direction"
            checked={direction === 'downstream'}
            onChange={() => onDirectionChange('downstream')}
            className="accent-blue-500"
          />
          <span className="text-[var(--text-secondary)]">Downstream</span>
        </label>
      </div>

      <label className="flex items-center gap-2 text-sm">
        <span className="text-[var(--text-muted)]">Depth: {maxDepth}</span>
        <input
          type="range"
          min={1}
          max={10}
          value={maxDepth}
          onChange={e => onMaxDepthChange(parseInt(e.target.value))}
          className="w-20"
        />
      </label>

      <label className="flex items-center gap-2 text-sm">
        <span className="text-[var(--text-muted)]">Confidence: {minConfidence.toFixed(1)}</span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.1}
          value={minConfidence}
          onChange={e => onMinConfidenceChange(parseFloat(e.target.value))}
          className="w-20"
        />
      </label>

      <div className="flex items-center gap-1 ml-auto">
        <button
          onClick={() => onTableViewChange(false)}
          className={`p-1.5 rounded ${!tableView ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-muted)]'}`}
          title="Graph View"
        >
          <Network size={16} />
        </button>
        <button
          onClick={() => onTableViewChange(true)}
          className={`p-1.5 rounded ${tableView ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-muted)]'}`}
          title="Table View"
        >
          <List size={16} />
        </button>
      </div>
    </div>
  );
}
