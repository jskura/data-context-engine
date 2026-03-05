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

export default function App() {
  const [sql, setSql] = useState("");
  const [role, setRole] = useState<string>("data");
  const [context, setContext] = useState<BatchContextResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<ConnectionStatus>("online");
  const [searchResults, setSearchResults] =
    useState<UnifiedSearchResponse | null>(null);
  const [deepDiveTable, setDeepDiveTable] = useState<string | null>(null);
  const portRef = useRef<chrome.runtime.Port | null>(null);

  useEffect(() => {
    // Load saved role
    chrome.storage.sync.get("role").then((data) => {
      if (data.role) setRole(data.role);
    });

    // Connect to service worker
    const port = chrome.runtime.connect({ name: "sidepanel" });
    portRef.current = port;

    port.onMessage.addListener((msg: ServiceWorkerMessage) => {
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
          break;
        case "SEARCH_RESULTS":
          setSearchResults(msg.results);
          setLoading(false);
          break;
      }
    });

    port.postMessage({ type: "PANEL_INIT" });
    return () => port.disconnect();
  }, []);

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
        <RoleSelector value={role} onChange={handleRoleChange} />
      </header>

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
              Start typing SQL to see table context and suggestions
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
