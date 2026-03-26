import { ZoomIn, ZoomOut, Maximize, Route, X } from 'lucide-react';

interface GraphControlsProps {
  layout: string;
  onLayoutChange: (layout: string) => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onFit: () => void;
  mode?: 'full' | 'joins';
  onModeChange?: (mode: 'full' | 'joins') => void;
  pathModeActive?: boolean;
  onTogglePathMode?: () => void;
  onClearPath?: () => void;
  hasPathHighlight?: boolean;
}

const LAYOUTS = [
  { value: 'cose-bilkent', label: 'Force-Directed' },
  { value: 'dagre', label: 'Hierarchical' },
  { value: 'concentric', label: 'Concentric' },
  { value: 'breadthfirst', label: 'Tree' },
];

export default function GraphControls({
  layout, onLayoutChange, onZoomIn, onZoomOut, onFit,
  mode = 'full', onModeChange, pathModeActive, onTogglePathMode, onClearPath, hasPathHighlight,
}: GraphControlsProps) {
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

      {onModeChange && (
        <div className="flex items-center rounded-lg border border-[var(--border)] overflow-hidden">
          <button
            onClick={() => onModeChange('full')}
            className={`px-3 py-1.5 text-xs font-medium transition-colors ${
              mode === 'full'
                ? 'bg-[var(--bg-card)] text-[var(--text-primary)] shadow-inner'
                : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
            }`}
          >
            Full Graph
          </button>
          <button
            onClick={() => onModeChange('joins')}
            className={`px-3 py-1.5 text-xs font-medium transition-colors ${
              mode === 'joins'
                ? 'bg-[var(--bg-card)] text-[var(--text-primary)] shadow-inner'
                : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
            }`}
          >
            Join Paths
          </button>
        </div>
      )}

      <div className="flex items-center gap-1 ml-auto">
        {onTogglePathMode && (
          <>
            <button
              onClick={onTogglePathMode}
              className={`p-1.5 rounded ${
                pathModeActive
                  ? 'bg-[#C4A46C]/20 text-[#C4A46C]'
                  : 'hover:bg-[var(--bg-card)] text-[var(--text-secondary)]'
              }`}
              title={pathModeActive ? 'Exit path mode (Esc)' : 'Find path between two nodes (P)'}
            >
              <Route size={16} />
            </button>
            {hasPathHighlight && (
              <button
                onClick={onClearPath}
                className="p-1.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
                title="Clear path"
              >
                <X size={16} />
              </button>
            )}
            <div className="w-px h-5 bg-[var(--border)]" />
          </>
        )}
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
