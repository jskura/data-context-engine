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

interface DiagnosticData {
  tabId?: number;
  hasSql?: boolean;
  sqlLength?: number;
  tables?: string[];
  hasContext?: boolean;
  apiHealthy?: boolean;
  apiUrl?: string;
  panelPortsCount?: number;
  tabStatesCount?: number;
}

export default function App() {
  const [sql, setSql] = useState("");
  const [role, setRole] = useState<string>("data");
  const [context, setContext] = useState<BatchContextResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<ConnectionStatus>("online");
  const [searchResults, setSearchResults] =
    useState<UnifiedSearchResponse | null>(null);
  const [deepDiveTable, setDeepDiveTable] = useState<string | null>(null);
  const [showDiag, setShowDiag] = useState(false);
  const [diagnostics, setDiagnostics] = useState<DiagnosticData | null>(null);
  const [lastError, setLastError] = useState<string | null>(null);
  const [messageLog, setMessageLog] = useState<string[]>([]);
  const portRef = useRef<chrome.runtime.Port | null>(null);

  const addLog = useCallback((msg: string) => {
    setMessageLog((prev) => [...prev.slice(-19), `${new Date().toLocaleTimeString()}: ${msg}`]);
  }, []);

  useEffect(() => {
    // Load saved role
    chrome.storage.sync.get("role").then((data) => {
      if (data.role) setRole(data.role);
    });

    // Connect to service worker
    const port = chrome.runtime.connect({ name: "sidepanel" });
    portRef.current = port;
    addLog("Connected to service worker");

    port.onMessage.addListener((msg: ServiceWorkerMessage) => {
      addLog(`Received: ${msg.type}`);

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
          setStatus("offline");
          setLastError(msg.error);
          addLog(`Error: ${msg.error}`);
          break;
        case "SEARCH_RESULTS":
          setSearchResults(msg.results);
          setLoading(false);
          break;
        case "API_HEALTHY":
          setStatus("online");
          addLog("API is healthy");
          break;
        case "DIAGNOSTICS":
          setDiagnostics((msg as any).data);
          break;
      }
    });

    port.postMessage({ type: "PANEL_INIT" });
    return () => port.disconnect();
  }, [addLog]);

  const handleRoleChange = useCallback((newRole: string) => {
    setRole(newRole);
    chrome.storage.sync.set({ role: newRole });
  }, []);

  const handleInsertSQL = useCallback((text: string) => {
    portRef.current?.postMessage({ type: "INSERT_SQL", text });
  }, []);

  const handleSearch = useCallback(
    (query: string) => {
      if (!query.trim()) {
        setSearchResults(null);
        return;
      }
      setLoading(true);
      portRef.current?.postMessage({ type: "SEARCH", query, role });
    },
    [role]
  );

  const handleDeepDive = useCallback((tableName: string) => {
    setDeepDiveTable(tableName);
  }, []);

  const handleRefreshDiag = useCallback(() => {
    portRef.current?.postMessage({ type: "GET_DIAGNOSTICS" });
  }, []);

  const [manualSql, setManualSql] = useState("");
  const handleManualSubmit = useCallback(async () => {
    if (!manualSql.trim()) return;
    addLog(`Manual SQL submitted: ${manualSql.slice(0, 60)}`);

    // Parse tables locally with same regex as service worker
    const TABLE_RE = /(?:FROM|JOIN)\s+`?([a-zA-Z0-9_](?:[a-zA-Z0-9_.-]*[a-zA-Z0-9_])?)`?/gi;
    const tables: string[] = [];
    let m: RegExpExecArray | null;
    while ((m = TABLE_RE.exec(manualSql)) !== null) tables.push(m[1]);
    const unique = [...new Set(tables)];
    addLog(`Parsed tables: [${unique.join(", ")}]`);

    if (unique.length === 0) {
      addLog("No tables found — use FROM or JOIN");
      return;
    }

    // Call API directly from panel (bypass service worker)
    const apiUrl = diagnostics?.apiUrl || "http://127.0.0.1:8000";
    setLoading(true);
    const newContext: BatchContextResult = { tables: {}, took_ms: 0 };

    for (const table of unique) {
      const shortName = table.split(".").pop()!;
      try {
        addLog(`Fetching: ${shortName}...`);
        const res = await fetch(`${apiUrl}/api/v1/fast/batch`, {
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
        if (!res.ok) {
          addLog(`API error ${res.status} for ${shortName}`);
          continue;
        }
        const data = await res.json();
        addLog(`Got context for ${shortName}: ${data.table?.results?.length ?? 0} results`);
        newContext.tables[shortName] = data;
        newContext.took_ms += data.took_ms ?? 0;
      } catch (err) {
        addLog(`Fetch error for ${shortName}: ${err}`);
      }
    }

    if (Object.keys(newContext.tables).length > 0) {
      setContext(newContext);
      setSql(manualSql);
      setStatus("online");
      addLog(`Context loaded: ${Object.keys(newContext.tables).length} tables`);
    } else {
      addLog("No context returned from API");
    }
    setLoading(false);
  }, [manualSql, addLog, diagnostics?.apiUrl, role]);

  // Collect all joins from all tables
  const allJoins = context
    ? Object.values(context.tables).flatMap((t) => t.joins?.joins ?? [])
    : [];

  // Collect warnings from columns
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
            onClick={() => { setShowDiag(!showDiag); if (!showDiag) handleRefreshDiag(); }}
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
          <div className="flex justify-between items-center mb-1">
            <span className="font-bold text-[11px]">Diagnostics</span>
            <button
              onClick={handleRefreshDiag}
              className="text-blue-500 hover:text-blue-700"
            >
              Refresh
            </button>
          </div>
          <div>Status: <span className={status === "online" ? "text-green-600" : "text-red-600"}>{status}</span></div>
          <div>SQL detected: {sql ? `${sql.length} chars` : "none"}</div>
          {sql && <div className="truncate text-gray-400">SQL: {sql.slice(0, 80)}...</div>}
          {lastError && <div className="text-red-500">Last error: {lastError}</div>}
          {diagnostics && (
            <>
              <div>Tab ID: {diagnostics.tabId}</div>
              <div>API URL: {diagnostics.apiUrl}</div>
              <div>API healthy: <span className={diagnostics.apiHealthy ? "text-green-600" : "text-red-600"}>{String(diagnostics.apiHealthy)}</span></div>
              <div>Tables in state: [{diagnostics.tables?.join(", ")}]</div>
              <div>Has context: {String(diagnostics.hasContext)}</div>
            </>
          )}
          <div className="mt-1 font-bold">Test SQL manually (calls API directly):</div>
          <textarea
            value={manualSql}
            onChange={(e) => setManualSql(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleManualSubmit(); } }}
            placeholder="SELECT * FROM customers"
            className="w-full text-[10px] font-mono p-1 border border-gray-300 rounded mt-0.5 h-[40px] resize-none"
          />
          <button
            onClick={() => handleManualSubmit()}
            className="text-[11px] bg-blue-500 text-white px-3 py-1 rounded hover:bg-blue-600 mt-0.5 font-medium"
          >
            Submit SQL
          </button>
          <div className="mt-1 font-bold">Message log:</div>
          <div className="max-h-[100px] overflow-y-auto">
            {messageLog.map((m, i) => (
              <div key={i} className="text-[9px] text-gray-500">{m}</div>
            ))}
          </div>
        </div>
      )}

      {/* Search */}
      <div className="px-3 py-2 border-b border-gray-100">
        <SearchBox onSearch={handleSearch} />
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
        {/* Loading indicator */}
        {loading && <SkeletonCard />}

        {/* Search results */}
        {searchResults && (
          <section>
            <h3 className="text-[11px] font-medium text-gray-500 uppercase tracking-wide mb-1">
              Search Results ({searchResults.total_found})
            </h3>
            {searchResults.results
              .filter(
                (r) =>
                  r.entity_type === "glossary_term" ||
                  r.entity_type === "business_term"
              )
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
              .filter(
                (r) =>
                  r.entity_type !== "glossary_term" &&
                  r.entity_type !== "business_term"
              )
              .map((r) => (
                <div
                  key={r.entity_id ?? r.id ?? r.name}
                  className="p-2 bg-white rounded border border-gray-200 mb-1 hover:border-blue-300 cursor-pointer transition-colors"
                  onClick={() => handleInsertSQL(r.name)}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-[13px] text-gray-900">
                      {r.name}
                    </span>
                    <ConfidenceDot confidence={r.confidence} />
                  </div>
                  {r.description && (
                    <p className="text-[12px] text-gray-500 truncate mt-0.5">
                      {r.description}
                    </p>
                  )}
                </div>
              ))}
            <p className="text-[11px] text-gray-400 mt-1">
              {searchResults.total_found} results in {searchResults.took_ms}ms
            </p>
          </section>
        )}

        {/* Active tables */}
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
                      entity_id: name,
                      name,
                      description: null,
                      confidence: 0.7,
                      match_type: "contains" as const,
                      schema_name: null,
                      dataset_name: null,
                    }
                  }
                  columns={tableData.columns?.suggestions ?? []}
                  onDeepDive={() => handleDeepDive(name)}
                />
              ))}
            </section>

            {/* Join suggestions */}
            {allJoins.length > 0 && (
              <section>
                <h3 className="text-[11px] font-medium text-gray-500 uppercase tracking-wide mb-1">
                  Suggested Joins
                </h3>
                {allJoins.map((join, i) => (
                  <JoinSuggestion
                    key={i}
                    join={join}
                    onInsert={handleInsertSQL}
                  />
                ))}
              </section>
            )}

            {/* Warnings */}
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
              Start typing SQL with FROM or JOIN clauses to see table context
            </p>
            <p className="text-[11px] mt-2 text-gray-300">
              e.g. SELECT * FROM my_dataset.my_table
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

// Helper component used inline
function ConfidenceDot({ confidence }: { confidence: number }) {
  const color =
    confidence >= 0.9
      ? "bg-green-600"
      : confidence >= 0.7
        ? "bg-yellow-600"
        : "bg-gray-400";
  return (
    <span
      className={`inline-block w-2 h-2 rounded-full ${color}`}
      title={`Confidence: ${(confidence * 100).toFixed(0)}%`}
    />
  );
}
