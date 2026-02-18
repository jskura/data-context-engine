import { useState, useCallback } from 'react';
import { Info, Settings2 } from 'lucide-react';
import { useRole } from '../hooks/useRole.ts';
import AgentSelector from '../components/chat/AgentSelector.tsx';
import ChatThread from '../components/chat/ChatThread.tsx';
import type { Message } from '../components/chat/ChatThread.tsx';
import ChatInput from '../components/chat/ChatInput.tsx';
import ContextInspector from '../components/chat/ContextInspector.tsx';
import { chat, createAgent, type ChatEvent } from '../api/conversationalAnalytics.ts';

type ContextMode = 'none' | 'role_personalized' | 'question_aware';

export default function ChatPage() {
  const { role } = useRole();
  const [agentId, setAgentId] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const [contextMode, setContextMode] = useState<ContextMode>('none');
  const [showInspector, setShowInspector] = useState(false);
  const [showCreateDialog, setShowCreateDialog] = useState(false);

  // Create agent form state
  const [newAgentId, setNewAgentId] = useState('');
  const [newAgentDesc, setNewAgentDesc] = useState('');
  const [creating, setCreating] = useState(false);

  const handleSend = useCallback(async (question: string) => {
    const userMsg: Message = { id: crypto.randomUUID(), role: 'user', text: question };
    const assistantMsg: Message = { id: crypto.randomUUID(), role: 'assistant', events: [], loading: true };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setLoading(true);

    try {
      const { events, context_snapshot } = await chat({
        ...(agentId ? { agent_id: agentId } : {}),
        question,
        role: role || undefined,
        inline_context_mode: agentId ? contextMode : 'question_aware',
      });

      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsg.id ? { ...m, events, context_snapshot, loading: false } : m
        )
      );
    } catch (err: unknown) {
      const errorText = err instanceof Error ? err.message : 'Unknown error';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsg.id
            ? { ...m, events: [{ event_type: 'error', error: errorText }], loading: false }
            : m
        )
      );
    } finally {
      setLoading(false);
    }
  }, [agentId, role, contextMode]);

  const isAgentless = !agentId;

  const handleCreateAgent = async () => {
    if (!newAgentId.trim()) return;
    setCreating(true);
    try {
      await createAgent({
        agent_id: newAgentId.trim(),
        description: newAgentDesc.trim(),
        role: role || undefined,
      });
      setAgentId(newAgentId.trim());
      setShowCreateDialog(false);
      setNewAgentId('');
      setNewAgentDesc('');
    } catch (err) {
      console.error('Failed to create agent:', err);
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border)] bg-[var(--bg-surface)]">
        <div className="flex items-center gap-4">
          <h1 className="text-lg font-semibold text-[var(--text-primary)]">Chat</h1>
          <AgentSelector
            selected={agentId}
            onSelect={setAgentId}
            onCreateNew={() => setShowCreateDialog(true)}
          />
        </div>
        <div className="flex items-center gap-2">
          {isAgentless ? (
            <span className="text-xs px-2 py-1 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
              Ad-hoc — context built per question
            </span>
          ) : (
            <select
              value={contextMode}
              onChange={(e) => setContextMode(e.target.value as ContextMode)}
              className="text-xs bg-[var(--bg-card)] border border-[var(--border)] rounded px-2 py-1 text-[var(--text-secondary)]"
              title="Context injection mode"
            >
              <option value="none">Published context only</option>
              <option value="role_personalized">+ Role personalized</option>
              <option value="question_aware">+ Question aware</option>
            </select>
          )}
          {agentId && (
            <button
              onClick={() => setShowInspector(!showInspector)}
              className={`p-1.5 rounded-lg transition-colors ${
                showInspector
                  ? 'bg-blue-500/10 text-blue-500'
                  : 'text-[var(--text-muted)] hover:bg-[var(--bg-card)] hover:text-[var(--text-primary)]'
              }`}
              title="Inspect agent context"
            >
              <Info size={16} />
            </button>
          )}
        </div>
      </div>

      {/* Chat area */}
      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1 flex flex-col">
          <ChatThread messages={messages} />
          <ChatInput
            onSend={handleSend}
            disabled={loading}
            placeholder={
              isAgentless
                ? 'Ask a question (ad-hoc mode — context built per question)...'
                : undefined
            }
          />
        </div>
      </div>

      {/* Context Inspector */}
      <ContextInspector
        agentId={agentId}
        open={showInspector}
        onClose={() => setShowInspector(false)}
      />

      {/* Create Agent Dialog */}
      {showCreateDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-[var(--bg-surface)] border border-[var(--border)] rounded-xl p-6 w-96 shadow-2xl">
            <h2 className="text-lg font-semibold text-[var(--text-primary)] mb-4">Create Agent</h2>
            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">Agent ID</label>
                <input
                  value={newAgentId}
                  onChange={(e) => setNewAgentId(e.target.value)}
                  placeholder="e.g., saas-analytics"
                  className="w-full px-3 py-2 text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-blue-500/50"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1">Description</label>
                <input
                  value={newAgentDesc}
                  onChange={(e) => setNewAgentDesc(e.target.value)}
                  placeholder="e.g., SaaS revenue and churn analytics"
                  className="w-full px-3 py-2 text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-blue-500/50"
                />
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                The agent will be created with knowledge graph context:
                table descriptions, glossary terms, relationships, and example queries.
                {role && ` Context will be filtered for the ${role} role.`}
              </div>
            </div>
            <div className="flex justify-end gap-2 mt-4">
              <button
                onClick={() => setShowCreateDialog(false)}
                className="px-3 py-1.5 text-sm rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)]"
              >
                Cancel
              </button>
              <button
                onClick={handleCreateAgent}
                disabled={creating || !newAgentId.trim()}
                className="px-3 py-1.5 text-sm rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50"
              >
                {creating ? 'Creating...' : 'Create'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
