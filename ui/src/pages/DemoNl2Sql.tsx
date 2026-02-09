import { useState, useCallback, useRef } from 'react';
import { useRole } from '../hooks/useRole.ts';
import PipelineStepper from '../components/demos/nl2sql/PipelineStepper.tsx';
import type { PipelinePhase, PhaseStatus } from '../components/demos/nl2sql/PipelineStepper.tsx';
import ParseOutput from '../components/demos/nl2sql/ParseOutput.tsx';
import TraverseOutput from '../components/demos/nl2sql/TraverseOutput.tsx';
import NL2SQLContextOutput from '../components/demos/nl2sql/ContextOutput.tsx';
import GenerateOutput from '../components/demos/nl2sql/GenerateOutput.tsx';
import ValidateOutput from '../components/demos/nl2sql/ValidateOutput.tsx';
import ClarificationDialog from '../components/demos/nl2sql/ClarificationDialog.tsx';
import FeedbackBar from '../components/demos/shared/FeedbackBar.tsx';
import LlmTraceViewer from '../components/demos/shared/LlmTraceViewer.tsx';
import { createReasoningEvent, emitEvents } from '../components/demos/shared/ReasoningEmitter.ts';
import { parsQuestion, traverseGraph, assembleContext, generateSql, validateSql } from '../api/nl2sql.ts';
import type {
  ParseResponse,
  TraverseResponse,
  NL2SQLContextResponse,
  GenerateResponse,
  ValidateResponse,
  LlmTraceEntry,
} from '../api/types.ts';

type PipelineState = 'idle' | 'parsing' | 'traversing' | 'assembling' | 'generating' | 'validating' | 'complete' | 'error';

const EXAMPLE_QUESTIONS = [
  'Top 10 customers by revenue this quarter',
  'Monthly churn rate by product category',
  'Average order value trend over last 12 months',
  'Revenue breakdown by region and sales channel',
  'Customer lifetime value by acquisition source',
];

const PHASE_TO_STATE: Record<PipelinePhase, PipelineState> = {
  parse: 'parsing',
  traverse: 'traversing',
  context: 'assembling',
  generate: 'generating',
  validate: 'validating',
};

