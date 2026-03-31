import { useState, useMemo, useCallback, useRef, useEffect } from 'react';
import type cytoscape from 'cytoscape';
import { ChevronLeft, ChevronRight, ChevronDown, ChevronUp, CircleDot, Circle } from 'lucide-react';
import GraphCanvas from '../graph/GraphCanvas.tsx';
import type { ContextPackage } from '../../api/types.ts';
import { getCytoscapeExport } from '../../api/export.ts';
import { extractStages, getCumulativeState } from '../../lib/contextStages.ts';
import type { StageDetail } from '../../lib/contextStages.ts';
import StageTimeline from './StageTimeline.tsx';
import TokenBudgetBar from './TokenBudgetBar.tsx';

interface PackageBuilderProps {
  contextPackage: ContextPackage;
  tokenEstimate: number;
}

export default function PackageBuilder({ contextPackage, tokenEstimate }: PackageBuilderProps) {
  const [currentStep, setCurrentStep] = useState(0);
  const [graphElements, setGraphElements] = useState<cytoscape.ElementDefinition[]>([]);
  const [graphLoading, setGraphLoading] = useState(true);
  const [graphNodeIds, setGraphNodeIds] = useState<Set<string>>(new Set());
  const [expandedSections, setExpandedSections] = useState<Set<string>>(new Set());
  const [selectedDetail, setSelectedDetail] = useState<StageDetail | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);

  const stages = useMemo(() => extractStages(contextPackage), [contextPackage]);
  const cumulative = useMemo(() => getCumulativeState(stages, currentStep), [stages, currentStep]);
  const currentStage = stages[currentStep];

  // Track active stage ID via ref for use in onInit callback
  const activeStageRef = useRef(currentStage?.id);
  activeStageRef.current = currentStage?.id;

  // Collect real graph IDs that are highlighted up to current step
  const highlightedIds = useMemo(() => cumulative.allGraphMatchIds, [cumulative]);

  // Collect real graph IDs for current stage only (for active glow)
  const activeIds = useMemo(() => {
    const stage = stages[currentStep];
    if (!stage) return new Set<string>();
    return new Set(stage.graphMatchIds);
  }, [stages, currentStep]);

  // Load full graph once
  useEffect(() => {
    getCytoscapeExport({ max_nodes: 200 })
      .then(exp => {
        const nodes = exp.elements.nodes.map(n => ({
          group: 'nodes' as const,
          data: {
            ...n.data,
            label: n.data.label.length > 20 ? n.data.label.slice(0, 20) + '...' : n.data.label,
          },
        }));
        const edges = exp.elements.edges.map(e => ({
          group: 'edges' as const,
          data: {
            ...e.data,
            id: `${e.data.source}-${e.data.target}-${e.data.relationship_type}`,
          },
        }));
        setGraphElements([...nodes, ...edges]);
        setGraphNodeIds(new Set(nodes.map(n => n.data.id as string)));
      })
      .catch(() => setGraphElements([]))
      .finally(() => setGraphLoading(false));
  }, []);

  // Apply highlighting classes whenever step changes or graph initializes
  const applyHighlighting = useCallback((cy: cytoscape.Core) => {
    // First: dim everything
    cy.elements().removeClass('stage-active stage-settled pkg-highlighted');
    cy.elements().addClass('pkg-dimmed');

    // Then: highlight matched nodes
    cy.nodes().forEach(node => {
      const id = node.id();
      if (activeIds.has(id)) {
        node.removeClass('pkg-dimmed').addClass('stage-active');
      } else if (highlightedIds.has(id)) {
        node.removeClass('pkg-dimmed').addClass('stage-settled');
      }
    });

    // Highlight edges where both endpoints are highlighted
    cy.edges().forEach(edge => {
      const srcHighlighted = highlightedIds.has(edge.source().id());
      const tgtHighlighted = highlightedIds.has(edge.target().id());
      if (srcHighlighted && tgtHighlighted) {
        edge.removeClass('pkg-dimmed').addClass('stage-settled');
      }
    });
  }, [highlightedIds, activeIds]);

  // Re-apply highlighting when step changes (without rebuilding graph)
  useEffect(() => {
    const cy = cyRef.current;
    if (cy) applyHighlighting(cy);
  }, [applyHighlighting]);

  const handleNext = useCallback(() => {
    if (currentStep < stages.length - 1) setCurrentStep(s => s + 1);
  }, [currentStep, stages.length]);

  const handlePrev = useCallback(() => {
    if (currentStep > 0) setCurrentStep(s => s - 1);
  }, [currentStep]);

  const handleJump = useCallback((step: number) => {
    if (step >= 0 && step < stages.length) setCurrentStep(step);
  }, [stages.length]);

  // Keyboard navigation
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === 'ArrowRight') handleNext();
      if (e.key === 'ArrowLeft') handlePrev();
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [handleNext, handlePrev]);

  // Auto-expand current stage section
  useEffect(() => {
    if (currentStage) {
      setExpandedSections(prev => new Set([...prev, currentStage.id]));
    }
  }, [currentStage]);

  const toggleSection = useCallback((stageId: string) => {
    setExpandedSections(prev => {
      const next = new Set(prev);
      if (next.has(stageId)) next.delete(stageId);
      else next.add(stageId);
      return next;
    });
  }, []);

  // Click a detail item → center + highlight on graph
  const handleDetailClick = useCallback((detail: StageDetail) => {
    setSelectedDetail(detail);
    const cy = cyRef.current;
    if (!cy) return;
    const node = cy.$id(detail.entityId);
    if (node.length > 0) {
      cy.center(node);
      cy.zoom({ level: 2, position: node.position() });
    }
  }, []);

  // Build a set of detail entityIds that have a corresponding graphMatchId on the graph
  const detailsOnGraph = useMemo(() => {
    const result = new Set<string>();
    for (let i = 0; i <= currentStep; i++) {
      const stage = stages[i];
      // If ANY graphMatchId from this stage is in graphNodeIds, mark ALL details from this stage
      const stageHasGraphMatch = stage.graphMatchIds.some(gid => graphNodeIds.has(gid));
      if (stageHasGraphMatch) {
        for (const d of stage.details) result.add(d.entityId);
      }
      // Also check individual detail entityIds directly
      for (const d of stage.details) {
        if (graphNodeIds.has(d.entityId)) result.add(d.entityId);
      }
    }
    return result;
  }, [stages, currentStep, graphNodeIds]);

  // Collect all details across all completed stages for the right panel
  const allDetails = useMemo(() => {
    return stages.slice(0, currentStep + 1).map(s => ({
      stage: s,
      details: s.details,
    }));
  }, [stages, currentStep]);

  return (
    <div className="flex h-full">
      {/* Left: vertical timeline */}
      <StageTimeline
        stages={stages}
        currentStep={currentStep}
        onJump={handleJump}
        onToggleDetail={() => {}}
      />

      {/* Center: graph + bars */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top nav */}
        <div className="shrink-0 flex items-center justify-between px-3 py-1.5 border-b border-[var(--border)] bg-[var(--bg-surface)]">
          <button
            onClick={handlePrev}
            disabled={currentStep === 0}
            className="flex items-center gap-1 px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)] disabled:opacity-30 transition-colors"
          >
            <ChevronLeft size={14} /> Prev
          </button>
          <div className="text-xs text-[var(--text-primary)] font-medium">
            <span style={{ color: currentStage?.color }}>{currentStage?.name}</span>
            <span className="text-[var(--text-muted)] ml-2">
              Step {currentStep + 1} / {stages.length}
            </span>
          </div>
          <button
            onClick={handleNext}
            disabled={currentStep >= stages.length - 1}
            className="flex items-center gap-1 px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)] disabled:opacity-30 transition-colors"
          >
            Next <ChevronRight size={14} />
          </button>
        </div>

        {/* Graph */}
        <div className="flex-1 min-h-0 relative overflow-hidden">
          {graphLoading ? (
            <div className="flex items-center justify-center h-full text-sm text-[var(--text-muted)] animate-pulse">
              Loading knowledge graph...
            </div>
          ) : graphElements.length === 0 ? (
            <div className="flex items-center justify-center h-full text-sm text-[var(--text-muted)]">
              No graph data available
            </div>
          ) : (
            <GraphCanvas
              elements={graphElements}
              layout="cose-bilkent"
              stageMode={true}
              onInit={(cy) => {
                cyRef.current = cy;
                applyHighlighting(cy);
              }}
              className="h-full"
            />
          )}

          {/* Running stats overlay */}
          <div className="absolute top-2 right-2 z-10">
            <RunningStats stats={cumulative.cumulativeStats} tokens={cumulative.cumulativeTokens} />
          </div>
        </div>

        {/* Token budget bar */}
        <TokenBudgetBar
          stages={stages}
          currentStep={currentStep}
          totalTokenEstimate={tokenEstimate}
        />
      </div>

      {/* Right: detail panel (always visible) */}
      <div className="w-[280px] shrink-0 border-l border-[var(--border)] bg-[var(--bg-surface)] flex flex-col overflow-hidden">
        <div className="shrink-0 px-3 py-2 border-b border-[var(--border)]">
          <div className="text-[10px] font-semibold uppercase tracking-widest text-[var(--text-muted)]">
            Package Contents
          </div>
          <div className="text-[10px] text-[var(--text-muted)] mt-0.5">
            {highlightedIds.size} highlighted &middot; {detailsOnGraph.size} on graph
          </div>
        </div>
        <div className="flex-1 overflow-y-auto">
          {allDetails.map(({ stage, details }) => {
            if (details.length === 0) return null;
            const isCurrent = stage.id === currentStage?.id;
            const isExpanded = expandedSections.has(stage.id);
            return (
              <div key={stage.id}>
                {/* Collapsible section header */}
                <button
                  onClick={() => toggleSection(stage.id)}
                  className="sticky top-0 z-10 w-full flex items-center justify-between px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider border-b border-[var(--border)] hover:brightness-110 transition-all cursor-pointer"
                  style={{
                    color: stage.color,
                    backgroundColor: isCurrent ? `${stage.color}15` : 'var(--bg-surface)',
                  }}
                >
                  <span>
                    {stage.name}
                    <span className="text-[var(--text-muted)] ml-1 font-normal normal-case">
                      ({details.length})
                    </span>
                  </span>
                  {isExpanded
                    ? <ChevronUp size={12} className="text-[var(--text-muted)]" />
                    : <ChevronDown size={12} className="text-[var(--text-muted)]" />
                  }
                </button>
                {/* Detail items (collapsible) */}
                {isExpanded && (
                  <div className="px-2 py-1 space-y-1">
                    {details.map(detail => {
                      const isOnGraph = detailsOnGraph.has(detail.entityId);
                      const isSelected = selectedDetail?.entityId === detail.entityId;
                      return (
                        <button
                          key={detail.entityId}
                          onClick={() => handleDetailClick(detail)}
                          className={`w-full text-left rounded px-2 py-1.5 border transition-colors cursor-pointer ${
                            isSelected
                              ? 'border-blue-500/50 bg-blue-500/10'
                              : 'border-[var(--border)]/30 bg-[var(--bg-card)] hover:border-[var(--border)]'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span
                              className="text-[11px] font-mono text-[var(--text-primary)]"
                              title={detail.entityName}
                              style={{ wordBreak: 'break-all' }}
                            >
                              {detail.entityName}
                            </span>
                            <span className="flex items-center gap-1 shrink-0">
                              <span title={isOnGraph ? 'On graph' : 'Not on graph'}>
                                {isOnGraph
                                  ? <CircleDot size={10} className="text-green-400" />
                                  : <Circle size={10} className="text-[var(--text-muted)]" />
                                }
                              </span>
                              {detail.discoverySource && (
                                <span className={`text-[8px] font-medium px-1 py-0.5 rounded ${
                                  detail.discoverySource === 'embedding' ? 'text-purple-400 bg-purple-500/10' :
                                  detail.discoverySource === 'hybrid' ? 'text-green-400 bg-green-500/10' :
                                  'text-blue-400 bg-blue-500/10'
                                }`}>
                                  {detail.discoverySource}
                                </span>
                              )}
                            </span>
                          </div>
                          <div className="flex items-center gap-1.5 mt-0.5 text-[9px] text-[var(--text-muted)]">
                            <span>{detail.entityType}</span>
                            {detail.confidence > 0 && (
                              <><span>&middot;</span><span>{(detail.confidence * 100).toFixed(0)}%</span></>
                            )}
                            {detail.columnCount != null && detail.columnCount > 0 && (
                              <><span>&middot;</span><span>{detail.columnCount} cols</span></>
                            )}
                            {detail.tokenContribution != null && detail.tokenContribution > 200 && (
                              <><span>&middot;</span><span>~{Math.round(detail.tokenContribution / 1000)}K tok</span></>
                            )}
                          </div>
                          {detail.reason && (
                            <div
                              className="text-[9px] text-[var(--text-secondary)] mt-0.5 leading-tight"
                              title={detail.reason}
                            >
                              {detail.reason}
                            </div>
                          )}
                          {/* Expanded provenance panel */}
                          {isSelected && detail.provenance && (
                            <ProvenancePanel provenance={detail.provenance} />
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
          {allDetails.every(d => d.details.length === 0) && (
            <div className="px-3 py-8 text-center text-xs text-[var(--text-muted)]">
              Step through the pipeline to see which entities are selected
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Provenance panel (inline sub-component)
// ---------------------------------------------------------------------------

function ProvenancePanel({ provenance }: { provenance: import('../../lib/contextStages.ts').EntityProvenance }) {
  const p = provenance;
  return (
    <div className="mt-1.5 pt-1.5 border-t border-[var(--border)]/30 space-y-1.5 text-[9px]" onClick={e => e.stopPropagation()}>
      {/* Derivation chain */}
      {p.derivedFromConcepts && p.derivedFromConcepts.length > 0 && (
        <div>
          <span className="text-[var(--text-muted)]">Derived from: </span>
          <span className="text-[var(--text-secondary)] font-mono">
            {p.derivedFromConcepts.join(', ')}
          </span>
        </div>
      )}

      {/* Resolved via term */}
      {p.resolvedViaTerm && (
        <div className="rounded bg-[var(--bg-surface)] px-1.5 py-1 border border-[var(--border)]/20">
          <div className="text-[var(--text-muted)]">
            Via glossary: <span className="text-[var(--text-primary)] font-medium">{p.resolvedViaTerm.termName}</span>
            <span className="ml-1 text-[var(--text-muted)]">({p.resolvedViaTerm.matchType}, {(p.resolvedViaTerm.matchConfidence * 100).toFixed(0)}%)</span>
          </div>
          {p.resolvedViaTerm.definition && (
            <div className="text-[var(--text-secondary)] mt-0.5 italic leading-tight">
              {p.resolvedViaTerm.definition}
            </div>
          )}
        </div>
      )}

      {/* SQL expression */}
      {p.sqlExpression && (
        <div>
          <span className="text-[var(--text-muted)]">SQL: </span>
          <code className="text-[var(--text-primary)] bg-[var(--bg-surface)] px-1 py-0.5 rounded font-mono">
            {p.sqlExpression}
          </code>
        </div>
      )}

      {/* Metric SQL */}
      {p.metricSql && (
        <div>
          <span className="text-[var(--text-muted)]">Metric SQL: </span>
          <code className="text-[var(--text-primary)] bg-[var(--bg-surface)] px-1 py-0.5 rounded font-mono">
            {p.metricSql}
          </code>
        </div>
      )}

      {/* Metric dimensions */}
      {p.metricDimensions && p.metricDimensions.length > 0 && (
        <div>
          <span className="text-[var(--text-muted)]">Dimensions: </span>
          <span className="text-[var(--text-secondary)] font-mono">
            {p.metricDimensions.join(', ')}
          </span>
        </div>
      )}

      {/* Description */}
      {p.description && (
        <div className="text-[var(--text-secondary)] italic leading-tight">
          {p.description}
        </div>
      )}

      {/* Embedding sub-scores */}
      {p.embeddingScores && (
        <div className="flex items-center gap-2">
          <span className="text-[var(--text-muted)]">Scores:</span>
          {p.embeddingScores.semantic != null && (
            <span className="text-purple-400">sem: {p.embeddingScores.semantic.toFixed(2)}</span>
          )}
          {p.embeddingScores.structural != null && (
            <span className="text-blue-400">str: {p.embeddingScores.structural.toFixed(2)}</span>
          )}
          {p.embeddingScores.matchSource && (
            <span className="text-[var(--text-muted)]">via {p.embeddingScores.matchSource}</span>
          )}
        </div>
      )}

      {/* Column references */}
      {p.columnReferences && p.columnReferences.length > 0 && (
        <div>
          <span className="text-[var(--text-muted)]">Column refs: </span>
          <span className="text-[var(--text-secondary)] font-mono break-all">
            {p.columnReferences.map(c => c.split('.').pop()).join(', ')}
          </span>
        </div>
      )}

      {/* Model references */}
      {p.modelReferences && p.modelReferences.length > 0 && (
        <div>
          <span className="text-[var(--text-muted)]">Table refs: </span>
          <span className="text-[var(--text-secondary)] font-mono break-all">
            {p.modelReferences.map(m => m.split('.').pop()).join(', ')}
          </span>
        </div>
      )}

      {/* Join conditions */}
      {p.joinConditions && p.joinConditions.length > 0 && (
        <div className="space-y-0.5">
          <span className="text-[var(--text-muted)]">Join conditions:</span>
          {p.joinConditions.map((jc, i) => (
            <div key={i} className="font-mono text-[var(--text-secondary)] pl-2">
              {jc.leftColumn} = {jc.rightColumn}
              <span className="text-[var(--text-muted)] ml-1">({jc.joinType}, {(jc.confidence * 100).toFixed(0)}%, {jc.source})</span>
            </div>
          ))}
        </div>
      )}

      {/* Columns (for tables — show first 8 then "and N more") */}
      {p.columns && p.columns.length > 0 && (
        <div>
          <span className="text-[var(--text-muted)]">Columns ({p.columns.length}):</span>
          <div className="pl-2 mt-0.5 space-y-0.5">
            {p.columns.slice(0, 8).map(col => (
              <div key={col.name} className="flex items-center gap-1">
                <span className="font-mono text-[var(--text-primary)]">{col.name}</span>
                <span className="text-[var(--text-muted)]">{col.dataType}</span>
                {col.role && (
                  <span className={`px-1 rounded text-[8px] ${
                    col.role === 'measure' ? 'text-green-400 bg-green-500/10' :
                    col.role === 'key' ? 'text-amber-400 bg-amber-500/10' :
                    col.role === 'temporal' ? 'text-blue-400 bg-blue-500/10' :
                    'text-[var(--text-muted)] bg-[var(--bg-card)]'
                  }`}>
                    {col.role}
                  </span>
                )}
              </div>
            ))}
            {p.columns.length > 8 && (
              <div className="text-[var(--text-muted)]">... and {p.columns.length - 8} more</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Running stats (inline sub-component)
// ---------------------------------------------------------------------------

function RunningStats({ stats, tokens }: { stats: { tables: number; columns: number; concepts: number; joins: number; metrics: number }; tokens: number }) {
  const items = [
    { label: 'Tables', value: stats.tables, color: '#6E8FA5' },
    { label: 'Columns', value: stats.columns, color: '#6E8FA5' },
    { label: 'Concepts', value: stats.concepts, color: '#C4A46C' },
    { label: 'Joins', value: stats.joins, color: '#7E8A9A' },
    { label: 'Metrics', value: stats.metrics, color: '#6FA585' },
  ];

  return (
    <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)]/90 backdrop-blur-sm text-[10px]">
      {items.map(it => (
        <div key={it.label} className="flex items-center gap-1">
          <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: it.color }} />
          <span className="font-mono text-[var(--text-secondary)]">{it.value}</span>
          <span className="text-[var(--text-muted)]">{it.label}</span>
        </div>
      ))}
      <div className="w-px h-3 bg-[var(--border)]" />
      <span className="font-mono text-[var(--text-primary)]">~{Math.round(tokens / 1000)}K</span>
      <span className="text-[var(--text-muted)]">tokens</span>
    </div>
  );
}
