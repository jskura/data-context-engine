import { useState } from 'react';

function CopyBlock({ label, content }: { label: string; content: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(content).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-[var(--text-secondary)]">{label}</span>
        <button
          onClick={handleCopy}
          className="text-[11px] px-2 py-0.5 rounded border border-[var(--border)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-card)] transition-colors"
        >
          {copied ? 'Copied!' : 'Copy'}
        </button>
      </div>
      <pre className="text-xs font-mono p-3 rounded-lg bg-[var(--bg-card)] border border-[var(--border)] overflow-x-auto text-[var(--text-secondary)]">
        {content}
      </pre>
    </div>
  );
}

const CLAUDE_DESKTOP_CONFIG = `{
  "mcpServers": {
    "kg-discovery": {
      "command": "python",
      "args": ["-m", "knowledge_extraction.mcp.kg_discovery_server"],
      "env": {
        "GRAPH_API_BASE_URL": "http://localhost:8000"
      }
    },
    "kg-lineage": {
      "command": "python",
      "args": ["-m", "knowledge_extraction.mcp.kg_lineage_server"],
      "env": {
        "GRAPH_API_BASE_URL": "http://localhost:8000"
      }
    },
    "kg-context": {
      "command": "python",
      "args": ["-m", "knowledge_extraction.mcp.kg_context_server"],
      "env": {
        "GRAPH_API_BASE_URL": "http://localhost:8000"
      }
    },
    "kg-governance": {
      "command": "python",
      "args": ["-m", "knowledge_extraction.mcp.kg_governance_server"],
      "env": {
        "GRAPH_API_BASE_URL": "http://localhost:8000"
      }
    }
  }
}`;

const CLAUDE_CODE_CONFIG = `{
  "mcpServers": {
    "kg-discovery": {
      "command": "python",
      "args": ["-m", "knowledge_extraction.mcp.kg_discovery_server"]
    },
    "kg-lineage": {
      "command": "python",
      "args": ["-m", "knowledge_extraction.mcp.kg_lineage_server"]
    },
    "kg-context": {
      "command": "python",
      "args": ["-m", "knowledge_extraction.mcp.kg_context_server"]
    },
    "kg-governance": {
      "command": "python",
      "args": ["-m", "knowledge_extraction.mcp.kg_governance_server"]
    }
  }
}`;

const SERVERS = [
  { id: 'kg-discovery', tools: 6, description: 'Search, explore, browse entities' },
  { id: 'kg-lineage', tools: 5, description: 'Lineage, impact, paths, joins' },
  { id: 'kg-context', tools: 6, description: 'Context assembly, glossary, terms' },
  { id: 'kg-governance', tools: 6, description: 'Health, tags, patterns, export' },
];

export default function SetupGuide() {
  return (
    <div className="space-y-6 max-w-3xl">
      {/* Quick start */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-5 space-y-4">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Quick Start</h2>
        <ol className="space-y-3">
          {[
            {
              title: 'Start the Graph API',
              detail: 'The MCP servers connect to the Graph API at localhost:8000.',
              code: './scripts/start_api.sh --bg',
            },
            {
              title: 'Install MCP dependencies',
              detail: 'The MCP servers require the mcp[server] package.',
              code: 'pip install "mcp[server]"',
            },
            {
              title: 'Configure your MCP client',
              detail: 'Add the server config to Claude Desktop or Claude Code (see below).',
            },
            {
              title: 'Start using tools',
              detail: 'The AI agent can now call 23 tools to search, explore, and analyze the knowledge graph.',
            },
          ].map((step, i) => (
            <li key={i} className="flex gap-3">
              <span className="flex-shrink-0 w-6 h-6 rounded-full bg-blue-500 text-white flex items-center justify-center text-xs font-bold mt-0.5">
                {i + 1}
              </span>
              <div>
                <div className="text-sm font-medium text-[var(--text-primary)]">{step.title}</div>
                <div className="text-xs text-[var(--text-muted)] mt-0.5">{step.detail}</div>
                {step.code && (
                  <code className="inline-block mt-1.5 px-2 py-1 rounded bg-[var(--bg-card)] border border-[var(--border)] text-xs font-mono text-[var(--text-secondary)]">
                    {step.code}
                  </code>
                )}
              </div>
            </li>
          ))}
        </ol>
      </div>

      {/* Config snippets */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-5 space-y-4">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Configuration</h2>
        <CopyBlock
          label="Claude Desktop (~/.config/claude/claude_desktop_config.json)"
          content={CLAUDE_DESKTOP_CONFIG}
        />
        <CopyBlock
          label="Claude Code (.claude/settings.local.json)"
          content={CLAUDE_CODE_CONFIG}
        />
      </div>

      {/* Server table */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
        <div className="px-5 py-3 border-b border-[var(--border)]">
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Server Reference</h2>
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-left">
              <th className="px-5 py-2.5 text-xs font-medium text-[var(--text-muted)]">Server ID</th>
              <th className="px-5 py-2.5 text-xs font-medium text-[var(--text-muted)]">Tools</th>
              <th className="px-5 py-2.5 text-xs font-medium text-[var(--text-muted)]">Description</th>
              <th className="px-5 py-2.5 text-xs font-medium text-[var(--text-muted)]">Module</th>
            </tr>
          </thead>
          <tbody>
            {SERVERS.map(s => (
              <tr key={s.id} className="border-b border-[var(--border)] last:border-b-0">
                <td className="px-5 py-2.5">
                  <code className="text-xs font-mono text-[var(--text-primary)]">{s.id}</code>
                </td>
                <td className="px-5 py-2.5 text-xs text-[var(--text-secondary)]">{s.tools}</td>
                <td className="px-5 py-2.5 text-xs text-[var(--text-secondary)]">{s.description}</td>
                <td className="px-5 py-2.5">
                  <code className="text-[11px] font-mono text-[var(--text-muted)]">
                    knowledge_extraction.mcp.{s.id.replace(/-/g, '_')}_server
                  </code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Environment variables */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-5 space-y-3">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Environment Variables</h2>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-left">
              <th className="py-2 text-xs font-medium text-[var(--text-muted)]">Variable</th>
              <th className="py-2 text-xs font-medium text-[var(--text-muted)]">Default</th>
              <th className="py-2 text-xs font-medium text-[var(--text-muted)]">Description</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="py-2">
                <code className="text-xs font-mono text-[var(--text-primary)]">GRAPH_API_BASE_URL</code>
              </td>
              <td className="py-2 text-xs text-[var(--text-muted)]">http://localhost:8000</td>
              <td className="py-2 text-xs text-[var(--text-secondary)]">Graph API base URL for MCP server HTTP calls</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
