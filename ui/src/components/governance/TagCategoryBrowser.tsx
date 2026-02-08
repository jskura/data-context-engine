import { useState, useEffect } from 'react';
import { searchByTag } from '../../api/tags.ts';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import TagBadge from '../shared/TagBadge.tsx';
import ConfidenceIndicator from '../shared/ConfidenceIndicator.tsx';
import type { TagSearchResult, Tag } from '../../api/types.ts';
import { TAG_COLORS } from '../../lib/colors.ts';

interface TagCategoryBrowserProps {
  categories: string[];
}

export default function TagCategoryBrowser({ categories }: TagCategoryBrowserProps) {
  const { open: openEntity } = useEntityDetail();
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [results, setResults] = useState<TagSearchResult[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!selectedCategory) {
      setResults([]);
      return;
    }
    setLoading(true);
    searchByTag(selectedCategory)
      .then(res => setResults(res.results))
      .catch(() => setResults([]))
      .finally(() => setLoading(false));
  }, [selectedCategory]);

  return (
    <div className="flex gap-4 h-full">
      <div className="w-56 shrink-0 space-y-1">
        <div className="text-xs font-medium text-[var(--text-muted)] uppercase mb-2">Tag Categories</div>
        {categories.map(cat => (
          <button
            key={cat}
            onClick={() => setSelectedCategory(cat)}
            className={`w-full text-left px-3 py-2 rounded-lg text-sm flex items-center gap-2 ${
              selectedCategory === cat
                ? 'bg-[var(--bg-card)] text-[var(--text-primary)]'
                : 'text-[var(--text-secondary)] hover:bg-[var(--bg-card)]'
            }`}
          >
            <span
              className="w-2 h-2 rounded-full shrink-0"
              style={{ backgroundColor: TAG_COLORS[cat] || '#94A3B8' }}
            />
            {cat}
          </button>
        ))}
      </div>

      <div className="flex-1 min-w-0">
        {!selectedCategory && (
          <div className="text-[var(--text-muted)] text-center py-8">Select a tag category</div>
        )}
        {loading && <div className="animate-pulse text-[var(--text-muted)]">Loading...</div>}
        {!loading && selectedCategory && results.length === 0 && (
          <div className="text-[var(--text-muted)] text-center py-8">No entities with this tag</div>
        )}
        {!loading && results.length > 0 && (
          <div className="space-y-2">
            {results.map(r => (
              <div
                key={r.entity_id}
                className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3"
              >
                <div className="flex items-center gap-2 mb-2">
                  <button
                    onClick={() => openEntity(r.entity_id)}
                    className="font-mono text-sm text-blue-500 hover:underline"
                  >
                    {r.name || r.entity_id}
                  </button>
                  {r.entity_type && (
                    <span className="text-xs text-[var(--text-muted)]">{r.entity_type}</span>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  {r.tags.map((tag: Tag, i: number) => (
                    <div key={i} className="flex items-center gap-1.5">
                      <TagBadge tag={tag.infotype || tag.category} variant="outline" />
                      <span className="text-[10px] text-[var(--text-muted)]">
                        {tag.is_propagated ? 'propagated' : 'detected'}
                      </span>
                      <ConfidenceIndicator value={tag.confidence} size="sm" />
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
