# Technical Design Document: Chrome Plugin for BigQuery Console

**Status:** Implemented (V1 — 2026-03-05)
**PRD:** `docs/design/CHROME_PLUGIN_PRD.md`
**GitHub Issue:** [#31](https://github.com/jskura/data-context-engine/issues/31)
**Date:** 2026-03-03
**Implementation Date:** 2026-03-05

### Implementation Notes (V1)

The V1 implementation follows this TDD with these deviations:

1. **Dual API path**: The side panel calls the Graph API both through the service worker port AND directly via `fetch()`. Direct calls provide resilience against Manifest V3 service worker termination.
2. **Enhanced editor detection**: Beyond CM6/CM5/fallback, also detects Monaco editors, large textareas, and traverses Shadow DOM trees. Includes polling-based backup (every 500ms) alongside MutationObserver.
3. **POST redirect handling**: FastAPI 307 redirects drop POST bodies. The API client manually re-sends POST requests on 307 with the body intact.
4. **CORS**: Uses `allow_origins=["*"]` instead of `chrome-extension://*` (Starlette doesn't support extension origin patterns).
5. **API base URL**: Defaults to `http://127.0.0.1:8000` (not `localhost`) for SSH tunnel compatibility.
6. **Diagnostics panel**: Added `?` toggle in panel header with API health check, manual SQL input (direct API call), and message log. Not in original TDD.
7. **Content script `all_frames: true`**: Added to detect editors in iframes (BQ Console may use them).

---

## 1. Architecture Overview

The extension consists of four runtime components communicating via Chrome's messaging APIs:

```
User types SQL in BigQuery Console
        |
        v
[MAIN world content script]              ← Reads CodeMirror via cmView
  - MutationObserver on .cm-content
  - Reads SQL: cmContent.cmView.view.state.doc.toString()
  - window.postMessage() to ISOLATED world
        |
        v
[ISOLATED world content script]           ← Bridge: DOM world ↔ Chrome APIs
  - window.addEventListener("message")
  - chrome.runtime.sendMessage({ type: "SQL_CHANGED", sql })
        |
        v
[Service Worker]                          ← API client, cache, debounce
  - Debounces (300ms)
  - Parses SQL → extracts table refs
  - Cache check (chrome.storage.session)
  - On miss: calls Graph API /fast/batch
  - port.postMessage() to side panel
        |
        v
[Side Panel (React + Tailwind)]           ← UI: tables, joins, metrics
  - chrome.runtime.connect() port
  - Renders context cards
  - User clicks [Insert JOIN]
  - port.postMessage({ type: "INSERT_SQL" })
        |
        v
[MAIN world content script]              ← Writes to CodeMirror
  - cmView.view.dispatch({ changes: { from, insert } })
  - Fallback: document.execCommand('insertText')
```

### Why Two Content Scripts?

Chrome content scripts run in an **ISOLATED** world by default -- they can see the DOM but not page JavaScript variables. CodeMirror instances live in the page's JS context (the **MAIN** world). We need:

| Script | World | Can Access | Cannot Access |
|--------|-------|-----------|--------------|
| `content-main.ts` | MAIN | `window`, CodeMirror, `cmView` | `chrome.*` APIs |
| `content-isolated.ts` | ISOLATED | `chrome.runtime`, `chrome.storage` | Page JS variables |

They communicate via `window.postMessage()` through the shared DOM.

---

## 2. Project Structure

```
chrome-plugin/
├── public/
│   ├── manifest.json
│   └── icons/
│       ├── icon-16.png
│       ├── icon-48.png
│       └── icon-128.png
├── src/
│   ├── sidepanel/
│   │   ├── index.html                # Side panel entry (Vite HTML entry)
│   │   ├── main.tsx                   # React mount
│   │   ├── index.css                  # Tailwind entry
│   │   ├── App.tsx                    # Root component
│   │   └── components/
│   │       ├── RoleSelector.tsx       # Role dropdown (6 roles)
│   │       ├── SearchBox.tsx          # Unified search input
│   │       ├── TableCard.tsx          # Table suggestion card
│   │       ├── JoinSuggestion.tsx     # Join recommendation + [Insert] button
│   │       ├── MetricCard.tsx         # Glossary term / metric display
│   │       ├── ColumnList.tsx         # Expandable column list with roles
│   │       ├── QualityBadge.tsx       # Quality score + freshness indicator
│   │       ├── WarningBanner.tsx      # PII, freshness, quality warnings
│   │       ├── DeepDivePanel.tsx      # Expanded context (lineage, examples)
│   │       ├── FeedbackButtons.tsx    # Thumbs up/down
│   │       └── StatusIndicator.tsx    # Online/stale/offline dot
│   ├── content/
│   │   ├── main.ts                    # MAIN world: CodeMirror access
│   │   └── isolated.ts               # ISOLATED world: Chrome API bridge
│   ├── background/
│   │   ├── service-worker.ts          # Entry point
│   │   ├── api-client.ts             # Graph API fetch wrapper
│   │   ├── cache.ts                   # chrome.storage.session cache
│   │   ├── sql-parser.ts             # Regex-based SQL table extraction
│   │   └── debounce.ts               # Per-tab debounce manager
│   ├── shared/
│   │   ├── types.ts                   # Message types, API response types
│   │   ├── constants.ts              # API base URL, TTLs, debounce timing
│   │   └── roles.ts                   # Role definitions
│   └── options/
│       ├── index.html                 # Options page
│       └── Options.tsx                # Settings: API URL, role, user ID
├── vite.config.ts
├── tailwind.config.ts
├── tsconfig.json
├── package.json
└── README.md
```

---

## 3. Manifest V3 Configuration

```json
{
  "manifest_version": 3,
  "name": "BigQuery SQL Context",
  "version": "0.1.0",
  "description": "Graph-powered SQL assistant for BigQuery Console",

  "permissions": [
    "sidePanel",
    "activeTab",
    "scripting",
    "storage",
    "alarms"
  ],

  "host_permissions": [
    "https://console.cloud.google.com/*"
  ],

  "side_panel": {
    "default_path": "sidepanel.html"
  },

  "action": {
    "default_title": "Open SQL Context Panel",
    "default_icon": {
      "16": "icons/icon-16.png",
      "48": "icons/icon-48.png",
      "128": "icons/icon-128.png"
    }
  },

  "background": {
    "service_worker": "service-worker.js",
    "type": "module"
  },

  "content_scripts": [
    {
      "matches": ["https://console.cloud.google.com/bigquery*"],
      "js": ["content-isolated.js"],
      "world": "ISOLATED",
      "run_at": "document_idle"
    },
    {
      "matches": ["https://console.cloud.google.com/bigquery*"],
      "js": ["content-main.js"],
      "world": "MAIN",
      "run_at": "document_idle"
    }
  ],

  "options_page": "options.html"
}
```

### Permission Justification

| Permission | Why |
|-----------|-----|
| `sidePanel` | Render the context panel |
| `activeTab` | Read current tab URL to determine if BQ Console |
| `scripting` | Dynamically inject content scripts if panel opens on existing tab |
| `storage` | Persist settings (API URL, role) and cache API responses |
| `alarms` | Periodic cache cleanup (every 30min) |
| `console.cloud.google.com/*` | Content script injection + API calls from service worker |

---

## 4. Content Script Design

### 4.1 MAIN World Script (`content-main.ts`)

Responsible for CodeMirror read/write. Cannot use `chrome.*` APIs.

```typescript
// src/content/main.ts -- MAIN world
const SRC = "BQ_CONTEXT_MAIN";
const ISOLATED_SRC = "BQ_CONTEXT_ISOLATED";

// --- Editor Adapter ---

interface EditorAdapter {
  read(): string;
  insert(text: string, pos?: number): void;
  version: "cm5" | "cm6" | "fallback";
}

function createAdapter(): EditorAdapter | null {
  // Strategy 1: CodeMirror 6 (.cm-content has .cmView property)
  const cmContent = document.querySelector(".cm-content") as any;
  if (cmContent?.cmView?.view) {
    const view = cmContent.cmView.view;
    return {
      version: "cm6",
      read: () => view.state.doc.toString(),
      insert: (text: string, pos?: number) => {
        const insertPos = pos ?? view.state.selection.main.head;
        view.dispatch({ changes: { from: insertPos, insert: text } });
        // Move cursor to end of inserted text
        view.dispatch({
          selection: { anchor: insertPos + text.length },
        });
      },
    };
  }

  // Strategy 2: CodeMirror 5 (global CodeMirror object)
  const CM = (window as any).CodeMirror;
  if (CM) {
    let cmInstance: any = null;
    CM.defineInitHook((inst: any) => (cmInstance = inst));
    // Also try to find existing instance via DOM
    const cmEl = document.querySelector(".CodeMirror") as any;
    if (cmEl?.CodeMirror) cmInstance = cmEl.CodeMirror;

    if (cmInstance) {
      return {
        version: "cm5",
        read: () => cmInstance.getValue(),
        insert: (text: string) => {
          const cursor = cmInstance.getCursor();
          cmInstance.replaceRange(text, cursor);
        },
      };
    }
  }

  // Strategy 3: DOM fallback (contenteditable)
  const editable = document.querySelector(
    '.cm-content, .CodeMirror-code, [contenteditable="true"]'
  );
  if (editable) {
    return {
      version: "fallback",
      read: () => {
        const lines = document.querySelectorAll(".cm-line, .CodeMirror-line");
        if (lines.length > 0) {
          return Array.from(lines).map((el) => el.textContent ?? "").join("\n");
        }
        return editable.textContent ?? "";
      },
      insert: (text: string) => {
        (editable as HTMLElement).focus();
        document.execCommand("insertText", false, text);
      },
    };
  }

  return null;
}

// --- Observe editor changes ---

function observeEditor(adapter: EditorAdapter, onChange: (sql: string) => void): void {
  let lastSQL = "";
  const target = document.querySelector(".cm-content, .CodeMirror-code");
  if (!target) return;

  const observer = new MutationObserver(() => {
    const sql = adapter.read();
    if (sql !== lastSQL) {
      lastSQL = sql;
      onChange(sql);
    }
  });

  observer.observe(target, {
    childList: true,
    subtree: true,
    characterData: true,
  });
}

// --- Wait for editor to appear, then initialize ---

function waitForEditor(maxWaitMs = 15000): Promise<EditorAdapter> {
  return new Promise((resolve, reject) => {
    const adapter = createAdapter();
    if (adapter) return resolve(adapter);

    const observer = new MutationObserver(() => {
      const adapter = createAdapter();
      if (adapter) {
        observer.disconnect();
        resolve(adapter);
      }
    });

    observer.observe(document.body, { childList: true, subtree: true });
    setTimeout(() => {
      observer.disconnect();
      reject(new Error("Editor not found within timeout"));
    }, maxWaitMs);
  });
}

// --- Initialize ---

async function init() {
  try {
    const adapter = await waitForEditor();
    console.log(`[BQ Context] Editor detected: ${adapter.version}`);

    // Push SQL changes to ISOLATED world
    observeEditor(adapter, (sql) => {
      window.postMessage({ source: SRC, type: "SQL_CHANGED", sql }, "*");
    });

    // Send initial SQL
    const initialSQL = adapter.read();
    if (initialSQL) {
      window.postMessage({ source: SRC, type: "SQL_CHANGED", sql: initialSQL }, "*");
    }

    // Handle requests from ISOLATED world
    window.addEventListener("message", (event) => {
      if (event.source !== window || event.data?.source !== ISOLATED_SRC) return;

      switch (event.data.type) {
        case "GET_EDITOR_CONTENT":
          window.postMessage(
            { source: SRC, type: "EDITOR_CONTENT", sql: adapter.read() },
            "*"
          );
          break;

        case "INSERT_SQL":
          adapter.insert(event.data.text, event.data.position);
          window.postMessage(
            { source: SRC, type: "INSERT_COMPLETE", success: true },
            "*"
          );
          break;
      }
    });
  } catch (err) {
    console.warn("[BQ Context] Editor detection failed:", err);
  }
}

init();
```

### 4.2 ISOLATED World Script (`content-isolated.ts`)

Bridges MAIN world ↔ Chrome extension APIs.

```typescript
// src/content/isolated.ts -- ISOLATED world
const MAIN_SRC = "BQ_CONTEXT_MAIN";
const ISOLATED_SRC = "BQ_CONTEXT_ISOLATED";

// --- Forward SQL changes from MAIN world to service worker ---

window.addEventListener("message", (event) => {
  if (event.source !== window || event.data?.source !== MAIN_SRC) return;

  if (event.data.type === "SQL_CHANGED") {
    chrome.runtime.sendMessage({
      type: "SQL_CHANGED",
      sql: event.data.sql,
      timestamp: Date.now(),
    });
  }

  if (event.data.type === "INSERT_COMPLETE") {
    chrome.runtime.sendMessage({
      type: "INSERT_COMPLETE",
      success: event.data.success,
    });
  }
});

// --- Handle requests from service worker / side panel ---

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  switch (message.type) {
    case "GET_SQL_FROM_EDITOR":
      requestFromMainWorld("GET_EDITOR_CONTENT").then((sql) => {
        sendResponse({ sql });
      });
      return true; // async response

    case "INSERT_SQL":
      window.postMessage(
        { source: ISOLATED_SRC, type: "INSERT_SQL", text: message.text, position: message.position },
        "*"
      );
      sendResponse({ sent: true });
      break;
  }
});

// --- Bridge helper: request → response via postMessage ---

function requestFromMainWorld(type: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error("MAIN world timeout")), 3000);

    const handler = (event: MessageEvent) => {
      if (event.source !== window || event.data?.source !== MAIN_SRC) return;
      if (type === "GET_EDITOR_CONTENT" && event.data.type === "EDITOR_CONTENT") {
        clearTimeout(timeout);
        window.removeEventListener("message", handler);
        resolve(event.data.sql);
      }
    };

    window.addEventListener("message", handler);
    window.postMessage({ source: ISOLATED_SRC, type }, "*");
  });
}
```

---

## 5. Service Worker Design

### 5.1 Entry Point (`service-worker.ts`)

```typescript
// src/background/service-worker.ts
import { ApiClient } from "./api-client";
import { CacheManager } from "./cache";
import { DebouncerManager } from "./debounce";
import { parseTables } from "./sql-parser";

const api = new ApiClient();
const cache = new CacheManager();
const debouncers = new DebouncerManager();

// --- Side panel setup ---
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });

// Enable panel only on BigQuery Console tabs
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status !== "complete" || !tab.url) return;
  const isBQ = tab.url.includes("console.cloud.google.com/bigquery");
  await chrome.sidePanel.setOptions({ tabId, path: "sidepanel.html", enabled: isBQ });
});

// --- Per-tab state ---
interface TabState {
  sql: string;
  tables: string[];        // Table names detected in SQL
  context: any | null;     // Latest context package
}
const tabStates = new Map<number, TabState>();

// --- Long-lived port to side panel ---
let panelPorts = new Map<number, chrome.runtime.Port>(); // tabId -> port

chrome.runtime.onConnect.addListener((port) => {
  if (port.name !== "sidepanel") return;

  // Determine which tab this panel belongs to
  const tabId = port.sender?.tab?.id;

  port.onMessage.addListener(async (msg) => {
    const activeTabId = tabId ?? (await getActiveTabId());
    if (!activeTabId) return;

    panelPorts.set(activeTabId, port);

    switch (msg.type) {
      case "PANEL_INIT": {
        const state = tabStates.get(activeTabId);
        if (state) {
          port.postMessage({ type: "SQL_CHANGED", sql: state.sql });
          if (state.context) {
            port.postMessage({ type: "CONTEXT_READY", context: state.context });
          }
        }
        break;
      }
      case "SEARCH": {
        const results = await api.search(msg.query, msg.role);
        port.postMessage({ type: "SEARCH_RESULTS", results });
        break;
      }
      case "DEEP_DIVE": {
        port.postMessage({ type: "CONTEXT_LOADING" });
        const context = await api.deepContext(msg.question, msg.role);
        port.postMessage({ type: "DEEP_CONTEXT_READY", context });
        break;
      }
      case "INSERT_SQL": {
        // Forward to content script in the active tab
        await chrome.tabs.sendMessage(activeTabId, {
          type: "INSERT_SQL",
          text: msg.text,
          position: msg.position,
        });
        break;
      }
      case "FEEDBACK": {
        await api.submitFeedback(msg.entityId, msg.signal, msg.context);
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

  // Update tab state
  const state: TabState = tabStates.get(tabId) ?? { sql: "", tables: [], context: null };
  state.sql = message.sql;
  tabStates.set(tabId, state);

  // Forward SQL to panel
  panelPorts.get(tabId)?.postMessage({ type: "SQL_CHANGED", sql: message.sql });

  // Debounced context fetch
  debouncers.debounce(tabId, 300, async () => {
    const newTables = parseTables(message.sql);
    const addedTables = newTables.filter((t) => !state.tables.includes(t));
    state.tables = newTables;

    if (addedTables.length === 0 && state.context) return; // No new tables

    const role = await getStoredRole();

    // Fetch context for each new table via batch endpoint
    for (const table of addedTables) {
      const cacheKey = `batch:${table}:${role ?? "none"}`;
      let result = await cache.get(cacheKey);

      if (!result) {
        panelPorts.get(tabId)?.postMessage({ type: "CONTEXT_LOADING" });
        result = await api.batchTableContext(table, role);
        await cache.set(cacheKey, result, 5 * 60 * 1000); // 5 min TTL
      }

      state.context = { ...state.context, ...result };
      panelPorts.get(tabId)?.postMessage({ type: "CONTEXT_READY", context: state.context });
    }
  });

  sendResponse({ received: true });
});

// --- Periodic cache cleanup ---
chrome.alarms.create("cache-cleanup", { periodInMinutes: 30 });
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "cache-cleanup") cache.cleanup();
});

// --- Helpers ---
async function getActiveTabId(): Promise<number | undefined> {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab?.id;
}

async function getStoredRole(): Promise<string | null> {
  const data = await chrome.storage.sync.get("role");
  return data.role ?? null;
}
```

### 5.2 SQL Parser (`sql-parser.ts`)

Extracts table references from partial, in-progress SQL.

```typescript
// src/background/sql-parser.ts

// Matches: FROM `project.dataset.table` alias
//          JOIN project.dataset.table AS alias
//          FROM table_name
const TABLE_REF = /(?:FROM|JOIN)\s+`?([a-zA-Z0-9_](?:[a-zA-Z0-9_.-]*[a-zA-Z0-9_])?)`?\s*(?:AS\s+)?([a-zA-Z_]\w*)?/gi;

/**
 * Extract table names from (possibly incomplete) SQL.
 * Returns short names (last segment after dots) for graph API lookup.
 */
export function parseTables(sql: string): string[] {
  const tables: string[] = [];
  let match: RegExpExecArray | null;

  TABLE_REF.lastIndex = 0;
  while ((match = TABLE_REF.exec(sql)) !== null) {
    const fullRef = match[1]; // e.g., "project.dataset.customers"
    tables.push(fullRef);
  }

  return [...new Set(tables)];
}

/**
 * Extract the short table name (last segment).
 * "project.dataset.customers" → "customers"
 */
export function shortName(tableRef: string): string {
  const parts = tableRef.split(".");
  return parts[parts.length - 1];
}

/**
 * Extract table aliases from SQL.
 * Returns Map<alias, fullTableRef>.
 */
export function parseAliases(sql: string): Map<string, string> {
  const aliases = new Map<string, string>();
  let match: RegExpExecArray | null;

  TABLE_REF.lastIndex = 0;
  while ((match = TABLE_REF.exec(sql)) !== null) {
    const fullRef = match[1];
    const alias = match[2];
    if (alias) {
      aliases.set(alias, fullRef);
    }
  }

  return aliases;
}
```

### 5.3 API Client (`api-client.ts`)

TypeScript types mirror the Graph API Pydantic models exactly.

```typescript
// src/background/api-client.ts
import { API_BASE_URL } from "../shared/constants";

// --- Response types (match Pydantic models in fast.py) ---

export interface TableSearchResult {
  entity_id: string;
  name: string;
  description: string | null;
  confidence: number;
  match_type: "exact" | "prefix" | "contains";
  schema_name: string | null;
  dataset_name: string | null;
}

export interface TableSearchResponse {
  query: string;
  results: TableSearchResult[];
  total_found: number;
  took_ms: number;
}

export interface JoinSuggestion {
  from_table: string;
  to_table: string;
  join_type: string;
  join_condition: string;
  confidence: number;
  source: "foreign_key" | "similarity" | "usage_pattern";
}

export interface JoinDiscoveryResponse {
  table_id: string;
  joins: JoinSuggestion[];
  total_found: number;
  took_ms: number;
}

export interface ColumnSuggestion {
  canonical_id: string;
  name: string;
  table_name: string;
  data_type: string;
  description: string | null;
  relevance_score: number;
  sample_values: string[];
}

export interface ColumnSuggestResponse {
  context_tables: string[];
  suggestions: ColumnSuggestion[];
  total_found: number;
  took_ms: number;
}

export interface TermResolution {
  term: string;
  resolved_entity_id: string;
  resolved_name: string;
  entity_type: string;
  confidence: number;
  sql_expression: string | null;
  definition: string | null;
  alternatives: Record<string, any>[];
  needs_disambiguation: boolean;
}

export interface TermResolveResponse {
  term: string;
  resolution: TermResolution | null;
  took_ms: number;
}

export interface UnifiedSearchResult {
  entity_id?: string;
  id?: string;
  name: string;
  entity_type: string;
  confidence: number;
  relevance_score?: number;
  role_boost?: number;
  [key: string]: any;
}

export interface UnifiedSearchResponse {
  query: string;
  results: UnifiedSearchResult[];
  total_found: number;
  sources_searched: string[];
  needs_disambiguation: boolean;
  took_ms: number;
}

// --- Batch endpoint types (new -- see section 8) ---

export interface BatchTableRequest {
  table_name: string;
  include_joins: boolean;
  include_columns: boolean;
  user_role: string | null;
  limit_joins: number;
  limit_columns: number;
}

export interface BatchTableResponse {
  table: TableSearchResponse;
  joins: JoinDiscoveryResponse | null;
  columns: ColumnSuggestResponse | null;
  took_ms: number;
}

// --- Error response ---

export interface ErrorResponse {
  error: string;
  detail: string | null;
  error_code: string | null;
  timestamp: string;
  request_id: string | null;
}

// --- API Client ---

export class ApiClient {
  private baseUrl: string;

  constructor() {
    this.baseUrl = API_BASE_URL;
  }

  async updateBaseUrl(): Promise<void> {
    const data = await chrome.storage.sync.get("apiUrl");
    if (data.apiUrl) this.baseUrl = data.apiUrl;
  }

  private async get<T>(path: string, params?: Record<string, string>): Promise<T> {
    const url = new URL(`${this.baseUrl}${path}`);
    if (params) {
      for (const [k, v] of Object.entries(params)) {
        if (v != null) url.searchParams.set(k, v);
      }
    }
    const res = await fetch(url.toString());
    if (!res.ok) {
      const err: ErrorResponse = await res.json().catch(() => ({ error: res.statusText }));
      throw new Error(err.error);
    }
    return res.json();
  }

  private async post<T>(path: string, body: Record<string, any>): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const err: ErrorResponse = await res.json().catch(() => ({ error: res.statusText }));
      throw new Error(err.error);
    }
    return res.json();
  }

  // --- Fast endpoints ---

  async searchTables(query: string, limit = 10): Promise<TableSearchResponse> {
    return this.get("/api/v1/fast/tables/search", { q: query, limit: String(limit) });
  }

  async discoverJoins(tableId: string, limit = 10): Promise<JoinDiscoveryResponse> {
    const encoded = encodeURIComponent(tableId);
    return this.get(`/api/v1/fast/tables/${encoded}/joins`, { limit: String(limit) });
  }

  async suggestColumns(tableIds: string[], limit = 20): Promise<ColumnSuggestResponse> {
    return this.get("/api/v1/fast/columns/suggest", {
      context: tableIds.join(","),
      limit: String(limit),
    });
  }

  async resolveTerm(term: string, role?: string): Promise<TermResolveResponse> {
    const params: Record<string, string> = { term };
    if (role) params.role = role;
    return this.get("/api/v1/fast/terms/resolve", params);
  }

  async search(query: string, role?: string): Promise<UnifiedSearchResponse> {
    const params: Record<string, string> = { q: query };
    if (role) params.user_role = role;
    return this.get("/api/v1/fast/search", params);
  }

  // --- Batch endpoint (new -- reduces 3 calls to 1) ---

  async batchTableContext(
    tableName: string,
    role: string | null,
  ): Promise<BatchTableResponse> {
    return this.post("/api/v1/fast/batch", {
      table_name: tableName,
      include_joins: true,
      include_columns: true,
      user_role: role,
      limit_joins: 10,
      limit_columns: 20,
    });
  }

  // --- Deep endpoints (on-demand) ---

  async deepContext(question: string, role?: string): Promise<any> {
    return this.post("/api/v1/deep/context/generate", {
      question,
      user_role: role,
      max_tables: 10,
      include_examples: true,
      include_lineage: true,
      include_quality_info: true,
      enable_embeddings: true,
    });
  }

  // --- Learning ---

  async submitFeedback(
    entityId: string,
    signal: string,
    context: Record<string, any>,
  ): Promise<void> {
    const data = await chrome.storage.sync.get("userId");
    await this.post("/api/v1/learning/feedback", {
      user_id: data.userId ?? "anonymous",
      entity_id: entityId,
      signal_type: signal,
      context,
    });
  }

  // --- Health check ---

  async healthCheck(): Promise<boolean> {
    try {
      const res = await fetch(`${this.baseUrl}/api/v1/health`, { signal: AbortSignal.timeout(2000) });
      return res.ok;
    } catch {
      return false;
    }
  }
}
```

### 5.4 Cache Manager (`cache.ts`)

Uses `chrome.storage.session` for hot cache (survives across service worker restarts within a session, cleared on browser close).

```typescript
// src/background/cache.ts

interface CacheEntry<T = any> {
  data: T;
  timestamp: number;
  ttl: number;
}

export class CacheManager {
  async get<T>(key: string): Promise<T | null> {
    const result = await chrome.storage.session.get(key);
    const entry = result[key] as CacheEntry<T> | undefined;
    if (!entry) return null;
    if (Date.now() - entry.timestamp > entry.ttl) {
      await chrome.storage.session.remove(key);
      return null;
    }
    return entry.data;
  }

  async set<T>(key: string, data: T, ttl: number): Promise<void> {
    await chrome.storage.session.set({ [key]: { data, timestamp: Date.now(), ttl } });
  }

  async cleanup(): Promise<void> {
    const all = await chrome.storage.session.get(null);
    const expired: string[] = [];
    for (const [key, value] of Object.entries(all)) {
      const entry = value as CacheEntry;
      if (entry.timestamp && Date.now() - entry.timestamp > entry.ttl) {
        expired.push(key);
      }
    }
    if (expired.length > 0) {
      await chrome.storage.session.remove(expired);
    }
  }
}
```

### 5.5 Debounce Manager (`debounce.ts`)

Per-tab debouncing. Timers are in-memory (lost on SW restart, which is acceptable -- the next keystroke re-triggers).

```typescript
// src/background/debounce.ts

export class DebouncerManager {
  private timers = new Map<number, ReturnType<typeof setTimeout>>();

  debounce(tabId: number, delayMs: number, fn: () => Promise<void>): void {
    const existing = this.timers.get(tabId);
    if (existing) clearTimeout(existing);

    this.timers.set(
      tabId,
      setTimeout(async () => {
        this.timers.delete(tabId);
        await fn();
      }, delayMs),
    );
  }

  clear(tabId: number): void {
    const timer = this.timers.get(tabId);
    if (timer) {
      clearTimeout(timer);
      this.timers.delete(tabId);
    }
  }
}
```

---

## 6. Side Panel React App

### 6.1 Root Component (`App.tsx`)

```tsx
// src/sidepanel/App.tsx
import { useState, useEffect, useRef, useCallback } from "react";
import type { BatchTableResponse, UnifiedSearchResponse } from "../background/api-client";
import { RoleSelector } from "./components/RoleSelector";
import { SearchBox } from "./components/SearchBox";
import { TableCard } from "./components/TableCard";
import { JoinSuggestion } from "./components/JoinSuggestion";
import { StatusIndicator } from "./components/StatusIndicator";

type ConnectionStatus = "online" | "stale" | "offline";

export default function App() {
  const [sql, setSql] = useState("");
  const [role, setRole] = useState<string>("data");
  const [context, setContext] = useState<BatchTableResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<ConnectionStatus>("online");
  const portRef = useRef<chrome.runtime.Port | null>(null);

  useEffect(() => {
    // Load saved role
    chrome.storage.sync.get("role").then((data) => {
      if (data.role) setRole(data.role);
    });

    // Connect to service worker
    const port = chrome.runtime.connect({ name: "sidepanel" });
    portRef.current = port;

    port.onMessage.addListener((msg) => {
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
          // handled by SearchBox callback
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

  return (
    <div className="h-screen flex flex-col bg-gray-50 text-sm">
      {/* Header */}
      <header className="px-3 py-2 bg-white border-b border-gray-200 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <StatusIndicator status={status} />
          <span className="font-semibold text-gray-900">SQL Context</span>
        </div>
        <RoleSelector value={role} onChange={handleRoleChange} />
      </header>

      {/* Search */}
      <div className="px-3 py-2 border-b border-gray-100">
        <SearchBox port={portRef.current} role={role} />
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
        {loading && (
          <div className="flex items-center gap-2 text-gray-400 text-xs">
            <div className="animate-spin h-3 w-3 border-2 border-blue-500 border-t-transparent rounded-full" />
            Fetching context...
          </div>
        )}

        {/* Active tables */}
        {context?.table?.results?.map((table) => (
          <TableCard key={table.entity_id} table={table} />
        ))}

        {/* Join suggestions */}
        {context?.joins?.joins && context.joins.joins.length > 0 && (
          <section>
            <h3 className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">
              Suggested Joins
            </h3>
            {context.joins.joins.map((join, i) => (
              <JoinSuggestion key={i} join={join} onInsert={handleInsertSQL} />
            ))}
          </section>
        )}
      </div>
    </div>
  );
}
```

### 6.2 Key Components

**JoinSuggestion** -- the highest-value interaction (click to insert a JOIN clause):

```tsx
// src/sidepanel/components/JoinSuggestion.tsx
import type { JoinSuggestion as JoinData } from "../../background/api-client";

interface Props {
  join: JoinData;
  onInsert: (sql: string) => void;
}

export function JoinSuggestion({ join, onInsert }: Props) {
  const joinSQL = `\nJOIN ${join.to_table}\n  ON ${join.join_condition}`;

  const confidenceColor =
    join.confidence >= 0.9 ? "text-green-600" :
    join.confidence >= 0.7 ? "text-yellow-600" : "text-gray-400";

  const sourceLabel =
    join.source === "foreign_key" ? "FK" :
    join.source === "usage_pattern" ? "Usage" : "Sim";

  return (
    <div className="flex items-center justify-between p-2 bg-white rounded border border-gray-200 mb-1 hover:border-blue-300 transition-colors">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="font-medium text-gray-900 truncate">{join.to_table}</span>
          <span className={`text-xs font-mono ${confidenceColor}`}>
            {(join.confidence * 100).toFixed(0)}%
          </span>
          <span className="text-xs bg-gray-100 text-gray-500 px-1 rounded">
            {sourceLabel}
          </span>
        </div>
        <code className="text-xs text-gray-500 block truncate mt-0.5">
          {join.join_condition}
        </code>
      </div>
      <button
        onClick={() => onInsert(joinSQL)}
        className="ml-2 px-2 py-1 text-xs bg-blue-50 text-blue-700 rounded hover:bg-blue-100 transition-colors whitespace-nowrap"
      >
        + JOIN
      </button>
    </div>
  );
}
```

---

## 7. Graph API Changes

### 7.1 CORS: Add Chrome Extension Origin

The API already has configurable CORS (`knowledge_extraction/api/config.py:56-71`). For the Chrome extension, Chrome sends requests with origin `chrome-extension://<extension-id>`.

**Change:** Add the extension origin to the allowed list:

```bash
# .env or environment variable
API_CORS_ORIGINS=http://localhost:5173,chrome-extension://<extension-id>
```

For development (sideloaded extension), the extension ID changes on each reload. Use a wildcard in dev:

```python
# knowledge_extraction/api/config.py -- add to cors_origins default
# Only for development; pin the ID in production
cors_origins: List[str] = Field(
    default=[
        "http://localhost:3000",
        "http://localhost:5173",
        "chrome-extension://*",  # Dev only -- restrict in production
    ],
)
```

**File:** `knowledge_extraction/api/config.py:56`
**Effort:** 1 line change

### 7.2 Batch Endpoint: `POST /api/v1/fast/batch`

New endpoint that combines table search + join discovery + column suggestions into a single round-trip with server-side parallelism.

**File:** `knowledge_extraction/api/routers/fast.py` (add to existing router)

```python
# --- Pydantic models ---

class BatchTableRequest(BaseModel):
    table_name: str = Field(..., min_length=1, max_length=100)
    include_joins: bool = True
    include_columns: bool = True
    user_role: Optional[str] = None
    limit_joins: int = Field(default=10, ge=1, le=20)
    limit_columns: int = Field(default=20, ge=1, le=50)

class BatchTableResponse(BaseModel):
    table: TableSearchResponse
    joins: Optional[JoinDiscoveryResponse] = None
    columns: Optional[ColumnSuggestResponse] = None
    took_ms: int

# --- Endpoint ---

@router.post(
    "/batch",
    response_model=BatchTableResponse,
    summary="Batch table context lookup",
    description="Combines table search, join discovery, and column suggestions in a single call.",
)
async def batch_table_context(
    request: BatchTableRequest,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> BatchTableResponse:
    """Single round-trip for Chrome plugin: search + joins + columns."""
    import asyncio
    start = time.time()

    # Step 1: Search for the table
    table_result = await search_tables(q=request.table_name, limit=5, storage=storage)

    if not table_result.results:
        return BatchTableResponse(
            table=table_result,
            took_ms=int((time.time() - start) * 1000),
        )

    table_id = table_result.results[0].entity_id

    # Step 2: Parallel fetch joins + columns
    tasks = []
    if request.include_joins:
        tasks.append(discover_joins(table_id=table_id, limit=request.limit_joins, storage=storage))
    if request.include_columns:
        tasks.append(suggest_columns(context=table_id, limit=request.limit_columns, storage=storage))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    joins_result = None
    columns_result = None
    idx = 0

    if request.include_joins:
        r = results[idx]
        if not isinstance(r, Exception):
            joins_result = r
        idx += 1

    if request.include_columns:
        r = results[idx]
        if not isinstance(r, Exception):
            columns_result = r

    return BatchTableResponse(
        table=table_result,
        joins=joins_result,
        columns=columns_result,
        took_ms=int((time.time() - start) * 1000),
    )
```

**Effort:** ~80 lines (delegates to existing endpoint functions)
**Performance:** ~170ms (1 round-trip) vs ~350ms (3 sequential calls)

### 7.3 Static Data Endpoints for Offline Cache

Two new endpoints to support the offline sync described in PRD section 14.3.

```python
# GET /api/v1/fast/tables/list -- all table names + descriptions
@router.get("/tables/list", summary="List all tables for offline cache")
async def list_all_tables(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    result = storage.query(
        "MATCH (t:Entity) WHERE t.type IN ['table', 'view', 'dbt_model'] "
        "RETURN t.id AS id, t.name AS name, t.description AS description "
        "ORDER BY t.name",
    )
    return {"tables": result, "count": len(result), "timestamp": datetime.utcnow().isoformat()}

# GET /api/v1/fast/terms/list -- all glossary terms
@router.get("/terms/list", summary="List all glossary terms for offline cache")
async def list_all_terms(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    result = storage.query(
        "MATCH (g:Entity) WHERE g.type = 'glossary_term' "
        "RETURN g.id AS id, g.name AS name, g.definition AS definition, "
        "g.sql_expression AS sql_expression "
        "ORDER BY g.name",
    )
    return {"terms": result, "count": len(result), "timestamp": datetime.utcnow().isoformat()}
```

**Effort:** ~30 lines total
**Called:** Once on extension startup + every 24 hours via `chrome.alarms`

---

## 8. Build System

### 8.1 Vite Configuration

Content scripts and the service worker must be self-contained single files (no code splitting). The side panel React app can use normal chunking.

```typescript
// vite.config.ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "path";
import { copyFileSync, mkdirSync } from "fs";

export default defineConfig({
  plugins: [
    react(),
    // Copy manifest.json and icons to dist after build
    {
      name: "copy-manifest",
      closeBundle() {
        copyFileSync("public/manifest.json", "dist/manifest.json");
        mkdirSync("dist/icons", { recursive: true });
        for (const size of ["16", "48", "128"]) {
          copyFileSync(`public/icons/icon-${size}.png`, `dist/icons/icon-${size}.png`);
        }
      },
    },
  ],

  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: process.env.NODE_ENV === "development" ? "inline" : false,
    rollupOptions: {
      input: {
        sidepanel: resolve(__dirname, "src/sidepanel/index.html"),
        "content-main": resolve(__dirname, "src/content/main.ts"),
        "content-isolated": resolve(__dirname, "src/content/isolated.ts"),
        "service-worker": resolve(__dirname, "src/background/service-worker.ts"),
        options: resolve(__dirname, "src/options/index.html"),
      },
      output: {
        entryFileNames: (chunk) => {
          // Content scripts + SW need stable names for manifest.json
          if (["content-main", "content-isolated", "service-worker"].includes(chunk.name)) {
            return "[name].js";
          }
          return "assets/[name]-[hash].js";
        },
        chunkFileNames: "assets/[name]-[hash].js",
        assetFileNames: "assets/[name]-[hash][extname]",
      },
    },
  },

  resolve: {
    alias: {
      "@": resolve(__dirname, "src"),
    },
  },
});
```

### 8.2 Package Dependencies

```json
{
  "name": "bq-sql-context",
  "private": true,
  "version": "0.1.0",
  "scripts": {
    "dev": "vite build --watch --mode development",
    "build": "vite build",
    "lint": "eslint src/ --ext .ts,.tsx",
    "typecheck": "tsc --noEmit"
  },
  "dependencies": {
    "react": "^19.0.0",
    "react-dom": "^19.0.0"
  },
  "devDependencies": {
    "@types/chrome": "^0.0.280",
    "@types/react": "^19.0.0",
    "@types/react-dom": "^19.0.0",
    "@vitejs/plugin-react": "^4.3.0",
    "autoprefixer": "^10.4.0",
    "postcss": "^8.4.0",
    "tailwindcss": "^4.0.0",
    "typescript": "^5.6.0",
    "vite": "^6.0.0"
  }
}
```

---

## 9. Testing Strategy

### 9.1 Unit Tests

| Module | Framework | What to test |
|--------|-----------|-------------|
| `sql-parser.ts` | Vitest | Table extraction from 20+ SQL patterns (CTEs, subqueries, backticks, aliases) |
| `cache.ts` | Vitest + chrome mock | TTL expiration, cleanup, storage limits |
| `api-client.ts` | Vitest + msw | All 7 endpoint wrappers, error handling, URL encoding |
| `debounce.ts` | Vitest + fake timers | Per-tab debouncing, cancellation, rapid-fire resilience |
| Side panel components | Vitest + testing-library | Render with mock data, click handlers, loading states |

### 9.2 Integration Tests

| Test | Method |
|------|--------|
| Content script ↔ Service worker messaging | Chrome extension test harness (Puppeteer + `--load-extension`) |
| Service worker ↔ Graph API | msw mock server returning real Pydantic model shapes |
| Batch endpoint | pytest against live Neo4j with test fixtures |

### 9.3 E2E Tests

| Test | Method |
|------|--------|
| Full flow: type SQL → see suggestions | Puppeteer with `--load-extension`, navigate to BQ Console |
| Insert JOIN click → SQL appears in editor | Puppeteer, verify editor content after click |
| Offline degradation | Kill API server, verify cached data still renders |

### 9.4 SQL Parser Test Cases

```typescript
// Critical patterns the parser must handle
const TEST_CASES = [
  // Standard
  { sql: "SELECT * FROM customers", tables: ["customers"] },
  { sql: "SELECT * FROM `project.dataset.customers`", tables: ["project.dataset.customers"] },
  { sql: "FROM customers c JOIN orders o ON c.id = o.customer_id", tables: ["customers", "orders"] },

  // Aliases
  { sql: "FROM customers AS c", tables: ["customers"] },

  // Multiple JOINs
  { sql: "FROM a JOIN b ON a.id = b.a_id LEFT JOIN c ON b.id = c.b_id", tables: ["a", "b", "c"] },

  // Subqueries (outer tables only -- subquery tables are also useful)
  { sql: "FROM (SELECT * FROM inner_table) sub JOIN outer_table", tables: ["inner_table", "outer_table"] },

  // CTEs
  { sql: "WITH cte AS (SELECT * FROM raw_data) SELECT * FROM cte JOIN dim_date", tables: ["raw_data", "cte", "dim_date"] },

  // Partial SQL (user still typing)
  { sql: "SELECT * FROM ", tables: [] },
  { sql: "SELECT * FROM custo", tables: ["custo"] },

  // BigQuery-specific fully qualified
  { sql: "FROM `my-project.analytics.fact_orders`", tables: ["my-project.analytics.fact_orders"] },
];
```

---

## 10. Deployment

### 10.1 Development (Sideloaded)

```bash
cd chrome-plugin
npm install
npm run build        # or `npm run dev` for watch mode

# In Chrome:
# 1. Navigate to chrome://extensions
# 2. Enable "Developer mode"
# 3. Click "Load unpacked" → select chrome-plugin/dist/
# 4. Navigate to BigQuery Console
# 5. Click extension icon to open side panel
```

### 10.2 Production (Chrome Web Store)

```bash
npm run build
cd dist
zip -r ../bq-sql-context.zip .

# Upload bq-sql-context.zip to Chrome Web Store Developer Dashboard
# Requires: Chrome developer account ($5 one-time fee)
# Review time: typically 1-3 business days
```

### 10.3 Graph API Configuration

```bash
# Add Chrome extension origin to CORS (production -- pin the extension ID)
export API_CORS_ORIGINS="http://localhost:5173,chrome-extension://abcdefghijklmnopqrstuvwxyz"

# Or for development (accept any extension)
export API_CORS_ORIGINS="http://localhost:5173,chrome-extension://*"

# Restart API
./scripts/start_api.sh --stop && ./scripts/start_api.sh --bg
```

---

## 11. Phased Implementation Sequence

### Phase 1: Skeleton + Table Detection (3 days)

1. Scaffold project (`npm create vite`, manifest.json, Vite config)
2. MAIN world content script: editor detection + `waitForEditor()` + `observeEditor()`
3. ISOLATED world content script: message bridge
4. Service worker: SQL_CHANGED handler, SQL parser, per-tab state
5. Side panel: minimal React shell showing detected SQL + table names
6. CORS: add `chrome-extension://*` to dev config
7. Verify: type SQL in BQ Console → see table names in side panel

### Phase 2: API Integration + Table Cards (2 days)

1. API client with all `/fast/*` wrappers
2. Cache manager (chrome.storage.session)
3. Batch endpoint (`POST /fast/batch`) on Graph API
4. Service worker: fetch context on new table → cache → forward to panel
5. Side panel: TableCard component with name, description, quality, row count
6. Verify: type `FROM customers` → see customer table metadata in panel

### Phase 3: Join Suggestions + Insert (2 days)

1. JoinSuggestion component with confidence, source badge, join condition
2. [+ JOIN] button → service worker → content script → CodeMirror insert
3. Side panel: column suggestions section
4. Verify: see join suggestions → click → JOIN clause inserted into BQ editor

### Phase 4: Search + Glossary (2 days)

1. SearchBox component → `/fast/search` via service worker
2. MetricCard component for glossary terms (definition, SQL expression, [Copy])
3. Term resolution on detected business terms in SQL
4. Verify: search "revenue" → see glossary term → copy SQL expression

### Phase 5: Polish + Offline + Feedback (2 days)

1. RoleSelector → `chrome.storage.sync` → passed to all API calls
2. StatusIndicator (online/stale/offline) with health check heartbeat
3. Offline sync: `/fast/tables/list` + `/fast/terms/list` → `chrome.storage.local`
4. FeedbackButtons (thumbs up/down) → `POST /learning/feedback`
5. Options page: API URL, role, user ID
6. Verify: disconnect API → cached data still renders with "stale" indicator

---

## 12. Risks and Mitigations

| Risk | Mitigation | Residual Risk |
|------|-----------|---------------|
| BQ Console changes editor DOM structure | `waitForEditor()` retries with MutationObserver; 3-tier fallback (CM6 → CM5 → execCommand) | Low -- fallback is DOM-agnostic |
| `cmView` internal property removed in CM update | Fallback to `.cm-line` textContent for reading; `execCommand` for writing | Low -- CM6 has maintained this property since v6.0 |
| Service worker terminated mid-operation | All state in `chrome.storage.session`; timers restart on next SQL change event | None -- by design |
| CORS rejected for extension origin | Dev: use `chrome-extension://*`; Prod: pin extension ID in env var | None |
| Rate limit needed on Graph API | Client-side debounce (300ms) + cache (5min TTL); server-side rate limit can be added later | Low |
| Vite code-splits content scripts | Explicit `entryFileNames` override ensures stable single-file output | None |

---

## Appendix A: Message Protocol

All messages between components use this shape:

```typescript
// Content MAIN → Content ISOLATED (via window.postMessage)
type MainToIsolated =
  | { source: "BQ_CONTEXT_MAIN"; type: "SQL_CHANGED"; sql: string }
  | { source: "BQ_CONTEXT_MAIN"; type: "EDITOR_CONTENT"; sql: string }
  | { source: "BQ_CONTEXT_MAIN"; type: "INSERT_COMPLETE"; success: boolean };

// Content ISOLATED → Content MAIN (via window.postMessage)
type IsolatedToMain =
  | { source: "BQ_CONTEXT_ISOLATED"; type: "GET_EDITOR_CONTENT" }
  | { source: "BQ_CONTEXT_ISOLATED"; type: "INSERT_SQL"; text: string; position?: number };

// Content ISOLATED → Service Worker (via chrome.runtime.sendMessage)
type ContentToSW =
  | { type: "SQL_CHANGED"; sql: string; timestamp: number }
  | { type: "INSERT_COMPLETE"; success: boolean };

// Service Worker → Content ISOLATED (via chrome.tabs.sendMessage)
type SWToContent =
  | { type: "GET_SQL_FROM_EDITOR" }
  | { type: "INSERT_SQL"; text: string; position?: number };

// Side Panel ↔ Service Worker (via chrome.runtime.connect port)
type PanelToSW =
  | { type: "PANEL_INIT" }
  | { type: "SEARCH"; query: string; role: string }
  | { type: "DEEP_DIVE"; question: string; role: string }
  | { type: "INSERT_SQL"; text: string; position?: number }
  | { type: "FEEDBACK"; entityId: string; signal: string; context: Record<string, any> };

type SWToPanel =
  | { type: "SQL_CHANGED"; sql: string }
  | { type: "CONTEXT_LOADING" }
  | { type: "CONTEXT_READY"; context: BatchTableResponse }
  | { type: "CONTEXT_ERROR"; error: string }
  | { type: "SEARCH_RESULTS"; results: UnifiedSearchResponse }
  | { type: "DEEP_CONTEXT_READY"; context: any };
```

## Appendix B: API Endpoint Quick Reference

| Endpoint | Method | Key Params | Response Model | Latency |
|----------|--------|-----------|----------------|---------|
| `/api/v1/fast/tables/search` | GET | `q`, `limit` | `TableSearchResponse` | <100ms |
| `/api/v1/fast/tables/{id}/joins` | GET | `limit` | `JoinDiscoveryResponse` | <150ms |
| `/api/v1/fast/columns/suggest` | GET | `context`, `limit` | `ColumnSuggestResponse` | <100ms |
| `/api/v1/fast/terms/resolve` | GET | `term`, `role` | `TermResolveResponse` | <100ms |
| `/api/v1/fast/search` | GET | `q`, `user_role` | `Dict[str, Any]` | <150ms |
| `/api/v1/fast/batch` | POST | `table_name`, `user_role` | `BatchTableResponse` | ~170ms |
| `/api/v1/fast/tables/list` | GET | — | `{ tables, count }` | <200ms |
| `/api/v1/fast/terms/list` | GET | — | `{ terms, count }` | <100ms |
| `/api/v1/deep/context/generate` | POST | `question`, `user_role` | `ContextGenerationResponse` | ~1-2s |
| `/api/v1/learning/feedback` | POST | `user_id`, `entity_id`, `signal_type` | — | <50ms |
| `/api/v1/health` | GET | — | `{ status }` | <10ms |
