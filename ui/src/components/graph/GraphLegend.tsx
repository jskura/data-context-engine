import { useState } from 'react';
import { Info, ChevronDown, ChevronRight } from 'lucide-react';
import { LAYER_COLORS, LAYER_DESCRIPTIONS, layerToShape, GRAPH_EDGE_COLOR, GRAPH_SAME_AS_COLOR } from '../../lib/colors.ts';

const LAYERS = [
  { id: 'physical', label: 'Physical' },
  { id: 'logical', label: 'Logical' },
  { id: 'semantic', label: 'Semantic' },
  { id: 'business', label: 'Business' },
  { id: 'metadata', label: 'Metadata' },
];

const PHYSICAL_EDGE_COLOR = '#6E8FA5';

function RingShapeIcon({ shape, color, size = 16 }: { shape: string; color: string; size?: number }) {
  const s = size;
  const cx = s / 2;
  const cy = s / 2;
  const r = s / 2 - 2;
  const strokeW = 2;

  const common = { fill: color, fillOpacity: 0.12, stroke: color, strokeWidth: strokeW };

  switch (shape) {
    case 'ellipse':
      return <svg width={s} height={s}><circle cx={cx} cy={cy} r={r} {...common} /></svg>;
    case 'round-rectangle':
      return <svg width={s} height={s}><rect x={2} y={2} width={s - 4} height={s - 4} rx={3} {...common} /></svg>;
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

interface GraphLegendProps {
  mode?: 'full' | 'joins';
}

export default function GraphLegend({ mode = 'full' }: GraphLegendProps) {
  const [expanded, setExpanded] = useState(false);
  const isJoins = mode === 'joins';

  return (
    <div className="absolute bottom-4 right-4 z-10 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]/90 backdrop-blur-sm shadow-lg overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-2 px-3 py-2 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
      >
        <Info size={12} className="text-[var(--text-muted)]" />
        <span>Graph Legend</span>
        {expanded
          ? <ChevronDown size={12} className="ml-auto text-[var(--text-muted)]" />
          : <ChevronRight size={12} className="ml-auto text-[var(--text-muted)]" />
        }
      </button>

      {expanded && (
        <div className="px-3 pb-3 space-y-3">
          {isJoins ? (
            <>
              {/* --- Tables --- */}
              <div>
                <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
                  Tables
                </div>
                <div className="flex items-center gap-2">
                  <RingShapeIcon shape="ellipse" color={LAYER_COLORS.physical} size={16} />
                  <span className="text-[11px] font-medium" style={{ color: LAYER_COLORS.physical }}>
                    Table / View
                  </span>
                </div>
                <div className="text-[10px] text-[var(--text-muted)] mt-1.5 leading-tight">
                  Ring size indicates total join frequency.
                </div>
              </div>

              {/* --- Join Connections --- */}
              <div>
                <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
                  Join Connections
                </div>
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2">
                    <svg width={28} height={8}>
                      <line x1={0} y1={4} x2={22} y2={4} stroke={PHYSICAL_EDGE_COLOR} strokeWidth={1.5} strokeOpacity={0.7} />
                      <polygon points="22,1 28,4 22,7" fill={PHYSICAL_EDGE_COLOR} fillOpacity={0.7} />
                    </svg>
                    <span className="text-[10px] text-[var(--text-secondary)]">JOINED_ON (column join)</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <svg width={28} height={8}>
                      <line x1={0} y1={4} x2={22} y2={4} stroke={PHYSICAL_EDGE_COLOR} strokeWidth={1.5} strokeOpacity={0.5} strokeDasharray="4 3" />
                      <polygon points="22,1 28,4 22,7" fill={PHYSICAL_EDGE_COLOR} fillOpacity={0.5} />
                    </svg>
                    <span className="text-[10px] text-[var(--text-secondary)]">QUERIED_TOGETHER (co-occurrence)</span>
                  </div>
                </div>
              </div>

              {/* --- Frequency --- */}
              <div>
                <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
                  Frequency
                </div>
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <svg width={28} height={4}>
                      <line x1={0} y1={2} x2={28} y2={2} stroke={PHYSICAL_EDGE_COLOR} strokeWidth={2} strokeOpacity={0.85} />
                    </svg>
                    <span className="text-[10px] text-[var(--text-secondary)]">High frequency</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <svg width={28} height={4}>
                      <line x1={0} y1={2} x2={28} y2={2} stroke={PHYSICAL_EDGE_COLOR} strokeWidth={1.5} strokeOpacity={0.4} />
                    </svg>
                    <span className="text-[10px] text-[var(--text-secondary)]">Medium frequency</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <svg width={28} height={4}>
                      <line x1={0} y1={2} x2={28} y2={2} stroke={PHYSICAL_EDGE_COLOR} strokeWidth={1} strokeOpacity={0.12} />
                    </svg>
                    <span className="text-[10px] text-[var(--text-secondary)]">Low frequency</span>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <>
              {/* --- Node Layers (full mode) --- */}
              <div>
                <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
                  Node Layers
                </div>
                <div className="space-y-1">
                  {LAYERS.map(l => {
                    const color = LAYER_COLORS[l.id] || '#7E8A9A';
                    const shape = layerToShape(l.id);
                    return (
                      <div key={l.id} className="flex items-center gap-2">
                        <RingShapeIcon shape={shape} color={color} size={16} />
                        <span className="text-[11px] font-medium" style={{ color }}>{l.label}</span>
                        <span className="text-[10px] text-[var(--text-muted)] ml-auto">
                          {LAYER_DESCRIPTIONS[l.id]}
                        </span>
                      </div>
                    );
                  })}
                </div>
                <div className="text-[10px] text-[var(--text-muted)] mt-1.5 leading-tight">
                  Ring color indicates data layer. Larger ring = more connections.
                </div>
              </div>

              {/* --- Connections (full mode) --- */}
              <div>
                <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
                  Connections
                </div>
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2">
                    <svg width={28} height={8}>
                      <line x1={0} y1={4} x2={22} y2={4} stroke={GRAPH_EDGE_COLOR} strokeWidth={1.5} strokeOpacity={0.6} />
                      <polygon points="22,1 28,4 22,7" fill={GRAPH_EDGE_COLOR} fillOpacity={0.6} />
                    </svg>
                    <span className="text-[10px] text-[var(--text-secondary)]">Structural relationship</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <svg width={28} height={8}>
                      <line x1={0} y1={4} x2={22} y2={4} stroke={GRAPH_SAME_AS_COLOR} strokeWidth={1.5} strokeDasharray="4 3" />
                      <polygon points="19,1 25,4 19,7" fill={GRAPH_SAME_AS_COLOR} />
                    </svg>
                    <span className="text-[10px] text-[var(--text-secondary)]">SAME_AS identity link</span>
                  </div>
                </div>
                <div className="text-[10px] text-[var(--text-muted)] mt-1.5 leading-tight">
                  Hover an edge to see its relationship type.
                </div>
              </div>
            </>
          )}

          {/* --- Interactions (both modes) --- */}
          <div>
            <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
              Interactions
            </div>
            <div className="space-y-0.5 text-[10px] text-[var(--text-muted)]">
              <div><span className="text-[var(--text-secondary)]">Click node</span> &mdash; focus its neighborhood</div>
              <div>
                <span className="text-[var(--text-secondary)]">{isJoins ? 'Hover edge' : 'Hover node'}</span>
                &mdash; {isJoins ? 'see join statistics' : 'see entity details'}
              </div>
              <div><span className="text-[var(--text-secondary)]">Right-click</span> &mdash; expand / find paths</div>
              <div><span className="text-[var(--text-secondary)]">Click background</span> &mdash; reset view</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
