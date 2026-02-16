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
import { parsQuestion, submitClarification, traverseGraph, assembleContext, generateSql, validateSql } from '../api/nl2sql.ts';
import type {
  ParseResponse,
  TraverseResponse,
  NL2SQLContextResponse,
  GenerateResponse,
  ValidateResponse,
  ClarificationNeeded,
  LlmTraceEntry,
  AmbiguityOption,
  Clarification,
} from '../api/types.ts';

type PipelineState = 'idle' | 'parsing' | 'traversing' | 'assembling' | 'generating' | 'validating' | 'complete' | 'error';

const EXAMPLE_QUESTIONS = [
  'What is our ARR by customer segment?',
  'Show me churn rate for enterprise customers this quarter',
  'Which features have the lowest adoption rate?',
  'Compare win rate by industry for deals over $50K',
  'What is the average resolution time for high-priority tickets?',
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
  const [clarification, setClarification] = useState<ClarificationNeeded | null>(null);
  const [resolvedClarifications, setResolvedClarifications] = useState<Clarification[]>([]);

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
    setResolvedClarifications([]);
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
                confidence: result.intent?.confidence ?? 0,
                context_snapshot: {
                  question: q,
                  concepts: result.concepts.map(c => c.text),
                  intent: result.intent?.type,
                },
              }),
            ]);
            break;
          }
          case 'traverse': {
            if (!parseResult) return;
            const result = await traverseGraph(parseResult.request_id, q, parseResult.concepts, role, parseResult.confidence_scores);
            setTraverseResult(result);

            emitEvents([
              createReasoningEvent({
                event_type: 'table_selection',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                chosen_entity_ids: result.tables_found.map(t => t.id),
                confidence: result.tables_found.reduce((s, t) => s + t.relevance_score, 0) / (result.tables_found.length || 1),
                context_snapshot: {
                  algorithm: result.traversal_path.algorithm,
                  tables_count: result.tables_found.length,
                },
              }),
            ]);
            break;
          }
          case 'context': {
            if (!traverseResult) return;
            const result = await assembleContext(parseResult!.request_id, traverseResult, role);
            setContextResult(result);

            emitEvents([
              createReasoningEvent({
                event_type: 'context_assembly',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                confidence: 0.9,
                context_snapshot: {
                  schema_tables: result.context_package.schema.tables.length,
                  semantic_metrics: result.context_package.semantic.metrics.length,
                },
              }),
            ]);
            break;
          }
          case 'generate': {
            if (!contextResult) return;
            const result = await generateSql(parseResult!.request_id, q, contextResult, role);
            setGenerateResult(result);

            if (result.llm_trace) {
              setLlmTraces(prev => [
                ...prev,
                {
                  phase: 'Generate',
                  prompt: `Generate SQL for: ${q}`,
                  response: result.sql,
                  model: result.llm_trace?.model ?? 'unknown',
                  tokens_prompt: result.llm_trace?.input_tokens ?? 0,
                  tokens_completion: result.llm_trace?.output_tokens ?? 0,
                  latency_ms: result.llm_trace?.time_ms ?? 0,
                },
              ]);
            }

            emitEvents([
              createReasoningEvent({
                event_type: 'query_generation',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                confidence: result.confidence,
                context_snapshot: {
                  sql: result.sql,
                  explanation: result.explanation,
                  llm_model: result.llm_trace?.model,
                },
              }),
            ]);
            break;
          }
          case 'validate': {
            if (!generateResult || !generateResult.sql?.trim()) {
              setPipelineState('complete');
              return;
            }
            const result = await validateSql(parseResult!.request_id, generateResult.sql);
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

  const runAll = useCallback(async (questionOverride?: string, existingParseResult?: ParseResponse) => {
    const q = (questionOverride ?? question).trim();
    if (!q) return;

    if (!existingParseResult) {
      resetPipeline();
      sessionId.current = crypto.randomUUID();
    }

    const phases: PipelinePhase[] = existingParseResult
      ? ['traverse', 'context', 'generate', 'validate']
      : ['parse', 'traverse', 'context', 'generate', 'validate'];

    let pResult: ParseResponse | null = existingParseResult ?? null;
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
                confidence: pResult.intent?.confidence ?? 0,
                context_snapshot: { question: q, intent: pResult.intent?.type },
              }),
            ]);
            break;
          }
          case 'traverse': {
            if (!pResult) return;
            tResult = await traverseGraph(pResult.request_id, q, pResult.concepts, role, pResult.confidence_scores);
            setTraverseResult(tResult);
            emitEvents([
              createReasoningEvent({
                event_type: 'table_selection',
                agent_id: 'demo_nl2sql_v1',
                session_id: sessionId.current,
                user_role: role,
                chosen_entity_ids: tResult.tables_found.map(t => t.id),
                confidence: tResult.tables_found.reduce((s, t) => s + t.relevance_score, 0) / (tResult.tables_found.length || 1),
                context_snapshot: { algorithm: tResult.traversal_path.algorithm },
              }),
            ]);
            break;
          }
          case 'context': {
            if (!tResult) return;
            cResult = await assembleContext(pResult.request_id, tResult, role);
            setContextResult(cResult);
            break;
          }
          case 'generate': {
            if (!cResult) return;
            gResult = await generateSql(pResult.request_id, q, cResult, role);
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
                context_snapshot: { sql: gResult.sql, explanation: gResult.explanation },
              }),
            ]);
            break;
          }
          case 'validate': {
            if (!gResult || !gResult.sql?.trim()) {
              break;
            }
            const vResult = await validateSql(pResult.request_id, gResult.sql);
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

  const handleClarificationSelect = async (option: AmbiguityOption) => {
    setClarification(null);
    const concept = parseResult?.ambiguities?.[0]?.concept;
    if (!concept || !parseResult) return;

    const q = question.trim();
    setPipelineState('parsing');

    try {
      const newClarifications: Clarification[] = [
        ...resolvedClarifications,
        { concept, resolved_to: option.value },
      ];

      const result = await submitClarification(
        q, concept, option.value, role,
        sessionId.current, undefined,
        resolvedClarifications.length ? resolvedClarifications : undefined,
      );

      setParseResult(result);
      setResolvedClarifications(newClarifications);

      if (result.status === 'CLARIFICATION_NEEDED' && result.clarification) {
        setClarification(result.clarification);
        return;
      }

      // Parse resolved — continue pipeline in run mode
      if (mode === 'run') {
        await runAll(undefined, result);
      }
      // Step mode: user clicks Next to advance
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Clarification failed');
      setPipelineState('error');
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

      {/* Clarification dialog */}
      {clarification && (
        <ClarificationDialog
          question={clarification.question}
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
