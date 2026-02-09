import { useState } from 'react';
import { Check, X, Edit3 } from 'lucide-react';
import { createReasoningEvent, emitEvents } from './ReasoningEmitter.ts';

interface FeedbackBarProps {
  agentId: string;
  sessionId: string;
  role?: string;
  entityIds?: string[];
  contextSnapshot?: Record<string, unknown>;
  /** Original SQL for correction mode (NL2SQL / SQL Assistant) */
  originalSql?: string;
  onAccept?: () => void;
  onReject?: () => void;
}

export default function FeedbackBar({
  agentId,
  sessionId,
  role,
  entityIds = [],
  contextSnapshot = {},
  originalSql,
  onAccept,
  onReject,
}: FeedbackBarProps) {
  const [submitted, setSubmitted] = useState<'accepted' | 'rejected' | null>(null);
  const [editing, setEditing] = useState(false);
  const [correctedSql, setCorrectedSql] = useState(originalSql ?? '');
  const [comment, setComment] = useState('');

  const handleAccept = () => {
    setSubmitted('accepted');
    emitEvents([
      createReasoningEvent({
        event_type: 'outcome',
        agent_id: agentId,
        session_id: sessionId,
        user_role: role,
        chosen_entity_ids: entityIds,
        confidence: 1.0,
        user_accepted: true,
        context_snapshot: { ...contextSnapshot, comment },
      }),
    ]);
    onAccept?.();
  };

  const handleReject = () => {
    setSubmitted('rejected');
    emitEvents([
      createReasoningEvent({
        event_type: 'outcome',
        agent_id: agentId,
        session_id: sessionId,
        user_role: role,
        chosen_entity_ids: entityIds,
        confidence: 0,
        user_accepted: false,
        context_snapshot: { ...contextSnapshot, comment },
      }),
    ]);
    onReject?.();
  };

  const handleSubmitCorrection = () => {
    setSubmitted('accepted');
    setEditing(false);
    emitEvents([
      createReasoningEvent({
        event_type: 'query_correction',
        agent_id: agentId,
        session_id: sessionId,
        user_role: role,
        chosen_entity_ids: entityIds,
        confidence: 1.0,
        user_accepted: true,
        user_correction: correctedSql,
        context_snapshot: {
          ...contextSnapshot,
          original_sql: originalSql,
          corrected_sql: correctedSql,
        },
      }),
    ]);
  };

  if (submitted) {
    return (
      <div className="flex items-center gap-3 px-4 py-3 rounded-lg bg-[var(--bg-card)] border border-[var(--border)]">
        <span className={`text-sm font-medium ${submitted === 'accepted' ? 'text-green-400' : 'text-red-400'}`}>
          {submitted === 'accepted' ? 'Feedback submitted: Accepted' : 'Feedback submitted: Rejected'}
        </span>
        <span className="text-xs text-[var(--text-muted)]">Session: {sessionId.slice(0, 8)}</span>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3 px-4 py-3 rounded-lg bg-[var(--bg-card)] border border-[var(--border)]">
        <span className="text-sm text-[var(--text-secondary)] mr-2">Feedback:</span>
        <button
          onClick={handleAccept}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-green-500/10 text-green-400 hover:bg-green-500/20 text-sm font-medium transition-colors"
        >
          <Check size={14} /> Accept
        </button>
        <button
          onClick={handleReject}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-red-500/10 text-red-400 hover:bg-red-500/20 text-sm font-medium transition-colors"
        >
          <X size={14} /> Reject
        </button>
        {originalSql !== undefined && (
          <button
            onClick={() => setEditing(!editing)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 text-sm font-medium transition-colors"
          >
            <Edit3 size={14} /> Edit SQL
          </button>
        )}

        <input
          type="text"
          value={comment}
          onChange={e => setComment(e.target.value)}
          placeholder="Optional comment..."
          className="ml-auto flex-1 max-w-xs rounded border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-2 py-1 text-xs"
        />

        <span className="text-xs text-[var(--text-muted)]">Session: {sessionId.slice(0, 8)}</span>
      </div>

      {editing && (
        <div className="px-4 py-3 rounded-lg bg-[var(--bg-card)] border border-[var(--border)] space-y-2">
          <label className="text-xs text-[var(--text-muted)]">Corrected SQL:</label>
          <textarea
            value={correctedSql}
            onChange={e => setCorrectedSql(e.target.value)}
            rows={6}
            className="w-full rounded border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-3 py-2 text-sm font-mono"
          />
          <button
            onClick={handleSubmitCorrection}
            className="px-4 py-1.5 rounded-md bg-blue-500 text-white text-sm font-medium hover:bg-blue-600"
          >
            Submit Correction
          </button>
        </div>
      )}
    </div>
  );
}
