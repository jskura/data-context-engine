import { TAG_COLORS } from '../../lib/colors.ts';

export default function TagBadge({ tag, variant = 'solid' }: { tag: string; variant?: 'solid' | 'outline' }) {
  const category = Object.keys(TAG_COLORS).find(k => tag.toUpperCase().startsWith(k));
  const color = category ? TAG_COLORS[category] : '#94A3B8';

  if (variant === 'outline') {
    return (
      <span
        className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border"
        style={{ borderColor: color, color }}
      >
        {tag}
      </span>
    );
  }

  return (
    <span
      className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium text-white"
      style={{ backgroundColor: color }}
    >
      {tag}
    </span>
  );
}
