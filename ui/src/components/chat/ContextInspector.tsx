import { useState, useEffect } from 'react';
import { X, Database, BookOpen, GitBranch, FileQuestion } from 'lucide-react';
import { getContextSnapshot, type ContextSnapshot } from '../../api/conversationalAnalytics.ts';

interface Props {
  agentId: string;
  open: boolean;
  onClose: () => void;
}

export default function ContextInspector({ agentId, open, onClose }: Props) {
  const [snapshot, setSnapshot] = useState<ContextSnapshot | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (open && agentId) {
      setLoading(true);
      getContextSnapshot(agentId)
        .then(setSnapshot)
        .catch(() => setSnapshot(null))
        .finally(() => setLoading(false));
    }
  }, [open, agentId]);

  if (!open) return null;

  return (
    <div className="fixed inset-y-0 right-0 w-96 bg-[var(--bg-surface)] border-l border-[var(--border)] shadow-2xl z-50 flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border)]">
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">Context Inspector</h3>
        <button onClick={onClose} className="text-[var(--text-muted)] hover:text-[var(--text-primary)]">
          <X size={16} />
        </button>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {loading && <div className="text-sm text-[var(--text-muted)]">Loading context...</div>}
        {!loading && !snapshot && <div className="text-sm text-[var(--text-muted)]">No context available</div>}
        {snapshot && (
          <>
            {/* Stats */}
            <div className="grid grid-cols-2 gap-2">
              {Object.entries(snapshot.stats).map(([key, val]) => (
                <div key={key} className="p-2 rounded bg-[var(--bg-card)] border border-[var(--border)]">
                  <div className="text-lg font-bold text-[var(--text-primary)]">{val}</div>
                  <div className="text-[10px] text-[var(--text-muted)] uppercase">{key.replace(/_/g, ' ')}</div>
                </div>
              ))}
            </div>

            {/* Tables */}
            <div>
              <div className="flex items-center gap-1.5 mb-2 text-xs font-medium text-[var(--text-secondary)]">
                <Database size={12} /> Tables ({snapshot.tables.length})
              </div>
              <div className="space-y-1">
                {snapshot.tables.map((t) => (
                  <div key={t.name} className="text-xs p-2 rounded bg-[var(--bg-card)] border border-[var(--border)]">
                    <div className="font-medium text-[var(--text-primary)]">{t.name}</div>
                    <div className="text-[var(--text-muted)] mt-0.5">{t.description || 'No description'}</div>
                    <div className="text-[var(--text-muted)]">{t.column_count} columns</div>
                  </div>
                ))}
              </div>
            </div>

            {/* Glossary */}
            {snapshot.glossary_terms.length > 0 && (
              <div>
                <div className="flex items-center gap-1.5 mb-2 text-xs font-medium text-[var(--text-secondary)]">
                  <BookOpen size={12} /> Glossary ({snapshot.glossary_terms.length})
                </div>
                <div className="flex flex-wrap gap-1">
                  {snapshot.glossary_terms.map((term) => (
                    <span key={term} className="text-xs px-2 py-0.5 rounded-full bg-purple-500/10 text-purple-400 border border-purple-500/20">
                      {term}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Relationships & Examples */}
            <div className="grid grid-cols-2 gap-2">
              <div className="p-2 rounded bg-[var(--bg-card)] border border-[var(--border)] flex items-center gap-2">
                <GitBranch size={14} className="text-blue-400" />
                <div>
                  <div className="text-sm font-bold text-[var(--text-primary)]">{snapshot.relationship_count}</div>
                  <div className="text-[10px] text-[var(--text-muted)]">Relationships</div>
                </div>
              </div>
              <div className="p-2 rounded bg-[var(--bg-card)] border border-[var(--border)] flex items-center gap-2">
                <FileQuestion size={14} className="text-green-400" />
                <div>
                  <div className="text-sm font-bold text-[var(--text-primary)]">{snapshot.example_query_count}</div>
                  <div className="text-[10px] text-[var(--text-muted)]">Examples</div>
                </div>
              </div>
            </div>

            {/* System Instruction Preview */}
            <div>
              <div className="text-xs font-medium text-[var(--text-secondary)] mb-1">System Instruction (preview)</div>
              <pre className="text-[10px] p-2 rounded bg-gray-950 text-gray-400 overflow-x-auto whitespace-pre-wrap font-mono max-h-40 overflow-y-auto">
                {snapshot.system_instruction_preview}
              </pre>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
