import { X } from 'lucide-react';
import ConfidenceIndicator from '../shared/ConfidenceIndicator.tsx';

interface EdgeDetailProps {
  data: Record<string, unknown>;
  position: { x: number; y: number };
  onClose: () => void;
}

export default function EdgeDetail({ data, position, onClose }: EdgeDetailProps) {
  return (
    <div
      className="absolute z-20 w-64 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-lg p-3"
      style={{ left: position.x, top: position.y }}
    >
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs font-medium text-[var(--text-muted)] uppercase">Relationship</span>
        <button onClick={onClose} className="text-[var(--text-muted)] hover:text-[var(--text-primary)]">
          <X size={12} />
        </button>
      </div>
      <div className="space-y-1.5 text-sm">
        <div>
          <span className="text-[var(--text-muted)]">Type: </span>
          <span className="text-[var(--text-primary)] font-mono text-xs">{String(data.relationship_type ?? '')}</span>
        </div>
        <div>
          <span className="text-[var(--text-muted)]">From: </span>
          <span className="text-[var(--text-primary)] font-mono text-xs">{String(data.source ?? '')}</span>
        </div>
        <div>
          <span className="text-[var(--text-muted)]">To: </span>
          <span className="text-[var(--text-primary)] font-mono text-xs">{String(data.target ?? '')}</span>
        </div>
        {data.confidence != null && (
          <div className="flex items-center gap-2">
            <span className="text-[var(--text-muted)]">Confidence: </span>
            <ConfidenceIndicator value={data.confidence as number} size="sm" />
          </div>
        )}
      </div>
    </div>
  );
}