export default function DemoNl2Sql() {
  const { role } = useRole();
  const sessionId = useRef(crypto.randomUUID());

  const [question, setQuestion] = useState('');
  const [pipelineState, setPipelineState] = useState<PipelineState>('idle');
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<'run' | 'step'>('run');
  const [activePhaseView, setActivePhaseView] = useState<PipelinePhase>('parse');

  // Phase results
  const [parseResult, setParseResult] = useState<ParseResponse | null>(null);
  const [traverseResult, setTraverseResult] = useState<TraverseResponse | null>(null);
  const [contextResult, setContextResult] = useState<NL2SQLContextResponse | null>(null);
  const [generateResult, setGenerateResult] = useState<GenerateResponse | null>(null);
  const [validateResult, setValidateResult] = useState<ValidateResponse | null>(null);
  const [llmTraces, setLlmTraces] = useState<LlmTraceEntry[]>([]);

  // Clarification
  const [clarification, setClarification] = useState<ParseResponse['clarification'] | null>(null);

  const resetPipeline = () => {
    setPipelineState('idle');
    setError(null);
    setParseResult(null);
    setTraverseResult(null);
    setContextResult(null);
    setGenerateResult(null);
    setValidateResult(null);
    setLlmTraces([]);
    setClarification(null);
  };

  const getPhaseStatus = (phase: PipelinePhase): PhaseStatus => {
    const stateIndex = ['parsing', 'traversing', 'assembling', 'generating', 'validating'].indexOf(
      PHASE_TO_STATE[phase],
    );
    const currentIndex = ['parsing', 'traversing', 'assembling', 'generating', 'validating'].indexOf(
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

  const runPhase = useCallback(
    async (phase: PipelinePhase) => {
      const q = question.trim();
      if (!q) return;

      setPipelineState(PHASE_TO_STATE[phase]);
      setError(null);

      try {
        switch (phase) {
          case 'parse': {
            const result = await parsQuestion(q, role);
            setParseResult(result);

            if (result.status === 'CLARIFICATION_NEEDED' && result.clarification) {
              setClarification(result.clarification);
              return;
            }

            emitEvents([
              createReasoningEvent({
                event_type: 'context_assembly',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                confidence: result.intent_confidence,
                context_snapshot: {
                  question: q,
                  concepts: result.concepts.map(c => c.text),
                  intent: result.intent,
                },
              }),
            ]);
            break;
          }
          case 'traverse': {
            if (!parseResult) return;
            const result = await traverseGraph(q, parseResult.concepts, role);
            setTraverseResult(result);

            emitEvents([
              createReasoningEvent({
                event_type: 'table_selection',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                chosen_entity_ids: result.tables_found.map(t => t.canonical_id),
                confidence: result.tables_found.reduce((s, t) => s + t.relevance, 0) / (result.tables_found.length || 1),
                context_snapshot: {
                  traversal_strategy: result.traversal_strategy,
                  layers_traversed: result.layers_traversed,
                  glossary_matches: result.glossary_matches.length,
                },
              }),
            ]);
            break;
          }
          case 'context': {
            if (!traverseResult) return;
            const result = await assembleContext(q, traverseResult, role);
            setContextResult(result);

            emitEvents([
              createReasoningEvent({
                event_type: 'context_assembly',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                confidence: 0.9,
                context_snapshot: {
                  schema_tables: result.schema_tables,
                  semantic_metrics: result.semantic_metrics,
                  temporal_resolution: result.temporal_resolution,
                },
              }),
            ]);
            break;
          }
          case 'generate': {
            if (!contextResult) return;
            const result = await generateSql(q, contextResult, role);
            setGenerateResult(result);

            if (result.llm_model) {
              setLlmTraces(prev => [
                ...prev,
                {
                  phase: 'Generate',
                  prompt: `Generate SQL for: ${q}`,
                  response: result.sql,
                  model: result.llm_model ?? 'unknown',
                  tokens_prompt: result.tokens_used ? Math.floor(result.tokens_used * 0.6) : 0,
                  tokens_completion: result.tokens_used ? Math.floor(result.tokens_used * 0.4) : 0,
                  latency_ms: result.latency_ms ?? 0,
                },
              ]);
            }

            emitEvents([
              createReasoningEvent({
                event_type: 'query_generation',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                chosen_entity_ids: result.tables_used,
                confidence: result.confidence,
                context_snapshot: {
                  sql: result.sql,
                  explanation: result.explanation,
                  llm_model: result.llm_model,
                  tokens_used: result.tokens_used,
                },
              }),
            ]);
            break;
          }
          case 'validate': {
            if (!generateResult) return;
            const result = await validateSql(generateResult.sql, generateResult.tables_used);
            setValidateResult(result);
            setPipelineState('complete');
            return;
          }
        }

        // In step mode, stop here; in run mode, continue to next phase
        if (mode === 'step') {
          // Stay in current phase state but don't advance
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : `${phase} phase failed`);
        setPipelineState('error');
      }
    },
    [question, role, parseResult, traverseResult, contextResult, generateResult, mode],
  );

  const runAll = useCallback(async () => {
    const q = question.trim();
    if (!q) return;

    resetPipeline();
    sessionId.current = crypto.randomUUID();

    const phases: PipelinePhase[] = ['parse', 'traverse', 'context', 'generate', 'validate'];

    let pResult: ParseResponse | null = null;
    let tResult: TraverseResponse | null = null;
    let cResult: NL2SQLContextResponse | null = null;
    let gResult: GenerateResponse | null = null;

    for (const phase of phases) {
      setPipelineState(PHASE_TO_STATE[phase]);
      setActivePhaseView(phase);

      try {
        switch (phase) {
          case 'parse': {
            pResult = await parsQuestion(q, role);
            setParseResult(pResult);
            if (pResult.status === 'CLARIFICATION_NEEDED' && pResult.clarification) {
              setClarification(pResult.clarification);
              return;
            }
            emitEvents([
              createReasoningEvent({
                event_type: 'context_assembly',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                confidence: pResult.intent_confidence,
                context_snapshot: { question: q, intent: pResult.intent },
              }),
            ]);
            break;
          }
          case 'traverse': {
            if (!pResult) return;
            tResult = await traverseGraph(q, pResult.concepts, role);
            setTraverseResult(tResult);
            emitEvents([
              createReasoningEvent({
                event_type: 'table_selection',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                chosen_entity_ids: tResult.tables_found.map(t => t.canonical_id),
                confidence: tResult.tables_found.reduce((s, t) => s + t.relevance, 0) / (tResult.tables_found.length || 1),
                context_snapshot: { traversal_strategy: tResult.traversal_strategy, layers_traversed: tResult.layers_traversed },
              }),
            ]);
            break;
          }
          case 'context': {
            if (!tResult) return;
            cResult = await assembleContext(q, tResult, role);
            setContextResult(cResult);
            break;
          }
          case 'generate': {
            if (!cResult) return;
            gResult = await generateSql(q, cResult, role);
            setGenerateResult(gResult);
            if (gResult.llm_model) {
              setLlmTraces(prev => [
                ...prev,
                {
                  phase: 'Generate',
                  prompt: `Generate SQL for: ${q}`,
                  response: gResult!.sql,
                  model: gResult!.llm_model ?? 'unknown',
                  tokens_prompt: gResult!.tokens_used ? Math.floor(gResult!.tokens_used * 0.6) : 0,
                  tokens_completion: gResult!.tokens_used ? Math.floor(gResult!.tokens_used * 0.4) : 0,
                  latency_ms: gResult!.latency_ms ?? 0,
                },
              ]);
            }
            emitEvents([
              createReasoningEvent({
                event_type: 'query_generation',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                chosen_entity_ids: gResult.tables_used,
                confidence: gResult.confidence,
                context_snapshot: { sql: gResult.sql, explanation: gResult.explanation },
              }),
            ]);
            break;
          }
          case 'validate': {
            if (!gResult) return;
            const vResult = await validateSql(gResult.sql, gResult.tables_used);
            setValidateResult(vResult);
            break;
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : `${phase} phase failed`);
        setPipelineState('error');
        return;
      }
    }

    setPipelineState('complete');
  }, [question, role]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (mode === 'run') {
        runAll();
      } else {
        runPhase('parse');
      }
    }
  };

  const handleClarificationSelect = (option: { label: string }) => {
    setClarification(null);
    setQuestion(prev => `${prev} (${option.label})`);
    // Re-run parse with disambiguated question
    if (mode === 'run') {
      runAll();
    }
  };

  const handleStepNext = () => {
    const phases: PipelinePhase[] = ['parse', 'traverse', 'context', 'generate', 'validate'];
    const currentIdx = phases.indexOf(activePhaseView);
    if (currentIdx < phases.length - 1) {
      const nextPhase = phases[currentIdx + 1];
      setActivePhaseView(nextPhase);
      runPhase(nextPhase);
    }
  };

  const phasesList: { key: PipelinePhase; label: string; status: PhaseStatus }[] = [
    { key: 'parse', label: 'Parse', status: getPhaseStatus('parse') },
    { key: 'traverse', label: 'Traverse', status: getPhaseStatus('traverse') },
    { key: 'context', label: 'Context', status: getPhaseStatus('context') },
    { key: 'generate', label: 'Generate', status: getPhaseStatus('generate') },
    { key: 'validate', label: 'Validate', status: getPhaseStatus('validate') },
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
          <div className="flex gap-1">
            <button
              onClick={() => { setMode('step'); runPhase('parse'); }}
              disabled={!question.trim() || (pipelineState !== 'idle' && pipelineState !== 'complete' && pipelineState !== 'error')}
              className="px-4 py-2.5 rounded-lg border border-[var(--border)] text-sm font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-card)] disabled:opacity-40 disabled:cursor-not-allowed"
            >
              Step
            </button>
            <button
              onClick={() => { setMode('run'); runAll(); }}
              disabled={!question.trim() || (pipelineState !== 'idle' && pipelineState !== 'complete' && pipelineState !== 'error')}
              className="px-5 py-2.5 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              Run All
            </button>
          </div>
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

      {/* Step mode next button */}
      {mode === 'step' && pipelineState !== 'idle' && pipelineState !== 'complete' && pipelineState !== 'error' && (
        <div className="flex justify-end">
          <button
            onClick={handleStepNext}
            className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600"
          >
            Next Step
          </button>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{error}</div>
      )}

      {/* Phase output panel */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-5 min-h-[200px]">
        {pipelineState === 'idle' && (
          <div className="text-center py-12 text-[var(--text-muted)]">
            <p className="text-lg mb-2">Enter a question to run the NL2SQL pipeline</p>
            <p className="text-sm">The 5-phase pipeline: Parse → Traverse → Context → Generate → Validate</p>
          </div>
        )}

        {activePhaseView === 'parse' && parseResult && (
          <ParseOutput data={parseResult} />
        )}

        {activePhaseView === 'traverse' && traverseResult && (
          <TraverseOutput data={traverseResult} />
        )}

        {activePhaseView === 'context' && contextResult && (
          <NL2SQLContextOutput data={contextResult} />
        )}

        {activePhaseView === 'generate' && generateResult && (
          <GenerateOutput data={generateResult} />
        )}

        {activePhaseView === 'validate' && validateResult && (
          <ValidateOutput data={validateResult} />
        )}

        {/* Loading indicator for active phase */}
        {['parsing', 'traversing', 'assembling', 'generating', 'validating'].includes(pipelineState) &&
          !parseResult && activePhaseView === 'parse' && (
            <div className="text-center py-12">
              <svg className="animate-spin h-8 w-8 mx-auto text-blue-500 mb-4" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
              </svg>
              <p className="text-[var(--text-muted)] capitalize">{pipelineState}...</p>
            </div>
          )}
      </div>

      {/* Feedback bar */}
      {pipelineState === 'complete' && generateResult && (
        <FeedbackBar
          agentId="demo_nl2sql_v1"
          sessionId={sessionId.current}
          role={role}
          entityIds={generateResult.tables_used}
          originalSql={generateResult.sql}
          contextSnapshot={{
            question,
            sql: generateResult.sql,
            confidence: generateResult.confidence,
            valid: validateResult?.valid,
          }}
        />
      )}

      {/* LLM trace */}
      <LlmTraceViewer traces={llmTraces} />

      {/* Clarification dialog */}
      {clarification && (
        <ClarificationDialog
          term={clarification.term}
          options={clarification.options}
          sessionId={sessionId.current}
          role={role}
          onSelect={handleClarificationSelect}
          onClose={() => setClarification(null)}
        />
      )}
    </div>
  );
}
