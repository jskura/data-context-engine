import { useState, useMemo } from 'react';
import { Check } from 'lucide-react';
import { applyTermReplacement, previewRewrite } from '../../../../lib/queryRewriter.ts';
import type { TermDisambiguation } from '../../../../api/types.ts';

interface TermCardProps {
  disambiguation: TermDisambiguation;
  currentSql: string;
  onSelect: (term: string, interpretation: TermDisambiguation['interpretations'][0]) => void;
}

export default function TermCard({ disambiguation, currentSql, onSelect }: TermCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);

  const handleSelect = (interp: TermDisambiguation['interpretations'][0], idx: number) => {
    setSelectedIdx(idx);
    onSelect(disambiguation.term, interp);
  };

  return (
    <div
      className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-2.5 cursor-pointer transition-all duration-150 hover:border-teal-500/30"
      onClick={() => setExpanded(!expanded)}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium text-[var(--text-primary)]">
            &ldquo;{disambiguation.term}&rdquo;
          </span>
          <span className="text-xs text-[var(--text-muted)]">
            {disambiguation.interpretations.length} interpretations
          </span>
        </div>
      </div>

      {expanded && (
        <div className="mt-2 pt-2 border-t border-[var(--border)] space-y-1.5">
          {disambiguation.interpretations.map((interp, i) => (
            <InterpretationRow
              key={i}
              interp={interp}
              term={disambiguation.term}
              currentSql={currentSql}
              selected={selectedIdx === i}
              onSelect={() => handleSelect(interp, i)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function InterpretationRow({
  interp,
  term,
  currentSql,
  selected,
  onSelect,
}: {
  interp: TermDisambiguation['interpretations'][0];
  term: string;
  currentSql: string;
  selected: boolean;
  onSelect: () => void;
}) {
  const confColor = interp.confidence >= 0.8 ? 'text-green-400'
    : interp.confidence >= 0.5 ? 'text-amber-400' : 'text-red-400';

  const preview = useMemo(() => {
    const rewrite = applyTermReplacement(currentSql, term, interp);
    return previewRewrite(currentSql, rewrite);
  }, [currentSql, term, interp]);

  return (
    <div
      className={`rounded border p-2 transition-colors ${
        selected
          ? 'border-teal-500/50 bg-teal-500/5'
          : 'border-[var(--border)] hover:border-teal-500/30'
      }`}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-xs font-medium text-[var(--text-primary)]">{interp.label}</span>
          <span className={`text-[10px] font-mono ${confColor}`}>{interp.confidence.toFixed(2)}</span>
          {interp.is_role_default && (
            <span className="px-1 py-0.5 rounded bg-teal-500/10 text-teal-400 text-[9px]">default</span>
          )}
        </div>
        <button
          onClick={(e) => { e.stopPropagation(); onSelect(); }}
          className="flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-teal-500/10 text-teal-400 hover:bg-teal-500/20"
        >
          {selected ? <Check size={12} /> : null}
          {selected ? 'Selected' : 'Use'}
        </button>
      </div>
      <p className="text-[10px] text-[var(--text-muted)] mt-1">{interp.description}</p>
      {preview && (
        <div className="mt-1.5 rounded bg-[var(--bg-surface)] p-1.5 font-mono text-[10px] leading-relaxed">
          <p className="text-[var(--text-muted)] line-through">{preview.before.split('\n').slice(-1).join('\n')}</p>
          <p className="text-green-400">{preview.after.split('\n').slice(-1).join('\n')}</p>
        </div>
      )}
    </div>
  );
}
