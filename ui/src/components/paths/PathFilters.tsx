import { ChevronDown, ChevronRight } from 'lucide-react';
import { LAYER_COLORS } from '../../lib/colors.ts';
import { ALL_LAYERS, ALL_REL_GROUPS, RELATIONSHIP_TYPE_GROUPS } from '../../lib/pathFilters.ts';

interface PathFiltersProps {
  enabledLayers: Set<string>;
  onToggleLayer: (layer: string) => void;
  enabledRelGroups: Set<string>;
  onToggleRelGroup: (group: string) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

export default function PathFilters({
  enabledLayers,
  onToggleLayer,
  enabledRelGroups,
  onToggleRelGroup,
  collapsed,
  onToggleCollapse,
}: PathFiltersProps) {
  const totalActive = enabledLayers.size + enabledRelGroups.size;
  const totalPossible = ALL_LAYERS.length + ALL_REL_GROUPS.length;

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-surface)]">
      <button
        onClick={onToggleCollapse}
        className="w-full flex items-center gap-2 px-3 py-2 text-sm font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
      >
        {collapsed ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
        Filters
        <span className="text-xs text-[var(--text-muted)]">
          ({totalActive}/{totalPossible} active)
        </span>
      </button>

      {!collapsed && (
        <div className="px-3 pb-3 space-y-3">
          {/* Layer chips */}
          <div>
            <div className="text-xs text-[var(--text-muted)] mb-1.5">Layers</div>
            <div className="flex flex-wrap gap-1.5">
              {ALL_LAYERS.map(layer => {
                const active = enabledLayers.has(layer);
                const color = LAYER_COLORS[layer.toLowerCase()] || '#64748B';
                return (
                  <button
                    key={layer}
                    onClick={() => onToggleLayer(layer)}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium transition-colors ${
                      active
                        ? 'bg-blue-500/20 text-blue-400'
                        : 'bg-[var(--bg-secondary)] text-[var(--text-muted)]'
                    }`}
                  >
                    <span
                      className="w-2 h-2 rounded-full"
                      style={{ backgroundColor: color }}
                    />
                    {layer}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Relationship type checkboxes */}
          <div>
            <div className="text-xs text-[var(--text-muted)] mb-1.5">Relationship Types</div>
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-x-4 gap-y-1">
              {ALL_REL_GROUPS.map(group => {
                const checked = enabledRelGroups.has(group);
                const count = RELATIONSHIP_TYPE_GROUPS[group].length;
                return (
                  <label key={group} className="flex items-center gap-1.5 cursor-pointer text-xs">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => onToggleRelGroup(group)}
                      className="accent-blue-500 w-3.5 h-3.5"
                    />
                    <span className={checked ? 'text-[var(--text-secondary)]' : 'text-[var(--text-muted)]'}>
                      {group}
                    </span>
                    <span className="text-[10px] text-[var(--text-muted)] bg-[var(--bg-secondary)] px-1 rounded">
                      {count}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
