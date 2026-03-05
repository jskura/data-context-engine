// Graph API client for Chrome extension service worker
import { API_BASE_URL, API_PREFIX } from "../shared/constants";
import type {
  TableSearchResponse,
  JoinDiscoveryResponse,
  ColumnSuggestResponse,
  TermResolveResponse,
  UnifiedSearchResponse,
  BatchTableResponse,
} from "../shared/types";

interface ErrorResponse {
  error: string;
  detail: string | null;
}

export class ApiClient {
  private baseUrl: string;

  constructor() {
    this.baseUrl = API_BASE_URL;
  }

  async updateBaseUrl(): Promise<void> {
    const data = await chrome.storage.sync.get("apiUrl");
    if (data.apiUrl) this.baseUrl = data.apiUrl;
  }

  getBaseUrl(): string {
    return this.baseUrl;
  }

  private async get<T>(
    path: string,
    params?: Record<string, string>
  ): Promise<T> {
    const url = new URL(`${this.baseUrl}${API_PREFIX}${path}`);
    if (params) {
      for (const [k, v] of Object.entries(params)) {
        if (v != null) url.searchParams.set(k, v);
      }
    }
    const res = await fetch(url.toString());
    if (!res.ok) {
      const err: ErrorResponse = await res
        .json()
        .catch(() => ({ error: res.statusText }));
      throw new Error(err.error);
    }
    return res.json();
  }

  private async post<T>(
    path: string,
    body: Record<string, any>
  ): Promise<T> {
    const res = await fetch(`${this.baseUrl}${API_PREFIX}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const err: ErrorResponse = await res
        .json()
        .catch(() => ({ error: res.statusText }));
      throw new Error(err.error);
    }
    return res.json();
  }

  // --- Fast endpoints ---

  async searchTables(
    query: string,
    limit = 10
  ): Promise<TableSearchResponse> {
    return this.get("/fast/tables/search", {
      q: query,
      limit: String(limit),
    });
  }

  async discoverJoins(
    tableId: string,
    limit = 10
  ): Promise<JoinDiscoveryResponse> {
    const encoded = encodeURIComponent(tableId);
    return this.get(`/fast/tables/${encoded}/joins`, {
      limit: String(limit),
    });
  }

  async suggestColumns(
    tableIds: string[],
    limit = 20
  ): Promise<ColumnSuggestResponse> {
    return this.get("/fast/columns/suggest", {
      context: tableIds.join(","),
      limit: String(limit),
    });
  }

  async resolveTerm(
    term: string,
    role?: string
  ): Promise<TermResolveResponse> {
    const params: Record<string, string> = { term };
    if (role) params.role = role;
    return this.get("/fast/terms/resolve", params);
  }

  async search(
    query: string,
    role?: string
  ): Promise<UnifiedSearchResponse> {
    const params: Record<string, string> = { q: query };
    if (role) params.user_role = role;
    return this.get("/fast/search", params);
  }

  // --- Batch endpoint (reduces 3 calls to 1) ---

  async batchTableContext(
    tableName: string,
    role: string | null
  ): Promise<BatchTableResponse> {
    return this.post("/fast/batch", {
      table_name: tableName,
      include_joins: true,
      include_columns: true,
      user_role: role,
      limit_joins: 10,
      limit_columns: 20,
    });
  }

  // --- Deep endpoints ---

  async deepContext(question: string, role?: string): Promise<any> {
    return this.post("/deep/context/generate", {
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
    context: Record<string, any>
  ): Promise<void> {
    const data = await chrome.storage.sync.get("userId");
    await this.post("/learning/feedback", {
      user_id: data.userId ?? "anonymous",
      entity_id: entityId,
      signal_type: signal,
      context,
    });
  }

  // --- Health check ---

  async healthCheck(): Promise<boolean> {
    try {
      const res = await fetch(`${this.baseUrl}${API_PREFIX}/health`, {
        signal: AbortSignal.timeout(2000),
      });
      return res.ok;
    } catch {
      return false;
    }
  }
}
