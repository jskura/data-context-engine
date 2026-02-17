import { useState } from 'react';
import { MCP_SERVERS, getToolsForServer } from '../../lib/mcp-catalog.ts';

interface Props {
  onToolSelect: (toolId: string) => void;
}

const SERVER_COLORS: Record<string, string> = {
  'kg-discovery': '#3B82F6',
  'kg-lineage': '#F59E0B',
  'kg-context': '#8B5CF6',
  'kg-governance': '#10B981',
};

export default function ServerCatalog({ onToolSelect }: Props) {
  const [expandedServer, setExpandedServer] = useState<string | null>(null);

  return (
    <div className="space-y-6">
      {/* Server grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {MCP_SERVERS.map(server => {
          const color = SERVER_COLORS[server.id] || '#64748B';
          const tools = getToolsForServer(server.id);
          const expanded = expandedServer === server.id;

          return (
            <div
              key={server.id}
              className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden"
            >
              {/* Server header */}
              <button
                onClick={() => setExpandedServer(expanded ? null : server.id)}
                className="w-full text-left p-4 hover:bg-[var(--bg-card)] transition-colors"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span
                        className="inline-block w-2.5 h-2.5 rounded-full flex-shrink-0"
                        style={{ backgroundColor: color }}
                      />
                      <h3 className="font-semibold text-[var(--text-primary)] truncate">
                        {server.name}
                      </h3>
                    </div>
                    <p className="text-xs text-[var(--text-muted)] mt-1 line-clamp-2">
                      {server.description}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <span className="text-xs font-medium text-[var(--text-secondary)] bg-[var(--bg-card)] px-2 py-0.5 rounded">
                      {server.toolCount} tools
                    </span>
                    <svg
                      className={`w-4 h-4 text-[var(--text-muted)] transition-transform ${expanded ? 'rotate-180' : ''}`}
                      fill="none" viewBox="0 0 24 24" stroke="currentColor"
                    >
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                    </svg>
                  </div>
                </div>
                <div className="flex items-center gap-3 mt-2 text-[10px] text-[var(--text-muted)]">
                  <span>Transport: {server.transport}</span>
                  <span>ID: {server.id}</span>
                </div>
              </button>

              {/* Tool list */}
              {expanded && (
                <div className="border-t border-[var(--border)]">
                  {tools.map((tool, i) => (
                    <button
                      key={tool.id}
                      onClick={() => onToolSelect(tool.id)}
                      className={`w-full text-left px-4 py-2.5 hover:bg-blue-500/5 transition-colors flex items-center justify-between gap-2 ${
                        i > 0 ? 'border-t border-[var(--border)]' : ''
                      }`}
                    >
                      <div className="min-w-0">
                        <code className="text-xs font-mono text-[var(--text-primary)]">
                          {tool.name}
                        </code>
                        <p className="text-[11px] text-[var(--text-muted)] truncate mt-0.5">
                          {tool.description}
                        </p>
                      </div>
                      <span className="text-[10px] text-blue-500 flex-shrink-0 font-medium">
                        Try &rarr;
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Servers', value: '4', color: '#64748B' },
          { label: 'Tools', value: '23', color: '#3B82F6' },
          { label: 'Resources', value: '12', color: '#8B5CF6' },
          { label: 'Prompts', value: '6', color: '#10B981' },
        ].map(s => (
          <div
            key={s.label}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 text-center"
          >
            <div className="text-2xl font-bold" style={{ color: s.color }}>{s.value}</div>
            <div className="text-xs text-[var(--text-muted)] mt-1">{s.label}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
