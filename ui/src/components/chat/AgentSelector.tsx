import { useState, useEffect } from 'react';
import { Bot, RefreshCw, Plus } from 'lucide-react';
import { listAgents, type Agent } from '../../api/conversationalAnalytics.ts';

interface Props {
  selected: string;
  onSelect: (agentId: string) => void;
  onCreateNew: () => void;
}

export default function AgentSelector({ selected, onSelect, onCreateNew }: Props) {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [loading, setLoading] = useState(false);

  const refresh = () => {
    setLoading(true);
    listAgents()
      .then(setAgents)
      .catch(() => setAgents([]))
      .finally(() => setLoading(false));
  };

  useEffect(() => { refresh(); }, []);

  return (
    <div className="flex items-center gap-2">
      <Bot size={16} className="text-[var(--text-muted)] shrink-0" />
      <select
        value={selected}
        onChange={(e) => onSelect(e.target.value)}
        className="text-sm bg-[var(--bg-card)] border border-[var(--border)] rounded-lg px-2 py-1.5 text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-blue-500/50"
      >
        <option value="">Ad-hoc (no agent)</option>
        {agents.map((a) => (
          <option key={a.agent_id} value={a.agent_id}>
            {a.agent_id} {a.description ? `— ${a.description}` : ''}
          </option>
        ))}
      </select>
      <button
        onClick={refresh}
        disabled={loading}
        className="p-1.5 rounded-lg hover:bg-[var(--bg-card)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors disabled:opacity-50"
        title="Refresh agents"
      >
        <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
      </button>
      <button
        onClick={onCreateNew}
        className="flex items-center gap-1 text-xs px-2.5 py-1.5 rounded-lg bg-blue-600 text-white hover:bg-blue-700 transition-colors"
      >
        <Plus size={12} /> New Agent
      </button>
    </div>
  );
}
