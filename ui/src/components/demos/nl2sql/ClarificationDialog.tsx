import { X } from 'lucide-react';
import { createReasoningEvent, emitEvents } from '../shared/ReasoningEmitter.ts';

interface ClarificationOption {
  label: string;
  description: string;
  entity_id?: string;
}

interface ClarificationDialogProps {
  term: string;
  options: ClarificationOption[];
  sessionId: string;
  role?: string;
  onSelect: (option: ClarificationOption) => void;
  onClose: () => void;
}

export default function ClarificationDialog({
  term,
  options,
  sessionId,
  role,
  onSelect,
  onClose,
}: ClarificationDialogProps) {
  const handleSelect = (selected: ClarificationOption) => {
    emitEvents([
      createReasoningEvent({
        event_type: 'disambiguation',
        agent_id: 'demo_nl2sql_v1',
        session_id: sessionId,
        user_role: role,
        chosen_entity_ids: selected.entity_id ? [selected.entity_id] : [],
        rejected_entity_ids: options
          .filter(o => o.entity_id && o.entity_id !== selected.entity_id)
          .map(o => o.entity_id!),
        confidence: 1.0,
        context_snapshot: { term, options: options.map(o => o.label), selected: selected.label },
      }),
    ]);
    onSelect(selected);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="w-full max-w-md rounded-xl bg-[var(--bg-surface)] border border-[var(--border)] shadow-xl">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[var(--border)]">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-primary)]">Clarification Needed</h2>
            <p className="text-sm text-[var(--text-muted)] mt-0.5">
              What do you mean by &quot;{term}&quot;?
            </p>
          </div>
          <button onClick={onClose} className="text-[var(--text-muted)] hover:text-[var(--text-primary)]">
            <X size={18} />
          </button>
        </div>

        <div className="p-5 space-y-2">
          {options.map((option, i) => (
            <button
              key={i}
              onClick={() => handleSelect(option)}
              className="w-full text-left px-4 py-3 rounded-lg border border-[var(--border)] hover:border-blue-500/50 hover:bg-blue-500/5 transition-colors"
            >
              <div className="text-sm font-medium text-[var(--text-primary)]">{option.label}</div>
              <div className="text-xs text-[var(--text-muted)] mt-0.5">{option.description}</div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
