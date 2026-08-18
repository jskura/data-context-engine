import { useState } from 'react';
import { MCP_RESOURCES, type McpResource } from '../../lib/mcp-catalog.ts';
import client from '../../api/client.ts';

const CATEGORIES: McpResource['category'][] = ['Schema', 'Stats', 'Glossary', 'Config'];

const CATEGORY_COLORS: Record<string, string> = {
  Schema: '#3B82F6',
  Stats: '#F59E0B',
  Glossary: '#8B5CF6',
  Config: '#64748B',
};

function JsonPreview({ data }: { data: unknown }) {
  const json = JSON.stringify(data, null, 2);
  const lines = json.split('\n');

  const colorize = (line: string) => {
    return line
      .replace(/"([^"]+)":/g, '<span class="text-blue-400">"$1"</span>:')
      .replace(/: "([^"]*)"/g, ': <span class="text-emerald-400">"$1"</span>')
      .replace(/: (-?\d+\.?\d*)/g, ': <span class="text-amber-400">$1</span>')
      .replace(/: (true|false)/g, ': <span class="text-purple-400">$1</span>')
      .replace(/: (null)/g, ': <span class="text-red-400">$1</span>');
  };

  return (
    <pre className="text-xs font-mono overflow-auto max-h-[300px] p-3 rounded-lg bg-[var(--bg-card)] border border-[var(--border)]">
      {lines.map((line, i) => (
        <div key={i} dangerouslySetInnerHTML={{ __html: colorize(line) }} />
      ))}
    </pre>
  );
}

function ResourceRow({ resource }: { resource: McpResource }) {
  const [expanded, setExpanded] = useState(false);
  const [liveData, setLiveData] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleExpand = async () => {
    if (expanded) {
      setExpanded(false);
      return;
    }
    setExpanded(true);

    if (resource.dynamic && resource.apiPath && !liveData) {
      setLoading(true);
      setError(null);
      try {
        const resp = await client.get(resource.apiPath);
        setLiveData(resp.data);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to load');
      } finally {
        setLoading(false);
      }
    }
  };

  const previewData = resource.dynamic ? liveData : resource.staticData;

  return (
    <div className="border-b border-[var(--border)] last:border-b-0">
      <button
        onClick={handleExpand}
        className="w-full text-left px-4 py-3 hover:bg-[var(--bg-card)] transition-colors flex items-center gap-3"
      >
        <svg
          className={`w-3.5 h-3.5 text-[var(--text-muted)] transition-transform flex-shrink-0 ${expanded ? 'rotate-90' : ''}`}
          fill="none" viewBox="0 0 24 24" stroke="currentColor"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
        </svg>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <code className="text-xs font-mono text-[var(--text-primary)]">{resource.uri}</code>
            {resource.dynamic && (
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-500 border border-amber-500/20">
                live
              </span>
            )}
          </div>
          <p className="text-[11px] text-[var(--text-muted)] mt-0.5 truncate">{resource.description}</p>
        </div>
      </button>
      {expanded && (
        <div className="px-4 pb-4 pl-11">
          {loading && (
            <div className="text-xs text-[var(--text-muted)] py-2">Loading...</div>
          )}
          {error && (
            <div className="text-xs text-red-400 py-2">{error}</div>
          )}
          {previewData != null && <JsonPreview data={previewData} />}
          {!previewData && !loading && !error && (
            <div className="text-xs text-[var(--text-muted)] py-2">No data available</div>
          )}
        </div>
      )}
    </div>
  );
}

export default function ResourceBrowser() {
  return (
    <div className="space-y-4">
      {CATEGORIES.map(category => {
        const resources = MCP_RESOURCES.filter(r => r.category === category);
        const color = CATEGORY_COLORS[category];
        return (
          <div
            key={category}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden"
          >
            <div className="px-4 py-3 border-b border-[var(--border)] flex items-center gap-2">
              <span
                className="inline-block w-2 h-2 rounded-full"
                style={{ backgroundColor: color }}
              />
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">{category}</h3>
              <span className="text-xs text-[var(--text-muted)]">({resources.length})</span>
            </div>
            {resources.map(r => (
              <ResourceRow key={r.uri} resource={r} />
            ))}
          </div>
        );
      })}
    </div>
  );
}
