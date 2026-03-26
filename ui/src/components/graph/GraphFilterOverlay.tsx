import { useState, useMemo } from 'react';
import { Filter, ChevronDown, ChevronRight } from 'lucide-react';
import { entityTypeToLayer, LAYER_COLORS, LAYER_LABELS, layerToShape } from '../../lib/colors.ts';

interface GraphFilterOverlayProps {
  entityTypes: string[];
  relationshipTypes: string[];
  selectedEntityTypes: string[];
  selectedRelationshipTypes: string[];
  minConfidence: number;
  onEntityTypesChange: (types: string[]) => void;
  onRelationshipTypesChange: (types: string[]) => void;
  onMinConfidenceChange: (value: number) => void;
  mode?: 'full' | 'joins';
  minFrequency?: number;
  maxFrequency?: number;
  onMinFrequencyChange?: (value: number) => void;
}

const LAYER_ORDER = ['physical', 'logical', 'semantic', 'business', 'metadata'];

/** Ring-style SVG shape icon matching Cytoscape graph rendering */
function ShapeIcon({ shape, color, size = 12 }: { shape: string; color: string; size?: number }) {
  const s = size;
  const cx = s / 2;
  const cy = s / 2;
  const r = s / 2 - 2;
  const strokeW = 1.5;
  const common = { fill: color, fillOpacity: 0.15, stroke: color, strokeWidth: strokeW };

  switch (shape) {
    case 'ellipse':
      return <svg width={s} height={s}><circle cx={cx} cy={cy} r={r} {...common} /></svg>;
    case 'round-rectangle':
      return <svg width={s} height={s}><rect x={2} y={2} width={s - 4} height={s - 4} rx={2} {...common} /></svg>;
    case 'diamond':
      return (
        <svg width={s} height={s}>
          <polygon points={`${cx},2 ${s - 2},${cy} ${cx},${s - 2} 2,${cy}`} {...common} />
        </svg>
      );
    case 'hexagon': {
      const pts = [0, 1, 2, 3, 4, 5].map(i => {
        const angle = (Math.PI / 3) * i - Math.PI / 2;
        return `${cx + r * Math.cos(angle)},${cy + r * Math.sin(angle)}`;
      }).join(' ');
      return <svg width={s} height={s}><polygon points={pts} {...common} /></svg>;
    }
    case 'octagon': {
      const d = r * 0.38;
      const pts = [
        `${cx - d},2`, `${cx + d},2`,
        `${s - 2},${cy - d}`, `${s - 2},${cy + d}`,
        `${cx + d},${s - 2}`, `${cx - d},${s - 2}`,
        `2,${cy + d}`, `2,${cy - d}`,
      ].join(' ');
      return <svg width={s} height={s}><polygon points={pts} {...common} /></svg>;
    }
    default:
      return <svg width={s} height={s}><circle cx={cx} cy={cy} r={r} {...common} /></svg>;
  }
}

