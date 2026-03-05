// Chrome extension service worker - orchestrates all background operations
import { ApiClient } from "./api-client";
import { CacheManager } from "./cache";
import { DebouncerManager } from "./debounce";
import { parseTables, shortName } from "./sql-parser";
import { DEBOUNCE_MS, CACHE_TTL_MS, CACHE_CLEANUP_INTERVAL_MIN } from "../shared/constants";
import type { BatchContextResult } from "../shared/types";

const LOG = "[BQ Context SW]";
const api = new ApiClient();
const cache = new CacheManager();
const debouncers = new DebouncerManager();

// --- Side panel setup ---
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
console.log(`${LOG} Service worker started`);

// Enable panel only on BigQuery Console tabs
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status !== "complete" || !tab.url) return;
  const isBQ = tab.url.includes("console.cloud.google.com/bigquery");
  console.log(`${LOG} Tab ${tabId} updated: isBQ=${isBQ}, url=${tab.url?.slice(0, 80)}`);
  await chrome.sidePanel.setOptions({
    tabId,
    path: "src/sidepanel/index.html",
    enabled: isBQ,
  });
});

// --- Per-tab state ---
interface TabState {
  sql: string;
  tables: string[];
  context: BatchContextResult | null;
}
const tabStates = new Map<number, TabState>();

// --- Long-lived port to side panel ---
const panelPorts = new Map<number, chrome.runtime.Port>();

chrome.runtime.onConnect.addListener((port) => {
  if (port.name !== "sidepanel") return;

  const tabId = port.sender?.tab?.id;
  console.log(`${LOG} Panel connected, sender tab=${tabId}`);

  port.onMessage.addListener(async (msg) => {
    const activeTabId = tabId ?? (await getActiveTabId());
    console.log(`${LOG} Panel message: ${msg.type}, activeTab=${activeTabId}`);
    if (!activeTabId) {
      console.warn(`${LOG} No active tab ID found`);
      return;
    }

    panelPorts.set(activeTabId, port);

    switch (msg.type) {
      case "PANEL_INIT": {
        await api.updateBaseUrl();
        const state = tabStates.get(activeTabId);
        console.log(`${LOG} PANEL_INIT: hasState=${!!state}, sql=${state?.sql?.length ?? 0} chars, hasContext=${!!state?.context}`);
        if (state) {
          port.postMessage({ type: "SQL_CHANGED", sql: state.sql });
          if (state.context) {
            port.postMessage({
              type: "CONTEXT_READY",
              context: state.context,
            });
          }
        }

        // Health check on init
        const healthy = await api.healthCheck();
        console.log(`${LOG} API health check: ${healthy}`);
        port.postMessage({
          type: healthy ? "API_HEALTHY" : "CONTEXT_ERROR",
          error: healthy ? undefined : "API not reachable at " + api.getBaseUrl(),
        });
        break;
      }
      case "SEARCH": {
        try {
          const results = await api.search(msg.query, msg.role);
          port.postMessage({ type: "SEARCH_RESULTS", results });
        } catch (err) {
          console.error(`${LOG} Search error:`, err);
          port.postMessage({
            type: "CONTEXT_ERROR",
            error: String(err),
          });
        }
        break;
      }
      case "DEEP_DIVE": {
        port.postMessage({ type: "CONTEXT_LOADING" });
        try {
          const context = await api.deepContext(msg.question, msg.role);
          port.postMessage({ type: "DEEP_CONTEXT_READY", context });
        } catch (err) {
          console.error(`${LOG} Deep dive error:`, err);
          port.postMessage({
            type: "CONTEXT_ERROR",
            error: String(err),
          });
        }
        break;
      }
      case "INSERT_SQL": {
        if (activeTabId) {
          await chrome.tabs.sendMessage(activeTabId, {
            type: "INSERT_SQL",
            text: msg.text,
            position: msg.position,
          });
        }
        break;
      }
      case "MANUAL_SQL": {
        // Simulate SQL_CHANGED from content script — for testing
        const manualSql = msg.sql ?? "";
        console.log(`${LOG} MANUAL_SQL received, length=${manualSql.length}`);
        const state = tabStates.get(activeTabId) ?? { sql: "", tables: [], context: null };
        state.sql = manualSql;
        tabStates.set(activeTabId, state);
        port.postMessage({ type: "SQL_CHANGED", sql: manualSql });

        // Parse and fetch context
        const manualTables = parseTables(manualSql);
        console.log(`${LOG} Manual SQL parsed tables: [${manualTables.join(", ")}]`);

        if (manualTables.length === 0) {
          port.postMessage({ type: "CONTEXT_ERROR", error: "No tables found in SQL. Use FROM or JOIN clauses." });
          break;
        }

        const manualRole = await getStoredRole();
        port.postMessage({ type: "CONTEXT_LOADING" });

        for (const table of manualTables) {
          const tableName = shortName(table);
          try {
            console.log(`${LOG} Manual: calling batch API for: ${tableName}`);
            const result = await api.batchTableContext(tableName, manualRole);
            console.log(`${LOG} Manual: batch result for ${tableName}:`, JSON.stringify(result).slice(0, 200));

            if (!state.context) {
              state.context = { tables: {}, took_ms: 0 };
            }
            state.context.tables[tableName] = result;
            state.context.took_ms += result.took_ms ?? 0;

            port.postMessage({ type: "CONTEXT_READY", context: state.context });
          } catch (err) {
            console.error(`${LOG} Manual: batch error for ${tableName}:`, err);
            port.postMessage({ type: "CONTEXT_ERROR", error: `${tableName}: ${err}` });
          }
        }
        state.tables = manualTables;
        break;
      }
      case "GET_DIAGNOSTICS": {
        const state = tabStates.get(activeTabId);
        const healthy = await api.healthCheck();
        port.postMessage({
          type: "DIAGNOSTICS",
          data: {
            tabId: activeTabId,
            hasSql: !!state?.sql,
            sqlLength: state?.sql?.length ?? 0,
            tables: state?.tables ?? [],
            hasContext: !!state?.context,
            apiHealthy: healthy,
            apiUrl: api.getBaseUrl(),
            panelPortsCount: panelPorts.size,
            tabStatesCount: tabStates.size,
          },
        });
        break;
      }
      case "FEEDBACK": {
        try {
          await api.submitFeedback(msg.entityId, msg.signal, msg.context);
        } catch {
          // Non-critical
        }
        break;
      }
    }
  });

  port.onDisconnect.addListener(() => {
    console.log(`${LOG} Panel disconnected`);
    for (const [tid, p] of panelPorts) {
      if (p === port) panelPorts.delete(tid);
    }
  });
});

