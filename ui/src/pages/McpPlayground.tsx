import { useState } from 'react';
import ServerCatalog from '../components/mcp/ServerCatalog.tsx';
import ToolPlayground from '../components/mcp/ToolPlayground.tsx';
import ResourceBrowser from '../components/mcp/ResourceBrowser.tsx';
import PromptGallery from '../components/mcp/PromptGallery.tsx';
import SetupGuide from '../components/mcp/SetupGuide.tsx';

type Tab = 'catalog' | 'tryit' | 'resources' | 'prompts' | 'setup';

const TABS: { key: Tab; label: string }[] = [
  { key: 'catalog', label: 'Catalog' },
  { key: 'tryit', label: 'Try It' },
  { key: 'resources', label: 'Resources' },
  { key: 'prompts', label: 'Prompts' },
  { key: 'setup', label: 'Setup' },
];

export default function McpPlayground() {
  const [tab, setTab] = useState<Tab>('catalog');
  const [selectedToolId, setSelectedToolId] = useState<string | null>(null);

  const handleToolSelect = (toolId: string) => {
    setSelectedToolId(toolId);
    setTab('tryit');
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[var(--text-primary)]">MCP Playground</h1>
          <p className="text-sm text-[var(--text-muted)] mt-1">
            4 servers &middot; 23 tools &middot; 12 resources &middot; 6 prompts
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-500 border border-emerald-500/20">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
            MCP Ready
          </span>
        </div>
      </div>

      {/* Tab bar */}
      <div className="flex gap-1 border-b border-[var(--border)]">
        {TABS.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t.key
                ? 'border-blue-500 text-blue-500'
                : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {tab === 'catalog' && <ServerCatalog onToolSelect={handleToolSelect} />}
      {tab === 'tryit' && <ToolPlayground initialToolId={selectedToolId} />}
      {tab === 'resources' && <ResourceBrowser />}
      {tab === 'prompts' && <PromptGallery />}
      {tab === 'setup' && <SetupGuide />}
    </div>
  );
}