export default function GraphFilterOverlay({
  entityTypes,
  relationshipTypes,
  selectedEntityTypes,
  selectedRelationshipTypes,
  minConfidence,
  onEntityTypesChange,
  onRelationshipTypesChange,
  onMinConfidenceChange,
  mode = 'full',
  minFrequency,
  maxFrequency,
  onMinFrequencyChange,
}: GraphFilterOverlayProps) {
  const [expanded, setExpanded] = useState(true);
  const [showEntityDetail, setShowEntityDetail] = useState(false);

  // Group entity types by layer
  const layerGroups = useMemo(() => {
    const groups: Record<string, string[]> = {};
    for (const layer of LAYER_ORDER) groups[layer] = [];
    for (const et of entityTypes) {
      const layer = entityTypeToLayer(et);
      if (!groups[layer]) groups[layer] = [];
      groups[layer].push(et);
    }
    return groups;
  }, [entityTypes]);

  // Which layers are fully selected (all entity types in layer are included, or no filter active)
  const noEntityFilter = selectedEntityTypes.length === 0;

  const isLayerSelected = (layer: string): boolean => {
    if (noEntityFilter) return true;
    const types = layerGroups[layer] || [];
    return types.length > 0 && types.every(t => selectedEntityTypes.includes(t));
  };

  const isLayerPartial = (layer: string): boolean => {
    if (noEntityFilter) return false;
    const types = layerGroups[layer] || [];
    const selected = types.filter(t => selectedEntityTypes.includes(t));
    return selected.length > 0 && selected.length < types.length;
  };

  const toggleLayer = (layer: string) => {
    const types = layerGroups[layer] || [];
    if (types.length === 0) return;

    if (noEntityFilter) {
      // First filter action: select ONLY this layer
      onEntityTypesChange(types);
    } else if (isLayerSelected(layer)) {
      // Deselect all types in this layer
      const remaining = selectedEntityTypes.filter(t => !types.includes(t));
      // If nothing left, clear filter (show all)
      onEntityTypesChange(remaining.length > 0 ? remaining : []);
    } else {
      // Select all types in this layer
      const merged = [...new Set([...selectedEntityTypes, ...types])];
      // If all types now selected, clear filter (show all)
      onEntityTypesChange(merged.length >= entityTypes.length ? [] : merged);
    }
  };

  const toggleEntityType = (t: string) => {
    if (noEntityFilter) {
      // First filter: select ONLY this type
      onEntityTypesChange([t]);
    } else {
      const updated = selectedEntityTypes.includes(t)
        ? selectedEntityTypes.filter(x => x !== t)
        : [...selectedEntityTypes, t];
      // If nothing left or all selected, clear filter (show all)
      onEntityTypesChange(updated.length === 0 || updated.length >= entityTypes.length ? [] : updated);
    }
  };

  const toggleRelType = (t: string) => {
    onRelationshipTypesChange(
      selectedRelationshipTypes.includes(t)
        ? selectedRelationshipTypes.filter(x => x !== t)
        : [...selectedRelationshipTypes, t]
    );
  };

  const clearFilters = () => {
    onEntityTypesChange([]);
    onRelationshipTypesChange([]);
    onMinConfidenceChange(0);
  };

  const hasActiveFilters = selectedEntityTypes.length > 0 || selectedRelationshipTypes.length > 0 || minConfidence > 0 || (minFrequency != null && minFrequency > 0);

  return (
    <div className="absolute top-4 left-4 z-10 w-60 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] shadow-lg">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-2 p-3 text-sm font-medium text-[var(--text-primary)]"
      >
        <Filter size={14} />
        Filters
        {hasActiveFilters && (
          <span className="w-2 h-2 rounded-full bg-blue-500" />
        )}
        {expanded ? <ChevronDown size={14} className="ml-auto" /> : <ChevronRight size={14} className="ml-auto" />}
      </button>

      {expanded && (
        <div className="px-3 pb-3 space-y-3 max-h-[70vh] overflow-y-auto">
          {/* Layer filters */}
          {LAYER_ORDER.some(l => (layerGroups[l] || []).length > 0) && (
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <div className="text-xs font-medium text-[var(--text-muted)] uppercase">Layers</div>
                {hasActiveFilters && (
                  <button
                    onClick={clearFilters}
                    className="text-[10px] text-blue-500 hover:text-blue-400"
                  >
                    Clear all
                  </button>
                )}
              </div>
              {LAYER_ORDER.map(layer => {
                const types = layerGroups[layer] || [];
                if (types.length === 0) return null;
                const color = LAYER_COLORS[layer] || '#64748B';
                const shape = layerToShape(layer);
                const selected = isLayerSelected(layer);
                const partial = isLayerPartial(layer);
                return (
                  <label
                    key={layer}
                    className="flex items-center gap-2 py-1 text-xs cursor-pointer group"
                  >
                    <input
                      type="checkbox"
                      checked={selected}
                      ref={(el) => { if (el) el.indeterminate = partial; }}
                      onChange={() => toggleLayer(layer)}
                      className="rounded border-[var(--border)]"
                    />
                    <ShapeIcon shape={shape} color={color} size={14} />
                    <span className={`flex-1 ${selected ? 'text-[var(--text-primary)]' : 'text-[var(--text-muted)]'}`}>
                      {LAYER_LABELS[layer] || layer}
                    </span>
                    <span className="text-[10px] text-[var(--text-muted)]">{types.length}</span>
                  </label>
                );
              })}
            </div>
          )}

          {/* Detailed entity type toggle */}
          {entityTypes.length > 0 && (
            <div>
              <button
                onClick={() => setShowEntityDetail(!showEntityDetail)}
                className="flex items-center gap-1 text-[10px] text-[var(--text-muted)] hover:text-[var(--text-secondary)] uppercase tracking-wider"
              >
                {showEntityDetail ? <ChevronDown size={10} /> : <ChevronRight size={10} />}
                Entity Types ({entityTypes.length})
              </button>
              {showEntityDetail && (
                <div className="mt-1 ml-1 space-y-0.5">
                  {LAYER_ORDER.map(layer => {
                    const types = layerGroups[layer] || [];
                    if (types.length === 0) return null;
                    const color = LAYER_COLORS[layer] || '#64748B';
                    return (
                      <div key={layer}>
                        <div className="text-[10px] font-medium mt-1 mb-0.5" style={{ color }}>
                          {LAYER_LABELS[layer]}
                        </div>
                        {types.map(t => (
                          <label key={t} className="flex items-center gap-2 py-0.5 text-[11px] text-[var(--text-secondary)] cursor-pointer pl-2">
                            <input
                              type="checkbox"
                              checked={noEntityFilter || selectedEntityTypes.includes(t)}
                              onChange={() => toggleEntityType(t)}
                              className="rounded border-[var(--border)]"
                              style={{ accentColor: color }}
                            />
                            {t}
                          </label>
                        ))}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* Relationship types */}
          {relationshipTypes.length > 0 && (
            <div>
              <div className="text-xs font-medium text-[var(--text-muted)] uppercase mb-1">Relationships</div>
              {relationshipTypes.map(t => (
                <label key={t} className="flex items-center gap-2 py-0.5 text-xs text-[var(--text-secondary)] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedRelationshipTypes.length === 0 || selectedRelationshipTypes.includes(t)}
                    onChange={() => toggleRelType(t)}
                    className="rounded border-[var(--border)]"
                  />
                  {t}
                </label>
              ))}
            </div>
          )}

          {/* Confidence slider */}
          <div>
            <div className="text-xs font-medium text-[var(--text-muted)] uppercase mb-1">
              Min Confidence: {minConfidence.toFixed(1)}
            </div>
            <input
              type="range"
              min={0}
              max={1}
              step={0.1}
              value={minConfidence}
              onChange={e => onMinConfidenceChange(parseFloat(e.target.value))}
              className="w-full"
            />
          </div>

          {/* Frequency slider (joins mode only) */}
          {mode === 'joins' && onMinFrequencyChange && (
            <div>
              <div className="text-xs font-medium text-[var(--text-muted)] uppercase mb-1">
                Min Frequency: {(minFrequency ?? 0).toLocaleString()}
              </div>
              <input
                type="range"
                min={0}
                max={maxFrequency ?? 100}
                step={1}
                value={minFrequency ?? 0}
                onChange={e => onMinFrequencyChange(Number(e.target.value))}
                className="w-full"
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
