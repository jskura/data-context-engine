import { useState, useCallback } from 'react';
import { useRole } from '../hooks/useRole.ts';
import StepPipeline from '../components/context/StepPipeline.tsx';
import ContextOutput from '../components/context/ContextOutput.tsx';
import PackageBuilder from '../components/context/PackageBuilder.tsx';
import RoleComparison from '../components/context/RoleComparison.tsx';
import { generateContext } from '../api/deep.ts';
import type { ContextGenerationResponse } from '../api/types.ts';

type Tab = 'pipeline' | 'builder' | 'output' | 'compare';

type EmbeddingStrategy = 'semantic' | 'structural' | 'hybrid';

export default function Context() {
  const { role } = useRole();
  const [question, setQuestion] = useState('');
  const [enableEmbeddings, setEnableEmbeddings] = useState(true);
  const [embeddingStrategy, setEmbeddingStrategy] = useState<EmbeddingStrategy>('semantic');
  const [result, setResult] = useState<ContextGenerationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>('pipeline');

  const handleGenerate = useCallback(async () => {
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await generateContext({
        question: question.trim(),
        user_role: role,
        include_examples: true,
        enable_embeddings: enableEmbeddings,
        embedding_mode: enableEmbeddings ? embeddingStrategy : undefined,
      });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate context');
    } finally {
      setLoading(false);
    }
  }, [question, role, enableEmbeddings, embeddingStrategy]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleGenerate();
    }
  };

  const tabs: { key: Tab; label: string }[] = [
    { key: 'pipeline', label: 'Pipeline' },
    { key: 'builder', label: 'Package Builder' },
    { key: 'output', label: 'Output' },
    { key: 'compare', label: 'Compare' },
  ];

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">Context Assembly</h1>

      {/* Question input */}
      <div className="flex gap-3">
        <input
          type="text"
          value={question}
          onChange={e => setQuestion(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask a question... e.g. What is our ARR by customer segment?"
          className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/40"
        />
        <button
          onClick={handleGenerate}
          disabled={!question.trim() || loading}
          className="px-5 py-2.5 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-2"
        >
          {loading ? (
            <>
              <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
              </svg>
              Generating...
            </>
          ) : (
            'Generate'
          )}
        </button>
      </div>

      {/* Embedding controls */}
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <label className="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={enableEmbeddings}
            onChange={e => setEnableEmbeddings(e.target.checked)}
            className="accent-blue-500"
          />
          <span className="text-[var(--text-secondary)]">Embedding Discovery</span>
        </label>
        {enableEmbeddings && (
          <div className="flex items-center gap-2">
            <span className="text-[var(--text-muted)]">Strategy:</span>
            {(['semantic', 'hybrid', 'structural'] as const).map(s => (
              <label key={s} className="flex items-center gap-1 cursor-pointer">
                <input
                  type="radio"
                  name="ctxEmbeddingStrategy"
                  checked={embeddingStrategy === s}
                  onChange={() => setEmbeddingStrategy(s)}
                  className="accent-purple-500"
                />
                <span className="text-[var(--text-secondary)] capitalize">{s}</span>
              </label>
            ))}
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{error}</div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 border-b border-[var(--border)]">
        {tabs.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t.key
                ? 'border-blue-500 text-blue-500'
                : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {!result && !loading && (
        <div className="text-center py-16 text-[var(--text-muted)]">
          <p className="text-lg mb-2">Enter a business question to visualize the context assembly pipeline</p>
          <p className="text-sm">The pipeline resolves ambiguous terms across Salesforce, Stripe, Segment, and Zendesk — try "What is our revenue?" and compare how Sales, Finance, and Executive roles get different context packages.</p>
        </div>
      )}

      {loading && (
        <div className="text-center py-16">
          <svg className="animate-spin h-8 w-8 mx-auto text-blue-500 mb-4" viewBox="0 0 24 24" fill="none">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
          </svg>
          <p className="text-[var(--text-muted)]">Generating context for your question...</p>
        </div>
      )}

      {result && tab === 'pipeline' && (
        <StepPipeline contextPackage={result.context_package} />
      )}

      {result && tab === 'builder' && (
        <div className="rounded-xl border border-[var(--border)] overflow-hidden" style={{ height: 'calc(100vh - 280px)', minHeight: '400px' }}>
          <PackageBuilder
            contextPackage={result.context_package}
            tokenEstimate={result.token_estimate}
          />
        </div>
      )}

      {result && tab === 'output' && (
        <ContextOutput result={result} />
      )}

      {tab === 'compare' && (
        <RoleComparison question={question} />
      )}
    </div>
  );
}
