import { useState, useEffect } from 'react';
import { ConceptsDetail, MappingsDetail, SemanticDiscoveryDetail, TablesDetail, JoinPathsDetail, ExamplesDetail, MetricsDetail } from './StepDetail.tsx';
import type { ContextPackage } from '../../api/types.ts';

interface Step {
  label: string;
  count: number;
  detail: React.ReactNode;
}

function buildSteps(pkg: ContextPackage): Step[] {
  return [
    {
      label: 'Concept Extraction',
      count: pkg.business_concepts?.length ?? 0,
      detail: <ConceptsDetail concepts={pkg.business_concepts ?? []} />,
    },
    {
      label: 'Term Resolution',
      count: (pkg.semantic_mappings ?? []).filter(m => m.glossary_term).length,
      detail: <MappingsDetail mappings={pkg.semantic_mappings ?? []} />,
    },
    {
      label: 'Semantic Discovery',
      count: (pkg.metadata?.embedding_discovery?.table_matches_count ?? 0) + (pkg.metadata?.embedding_discovery?.glossary_matches_count ?? 0),
      detail: <SemanticDiscoveryDetail stats={pkg.metadata?.embedding_discovery} />,
    },
    {
      label: 'Metric Resolution',
      count: pkg.metric_definitions?.length ?? 0,
      detail: <MetricsDetail metrics={pkg.metric_definitions ?? []} />,
    },
    {
      label: 'Entity Discovery',
      count: (pkg.semantic_mappings ?? []).reduce((acc, m) => acc + (m.model_references?.length ?? 0) + (m.column_references?.length ?? 0), 0),
      detail: (
        <div className="text-sm text-[var(--text-muted)] space-y-1">
          {(pkg.semantic_mappings ?? []).filter(m => (m.model_references?.length ?? 0) + (m.column_references?.length ?? 0) > 0).map((m, i) => (
            <div key={i}>
              <span className="text-[var(--text-primary)]">{m.concept.concept}</span>
              {m.model_references?.length > 0 && <span className="ml-2">models: <span className="font-mono">{m.model_references.join(', ')}</span></span>}
              {m.column_references?.length > 0 && <span className="ml-2">columns: <span className="font-mono">{m.column_references.join(', ')}</span></span>}
            </div>
          ))}
          {(pkg.semantic_mappings ?? []).every(m => !(m.model_references?.length) && !(m.column_references?.length)) && (
            <p>No entity references discovered</p>
          )}
        </div>
      ),
    },
    {
      label: 'Table Selection',
      count: pkg.recommended_tables?.length ?? 0,
      detail: <TablesDetail tables={pkg.recommended_tables ?? []} />,
    },
    {
      label: 'Join Path Discovery',
      count: pkg.join_paths?.length ?? 0,
      detail: <JoinPathsDetail paths={pkg.join_paths ?? []} />,
    },
    {
      label: 'Example Matching',
      count: pkg.example_queries?.length ?? 0,
      detail: <ExamplesDetail examples={pkg.example_queries ?? []} />,
    },
    {
      label: 'Package Assembly',
      count: pkg.prompt_context ? Math.round(pkg.prompt_context.length / 4) : 0,
      detail: (
        <div className="text-sm text-[var(--text-muted)] space-y-1">
          <p>Token estimate: <span className="font-mono text-[var(--text-primary)]">{pkg.prompt_context ? Math.round(pkg.prompt_context.length / 4).toLocaleString() : 0}</span></p>
          <p>Intents: {(pkg.intents ?? []).length > 0 ? pkg.intents.join(', ') : 'none detected'}</p>
          {(pkg.warnings ?? []).length > 0 && (
            <p className="text-amber-400">Warnings: {pkg.warnings.join('; ')}</p>
          )}
        </div>
      ),
    },
  ];
}

interface StepPipelineProps {
  contextPackage: ContextPackage;
  animate?: boolean;
}

export default function StepPipeline({ contextPackage, animate = true }: StepPipelineProps) {
  const steps = buildSteps(contextPackage);
  const [visibleCount, setVisibleCount] = useState(animate ? 0 : steps.length);
  const [expanded, setExpanded] = useState<Set<number>>(new Set());

  useEffect(() => {
    if (!animate) {
      setVisibleCount(steps.length);
      return;
    }
    setVisibleCount(0);
    let i = 0;
    const interval = setInterval(() => {
      i++;
      setVisibleCount(i);
      if (i >= steps.length) clearInterval(interval);
    }, 300);
    return () => clearInterval(interval);
  }, [contextPackage, animate, steps.length]);

  const toggle = (idx: number) => {
    setExpanded(prev => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  return (
    <div className="space-y-1">
      {steps.map((step, idx) => {
        const visible = idx < visibleCount;
        const isExpanded = expanded.has(idx);
        return (
          <div
            key={idx}
            className={`transition-all duration-300 ${visible ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-2'}`}
          >
            <button
              onClick={() => toggle(idx)}
              className="w-full flex items-center gap-3 px-3 py-2 rounded-lg hover:bg-[var(--bg-card)] transition-colors text-left"
            >
              {/* Step number */}
              <div className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0 transition-colors duration-300 ${
                visible ? 'bg-blue-500/20 text-blue-400' : 'bg-[var(--bg-card)] text-[var(--text-muted)]'
              }`}>
                {idx + 1}
              </div>
              {/* Connector line */}
              {idx < steps.length - 1 && (
                <div className="absolute ml-[13px] mt-9 w-px h-4 bg-[var(--border)]" />
              )}
              {/* Label */}
              <span className="text-sm font-medium text-[var(--text-primary)] flex-1">{step.label}</span>
              {/* Count badge */}
              <span className="text-xs font-mono px-2 py-0.5 rounded-full bg-[var(--bg-card)] text-[var(--text-muted)]">
                {idx === steps.length - 1 ? `~${step.count.toLocaleString()} tokens` : step.count}
              </span>
              {/* Expand icon */}
              <svg className={`w-4 h-4 text-[var(--text-muted)] transition-transform ${isExpanded ? 'rotate-180' : ''}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
              </svg>
            </button>
            {isExpanded && (
              <div className="ml-10 mr-3 mb-2 mt-1">
                {step.detail}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
