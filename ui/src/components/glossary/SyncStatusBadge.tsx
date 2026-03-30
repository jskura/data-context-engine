const SYNC_STATUS_COLORS: Record<string, string> = {
  synced: '#22C55E',     // green
  modified: '#F59E0B',   // amber
  approved: '#3B82F6',   // blue
  pending: '#94A3B8',    // gray
  failed: '#EF4444',     // red
};

interface SyncStatusBadgeProps {
  status: string | null | undefined;
}

export default function SyncStatusBadge({ status }: SyncStatusBadgeProps) {
  if (!status) return null;
  const color = SYNC_STATUS_COLORS[status] || '#94A3B8';
  return (
    <span
      className="w-2 h-2 rounded-full shrink-0 ml-auto"
      style={{ backgroundColor: color }}
      title={`Sync: ${status}`}
    />
  );
}
