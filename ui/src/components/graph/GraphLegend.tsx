import { LAYER_COLORS, layerToShape } from '../../lib/colors.ts';

const LAYERS = [
  { id: 'physical', label: 'Physical' },
  { id: 'logical', label: 'Logical' },
  { id: 'semantic', label: 'Semantic' },
  { id: 'business', label: 'Business' },
  { id: 'metadata', label: 'Metadata' },
];

function ShapeIcon({ shape, color }: { shape: string; color: string }) {
  const s = 14;
  const cx = s / 2;
  const cy = s / 2;
  const r = s / 2 - 1;

  switch (shape) {
    case 'ellipse':
      return <svg width={s} height={s}><circle cx={cx} cy={cy} r={r} fill={color} /></svg>;
    case 'round-rectangle':
      return <svg width={s} height={s}><rect x={1} y={1} width={s - 2} height={s - 2} rx={2} fill={color} /></svg>;
    case 'diamond':
      return (
        <svg width={s} height={s}>
          <polygon points={`${cx},1 ${s - 1},${cy} ${cx},${s - 1} 1,${cy}`} fill={color} />
        </svg>
      );
    case 'hexagon': {
      const pts = [0, 1, 2, 3, 4, 5].map(i => {
        const angle = (Math.PI / 3) * i - Math.PI / 2;
        return `${cx + r * Math.cos(angle)},${cy + r * Math.sin(angle)}`;
      }).join(' ');
      return <svg width={s} height={s}><polygon points={pts} fill={color} /></svg>;
    }
    case 'octagon': {
      const d = r * 0.38;
      const pts = [
        `${cx - d},1`, `${cx + d},1`,
        `${s - 1},${cy - d}`, `${s - 1},${cy + d}`,
        `${cx + d},${s - 1}`, `${cx - d},${s - 1}`,
        `1,${cy + d}`, `1,${cy - d}`,
      ].join(' ');
      return <svg width={s} height={s}><polygon points={pts} fill={color} /></svg>;
    }
    default:
      return <svg width={s} height={s}><circle cx={cx} cy={cy} r={r} fill={color} /></svg>;
  }
}

export default function GraphLegend() {
  return (
    <div className="absolute bottom-4 right-4 z-10 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]/90 backdrop-blur-sm shadow-lg px-3 py-2">
      <div className="text-[10px] font-medium text-[var(--text-muted)] uppercase tracking-wider mb-1.5">Legend</div>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {LAYERS.map(l => (
          <div key={l.id} className="flex items-center gap-1.5">
            <ShapeIcon shape={layerToShape(l.id)} color={LAYER_COLORS[l.id] || '#64748B'} />
            <span className="text-[11px] text-[var(--text-secondary)]">{l.label}</span>
          </div>
        ))}
      </div>
      <div className="flex items-center gap-3 mt-1.5 pt-1.5 border-t border-[var(--border)]">
        <div className="flex items-center gap-1.5">
          <svg width={20} height={6}>
            <line x1={0} y1={3} x2={20} y2={3} stroke="#F59E0B" strokeWidth={2} strokeDasharray="4 3" />
          </svg>
          <span className="text-[10px] text-[var(--text-muted)]">SAME_AS</span>
        </div>
        <div className="flex items-center gap-1.5">
          <svg width={20} height={6}>
            <line x1={0} y1={3} x2={16} y2={3} stroke="#22C55E" strokeWidth={2} />
            <polygon points="16,0 20,3 16,6" fill="#22C55E" />
          </svg>
          <span className="text-[10px] text-[var(--text-muted)]">Directed</span>
        </div>
      </div>
    </div>
  );
}
