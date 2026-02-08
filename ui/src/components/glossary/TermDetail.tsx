import { useState, useEffect } from 'react';
import { getTermDetail, getTermSynonyms, getTermRelated, getTermDefinitions } from '../../api/glossary.ts';
import type { DefinitionRelationship } from '../../api/glossary.ts';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import TagBadge from '../shared/TagBadge.tsx';
import type { Entity } from '../../api/types.ts';

/** Prefer display_name from properties over the raw resource name. */
function displayName(entity: Entity): string {
  return String(entity.properties?.display_name || entity.name || entity.canonical_id);
}

interface TermDetailProps {
  termId: string;
}

export default function TermDetail({ termId }: TermDetailProps) {
  const { open: openEntity } = useEntityDetail();
  const [term, setTerm] = useState<Entity | null>(null);
  const [synonyms, setSynonyms] = useState<Entity[]>([]);
  const [related, setRelated] = useState<Entity[]>([]);
  const [definitions, setDefinitions] = useState<DefinitionRelationship[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    Promise.allSettled([
      getTermDetail(termId),
      getTermSynonyms(termId),
      getTermRelated(termId),
      getTermDefinitions(termId),
    ]).then(([termR, synR, relR, defR]) => {
      if (termR.status === 'fulfilled') setTerm(termR.value);
      if (synR.status === 'fulfilled') setSynonyms(synR.value.entities);
      if (relR.status === 'fulfilled') setRelated(relR.value.entities);
      if (defR.status === 'fulfilled') setDefinitions(defR.value);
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
  const overview = String(props.overview || '');
  const sqlExpression = String(props.sql_expression || props.expression || '');

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-xl font-bold text-[var(--text-primary)]">{displayName(term)}</h2>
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

      {overview && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-1">Overview</h3>
          <p className="text-sm text-[var(--text-secondary)]">{overview}</p>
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
              <TagBadge key={s.canonical_id} tag={displayName(s)} variant="outline" />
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
                {displayName(r)}
              </button>
            ))}
          </div>
        </div>
      )}

      {definitions.length > 0 && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-2">Linked Assets</h3>
          <div className="space-y-1">
            {definitions.map(d => (
              <button
                key={d.target_id}
                onClick={() => openEntity(d.target_id)}
                className="flex items-center gap-2 text-sm text-blue-500 hover:underline"
              >
                {String(d.properties?.target_name || d.target_id)}
                <span className="text-xs text-[var(--text-muted)]">({String(d.properties?.target_type || 'asset')})</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
