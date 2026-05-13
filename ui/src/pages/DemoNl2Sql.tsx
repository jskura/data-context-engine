import { useState, useCallback, useRef } from 'react';
import { useRole } from '../hooks/useRole.ts';
import PipelineStepper from '../components/demos/nl2sql/PipelineStepper.tsx';
import type { PipelinePhase, PhaseStatus } from '../components/demos/nl2sql/PipelineStepper.tsx';
import ParseOutput from '../components/demos/nl2sql/ParseOutput.tsx';
import ContextSearchOutput from '../components/demos/nl2sql/ContextSearchOutput.tsx';
import GenerateOutput from '../components/demos/nl2sql/GenerateOutput.tsx';
import FeedbackBar from '../components/demos/shared/FeedbackBar.tsx';
import LlmTraceViewer from '../components/demos/shared/LlmTraceViewer.tsx';
import { createReasoningEvent, emitEvents } from '../components/demos/shared/ReasoningEmitter.ts';
import { parsQuestion, contextSearch, generateSql } from '../api/nl2sql.ts';
import type {
  ParseResponse,
  GenerateResponse,
  ContextSearchResultData,
  LlmTraceEntry,
} from '../api/types.ts';

type PipelineState = 'idle' | 'parsing' | 'searching' | 'generating' | 'complete' | 'error';

const EXAMPLE_QUESTIONS = [
  'What is our ARR by customer segment?',
  'Show me churn rate for enterprise customers this quarter',
  'Which features have the lowest adoption rate?',
  'Compare win rate by industry for deals over $50K',
  'What is the average resolution time for high-priority tickets?',
];

const PHASE_TO_STATE: Record<PipelinePhase, PipelineState> = {
  parse: 'parsing',
  context_search: 'searching',
  generate: 'generating',
};

