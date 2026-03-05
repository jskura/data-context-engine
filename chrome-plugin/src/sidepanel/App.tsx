import { useState, useEffect, useRef, useCallback } from "react";
import type {
  BatchContextResult,
  UnifiedSearchResponse,
  ServiceWorkerMessage,
} from "../shared/types";
import { StatusIndicator } from "./components/StatusIndicator";
import { RoleSelector } from "./components/RoleSelector";
import { SearchBox } from "./components/SearchBox";
import { TableCard } from "./components/TableCard";
import { JoinSuggestion } from "./components/JoinSuggestion";
import { MetricCard } from "./components/MetricCard";
import { WarningBanner } from "./components/WarningBanner";
import { SkeletonCard } from "./components/SkeletonCard";
import { DeepDivePanel } from "./components/DeepDivePanel";

type ConnectionStatus = "online" | "stale" | "offline";

const API_URL = "http://127.0.0.1:8000";
const API_PREFIX = "/api/v1";

export default function App() {
  const [sql, setSql] = useState("");
  const [role, setRole] = useState<string>("data");
  const [context, setContext] = useState<BatchContextResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<ConnectionStatus>("stale");
  const [searchResults, setSearchResults] =
    useState<UnifiedSearchResponse | null>(null);
  const [deepDiveTable, setDeepDiveTable] = useState<string | null>(null);
  const [showDiag, setShowDiag] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);
  const [messageLog, setMessageLog] = useState<string[]>([]);
  const [manualSql, setManualSql] = useState("");
  const [apiUrl, setApiUrl] = useState(API_URL);
  const portRef = useRef<chrome.runtime.Port | null>(null);

  const addLog = useCallback((msg: string) => {
    setMessageLog((prev) => [...prev.slice(-29), `${new Date().toLocaleTimeString()}: ${msg}`]);
  }, []);

  // Safe port message sender — never throws
  const sendPort = useCallback((msg: Record<string, any>) => {
    try {
      portRef.current?.postMessage(msg);
    } catch {
      // Port disconnected — ignore, panel still works via direct API calls
    }
  }, []);

  // Connect/reconnect to service worker
  const connectPort = useCallback(() => {
    try {
      const port = chrome.runtime.connect({ name: "sidepanel" });
      portRef.current = port;

      port.onMessage.addListener((msg: ServiceWorkerMessage) => {
        addLog(`SW: ${msg.type}`);
        switch (msg.type) {
          case "SQL_CHANGED":
            setSql(msg.sql);
            setStatus("online");
            break;
          case "CONTEXT_LOADING":
            setLoading(true);
            break;
          case "CONTEXT_READY":
            setContext(msg.context);
            setLoading(false);
            setStatus("online");
            break;
          case "CONTEXT_ERROR":
            setLoading(false);
            setLastError((msg as any).error);
            break;
          case "SEARCH_RESULTS":
            setSearchResults((msg as any).results);
            setLoading(false);
            break;
          case "API_HEALTHY":
            setStatus("online");
            addLog("API healthy via SW");
            break;
        }
      });

      port.onDisconnect.addListener(() => {
        addLog("SW port disconnected");
        portRef.current = null;
        // Auto-reconnect after 2s
        setTimeout(() => {
          addLog("Reconnecting to SW...");
          connectPort();
        }, 2000);
      });

      port.postMessage({ type: "PANEL_INIT" });
      addLog("Connected to SW");
    } catch (err) {
      addLog(`SW connect failed: ${err}`);
      portRef.current = null;
    }
  }, [addLog]);

  // --- Direct API helpers (bypass service worker entirely) ---

  const apiFetch = useCallback(async (path: string, options?: RequestInit) => {
    const url = `${apiUrl}${API_PREFIX}${path}`;
    const res = await fetch(url, options);
    if (res.status === 307) {
      const redirect = res.headers.get("Location");
      if (redirect) {
        const res2 = await fetch(redirect, options);
        if (!res2.ok) throw new Error(`HTTP ${res2.status}`);
        return res2.json();
      }
    }
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }, [apiUrl]);

  const apiHealthCheck = useCallback(async () => {
    try {
      const data = await apiFetch("/health");
      setStatus(data.status === "healthy" ? "online" : "stale");
      addLog(`API: ${data.status}`);
      return true;
    } catch (err) {
      setStatus("offline");
      setLastError(`API unreachable: ${err}`);
      addLog(`API health failed: ${err}`);
      return false;
    }
  }, [apiFetch, addLog]);

  // --- Init ---
  useEffect(() => {
    chrome.storage.sync.get(["role", "apiUrl"]).then((data) => {
      if (data.role) setRole(data.role);
      if (data.apiUrl) setApiUrl(data.apiUrl);
    });

    connectPort();
    apiHealthCheck();

    return () => {
      try { portRef.current?.disconnect(); } catch { /* ignore */ }
    };
  }, [connectPort, apiHealthCheck]);

  // --- Handlers ---

  const handleRoleChange = useCallback((newRole: string) => {
    setRole(newRole);
    chrome.storage.sync.set({ role: newRole });
  }, []);

  const handleInsertSQL = useCallback((text: string) => {
    sendPort({ type: "INSERT_SQL", text });
  }, [sendPort]);

  const handleSearch = useCallback(
    async (query: string) => {
      if (!query.trim()) {
        setSearchResults(null);
        return;
      }
      setLoading(true);
      try {
        const params = new URLSearchParams({ q: query });
        if (role) params.set("user_role", role);
        const results = await apiFetch(`/fast/search?${params}`);
        setSearchResults(results);
        addLog(`Search: ${results.total_found} results`);
      } catch (err) {
        addLog(`Search error: ${err}`);
        setLastError(String(err));
      }
      setLoading(false);
    },
    [role, apiFetch, addLog]
  );

  const handleDeepDive = useCallback((tableName: string) => {
    setDeepDiveTable(tableName);
  }, []);

  const handleManualSubmit = useCallback(async () => {
    if (!manualSql.trim()) return;
    addLog(`SQL: ${manualSql.slice(0, 60)}`);

    const TABLE_RE = /(?:FROM|JOIN)\s+`?([a-zA-Z0-9_](?:[a-zA-Z0-9_.-]*[a-zA-Z0-9_])?)`?/gi;
    const tables: string[] = [];
    let m: RegExpExecArray | null;
    while ((m = TABLE_RE.exec(manualSql)) !== null) tables.push(m[1]);
    const unique = [...new Set(tables)];
    addLog(`Tables: [${unique.join(", ")}]`);

    if (unique.length === 0) {
      addLog("No tables found — need FROM or JOIN");
      return;
    }

    setLoading(true);
    const newContext: BatchContextResult = { tables: {}, took_ms: 0 };

    for (const table of unique) {
      const shortName = table.split(".").pop()!;
      try {
        addLog(`Fetching: ${shortName}`);
        const data = await apiFetch("/fast/batch", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            table_name: shortName,
            include_joins: true,
            include_columns: true,
            user_role: role,
            limit_joins: 10,
            limit_columns: 20,
          }),
        });
        addLog(`${shortName}: ${data.table?.results?.length ?? 0} results`);
        newContext.tables[shortName] = data;
        newContext.took_ms += data.took_ms ?? 0;
      } catch (err) {
        addLog(`Error ${shortName}: ${err}`);
      }
    }

    if (Object.keys(newContext.tables).length > 0) {
      setContext(newContext);
      setSql(manualSql);
      setStatus("online");
      addLog(`Loaded ${Object.keys(newContext.tables).length} tables`);
    } else {
      addLog("No context returned");
    }
    setLoading(false);
  }, [manualSql, addLog, apiFetch, role]);

  // --- Derived data ---

  const allJoins = context
    ? Object.values(context.tables).flatMap((t) => t.joins?.joins ?? [])
    : [];

  const warnings: string[] = [];
  if (context) {
    for (const tableData of Object.values(context.tables)) {
      for (const col of tableData.columns?.suggestions ?? []) {
        if (
          col.name.toLowerCase().includes("email") ||
          col.name.toLowerCase().includes("phone") ||
          col.name.toLowerCase().includes("ssn")
        ) {
          warnings.push(`${col.table_name}.${col.name} may contain PII`);
        }
      }
    }
  }

  // --- Render ---

  if (deepDiveTable && context?.tables[deepDiveTable]) {
    return (
      <DeepDivePanel
        tableName={deepDiveTable}
        tableData={context.tables[deepDiveTable]}
        onBack={() => setDeepDiveTable(null)}
        onInsert={handleInsertSQL}
      />
    );
  }

  return (
    <div className="h-screen flex flex-col bg-[#f8f9fa] text-sm">
      {/* Header */}
      <header className="px-3 py-2 bg-white border-b border-gray-200 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <StatusIndicator status={status} />
          <span className="font-semibold text-[14px] text-gray-900">
            SQL Context
          </span>
        </div>
        <div className="flex items-center gap-2">
          <RoleSelector value={role} onChange={handleRoleChange} />
          <button
            onClick={() => setShowDiag(!showDiag)}
            className="text-[10px] text-gray-400 hover:text-gray-600 px-1"
            title="Toggle diagnostics"
          >
            {showDiag ? "x" : "?"}
          </button>
        </div>
      </header>

      {/* Diagnostics panel */}
      {showDiag && (
        <div className="px-3 py-2 bg-gray-50 border-b border-gray-200 text-[10px] font-mono text-gray-600 space-y-0.5">
          <div className="font-bold text-[11px] mb-1">Diagnostics</div>
          <div>Status: <span className={status === "online" ? "text-green-600" : status === "offline" ? "text-red-600" : "text-yellow-600"}>{status}</span></div>
          <div>API: {apiUrl}</div>
          <div>SQL: {sql ? `${sql.length} chars` : "none"}</div>
          {lastError && <div className="text-red-500">Error: {lastError}</div>}

          <div className="mt-2 font-bold">Test SQL (direct API call):</div>
          <textarea
            value={manualSql}
            onChange={(e) => setManualSql(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleManualSubmit(); } }}
            placeholder="SELECT * FROM customers"
            className="w-full text-[10px] font-mono p-1.5 border border-gray-300 rounded mt-0.5 h-[48px] resize-none bg-white"
          />
          <div className="flex gap-2 mt-1">
            <button
              onClick={handleManualSubmit}
              className="text-[11px] bg-blue-500 text-white px-3 py-1 rounded hover:bg-blue-600 font-medium"
            >
              Fetch Context
            </button>
            <button
              onClick={apiHealthCheck}
              className="text-[11px] bg-gray-200 text-gray-700 px-3 py-1 rounded hover:bg-gray-300"
            >
              Check API
            </button>
          </div>

          <div className="mt-2 font-bold">Log:</div>
          <div className="max-h-[120px] overflow-y-auto bg-white border border-gray-200 rounded p-1">
            {messageLog.map((m, i) => (
              <div key={i} className="text-[9px] text-gray-500">{m}</div>
            ))}
            {messageLog.length === 0 && <div className="text-[9px] text-gray-300">No messages yet</div>}
          </div>
        </div>
      )}

      {/* Search */}
      <div className="px-3 py-2 border-b border-gray-100">
        <SearchBox onSearch={handleSearch} />
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
        {loading && <SkeletonCard />}

        {/* Search results */}
        {searchResults && (
          <section>
            <h3 className="text-[11px] font-medium text-gray-500 uppercase tracking-wide mb-1">
              Search Results ({searchResults.total_found})
            </h3>
            {searchResults.results
              .filter((r) => r.entity_type === "glossary_term" || r.entity_type === "business_term")
              .map((r) => (
                <MetricCard
                  key={r.entity_id ?? r.id ?? r.name}
                  term={r.name}
                  definition={r.definition ?? r.description ?? null}
                  sqlExpression={r.sql_expression ?? null}
                  confidence={r.confidence}
                  onCopy={handleInsertSQL}
                />
              ))}
            {searchResults.results
              .filter((r) => r.entity_type !== "glossary_term" && r.entity_type !== "business_term")
              .map((r) => (
                <div
                  key={r.entity_id ?? r.id ?? r.name}
                  className="p-2 bg-white rounded border border-gray-200 mb-1 hover:border-blue-300 cursor-pointer transition-colors"
                  onClick={() => handleInsertSQL(r.name)}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-[13px] text-gray-900">{r.name}</span>
                    <ConfidenceDot confidence={r.confidence} />
                  </div>
                  {r.description && (
                    <p className="text-[12px] text-gray-500 truncate mt-0.5">{r.description}</p>
                  )}
                </div>
              ))}
            <p className="text-[11px] text-gray-400 mt-1">
              {searchResults.total_found} results in {searchResults.took_ms}ms
            </p>
          </section>
        )}

        {/* Active tables from context */}
        {!searchResults && context && (
          <>
            <section>
              <h3 className="text-[11px] font-medium text-gray-500 uppercase tracking-wide mb-1">
                Active Tables ({Object.keys(context.tables).length})
              </h3>
              {Object.entries(context.tables).map(([name, tableData]) => (
                <TableCard
                  key={name}
                  table={
                    tableData.table.results[0] ?? {
                      entity_id: name, name,
                      description: null, confidence: 0.7,
                      match_type: "contains" as const,
                      schema_name: null, dataset_name: null,
                    }
                  }
                  columns={tableData.columns?.suggestions ?? []}
                  onDeepDive={() => handleDeepDive(name)}
                />
              ))}
            </section>

            {allJoins.length > 0 && (
              <section>
                <h3 className="text-[11px] font-medium text-gray-500 uppercase tracking-wide mb-1">
                  Suggested Joins
                </h3>
                {allJoins.map((join, i) => (
                  <JoinSuggestion key={i} join={join} onInsert={handleInsertSQL} />
                ))}
              </section>
            )}

            {warnings.map((w, i) => (
              <WarningBanner key={i} message={w} variant="pii" />
            ))}
          </>
        )}

        {/* Empty state */}
        {!searchResults && !context && !loading && (
          <div className="flex flex-col items-center justify-center h-full text-gray-400 text-center px-4">
            <p className="text-[13px] mb-1">No tables detected</p>
            <p className="text-[11px]">
              Click <strong>?</strong> above to test with manual SQL, or type a query in BQ Console
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

function ConfidenceDot({ confidence }: { confidence: number }) {
  const color =
    confidence >= 0.9 ? "bg-green-600"
    : confidence >= 0.7 ? "bg-yellow-600"
    : "bg-gray-400";
  return (
    <span
      className={`inline-block w-2 h-2 rounded-full ${color}`}
      title={`Confidence: ${(confidence * 100).toFixed(0)}%`}
    />
  );
}
