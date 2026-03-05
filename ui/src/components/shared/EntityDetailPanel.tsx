import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { X, ExternalLink, Network, Sparkles, FileText } from 'lucide-react';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import { useWizardActivity } from '../../context/WizardActivityContext.tsx';
import { useApi } from '../../hooks/useApi.ts';
import { getEntity } from '../../api/entities.ts';
import { getEntityRelationships } from '../../api/entities.ts';
import LayerBadge from './LayerBadge.tsx';
import ConfidenceIndicator from './ConfidenceIndicator.tsx';
import type { Entity, EntityWithRelationships, Relationship } from '../../api/types.ts';

const HIDDEN_PROPERTY_PATTERNS = [
  'embedding', 'embedding_text', 'embedding_model', 'embedding_updated',
];

function isHiddenProperty(key: string): boolean {
  const k = key.toLowerCase();
  return HIDDEN_PROPERTY_PATTERNS.some(p => k.includes(p));
}

function PropertyList({ properties }: { properties: Record<string, unknown> }) {
  const entries = Object.entries(properties).filter(
    ([k, v]) => v != null && v !== '' && !isHiddenProperty(k)
  );
  if (entries.length === 0) return <p className="text-sm text-[var(--text-muted)]">No properties</p>;
  return (
    <dl className="space-y-1">
      {entries.map(([k, v]) => (
        <div key={k} className="flex gap-2 text-sm">
          <dt className="text-[var(--text-muted)] min-w-[100px] shrink-0">{k}</dt>
          <dd className="text-[var(--text-primary)] font-mono text-xs break-all">{String(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

function RelationshipGroup({ type, rels, currentEntityId, onEntityClick }: { type: string; rels: Relationship[]; currentEntityId: string; onEntityClick: (id: string) => void }) {
  return (
    <div>
      <h4 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-1">{type}</h4>
      <div className="space-y-1">
        {rels.map((r, i) => {
          // Navigate to the OTHER entity, not back to the current one
          const otherId = r.target_id === currentEntityId ? r.source_id : r.target_id;
          return (
            <div key={i} className="flex items-center justify-between gap-2 py-1">
              <button
                onClick={() => onEntityClick(otherId)}
                title={otherId}
                className="text-sm text-blue-500 hover:underline font-mono truncate text-left"
              >
                {otherId}
              </button>
              <ConfidenceIndicator value={r.confidence} size="sm" />
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function EntityDetailPanel() {
  const { entityId, isOpen, close, open } = useEntityDetail();
  const navigate = useNavigate();
  const { draftStatusMap } = useWizardActivity();
  const hasDraft = entityId ? entityId in draftStatusMap : false;

  const { data: entity, loading: loadingEntity, error: entityError } = useApi<Entity>(
    () => entityId ? getEntity(entityId) : Promise.reject(new Error('no id')),
    [entityId]
  );

  const { data: relData, loading: loadingRels } = useApi<EntityWithRelationships>(
    () => entityId ? getEntityRelationships(entityId) : Promise.reject(new Error('no id')),
    [entityId]
  );

  // Close on Esc
  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      if (e.key === 'Escape') close();
    }
    if (isOpen) {
      window.addEventListener('keydown', handleKey);
      return () => window.removeEventListener('keydown', handleKey);
    }
  }, [isOpen, close]);

  if (!entityId) return null;

  const grouped: Record<string, Relationship[]> = {};
  relData?.relationships?.forEach(r => {
    const key = r.relationship_type;
    if (!grouped[key]) grouped[key] = [];
    grouped[key].push(r);
  });

  return (
    <>
      {/* Backdrop */}
      {isOpen && (
        <div className="fixed inset-0 bg-black/20 z-40" onClick={close} />
      )}

      {/* Panel */}
      <div
        className={`fixed top-0 right-0 h-screen w-[400px] bg-[var(--bg-surface)] border-l border-[var(--border)] shadow-2xl z-50 transition-transform duration-300 ${
          isOpen ? 'translate-x-0' : 'translate-x-full'
        }`}
      >
        <div className="h-full overflow-y-auto">
          {/* Header */}
          <div className="sticky top-0 bg-[var(--bg-surface)] border-b border-[var(--border)] px-4 py-3 flex items-start justify-between">
            <div className="min-w-0">
              {entity ? (
                <>
                  <h2 className="text-lg font-semibold text-[var(--text-primary)] truncate">{entity.name}</h2>
                  <div className="flex items-center gap-2 mt-1">
                    <LayerBadge entityType={entity.entity_type} />
                    <span className="text-xs text-[var(--text-muted)]">{entity.source_system}</span>
                  </div>
                </>
              ) : loadingEntity ? (
                <div className="h-6 w-40 bg-[var(--bg-card)] animate-pulse rounded" />
              ) : entityError ? (
                <p className="text-sm text-red-400">{entityError}</p>
              ) : null}
            </div>
            <button onClick={close} className="p-1 hover:bg-[var(--bg-card)] rounded text-[var(--text-muted)]">
              <X size={18} />
            </button>
          </div>

          {entity && (
            <div className="px-4 py-3 space-y-4">
              {/* ID */}
              <div>
                <h3 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-1">Canonical ID</h3>
                <p className="text-sm font-mono text-[var(--text-primary)] break-all">{entity.canonical_id}</p>
              </div>

              {/* Properties */}
              <div>
                <h3 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-2">Properties</h3>
                <PropertyList properties={entity.properties} />
              </div>

              {/* Relationships */}
              <div>
                <h3 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-2">
                  Relationships {relData && `(${relData.total_relationships})`}
                </h3>
                {loadingRels ? (
                  <div className="space-y-2">
                    {[1, 2, 3].map(i => (
                      <div key={i} className="h-4 bg-[var(--bg-card)] animate-pulse rounded" />
                    ))}
                  </div>
                ) : Object.keys(grouped).length === 0 ? (
                  <p className="text-sm text-[var(--text-muted)]">No relationships</p>
                ) : (
                  <div className="space-y-3">
                    {Object.entries(grouped).map(([type, rels]) => (
                      <RelationshipGroup key={type} type={type} rels={rels} currentEntityId={entityId!} onEntityClick={open} />
                    ))}
                  </div>
                )}
              </div>

              {/* Actions */}
              <div>
                <h3 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide mb-2">Actions</h3>
                <div className="flex flex-wrap gap-2">
                  <button
                    onClick={() => {
                      navigate('/graph?entity=' + encodeURIComponent(entityId!));
                      close();
                    }}
                    className="flex items-center gap-1 px-3 py-1.5 text-sm rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)]"
                  >
                    <Network size={12} />
                    Show in Graph
                  </button>
                  {hasDraft ? (
                    <button
                      onClick={() => {
                        navigate(`/wizard?entity_id=${encodeURIComponent(entityId!)}`);
                        close();
                      }}
                      className="flex items-center gap-1 px-3 py-1.5 text-sm rounded-lg border border-purple-500/30 text-purple-400 hover:bg-purple-500/10"
                    >
                      <FileText size={12} />
                      View Draft
                    </button>
                  ) : (
                    <button
                      onClick={() => {
                        navigate(`/wizard?entity_id=${encodeURIComponent(entityId!)}`);
                        close();
                      }}
                      className="flex items-center gap-1 px-3 py-1.5 text-sm rounded-lg border border-teal-500/30 text-teal-400 hover:bg-teal-500/10"
                    >
                      <Sparkles size={12} />
                      Generate Description
                    </button>
                  )}
                  {[
                    { label: 'View Lineage', path: '/lineage', enabled: false },
                    { label: 'View Impact', path: '/governance', enabled: false },
                    { label: 'Find Paths', path: '/paths', enabled: false },
                  ].map(action => (
                    <button
                      key={action.label}
                      disabled={!action.enabled}
                      className="flex items-center gap-1 px-3 py-1.5 text-sm rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] disabled:opacity-40 disabled:cursor-not-allowed"
                    >
                      <ExternalLink size={12} />
                      {action.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
