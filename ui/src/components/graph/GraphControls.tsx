import { ZoomIn, ZoomOut, Maximize } from 'lucide-react';

interface GraphControlsProps {
  layout: string;
  onLayoutChange: (layout: string) => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onFit: () => void;
}

const LAYOUTS = [
  { value: 'cose-bilkent', label: 'Force-Directed' },
  { value: 'dagre', label: 'Hierarchical' },
  { value: 'concentric', label: 'Concentric' },
  { value: 'breadthfirst', label: 'Tree' },
];

export default function GraphControls({ layout, onLayoutChange, onZoomIn, onZoomOut, onFit }: GraphControlsProps) {
  return (
    <div className="flex items-center gap-3 p-3 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
      <label className="flex items-center gap-2 text-sm text-[var(--text-secondary)]">
        Layout
        <select
          value={layout}
          onChange={e => onLayoutChange(e.target.value)}
          className="px-2 py-1 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none"
        >
          {LAYOUTS.map(l => (
            <option key={l.value} value={l.value}>{l.label}</option>
          ))}
        </select>
      </label>
      <div className="flex items-center gap-1 ml-auto">
        <button onClick={onZoomIn} className="p-1.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-secondary)]" title="Zoom In">
          <ZoomIn size={16} />
        </button>
        <button onClick={onZoomOut} className="p-1.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-secondary)]" title="Zoom Out">
          <ZoomOut size={16} />
        </button>
        <button onClick={onFit} className="p-1.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-secondary)]" title="Fit to View">
          <Maximize size={16} />
        </button>
      </div>
    </div>
  );
}
