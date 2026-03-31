interface SyncStatusBadgeProps {
  status?: string | null;
}

const statusConfig: Record<string, { color: string; title: string }> = {
  synced:   { color: 'bg-green-500',  title: 'Synced to Dataplex' },
  modified: { color: 'bg-amber-400',  title: 'Modified — not yet synced' },
  approved: { color: 'bg-blue-400',   title: 'Approved — ready to sync' },
  pending:  { color: 'bg-slate-400',  title: 'Pending review' },
  failed:   { color: 'bg-red-500',    title: 'Sync failed' },
};

export default function SyncStatusBadge({ status }: SyncStatusBadgeProps) {
  if (!status) return null;
  const cfg = statusConfig[status] ?? { color: 'bg-slate-400', title: status };
  return (
    <span
      className={`inline-block w-1.5 h-1.5 rounded-full shrink-0 ${cfg.color}`}
      title={cfg.title}
    />
  );
}