export default function DemoNl2Sql() {
  const { role } = useRole();
  const sessionId = useRef(crypto.randomUUID());

  const [question, setQuestion] = useState('');
  const [pipelineState, setPipelineState] = useState<PipelineState>('idle');
  const [error, setError] = useState<string | null>(null);
  const [activePhaseView, setActivePhaseView] = useState<PipelinePhase>('parse');

  // Phase results
  const [parseResult, setParseResult] = useState<ParseResponse | null>(null);
  const [contextSearchResult, setContextSearchResult] = useState<ContextSearchResultData | null>(null);
  const [generateResult, setGenerateResult] = useState<GenerateResponse | null>(null);
  const [llmTraces, setLlmTraces] = useState<LlmTraceEntry[]>([]);

  const resetPipeline = () => {
    setPipelineState('idle');
    setError(null);
    setParseResult(null);
    setContextSearchResult(null);
    setGenerateResult(null);
    setLlmTraces([]);
  };

  const getPhaseStatus = (phase: PipelinePhase): PhaseStatus => {
    const stateIndex = ['parsing', 'searching', 'generating'].indexOf(
      PHASE_TO_STATE[phase],
    );
    const currentIndex = ['parsing', 'searching', 'generating'].indexOf(
      pipelineState,
    );

    if (pipelineState === 'error') {
      if (stateIndex < currentIndex) return 'complete';
      if (stateIndex === currentIndex) return 'error';
      return 'pending';
    }
    if (pipelineState === 'complete') return 'complete';
    if (stateIndex < currentIndex) return 'complete';
    if (stateIndex === currentIndex) return 'active';
    return 'pending';
  };

  const runAll = useCallback(async () => {
    const q = question.trim();
    if (!q) return;

    resetPipeline();
    sessionId.current = crypto.randomUUID();

    let pResult: ParseResponse | null = null;
    let csResult: ContextSearchResultData | null = null;
    let gResult: GenerateResponse | null = null;

    // Phase 1: Parse
    try {
      setPipelineState('parsing');
      setActivePhaseView('parse');

      pResult = await parsQuestion(q, role);
      setParseResult(pResult);

      emitEvents([
        createReasoningEvent({
          event_type: 'context_assembly',
          agent_id: 'demo_nl2sql_v1',
          session_id: sessionId.current,
          user_role: role,
          confidence: pResult.intent?.confidence ?? 0,
          context_snapshot: {
            question: q,
            concepts: pResult.concepts.map(c => c.text),
            intent: pResult.intent?.type,
          },
        }),
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Parse failed');
      setPipelineState('error');
      return;
    }

    // Phase 2: Context Search (Super Search agent)
    try {
      setPipelineState('searching');
      setActivePhaseView('context_search');

      csResult = await contextSearch(q, role);
      setContextSearchResult(csResult);

      emitEvents([
        createReasoningEvent({
          event_type: 'table_selection',
          agent_id: 'demo_nl2sql_v1',
          session_id: sessionId.current,
          user_role: role,
          chosen_entity_ids: csResult.tables.map(t => t.entity_id),
          confidence: csResult.confidence,
          context_snapshot: {
            tables_count: csResult.tables.length,
            joins_count: csResult.joins.length,
            tool_calls: csResult.tool_calls.length,
          },
        }),
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Context Search failed');
      setPipelineState('error');
      return;
    }

    // Phase 3: Generate SQL
    try {
      setPipelineState('generating');
      setActivePhaseView('generate');

      gResult = await generateSql(pResult.request_id, q, csResult);
      setGenerateResult(gResult);

      if (gResult.llm_trace) {
        setLlmTraces(prev => [
          ...prev,
          {
            phase: 'Generate',
            prompt: `Generate SQL for: ${q}`,
            response: gResult!.sql,
            model: gResult!.llm_trace?.model ?? 'unknown',
            tokens_prompt: gResult!.llm_trace?.input_tokens ?? 0,
            tokens_completion: gResult!.llm_trace?.output_tokens ?? 0,
            latency_ms: gResult!.llm_trace?.time_ms ?? 0,
          },
        ]);
      }

      emitEvents([
        createReasoningEvent({
          event_type: 'query_generation',
          agent_id: 'demo_nl2sql_v1',
          session_id: sessionId.current,
          user_role: role,
          confidence: gResult.confidence,
          context_snapshot: {
            sql: gResult.sql,
            explanation: gResult.explanation,
            llm_model: gResult.llm_trace?.model,
          },
        }),
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'SQL generation failed');
      setPipelineState('error');
      return;
    }

    setPipelineState('complete');
  }, [question, role]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      runAll();
    }
  };

  const phasesList: { key: PipelinePhase; label: string; status: PhaseStatus }[] = [
    { key: 'parse', label: 'Parse', status: getPhaseStatus('parse') },
    { key: 'context_search', label: 'Context Search', status: getPhaseStatus('context_search') },
    { key: 'generate', label: 'Generate', status: getPhaseStatus('generate') },
  ];

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">NL2SQL Pipeline</h1>

      {/* Question input */}
      <div className="space-y-3">
        <div className="flex gap-3">
          <input
            type="text"
            value={question}
            onChange={e => setQuestion(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Enter a business question..."
            className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/40"
          />
          <button
            onClick={runAll}
            disabled={!question.trim() || (pipelineState !== 'idle' && pipelineState !== 'complete' && pipelineState !== 'error')}
            className="px-5 py-2.5 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            Run
          </button>
        </div>

        {/* Example questions */}
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-[var(--text-muted)]">Examples:</span>
          {EXAMPLE_QUESTIONS.map(eq => (
            <button
              key={eq}
              onClick={() => setQuestion(eq)}
              className="px-2.5 py-1 rounded-full bg-[var(--bg-card)] border border-[var(--border)] text-xs text-[var(--text-secondary)] hover:border-blue-500/50 hover:text-blue-400 transition-colors"
            >
              {eq}
            </button>
          ))}
        </div>
      </div>

      {/* Pipeline stepper */}
      <PipelineStepper
        phases={phasesList}
        activePhase={activePhaseView}
        onPhaseClick={phase => setActivePhaseView(phase)}
      />

      {/* Error */}
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{error}</div>
      )}

      {/* Phase output panel */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-5 min-h-[200px]">
        {pipelineState === 'idle' && (
          <div className="text-center py-12 text-[var(--text-muted)]">
            <p className="text-lg mb-2">Enter a question to run the NL2SQL pipeline</p>
            <p className="text-sm">Parse → Context Search → Generate SQL</p>
          </div>
        )}

        {activePhaseView === 'parse' && parseResult && (
          <ParseOutput data={parseResult} />
        )}

        {activePhaseView === 'context_search' && contextSearchResult && (
          <ContextSearchOutput data={contextSearchResult} />
        )}

        {activePhaseView === 'generate' && generateResult && (
          <GenerateOutput data={generateResult} />
        )}

        {/* Loading indicator for active phase */}
        {pipelineState !== 'idle' && pipelineState !== 'complete' && pipelineState !== 'error' && (
          (() => {
            const phaseMap: Record<string, PipelinePhase> = {
              parsing: 'parse',
              searching: 'context_search',
              generating: 'generate',
            };
            const activePhase = phaseMap[pipelineState];
            const hasResult =
              (activePhase === 'parse' && parseResult) ||
              (activePhase === 'context_search' && contextSearchResult) ||
              (activePhase === 'generate' && generateResult);
            if (!hasResult && activePhaseView === activePhase) {
              return (
                <div className="text-center py-12">
                  <svg className="animate-spin h-8 w-8 mx-auto text-blue-500 mb-4" viewBox="0 0 24 24" fill="none">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                  </svg>
                  <p className="text-[var(--text-muted)] capitalize">
                    {pipelineState === 'searching' ? 'Searching context...' : `${pipelineState}...`}
                  </p>
                </div>
              );
            }
            return null;
          })()
        )}
      </div>

      {/* Feedback bar */}
      {pipelineState === 'complete' && generateResult && (
        <FeedbackBar
          agentId="demo_nl2sql_v1"
          sessionId={sessionId.current}
          role={role}
          entityIds={[]}
          originalSql={generateResult.sql}
          contextSnapshot={{
            question,
            sql: generateResult.sql,
            confidence: generateResult.confidence,
          }}
        />
      )}

      {/* LLM trace */}
      <LlmTraceViewer traces={llmTraces} />
    </div>
  );
}
