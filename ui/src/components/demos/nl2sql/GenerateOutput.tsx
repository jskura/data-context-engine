import { useState } from 'react';
import { Copy, Check } from 'lucide-react';
import type { GenerateResponse } from '../../../api/types.ts';

interface GenerateOutputProps {
  data: GenerateResponse;
}

export default function GenerateOutput({ data }: GenerateOutputProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(data.sql).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  const confidenceColor = data.confidence >= 0.8
    ? 'text-green-400'
    : data.confidence >= 0.5
      ? 'text-amber-400'
      : 'text-red-400';

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">Generated SQL</h3>
        <div className="flex items-center gap-3">
          <span className={`text-sm font-mono font-medium ${confidenceColor}`}>
            {(data.confidence * 100).toFixed(0)}% confidence
          </span>
          <button
            onClick={handleCopy}
            className="flex items-center gap-1 px-2 py-1 rounded text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-card)] transition-colors"
          >
            {copied ? <Check size={12} /> : <Copy size={12} />}
            {copied ? 'Copied' : 'Copy'}
          </button>
        </div>
      </div>

      {/* SQL block */}
      <div className="rounded-lg bg-[var(--bg-surface)] border border-[var(--border)] overflow-hidden">
        <div className="flex items-center justify-between px-4 py-2 border-b border-[var(--border)] bg-[var(--bg-card)]">
          <span className="text-xs text-[var(--text-muted)]">{data.dialect}</span>
          <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
            {data.llm_model && <span>{data.llm_model}</span>}
            {data.tokens_used != null && <span>{data.tokens_used} tokens</span>}
            {data.latency_ms != null && <span>{data.latency_ms}ms</span>}
          </div>
        </div>
        <pre className="p-4 text-sm font-mono text-[var(--text-primary)] overflow-auto whitespace-pre-wrap">
          {data.sql}
        </pre>
      </div>

      {/* Explanation */}
      {data.explanation && (
        <div className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-4">
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Explanation</h4>
          <p className="text-sm text-[var(--text-secondary)]">{data.explanation}</p>
        </div>
      )}

      {/* Tables used */}
      {data.tables_used.length > 0 && (
        <div className="flex items-center gap-2">
          <span className="text-xs text-[var(--text-muted)]">Tables:</span>
          <div className="flex flex-wrap gap-1.5">
            {data.tables_used.map(t => (
              <span key={t} className="px-2 py-0.5 rounded bg-blue-500/10 text-blue-400 text-xs font-mono">
                {t}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
