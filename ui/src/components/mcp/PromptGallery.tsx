import { useState } from 'react';
import { MCP_PROMPTS } from '../../lib/mcp-catalog.ts';

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  return (
    <button
      onClick={handleCopy}
      className="text-[11px] px-2 py-1 rounded border border-[var(--border)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-card)] transition-colors"
    >
      {copied ? 'Copied!' : 'Copy'}
    </button>
  );
}

export default function PromptGallery() {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {MCP_PROMPTS.map(prompt => {
        const fullText = [
          prompt.name,
          '',
          prompt.description,
          '',
          'Parameters:',
          ...prompt.params.map(p => `  - ${p.name}: ${p.description}${p.default ? ` (default: ${p.default})` : ''}`),
          ...(prompt.params.length === 0 ? ['  (none)'] : []),
          '',
          'Steps:',
          ...prompt.steps.map((s, i) => `  ${i + 1}. ${s}`),
        ].join('\n');

        return (
          <div
            key={prompt.id}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 space-y-3"
          >
            {/* Header */}
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="font-semibold text-sm text-[var(--text-primary)]">{prompt.name}</h3>
                <p className="text-xs text-[var(--text-muted)] mt-0.5">{prompt.description}</p>
              </div>
              <CopyButton text={fullText} />
            </div>

            {/* Params */}
            {prompt.params.length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Parameters</div>
                <div className="flex flex-wrap gap-1.5">
                  {prompt.params.map(p => (
                    <span
                      key={p.name}
                      className="text-xs px-2 py-0.5 rounded-full bg-[var(--bg-card)] border border-[var(--border)] text-[var(--text-secondary)]"
                      title={p.description}
                    >
                      {p.name}
                      {p.default && <span className="text-[var(--text-muted)]">={p.default}</span>}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Steps */}
            <div className="space-y-1.5">
              <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">Steps</div>
              <ol className="space-y-1">
                {prompt.steps.map((step, i) => (
                  <li key={i} className="flex gap-2 text-xs">
                    <span className="flex-shrink-0 w-4 h-4 rounded-full bg-blue-500/10 text-blue-500 flex items-center justify-center text-[10px] font-bold mt-0.5">
                      {i + 1}
                    </span>
                    <span className="text-[var(--text-secondary)]">{step}</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        );
      })}
    </div>
  );
}
