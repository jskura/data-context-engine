// Chrome extension service worker - orchestrates all background operations
import { ApiClient } from "./api-client";
import { CacheManager } from "./cache";
import { DebouncerManager } from "./debounce";
import { parseTables, shortName } from "./sql-parser";
import { DEBOUNCE_MS, CACHE_TTL_MS, CACHE_CLEANUP_INTERVAL_MIN } from "../shared/constants";
import type { BatchContextResult } from "../shared/types";

const api = new ApiClient();
const cache = new CacheManager();
const debouncers = new DebouncerManager();

// --- Side panel setup ---
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });

// Enable panel only on BigQuery Console tabs
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status !== "complete" || !tab.url) return;
  const isBQ = tab.url.includes("console.cloud.google.com/bigquery");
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

  port.onMessage.addListener(async (msg) => {
    const activeTabId = tabId ?? (await getActiveTabId());
    if (!activeTabId) return;

    panelPorts.set(activeTabId, port);

    switch (msg.type) {
      case "PANEL_INIT": {
        await api.updateBaseUrl();
        const state = tabStates.get(activeTabId);
        if (state) {
          port.postMessage({ type: "SQL_CHANGED", sql: state.sql });
          if (state.context) {
            port.postMessage({
              type: "CONTEXT_READY",
              context: state.context,
            });
          }
        }
        break;
      }
      case "SEARCH": {
        try {
          const results = await api.search(msg.query, msg.role);
          port.postMessage({ type: "SEARCH_RESULTS", results });
        } catch (err) {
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

  const state: TabState = tabStates.get(tabId) ?? {
    sql: "",
    tables: [],
    context: null,
  };
  state.sql = message.sql;
  tabStates.set(tabId, state);

  // Forward SQL to panel
  panelPorts.get(tabId)?.postMessage({ type: "SQL_CHANGED", sql: message.sql });

  // Debounced context fetch
  debouncers.debounce(tabId, DEBOUNCE_MS, async () => {
    const newTables = parseTables(message.sql);
    const addedTables = newTables.filter((t) => !state.tables.includes(t));
    state.tables = newTables;

    if (addedTables.length === 0 && state.context) return;

    const role = await getStoredRole();

    for (const table of addedTables) {
      const tableName = shortName(table);
      const cacheKey = `batch:${tableName}:${role ?? "none"}`;
      let result = await cache.get<any>(cacheKey);

      if (!result) {
        panelPorts
          .get(tabId)
          ?.postMessage({ type: "CONTEXT_LOADING" });
        try {
          result = await api.batchTableContext(tableName, role);
          await cache.set(cacheKey, result, CACHE_TTL_MS);
        } catch (err) {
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