// --- Handle SQL changes from content script ---

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type !== "SQL_CHANGED") return;

  const tabId = sender.tab?.id;
  if (!tabId) return;

  console.log(`${LOG} SQL_CHANGED from tab ${tabId}, sql length=${message.sql?.length ?? 0}`);

  const state: TabState = tabStates.get(tabId) ?? {
    sql: "",
    tables: [],
    context: null,
  };
  state.sql = message.sql;
  tabStates.set(tabId, state);

  // Forward SQL to panel
  const port = panelPorts.get(tabId);
  if (port) {
    port.postMessage({ type: "SQL_CHANGED", sql: message.sql });
    console.log(`${LOG} Forwarded SQL to panel`);
  } else {
    console.warn(`${LOG} No panel port for tab ${tabId}`);
  }

  // Debounced context fetch
  debouncers.debounce(tabId, DEBOUNCE_MS, async () => {
    const newTables = parseTables(message.sql);
    console.log(`${LOG} Parsed tables: [${newTables.join(", ")}]`);
    const addedTables = newTables.filter((t) => !state.tables.includes(t));
    state.tables = newTables;

    if (addedTables.length === 0 && state.context) {
      console.log(`${LOG} No new tables, skipping fetch`);
      return;
    }

    if (addedTables.length === 0 && newTables.length === 0) {
      console.log(`${LOG} No tables found in SQL`);
      return;
    }

    const role = await getStoredRole();
    console.log(`${LOG} Fetching context for ${addedTables.length} new tables, role=${role}`);

    for (const table of addedTables) {
      const tableName = shortName(table);
      const cacheKey = `batch:${tableName}:${role ?? "none"}`;
      let result = await cache.get<any>(cacheKey);

      if (!result) {
        panelPorts
          .get(tabId)
          ?.postMessage({ type: "CONTEXT_LOADING" });
        try {
          console.log(`${LOG} Calling batch API for table: ${tableName}`);
          result = await api.batchTableContext(tableName, role);
          console.log(`${LOG} Batch API response for ${tableName}:`, JSON.stringify(result).slice(0, 200));
          await cache.set(cacheKey, result, CACHE_TTL_MS);
        } catch (err) {
          console.error(`${LOG} Batch API error for ${tableName}:`, err);
          panelPorts
            .get(tabId)
            ?.postMessage({ type: "CONTEXT_ERROR", error: String(err) });
          continue;
        }
      }

      if (!state.context) {
        state.context = { tables: {}, took_ms: 0 };
      }
      state.context.tables[tableName] = result;
      state.context.took_ms += result.took_ms ?? 0;

      panelPorts
        .get(tabId)
        ?.postMessage({ type: "CONTEXT_READY", context: state.context });
    }
  });

  sendResponse({ received: true });
});

// --- Periodic cache cleanup ---
chrome.alarms.create("cache-cleanup", {
  periodInMinutes: CACHE_CLEANUP_INTERVAL_MIN,
});
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "cache-cleanup") cache.cleanup();
});

// --- Helpers ---
async function getActiveTabId(): Promise<number | undefined> {
  const [tab] = await chrome.tabs.query({
    active: true,
    currentWindow: true,
  });
  return tab?.id;
}

async function getStoredRole(): Promise<string | null> {
  const data = await chrome.storage.sync.get("role");
  return data.role ?? null;
}
