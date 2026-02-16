interface CoverageBarProps {
  documented: number;
  hasDraft: number;
  total: number;
}

export default function CoverageBar({ documented, hasDraft, total }: CoverageBarProps) {
  if (total === 0) {
    return (
      <div className="flex items-center gap-2">
        <div className="flex-1 h-2 rounded-full bg-[var(--bg-card)]" />
        <span className="text-xs text-[var(--text-muted)] font-mono whitespace-nowrap">0/0</span>
      </div>
    );
  }

  const documentedPct = (documented / total) * 100;
  const draftPct = (hasDraft / total) * 100;
  const undocumentedPct = 100 - documentedPct - draftPct;

  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-2 rounded-full bg-[var(--bg-card)] overflow-hidden flex">
        {documentedPct > 0 && (
          <div
            className="h-full bg-emerald-500 transition-all duration-300"
            style={{ width: `${documentedPct}%` }}
            title={`${documented} documented`}
          />
        )}
        {draftPct > 0 && (
          <div
            className="h-full bg-amber-500 transition-all duration-300"
            style={{ width: `${draftPct}%` }}
            title={`${hasDraft} with draft`}
          />
        )}
        {undocumentedPct > 0 && (
          <div
            className="h-full bg-gray-500/30 transition-all duration-300"
            style={{ width: `${undocumentedPct}%` }}
            title={`${total - documented - hasDraft} undocumented`}
          />
        )}
      </div>
      <span className="text-xs text-[var(--text-muted)] font-mono whitespace-nowrap">
        {documented}/{total}
      </span>
    </div>
  );
}
