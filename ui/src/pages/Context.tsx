import { useState, useCallback, useEffect, useRef } from 'react';
import { useRole } from '../hooks/useRole.ts';
import StepPipeline from '../components/context/StepPipeline.tsx';
import ContextOutput from '../components/context/ContextOutput.tsx';
import PackageBuilder from '../components/context/PackageBuilder.tsx';
import RoleComparison from '../components/context/RoleComparison.tsx';
import AgentTrace from '../components/context/AgentTrace.tsx';
import ErrorBoundary from '../components/context/ErrorBoundary.tsx';
import { generateContext, contextSearchStream } from '../api/deep.ts';
import type { ContextGenerationResponse, ContextSearchResultData } from '../api/types.ts';
import type { TraceEvent } from '../components/context/AgentTrace.tsx';

type Tab = 'agent' | 'pipeline' | 'builder' | 'output' | 'compare';
type Engine = 'super_search' | 'legacy';

export default function Context() {
  const { role } = useRole();
  const [question, setQuestion] = useState('');
  const [engine, setEngine] = useState<Engine>('super_search');
  const [legacyResult, setLegacyResult] = useState<ContextGenerationResponse | null>(null);
  const [agentResult, setAgentResult] = useState<ContextSearchResultData | null>(null);
  const [agentEvents, setAgentEvents] = useState<TraceEvent[]>([]);
  const [agentProcessingMs, setAgentProcessingMs] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>('agent');
  const [elapsedMs, setElapsedMs] = useState(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startTimeRef = useRef<number>(0);

  // Live timer: ticks every 100ms while loading
  useEffect(() => {
    if (loading) {
      startTimeRef.current = Date.now();
      setElapsedMs(0);
      timerRef.current = setInterval(() => {
        setElapsedMs(Date.now() - startTimeRef.current);
      }, 100);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    return () => { if (timerRef.current) clearInterval(timerRef.current); };
  }, [loading]);

  const handleGenerate = useCallback(async () => {
    if (!question.trim()) return;
    setLoading(true);
    setError(null);

    if (engine === 'super_search') {
      setAgentResult(null);
      setAgentEvents([]);
      setAgentProcessingMs(0);
      setTab('agent');
      try {
        for await (const event of contextSearchStream({
          question: question.trim(),
          user_role: role,
        })) {
          const traceEvent: TraceEvent = {
            type: event.event_type,
            data: event.data,
            timestamp: event.timestamp,
          };
          setAgentEvents(prev => [...prev, traceEvent]);

          if (event.event_type === 'result' && event.data.result) {
            const r = event.data.result as ContextSearchResultData;
            setAgentResult(r);
            setAgentProcessingMs(r.processing_time_ms);
          }
          if (event.event_type === 'error') {
            setError((event.data.error as string) || 'Agent error');
            setAgentProcessingMs((event.data.elapsed_ms as number) || 0);
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Context search failed');
      }
    } else {
      setLegacyResult(null);
      setTab('pipeline');
      try {
        const data = await generateContext({
          question: question.trim(),
          user_role: role,
          include_examples: true,
          enable_embeddings: true,
        });
        setLegacyResult(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to generate context');
      }
    }

    setLoading(false);
  }, [question, role, engine]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleGenerate();
    }
  };

  const tabs: { key: Tab; label: string; requiresLegacy?: boolean; requiresAgent?: boolean }[] = [
    { key: 'agent', label: 'Super Search', requiresAgent: true },
    { key: 'pipeline', label: 'Pipeline', requiresLegacy: true },
    { key: 'builder', label: 'Package Builder', requiresLegacy: true },
    { key: 'output', label: 'Output', requiresLegacy: true },
    { key: 'compare', label: 'Compare' },
  ];

  const visibleTabs = tabs.filter(t => {
    if (t.requiresAgent && engine !== 'super_search') return false;
    if (t.requiresLegacy && engine !== 'legacy') return false;
    return true;
  });

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">
          {engine === 'super_search' ? 'Super Search' : 'Context Assembly'}
        </h1>
        {/* Engine toggle */}
        <div className="flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-0.5">
          <button
            onClick={() => { setEngine('super_search'); setTab('agent'); }}
            className={`px-3 py-1 text-xs rounded-md transition-colors ${
              engine === 'super_search'
                ? 'bg-blue-500 text-white'
                : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            Super Search
          </button>
          <button
            onClick={() => { setEngine('legacy'); setTab('pipeline'); }}
            className={`px-3 py-1 text-xs rounded-md transition-colors ${
              engine === 'legacy'
                ? 'bg-blue-500 text-white'
                : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            Legacy Pipeline
          </button>
        </div>
      </div>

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
              Searching...
            </>
          ) : (
            'Generate'
          )}
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{error}</div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 border-b border-[var(--border)]">
        {visibleTabs.map(t => (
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
      <ErrorBoundary>
        {/* Super Search agent tab */}
        {tab === 'agent' && (
          <AgentTrace
            events={agentEvents}
            result={agentResult}
            loading={loading}
            processingTimeMs={agentProcessingMs}
            elapsedMs={elapsedMs}
          />
        )}

        {/* Legacy pipeline tab */}
        {tab === 'pipeline' && (
          legacyResult ? (
            <StepPipeline contextPackage={legacyResult.context_package} />
          ) : !loading ? (
            <EmptyState message="Run the legacy pipeline to see the 9-step context assembly process." />
          ) : null
        )}

        {/* Package builder tab */}
        {tab === 'builder' && (
          legacyResult ? (
            <div className="rounded-xl border border-[var(--border)] overflow-hidden" style={{ height: 'calc(100vh - 280px)', minHeight: '400px' }}>
              <PackageBuilder
                contextPackage={legacyResult.context_package}
                tokenEstimate={legacyResult.token_estimate}
              />
            </div>
          ) : !loading ? (
            <EmptyState message="Run the legacy pipeline to see the package builder visualization." />
          ) : null
        )}

        {/* Output tab */}
        {tab === 'output' && (
          legacyResult ? (
            <ContextOutput result={legacyResult} />
          ) : !loading ? (
            <EmptyState message="Run the legacy pipeline to see the output details." />
          ) : null
        )}

        {/* Compare tab */}
        {tab === 'compare' && (
          <RoleComparison question={question} />
        )}
      </ErrorBoundary>

      {/* Loading state */}
      {loading && tab !== 'agent' && (
        <div className="text-center py-16">
          <svg className="animate-spin h-8 w-8 mx-auto text-blue-500 mb-4" viewBox="0 0 24 24" fill="none">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
          </svg>
          <p className="text-[var(--text-muted)]">Generating context for your question...</p>
        </div>
      )}
    </div>
  );
}

function EmptyState({ message }: { message: string }) {
  return (
    <div className="text-center py-16 text-[var(--text-muted)]">
      <p className="text-sm">{message}</p>
    </div>
  );
}
