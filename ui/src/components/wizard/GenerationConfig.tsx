import { useState } from 'react';
import { X, Sparkles } from 'lucide-react';
import type { GenerationStrategy } from '../../api/types.ts';

interface GenerationConfigProps {
  entityId: string;
  entityName: string;
  open: boolean;
  onClose: () => void;
  onGenerate: (config: {
    strategy: GenerationStrategy;
    context_depth: number;
    model: string;
    instructions: string;
    include_documented: boolean;
  }) => void;
  generating: boolean;
  batchCount?: number;
}

const STRATEGIES: { value: GenerationStrategy; label: string; description: string }[] = [
  { value: 'graph_enriched', label: 'Graph Enriched', description: 'Full graph context (lineage, glossary, usage)' },
  { value: 'naive', label: 'Naive', description: 'Schema only (fast, less context)' },
  { value: 'incremental', label: 'Incremental', description: 'Documented columns first, then undocumented' },
];

const MODELS = [
  { value: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash (default)' },
  { value: 'gemini-2.5-pro', label: 'Gemini 2.5 Pro' },
  { value: 'gemini-2.0-flash', label: 'Gemini 2.0 Flash' },
];

export default function GenerationConfig({
  entityId,
  entityName,
  open,
  onClose,
  onGenerate,
  generating,
  batchCount,
}: GenerationConfigProps) {
  const isBatch = (batchCount ?? 0) > 0;
  const [strategy, setStrategy] = useState<GenerationStrategy>('graph_enriched');
  const [depth, setDepth] = useState(2);
  const [model, setModel] = useState('gemini-2.5-flash');
  const [instructions, setInstructions] = useState('');
  const [includeDocumented, setIncludeDocumented] = useState(false);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="w-full max-w-lg rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[var(--border)]">
          <div>
            <h3 className="text-lg font-semibold text-[var(--text-primary)]">
              {isBatch ? `Generate Descriptions for ${batchCount} Tables` : 'Generate Descriptions'}
            </h3>
            <p className="text-xs text-[var(--text-muted)] mt-0.5 truncate max-w-xs" title={entityId}>
              {isBatch ? entityId : entityName}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
          >
            <X size={18} />
          </button>
        </div>

        {/* Body */}
        <div className="px-6 py-4 space-y-4">
          {/* Strategy */}
          <div>
            <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">Strategy</label>
            <select
              value={strategy}
              onChange={e => setStrategy(e.target.value as GenerationStrategy)}
              className="w-full px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/50"
            >
              {STRATEGIES.map(s => (
                <option key={s.value} value={s.value}>{s.label}</option>
              ))}
            </select>
            <p className="text-xs text-[var(--text-muted)] mt-1">
              {STRATEGIES.find(s => s.value === strategy)?.description}
            </p>
          </div>

          {/* Depth */}
          <div>
            <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
              Context Depth: {depth}
            </label>
            <input
              type="range"
              min={1}
              max={3}
              value={depth}
              onChange={e => setDepth(Number(e.target.value))}
              className="w-full accent-blue-500"
            />
            <div className="flex justify-between text-xs text-[var(--text-muted)]">
              <span>1 (Direct)</span>
              <span>2 (Neighbors)</span>
              <span>3 (Deep)</span>
            </div>
          </div>

          {/* Model */}
          <div>
            <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">Model</label>
            <select
              value={model}
              onChange={e => setModel(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/50"
            >
              {MODELS.map(m => (
                <option key={m.value} value={m.value}>{m.label}</option>
              ))}
            </select>
          </div>

          {/* Instructions */}
          <div>
            <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
              Custom Instructions <span className="text-[var(--text-muted)] font-normal">(optional)</span>
            </label>
            <textarea
              value={instructions}
              onChange={e => setInstructions(e.target.value)}
              placeholder="e.g., Focus on business context, mention data freshness..."
              maxLength={2000}
              rows={3}
              className="w-full px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] text-sm resize-none focus:outline-none focus:ring-2 focus:ring-blue-500/50 placeholder:text-[var(--text-muted)]"
            />
          </div>

          {/* Include documented */}
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeDocumented}
              onChange={e => setIncludeDocumented(e.target.checked)}
              className="rounded border-[var(--border)] accent-blue-500"
            />
            <span className="text-sm text-[var(--text-secondary)]">
              Include already-documented entities
            </span>
          </label>
        </div>

        {/* Footer */}
        <div className="flex justify-end gap-2 px-6 py-4 border-t border-[var(--border)]">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={() => onGenerate({ strategy, context_depth: depth, model, instructions, include_documented: includeDocumented })}
            disabled={generating}
            className="flex items-center gap-2 px-4 py-2 text-sm rounded-lg bg-blue-600 text-white hover:bg-blue-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Sparkles size={16} />
            {generating
              ? 'Generating...'
              : isBatch
                ? `Generate ${batchCount} Descriptions`
                : 'Generate'}
          </button>
        </div>
      </div>
    </div>
  );
}
