# BigQuery SQL Context — Chrome Extension

Graph-powered SQL assistant that runs as a Chrome Side Panel alongside BigQuery Console. Reads SQL from the editor in real-time, fetches table metadata from the Graph API, and displays context cards with join suggestions, column info, and glossary terms.

## Architecture

```
BQ Console Editor → [MAIN world content script] → window.postMessage
  → [ISOLATED world content script] → chrome.runtime.sendMessage
  → [Service Worker] → debounce → parse tables → batch API call
  → [Side Panel (React)] → renders TableCard, JoinSuggestion, MetricCard
```

Two content scripts are needed because Chrome extensions can't access page JavaScript (CodeMirror) from the ISOLATED world, and can't access `chrome.*` APIs from the MAIN world. They bridge via `window.postMessage()`.

## Quick Start

```bash
# Install dependencies
npm install

# Build (outputs to dist/)
npm run build

# Type check
npx tsc --noEmit
```

### Load in Chrome

1. Navigate to `chrome://extensions`
2. Enable **Developer mode** (top-right toggle)
3. Click **Load unpacked** → select the `chrome-plugin/dist/` directory
4. Open BigQuery Console — click the extension icon to open the side panel

### API Connection

The extension connects to the Graph API at `http://127.0.0.1:8000` by default.

**Remote server via SSH tunnel:**
```bash
gcloud compute ssh --zone "ZONE" "INSTANCE" \
  --tunnel-through-iap --project "PROJECT" \
  -- -NL 8000:localhost:8000
```

The API URL can be changed in the extension's Options page or via `chrome.storage.sync`.

## Project Structure

```
chrome-plugin/
├── public/
│   ├── manifest.json              # Manifest V3
│   └── icons/                     # Extension icons (16/48/128px)
├── src/
│   ├── content/
│   │   ├── main.ts                # MAIN world: reads/writes CodeMirror editor
│   │   └── isolated.ts            # ISOLATED world: bridges DOM ↔ Chrome APIs
│   ├── background/
│   │   ├── service-worker.ts      # Orchestrates messaging, state, API calls
│   │   ├── api-client.ts          # Graph API fetch wrapper
│   │   ├── sql-parser.ts          # Regex table extraction from SQL
│   │   ├── cache.ts               # chrome.storage.session cache with TTL
│   │   └── debounce.ts            # Per-tab debounce manager
│   ├── sidepanel/
│   │   ├── App.tsx                # Root component (state, port, direct API calls)
│   │   ├── main.tsx               # React mount
│   │   ├── index.html             # Vite entry
│   │   ├── index.css              # Tailwind entry
│   │   └── components/
│   │       ├── StatusIndicator.tsx # Green/yellow/red connection dot
│   │       ├── RoleSelector.tsx    # 6-role dropdown (persists to storage)
│   │       ├── SearchBox.tsx       # Debounced search input
│   │       ├── TableCard.tsx       # Table metadata + confidence + columns
│   │       ├── ColumnList.tsx      # Column list with role badges
│   │       ├── JoinSuggestion.tsx  # Join card with [+ JOIN] insert button
│   │       ├── MetricCard.tsx      # Glossary term with SQL expression
│   │       ├── WarningBanner.tsx   # PII/quality/freshness warnings
│   │       ├── SkeletonCard.tsx    # Loading placeholder
│   │       └── DeepDivePanel.tsx   # Full table metadata slide-over
│   ├── shared/
│   │   ├── types.ts               # All TypeScript interfaces + message types
│   │   ├── constants.ts           # API_BASE_URL, DEBOUNCE_MS, CACHE_TTL_MS
│   │   └── roles.ts              # 6 personalization roles
│   └── options/
│       ├── index.html             # Options page entry
│       └── Options.tsx            # Settings form (API URL, role, user ID)
├── vite.config.ts                 # Multi-entry build (5 entries)
├── tsconfig.json
└── package.json
```

## Tech Stack

- **React 19** + **TypeScript 5.6** + **Vite 6** + **Tailwind CSS 4**
- **Chrome Manifest V3** with Side Panel API
- **@types/chrome** for Chrome extension API types

## Key Design Decisions

### Dual API Path (Service Worker + Direct)
The side panel makes API calls both through the service worker port (for editor-driven SQL changes) and directly via `fetch()` (for search, manual SQL testing, health checks). This ensures the panel remains functional even if the service worker port disconnects (Manifest V3 service workers can be terminated after idle timeout).

### Editor Detection Strategy
The MAIN world content script tries multiple strategies to find the SQL editor:
1. **CodeMirror 6** — `.cm-content` with `.cmView.view` property
2. **CodeMirror 5** — `.CodeMirror` element with `.CodeMirror` property
3. **Monaco** — `window.monaco.editor.getEditors()`
4. **Textarea** — Large `<textarea>` elements
5. **DOM fallback** — `contenteditable` elements, `.cm-line` text extraction

Also searches inside Shadow DOM trees and polls every 500ms as backup.

### POST Redirect Handling
FastAPI returns 307 redirects for trailing-slash mismatches. Standard `fetch()` drops the POST body on redirect. The API client manually follows 307 redirects by re-sending the request with the body intact.

### CORS Configuration
The Graph API CORS is set to `allow_origins=["*"]` to support `chrome-extension://` origins (Starlette doesn't support `chrome-extension://*` patterns).

## Diagnostics

Click the `?` button in the panel header to access diagnostics:
- **API health check** — verifies connectivity to Graph API
- **Manual SQL input** — paste SQL and fetch context directly (bypasses editor detection)
- **Message log** — shows all service worker messages and API calls

## Backend Endpoints

The extension uses these Graph API endpoints:

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v1/fast/batch` | POST | Combined table search + joins + columns |
| `/api/v1/fast/search` | GET | Unified search across all entity types |
| `/api/v1/fast/tables/list` | GET | All table names (offline cache) |
| `/api/v1/fast/terms/list` | GET | All glossary terms (offline cache) |
| `/api/v1/health` | GET | API health check |
| `/api/v1/deep/context/generate` | POST | Deep context with embeddings |
| `/api/v1/learning/feedback` | POST | User feedback signals |

## Known Issues

- **Editor detection on BQ SQL Studio**: The CodeMirror detection may not work on all versions of the BigQuery Console. Use the diagnostics panel's manual SQL input as a workaround.
- **Service worker idle termination**: Manifest V3 service workers terminate after ~5 minutes of inactivity. The panel auto-reconnects, and direct API calls continue working.

## Related Documents

- PRD: `docs/design/CHROME_PLUGIN_PRD.md`
- TDD: `docs/tdd/CHROME_PLUGIN_TDD.md`
- UX Spec: `docs/design/CHROME_PLUGIN_UX_SPEC.md`
