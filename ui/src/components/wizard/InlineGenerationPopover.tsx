import { useState } from 'react';
import { Sparkles, X } from 'lucide-react';
import { startGeneration } from '../../api/wizard.ts';
import type { GenerationStrategy } from '../../api/types.ts';

interface InlineGenerationPopoverProps {
  entityId: string;
  entityName: string;
  position: { x: number; y: number };
  onClose: () => void;
  onJobStarted?: (jobId: string) => void;
}

export default function InlineGenerationPopover({
  entityId,
  entityName,
  position,
  onClose,
  onJobStarted,
}: InlineGenerationPopoverProps) {
  const [strategy, setStrategy] = useState<GenerationStrategy>('graph_enriched');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleGenerate = async () => {
    setLoading(true);
    setError(null);
    try {
      const job = await startGeneration({
        entity_id: entityId,
        strategy,
        include_columns: true,
      });
      onJobStarted?.(job.job_id);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Generation failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="absolute z-30 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-xl p-3 w-[260px]"
      style={{ left: position.x, top: position.y }}
    >
      <div className="flex items-center justify-between mb-2">
        <h4 className="text-sm font-medium text-[var(--text-primary)] truncate">{entityName}</h4>
        <button onClick={onClose} className="p-0.5 hover:bg-[var(--bg-card)] rounded text-[var(--text-muted)]">
          <X size={14} />
        </button>
      </div>

      <label className="block text-xs text-[var(--text-muted)] mb-1">Strategy</label>
      <select
        value={strategy}
        onChange={(e) => setStrategy(e.target.value as GenerationStrategy)}
        className="w-full px-2 py-1 text-sm rounded border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] mb-3"
      >
        <option value="graph_enriched">Graph Enriched</option>
        <option value="naive">Naive (Schema Only)</option>
        <option value="incremental">Incremental</option>
      </select>

      {error && (
        <p className="text-xs text-red-400 mb-2">{error}</p>
      )}

      <button
        onClick={handleGenerate}
        disabled={loading}
        className="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 text-sm rounded-lg bg-teal-600 text-white hover:bg-teal-700 transition-colors disabled:opacity-50"
      >
        <Sparkles size={14} />
        {loading ? 'Starting...' : 'Generate'}
      </button>
    </div>
  );
}
