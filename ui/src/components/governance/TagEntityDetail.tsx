import { useState, useEffect } from 'react';
import { getEntityTags } from '../../api/tags.ts';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import TagBadge from '../shared/TagBadge.tsx';
import ConfidenceIndicator from '../shared/ConfidenceIndicator.tsx';
import type { Tag } from '../../api/types.ts';

interface TagEntityDetailProps {
  entityId: string;
  entityName?: string;
}

export default function TagEntityDetail({ entityId, entityName }: TagEntityDetailProps) {
  const { open: openEntity } = useEntityDetail();
  const [tags, setTags] = useState<Tag[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    getEntityTags(entityId)
      .then(res => setTags(res.tags))
      .catch(() => setTags([]))
      .finally(() => setLoading(false));
  }, [entityId]);

  if (loading) {
    return <div className="animate-pulse p-4"><div className="h-4 bg-[var(--bg-card)] rounded w-1/2" /></div>;
  }

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 space-y-3">
      <button
        onClick={() => openEntity(entityId)}
        className="font-mono text-sm text-blue-500 hover:underline"
      >
        {entityName || entityId}
      </button>
      {tags.length === 0 ? (
        <div className="text-xs text-[var(--text-muted)]">No tags</div>
      ) : (
        <div className="space-y-2">
          {tags.map((tag, i) => (
            <div key={i} className="flex items-center gap-3 text-sm">
              <TagBadge tag={tag.infotype || tag.category} />
              <span className="text-xs text-[var(--text-muted)]">{tag.category}</span>
              <ConfidenceIndicator value={tag.confidence} size="sm" />
              <span className="text-[10px] text-[var(--text-muted)]">
                {tag.is_propagated ? 'propagated' : 'detected'}
              </span>
              <span className="text-[10px] text-[var(--text-muted)]">via {tag.source}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
