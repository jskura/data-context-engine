import { entityTypeToLayer, LAYER_COLORS } from '../../lib/colors.ts';

export default function LayerBadge({ entityType }: { entityType: string }) {
  const layer = entityTypeToLayer(entityType);
  const color = LAYER_COLORS[layer] || '#64748B';

  return (
    <span
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium"
      style={{ backgroundColor: `${color}20`, color }}
    >
      <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: color }} />
      {layer}
    </span>
  );
}
