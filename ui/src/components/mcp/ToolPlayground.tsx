import { useState, useEffect, useCallback } from 'react';
import { MCP_TOOLS, MCP_SERVERS, executeToolApi, type McpTool, type McpToolParam } from '../../lib/mcp-catalog.ts';

interface Props {
  initialToolId: string | null;
}

/** Regex-based JSON syntax coloring */
function JsonViewer({ data }: { data: unknown }) {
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
    <pre className="text-xs font-mono overflow-auto max-h-[500px] p-4 rounded-lg bg-[var(--bg-card)] border border-[var(--border)]">
      {lines.map((line, i) => (
        <div key={i} dangerouslySetInnerHTML={{ __html: colorize(line) }} />
      ))}
    </pre>
  );
}

function ParamInput({
  param,
  value,
  onChange,
}: {
  param: McpToolParam;
  value: string;
  onChange: (val: string) => void;
}) {
  if (param.type === 'boolean') {
    return (
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={value === 'true'}
          onChange={(e) => onChange(String(e.target.checked))}
          className="rounded border-[var(--border)] bg-[var(--bg-card)]"
        />
        <span className="text-xs text-[var(--text-secondary)]">{param.description}</span>
      </label>
    );
  }

  if (param.options) {
    return (
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full px-3 py-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
      >
        <option value="">-- select --</option>
        {param.options.map(opt => (
          <option key={opt} value={opt}>{opt}</option>
        ))}
      </select>
    );
  }

  return (
    <input
      type={param.type === 'number' ? 'number' : 'text'}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={param.default !== undefined ? `Default: ${param.default}` : param.description}
      className="w-full px-3 py-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-1 focus:ring-blue-500"
    />
  );
}

export default function ToolPlayground({ initialToolId }: Props) {
  const [selectedToolId, setSelectedToolId] = useState<string>(initialToolId || '');
  const [paramValues, setParamValues] = useState<Record<string, string>>({});
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<{ data: unknown; durationMs: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedTool: McpTool | undefined = MCP_TOOLS.find(t => t.id === selectedToolId);

  // When tool selection changes, reset params to defaults
  useEffect(() => {
    if (!selectedTool) {
      setParamValues({});
      return;
    }
    const defaults: Record<string, string> = {};
    for (const p of selectedTool.params) {
      if (p.default !== undefined) {
        defaults[p.name] = String(p.default);
      }
    }
    setParamValues(defaults);
    setResult(null);
    setError(null);
  }, [selectedToolId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Sync initialToolId changes from parent
  useEffect(() => {
    if (initialToolId) setSelectedToolId(initialToolId);
  }, [initialToolId]);

  const handleRun = useCallback(async () => {
    if (!selectedTool) return;
    setRunning(true);
    setError(null);
    setResult(null);

    // Build params: convert types, omit empties
    const params: Record<string, unknown> = {};
    for (const p of selectedTool.params) {
      const raw = paramValues[p.name];
      if (raw === undefined || raw === '') continue;
      if (p.type === 'boolean') {
        params[p.name] = raw === 'true';
      } else if (p.type === 'number') {
        params[p.name] = Number(raw);
      } else {
        params[p.name] = raw;
      }
    }

    try {
      const res = await executeToolApi(selectedTool.id, params);
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(false);
    }
  }, [selectedTool, paramValues]);

  // Group tools by server for the picker
  const groupedOptions = MCP_SERVERS.map(s => ({
    label: s.name,
    tools: MCP_TOOLS.filter(t => t.server === s.id),
  }));

  return (
    <div className="space-y-4">
      {/* Tool picker */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="flex-1">
          <label className="block text-xs font-medium text-[var(--text-muted)] mb-1">Tool</label>
          <select
            value={selectedToolId}
            onChange={(e) => setSelectedToolId(e.target.value)}
            className="w-full px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-sm text-[var(--text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            <option value="">Select a tool...</option>
            {groupedOptions.map(g => (
              <optgroup key={g.label} label={g.label}>
                {g.tools.map(t => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>
      </div>

      {/* Tool description */}
      {selectedTool && (
        <p className="text-sm text-[var(--text-secondary)]">{selectedTool.description}</p>
      )}

      {/* Param form */}
      {selectedTool && selectedTool.params.length > 0 && (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 space-y-3">
          <h3 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wider">Parameters</h3>
          <div className="grid gap-3">
            {selectedTool.params.map(p => (
              <div key={p.name} className="grid grid-cols-[140px_1fr] gap-2 items-start">
                <label className="text-xs font-mono text-[var(--text-secondary)] pt-2 truncate" title={p.name}>
                  {p.name}
                  {p.required && <span className="text-red-400 ml-0.5">*</span>}
                </label>
                <ParamInput
                  param={p}
                  value={paramValues[p.name] || ''}
                  onChange={(val) => setParamValues(prev => ({ ...prev, [p.name]: val }))}
                />
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Run button */}
      {selectedTool && (
        <button
          onClick={handleRun}
          disabled={running}
          className={`px-6 py-2 rounded-lg text-sm font-medium transition-colors ${
            running
              ? 'bg-blue-500/50 text-white cursor-wait'
              : 'bg-blue-500 text-white hover:bg-blue-600'
          }`}
        >
          {running ? 'Running...' : 'Run'}
        </button>
      )}

      {/* Error */}
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {/* Result */}
      {result && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wider">Response</h3>
            <span className="text-xs text-[var(--text-muted)]">{result.durationMs}ms</span>
          </div>
          <JsonViewer data={result.data} />
        </div>
      )}

      {/* Empty state */}
      {!selectedTool && (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-12 text-center text-[var(--text-muted)]">
          <p className="text-lg">Select a tool to get started</p>
          <p className="text-sm mt-2">Choose from 23 MCP tools across 4 servers, then configure parameters and run.</p>
        </div>
      )}
    </div>
  );
}
