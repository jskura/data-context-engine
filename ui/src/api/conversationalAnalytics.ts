/**
 * CA Context Service API client.
 *
 * Talks to the CA Context Service (port 8002) proxied via /ca-api.
 */

import axios from 'axios';

const CA_BASE = '/ca-api/api/v1';

// ── Types ──────────────────────────────────────────────────────────

export interface Agent {
  agent_id: string;
  resource_name?: string;
  description?: string;
  context_stats?: Record<string, number>;
  created_at?: string;
  updated_at?: string;
  config?: Record<string, unknown>;
}

export interface CreateAgentRequest {
  agent_id: string;
  description?: string;
  role?: string;
  include_glossary?: boolean;
  include_relationships?: boolean;
  include_example_queries?: boolean;
}

export interface ChatRequest {
  agent_id?: string;
  question: string;
  role?: string;
  conversation_id?: string;
  inline_context_mode?: 'none' | 'role_personalized' | 'question_aware';
}

export interface ChatEvent {
  event_type: 'thought' | 'text' | 'sql' | 'data' | 'chart' | 'progress' | 'done' | 'error';
  text?: string;
  sql?: string;
  data?: { columns: string[]; rows: Record<string, unknown>[] };
  chart?: string;
  total_time_ms?: number;
  error?: string;
}

export interface ContextColumn {
  name: string;
  description: string;
}

export interface ContextTable {
  project_id: string;
  dataset_id: string;
  table_id: string;
  name: string;
  description: string;
  columns: ContextColumn[];
  tags: string[];
  synonyms: string[];
}

export interface ContextGlossaryTerm {
  term: string;
  definition: string;
  synonyms: string[];
}

export interface ContextSnapshotData {
  tables: ContextTable[];
  glossary: ContextGlossaryTerm[];
  relationships: Record<string, unknown>[];
  example_queries: { question: string; sql: string }[];
  system_instruction: string;
  role: string | null;
  stats: Record<string, number>;
}

export interface ContextSnapshot {
  agent_id: string;
  stats: Record<string, number>;
  tables: { name: string; description: string; column_count: number }[];
  glossary_terms: string[];
  relationship_count: number;
  example_query_count: number;
  system_instruction_preview: string;
}

// ── Agent Management ───────────────────────────────────────────────

export async function listAgents(): Promise<Agent[]> {
  const resp = await axios.get(`${CA_BASE}/agents`);
  return resp.data.agents || [];
}

export async function createAgent(req: CreateAgentRequest): Promise<Agent> {
  const resp = await axios.post(`${CA_BASE}/agents`, req);
  return resp.data;
}

export async function getAgent(agentId: string): Promise<Agent> {
  const resp = await axios.get(`${CA_BASE}/agents/${agentId}`);
  return resp.data;
}

export async function syncAgent(agentId: string): Promise<{ synced: boolean; context_stats: Record<string, number> }> {
  const resp = await axios.post(`${CA_BASE}/agents/${agentId}/sync`);
  return resp.data;
}

export async function deleteAgent(agentId: string): Promise<void> {
  await axios.delete(`${CA_BASE}/agents/${agentId}`);
}

export async function getContextSnapshot(agentId: string): Promise<ContextSnapshot> {
  const resp = await axios.get(`${CA_BASE}/agents/${agentId}/context-snapshot`);
  return resp.data;
}

// ── Chat ───────────────────────────────────────────────────────────

export interface ChatResponse {
  events: ChatEvent[];
  context_snapshot: ContextSnapshotData | null;
}

export async function chat(req: ChatRequest): Promise<ChatResponse> {
  const resp = await axios.post(`${CA_BASE}/chat`, req);
  return {
    events: resp.data.events || [],
    context_snapshot: resp.data.context_snapshot ?? null,
  };
}

export async function* streamChat(req: ChatRequest): AsyncGenerator<ChatEvent> {
  const response = await fetch(`${CA_BASE}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  });

  if (!response.ok) {
    throw new Error(`Chat stream failed: ${response.status}`);
  }

  const reader = response.body?.getReader();
  if (!reader) return;

  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';

    let currentEventType = '';
    for (const line of lines) {
      if (line.startsWith('event: ')) {
        currentEventType = line.slice(7).trim();
      } else if (line.startsWith('data: ') && currentEventType) {
        try {
          const data = JSON.parse(line.slice(6));
          yield { event_type: currentEventType as ChatEvent['event_type'], ...data };
        } catch {
          // Skip malformed JSON
        }
        currentEventType = '';
      }
    }
  }
}

// ── Health ──────────────────────────────────────────────────────────

export async function getHealth(): Promise<Record<string, unknown>> {
  const resp = await axios.get('/ca-api/health');
  return resp.data;
}
