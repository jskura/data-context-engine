import { useState } from 'react';
import type { ContextGenerationResponse } from '../../api/types.ts';

interface ContextOutputProps {
  result: ContextGenerationResponse;
}

export default function ContextOutput({ result }: ContextOutputProps) {
  const [showJson, setShowJson] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(JSON.stringify(result.context_package, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-4">
      {/* Stats bar */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <StatCard label="Token Estimate" value={result.token_estimate.toLocaleString()} />
        <StatCard label="Tables" value={result.tables_included.toString()} />
        <StatCard label="Columns" value={result.columns_included.toString()} />
        <StatCard label="Examples" value={result.examples_included.toString()} />
        <StatCard
          label="Semantic Matches"
          value={(result.context_package.metadata?.embedding_discovery?.raw_matches_count ?? 0).toString()}
          accent={result.context_package.metadata?.embedding_discovery ? 'purple' : undefined}
        />
      </div>

      <div className="flex items-center justify-between">
        <span className="text-xs text-[var(--text-muted)]">
          Processed in {result.took_ms}ms
        </span>
        <div className="flex gap-2">
          <button
            onClick={handleCopy}
            className="px-3 py-1 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors"
          >
            {copied ? 'Copied!' : 'Copy JSON'}
          </button>
          <button
            onClick={() => setShowJson(!showJson)}
            className="px-3 py-1 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors"
          >
            {showJson ? 'Hide JSON' : 'Show JSON'}
          </button>
        </div>
      </div>

      {/* Prompt context preview */}
      {result.context_package.prompt_context && (
        <div>
          <p className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-2">Prompt Context Preview</p>
          <pre className="text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-card)] border border-[var(--border)] rounded-xl p-4 max-h-64 overflow-auto whitespace-pre-wrap">
            {result.context_package.prompt_context.slice(0, 2000)}
            {result.context_package.prompt_context.length > 2000 && '\n\n... truncated ...'}
          </pre>
        </div>
      )}

      {/* Full JSON tree */}
      {showJson && (
        <div>
          <p className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-2">Full Response</p>
          <pre className="text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-card)] border border-[var(--border)] rounded-xl p-4 max-h-96 overflow-auto whitespace-pre-wrap">
            {JSON.stringify(result.context_package, null, 2)}
          </pre>
        </div>
      )}

      {/* Explanation */}
      {result.explanation && (
        <div>
          <p className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-2">Explanation</p>
          <pre className="text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-card)] border border-[var(--border)] rounded-xl p-4 max-h-48 overflow-auto whitespace-pre-wrap">
            {JSON.stringify(result.explanation, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}

function StatCard({ label, value, accent }: { label: string; value: string; accent?: string }) {
  const accentClass = accent === 'purple' ? 'text-purple-400' : 'text-[var(--text-primary)]';
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-center">
      <p className={`text-lg font-bold ${accentClass}`}>{value}</p>
      <p className="text-xs text-[var(--text-muted)]">{label}</p>
    </div>
  );
}
