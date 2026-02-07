import { confidenceColor } from '../../lib/colors.ts';

export default function ConfidenceIndicator({ value, size = 'md' }: { value: number; size?: 'sm' | 'md' }) {
  const color = confidenceColor(value);
  const h = size === 'sm' ? 'h-1.5' : 'h-2';
  const w = size === 'sm' ? 'w-16' : 'w-24';

  return (
    <div className="flex items-center gap-2">
      <div className={`${w} ${h} rounded-full bg-[var(--bg-card)] overflow-hidden`}>
        <div
          className={`${h} rounded-full transition-all`}
          style={{ width: `${value * 100}%`, backgroundColor: color }}
        />
      </div>
      <span className="text-xs font-mono text-[var(--text-muted)]">{value.toFixed(2)}</span>
    </div>
  );
}
