import type { TermDisambiguation } from '../../../api/types.ts';

interface DisambiguationPanelProps {
  disambiguations: TermDisambiguation[];
  onSelect: (term: string, interpretation: TermDisambiguation['interpretations'][0]) => void;
}

export default function DisambiguationPanel({ disambiguations, onSelect }: DisambiguationPanelProps) {
  if (disambiguations.length === 0) {
    return <p className="text-sm text-[var(--text-muted)] py-4">No ambiguous terms detected.</p>;
  }

  return (
    <div className="space-y-3">
      {disambiguations.map((d, i) => (
        <div key={i} className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
          <h4 className="text-sm font-medium text-amber-400 mb-2">
            &quot;{d.term}&quot; could mean:
          </h4>
          <div className="space-y-1.5">
            {d.interpretations.map((interp, j) => (
              <button
                key={j}
                onClick={() => onSelect(d.term, interp)}
                className={`w-full text-left flex items-center justify-between px-3 py-2 rounded border transition-colors ${
                  interp.is_role_default
                    ? 'border-blue-500/30 bg-blue-500/5 hover:bg-blue-500/10'
                    : 'border-[var(--border)] hover:border-blue-500/30 hover:bg-blue-500/5'
                }`}
              >
                <div>
                  <span className="text-sm text-[var(--text-primary)]">{interp.label}</span>
                  {interp.is_role_default && (
                    <span className="ml-2 px-1.5 py-0.5 rounded text-[10px] bg-blue-500/10 text-blue-400">
                      Role default
                    </span>
                  )}
                  <p className="text-xs text-[var(--text-muted)] mt-0.5">{interp.description}</p>
                </div>
                <span className="text-xs font-mono text-[var(--text-muted)]">
                  {interp.confidence.toFixed(2)}
                </span>
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
