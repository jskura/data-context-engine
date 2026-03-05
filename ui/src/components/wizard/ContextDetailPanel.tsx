import { useEffect } from 'react';
import { X } from 'lucide-react';
import type { ContextBreakdown } from '../../api/types.ts';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import { CONTEXT_CATEGORY_COLORS } from '../../lib/colors.ts';
import ConfidenceBreakdown from './ConfidenceBreakdown.tsx';
import ContextCategorySection from './ContextCategorySection.tsx';

interface ContextDetailPanelProps {
  breakdown: ContextBreakdown | null;
  isOpen: boolean;
  onClose: () => void;
  onHighlightEntity?: (entityId: string) => void;
  graphEntityIds?: Set<string>;
}

export default function ContextDetailPanel({
  breakdown,
  isOpen,
  onClose,
  onHighlightEntity,
  graphEntityIds,
}: ContextDetailPanelProps) {
  const { open: openEntity } = useEntityDetail();

  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose();
    }
    if (isOpen) {
      window.addEventListener('keydown', handleKey);
      return () => window.removeEventListener('keydown', handleKey);
    }
  }, [isOpen, onClose]);

  if (!breakdown) return null;

  const cats = breakdown.categories;

  return (
    <>
      {isOpen && <div className="fixed inset-0 bg-black/20 z-40" onClick={onClose} />}

      <div
        className={`fixed top-0 right-0 h-screen w-[400px] bg-[var(--bg-surface)] border-l border-[var(--border)] shadow-2xl z-50 transition-transform duration-300 ${
          isOpen ? 'translate-x-0' : 'translate-x-full'
        }`}
      >
        <div className="h-full overflow-y-auto">
          {/* Header */}
          <div className="sticky top-0 bg-[var(--bg-surface)] border-b border-[var(--border)] px-4 py-3">
            <div className="flex items-start justify-between">
              <div className="min-w-0">
                <p className="text-xs text-[var(--text-muted)]">Context Sources for</p>
                <h2 className="text-lg font-semibold text-[var(--text-primary)] truncate">
                  {breakdown.entity_name}
                </h2>
                <div className="flex items-center gap-2 mt-1">
                  <span className="text-xs px-1.5 py-0.5 rounded bg-[var(--bg-card)] text-[var(--text-muted)]">
                    {breakdown.strategy}
                  </span>
                  <span className="text-xs text-[var(--text-muted)]">
                    Confidence: {(breakdown.confidence * 100).toFixed(0)}%
                  </span>
                </div>
              </div>
              <button onClick={onClose} className="p-1 hover:bg-[var(--bg-card)] rounded text-[var(--text-muted)]">
                <X size={18} />
              </button>
            </div>
          </div>

          {/* Confidence Breakdown */}
          <div className="px-4 py-3 border-b border-[var(--border)]">
            <h3 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-2">
              Confidence Breakdown
            </h3>
            <ConfidenceBreakdown
              breakdown={breakdown.confidence_breakdown}
              confidence={breakdown.confidence}
            />
          </div>

          {/* Category Sections */}
          <div>
            <ContextCategorySection
              title="Upstream Lineage"
              color={CONTEXT_CATEGORY_COLORS.upstream_lineage}
              entities={cats.upstream_lineage}
              defaultOpen={cats.upstream_lineage.length > 0}
              onEntityClick={openEntity}
              onHighlightEntity={onHighlightEntity}
              graphEntityIds={graphEntityIds}
            />
            <ContextCategorySection
              title="Downstream Lineage"
              color={CONTEXT_CATEGORY_COLORS.downstream_lineage}
              entities={cats.downstream_lineage}
              defaultOpen={false}
              onEntityClick={openEntity}
              onHighlightEntity={onHighlightEntity}
              graphEntityIds={graphEntityIds}
            />
            <ContextCategorySection
              title="Glossary Terms"
              color={CONTEXT_CATEGORY_COLORS.glossary_terms}
              entities={cats.glossary_terms}
              defaultOpen={cats.glossary_terms.length > 0}
              onEntityClick={openEntity}
              onHighlightEntity={onHighlightEntity}
              graphEntityIds={graphEntityIds}
            />
            <ContextCategorySection
              title="dbt Documentation"
              color={CONTEXT_CATEGORY_COLORS.dbt_links}
              entities={cats.dbt_links}
              defaultOpen={cats.dbt_links.length > 0}
              onEntityClick={openEntity}
              onHighlightEntity={onHighlightEntity}
              graphEntityIds={graphEntityIds}
            />
            <ContextCategorySection
              title="Usage Statistics"
              color={CONTEXT_CATEGORY_COLORS.usage_stats}
              data={cats.usage_stats}
              defaultOpen={false}
            />
            <ContextCategorySection
              title="Quality Info"
              color={CONTEXT_CATEGORY_COLORS.quality_info}
              data={cats.quality_info}
              defaultOpen={false}
            />
            <ContextCategorySection
              title="Tags"
              color={CONTEXT_CATEGORY_COLORS.tags}
              tags={cats.tags}
              defaultOpen={false}
            />
            <ContextCategorySection
              title="Semantic Layer"
              color={CONTEXT_CATEGORY_COLORS.semantic_layer}
              entities={cats.semantic_layer}
              defaultOpen={false}
              onEntityClick={openEntity}
              onHighlightEntity={onHighlightEntity}
              graphEntityIds={graphEntityIds}
            />
          </div>
        </div>
      </div>
    </>
  );
}
