/**
 * Model Chat API — calls the NL2Metadata agent endpoint.
 *
 * Routes user questions to the ADK-based NL2Metadata agent, which uses
 * Gemini plus the Graph API tools to answer metadata questions server-side.
 * Conversations are multi-turn: pass back the `conversation_id` from a
 * previous response and the agent resolves follow-ups against earlier turns.
 */

import { createApiClient } from './client.ts';
import type { ChatCitation, ModelChatResponse } from './types.ts';

// The agent runs an LLM tool loop, so it is far slower than a graph query.
const client = createApiClient(120000);

/** Mirrors AskResponse in knowledge_extraction/api/routers/nl2metadata.py. */
interface AskResponse {
  question: string;
  answer_text: string;
  entity_names: string[];
  entity_ids: string[];
  intent_detected: string;
  confidence: number;
  tool_calls: string[];
  has_definition: boolean;
  has_lineage: boolean;
  has_path: boolean;
  has_stats: boolean;
  status: string;
  error?: string | null;
  processing_time_ms: number;
  model_used: string;
  conversation_id?: string | null;
}

function buildCitations(data: AskResponse): ChatCitation[] {
  // entity_names and entity_ids are parallel arrays; either may be shorter.
  const count = Math.max(data.entity_names.length, data.entity_ids.length);
  return Array.from({ length: count }, (_, i) => ({
    source: data.entity_names[i] ?? data.entity_ids[i],
    entity_id: data.entity_ids[i],
    confidence: data.confidence,
  }));
}

function buildTechnicalDetails(data: AskResponse): string {
  const capabilities = [
    data.has_definition && 'definition',
    data.has_lineage && 'lineage',
    data.has_path && 'path',
    data.has_stats && 'stats',
  ].filter(Boolean);

  return [
    `Intent: ${data.intent_detected || 'unknown'}`,
    `Model: ${data.model_used}`,
    `Processing time: ${data.processing_time_ms.toFixed(0)}ms`,
    data.tool_calls.length ? `Tools: ${data.tool_calls.join(', ')}` : 'Tools: none',
    capabilities.length ? `Resolved: ${capabilities.join(', ')}` : null,
    data.status !== 'SUCCESS' ? `Status: ${data.status}` : null,
  ].filter(Boolean).join('\n');
}

function errorResponse(message: string, conversation_id?: string): ModelChatResponse {
  return {
    answer: message,
    confidence: 0,
    citations: [],
    follow_ups: [],
    query_type: 'error',
    entities_referenced: [],
    conversation_id,
  };
}

export async function sendChatMessage(
  question: string,
  conversation_id?: string,
  _role?: string,
  clarification_response?: string,
): Promise<ModelChatResponse> {
  // The agent has no structured clarification round-trip; when the user picks
  // an entity we fold that choice into the question text instead.
  const prompt = clarification_response
    ? `${question}\n\n(Disambiguation: the user means "${clarification_response}".)`
    : question;

  try {
    const { data } = await client.post<AskResponse>('/nl2metadata/ask', {
      question: prompt,
      conversation_id,
    });

    if (data.error) {
      return errorResponse(data.error, data.conversation_id ?? conversation_id);
    }

    return {
      answer: data.answer_text,
      confidence: data.confidence,
      citations: buildCitations(data),
      graph_data: undefined,
      // The agent answers in prose and does not propose follow-up questions.
      follow_ups: [],
      technical_details: buildTechnicalDetails(data),
      query_type: data.intent_detected || 'graph_result',
      entities_referenced: data.entity_names,
      conversation_id: data.conversation_id ?? conversation_id,
    };
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Failed to reach the NL2Metadata agent';
    return errorResponse(`Error: ${message}`, conversation_id);
  }
}

/**
 * The agent endpoint is not streaming, so this resolves in one shot and
 * delivers the whole answer as a single chunk.
 */
export async function streamChatMessage(
  question: string,
  conversation_id?: string,
  role?: string,
  onChunk?: (chunk: string) => void,
): Promise<ModelChatResponse> {
  const response = await sendChatMessage(question, conversation_id, role);
  onChunk?.(response.answer);
  return response;
}

export async function getModelStats(): Promise<Record<string, unknown>> {
  try {
    const { data } = await client.get('/graph/health/');
    return data ?? {};
  } catch {
    return {};
  }
}
