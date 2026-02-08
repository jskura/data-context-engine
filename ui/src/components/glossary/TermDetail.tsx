import { useState, useEffect } from 'react';
import { getTermDetail, getTermSynonyms, getTermRelated } from '../../api/glossary.ts';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import TagBadge from '../shared/TagBadge.tsx';
import type { Entity } from '../../api/types.ts';

interface TermDetailProps {
  termId: string;
}

export default function TermDetail({ termId }: TermDetailProps) {
  const { open: openEntity } = useEntityDetail();
  const [term, setTerm] = useState<Entity | null>(null);
  const [synonyms, setSynonyms] = useState<Entity[]>([]);
  const [related, setRelated] = useState<Entity[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    Promise.allSettled([
      getTermDetail(termId),
      getTermSynonyms(termId),
      getTermRelated(termId),
    ]).then(([termR, synR, relR]) => {
      if (termR.status === 'fulfilled') setTerm(termR.value);
      if (synR.status === 'fulfilled') setSynonyms(synR.value.entities);
      if (relR.status === 'fulfilled') setRelated(relR.value.entities);
      setLoading(false);
    });
  }, [termId]);

  if (loading) {
    return (
      <div className="animate-pulse space-y-4 p-6">
        <div className="h-6 bg-[var(--bg-card)] rounded w-1/2" />
        <div className="h-4 bg-[var(--bg-card)] rounded w-3/4" />
        <div className="h-4 bg-[var(--bg-card)] rounded w-2/3" />
      </div>
    );
  }

  if (!term) {
    return (
      <div className="p-6 text-[var(--text-muted)]">Term not found</div>
    );
  }

  const props = term.properties || {};
  const definition = String(props.definition || props.description || '');
  const sqlExpression = String(props.sql_expression || props.expression || '');
  const linkedAssets = (props.linked_assets as Entity[]) || [];

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-xl font-bold text-[var(--text-primary)]">{term.name}</h2>
        <div className="flex items-center gap-2 mt-1 text-xs text-[var(--text-muted)]">
          <span>{term.entity_type}</span>
          <span>from {term.source_system}</span>
        </div>
      </div>

      {definition && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-1">Definition</h3>
          <p className="text-sm text-[var(--text-secondary)]">{definition}</p>
        </div>
      )}

      {sqlExpression && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-1">SQL Expression</h3>
          <pre className="bg-[var(--bg-card)] rounded-lg p-3 text-xs font-mono text-[var(--text-primary)] overflow-x-auto">
            {sqlExpression}
          </pre>
        </div>
      )}

      {synonyms.length > 0 && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-2">Synonyms</h3>
          <div className="flex flex-wrap gap-1.5">
            {synonyms.map(s => (
              <TagBadge key={s.canonical_id} tag={s.name} variant="outline" />
            ))}
          </div>
        </div>
      )}

      {related.length > 0 && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-2">Related Terms</h3>
          <div className="space-y-1">
            {related.map(r => (
              <button
                key={r.canonical_id}
                onClick={() => openEntity(r.canonical_id)}
                className="block text-sm text-blue-500 hover:underline"
              >
                {r.name}
              </button>
            ))}
          </div>
        </div>
      )}

      {linkedAssets.length > 0 && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-2">Linked Assets</h3>
          <div className="space-y-1">
            {linkedAssets.map((a: Entity) => (
              <button
                key={a.canonical_id}
                onClick={() => openEntity(a.canonical_id)}
                className="flex items-center gap-2 text-sm text-blue-500 hover:underline"
              >
                {a.name}
                <span className="text-xs text-[var(--text-muted)]">({a.entity_type})</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
