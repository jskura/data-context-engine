import client from './client.ts';
import type { ModelChatResponse, ModelStatsResponse } from './types.ts';

export async function sendChatMessage(
  question: string,
  conversation_id?: string,
  role?: string,
  clarification_response?: string,
): Promise<ModelChatResponse> {
  const { data } = await client.post('/nl2sql/model/chat', {
    message: question,
    conversation_id,
    user_role: role,
    clarification_response,
  });

  // Backend returns { conversation_id, message: { content, suggestions, graph_result, clarification, ... } }
  // but frontend ModelChatResponse expects flat { answer, citations, follow_ups, ... }
  const msg = data?.message;
  const gr = msg?.graph_result;
  return {
    answer: msg?.content ?? '',
    confidence: gr?.entities?.[0]?.confidence ?? 0.8,
    citations: (gr?.citations ?? []).map((c: { text?: string; source?: string; entity_id?: string; confidence?: number }) => ({
      source: c.text ?? c.source ?? 'graph',
      entity_id: c.entity_id,
      confidence: c.confidence,
    })),
    graph_data: (gr?.visualization?.nodes?.length ?? 0) > 0
      ? {
          nodes: (gr.visualization.nodes ?? []).map((n: { id: string; label: string; type?: { value?: string } | string }) => ({
            id: n.id,
            label: n.label,
            type: (typeof n.type === 'object' ? n.type?.value : n.type) ?? 'entity',
            properties: {},
          })),
          edges: (gr.visualization.edges ?? []).map((e: { source: string; target: string; type?: { value?: string } | string; label?: string }) => ({
            source: e.source,
            target: e.target,
            type: (typeof e.type === 'object' ? e.type?.value : e.type) ?? '',
            label: e.label,
          })),
        }
      : undefined,
    follow_ups: msg?.suggestions ?? [],
    technical_details: msg?.technical_details ?? undefined,
    query_type: msg?.type ?? 'unknown',
    entities_referenced: (gr?.entities ?? []).map((e: { id: string }) => e.id),
    clarification: msg?.clarification ?? undefined,
    conversation_id: data?.conversation_id,
  };
}

export async function streamChatMessage(
  question: string,
  conversation_id?: string,
  role?: string,
  onChunk?: (chunk: string) => void,
): Promise<ModelChatResponse> {
  const response = await fetch('/api/v1/nl2sql/model/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message: question, conversation_id, user_role: role }),
  });

  if (!response.ok) {
    throw new Error(`Chat stream failed: ${response.statusText}`);
  }

  if (!response.body) {
    throw new Error('No response body for streaming');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let fullText = '';
  let lastParsed: ModelChatResponse | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    const chunk = decoder.decode(value, { stream: true });

    // Parse SSE events
    const lines = chunk.split('\n');
    for (const line of lines) {
      if (line.startsWith('data: ')) {
        const payload = line.slice(6);
        if (payload === '[DONE]') break;
        try {
          const parsed = JSON.parse(payload);
          if (parsed.token) {
            fullText += parsed.token;
            onChunk?.(fullText);
          }
          if (parsed.complete) {
            lastParsed = parsed;
          }
        } catch {
          // Partial JSON, accumulate text
          fullText += payload;
          onChunk?.(fullText);
        }
      }
    }
  }

  return lastParsed ?? {
    answer: fullText,
    confidence: 0,
    citations: [],
    follow_ups: [],
    query_type: 'unknown',
    entities_referenced: [],
  };
}

export async function getModelStats(): Promise<ModelStatsResponse> {
  const { data } = await client.get('/nl2sql/model/stats');
  return data;
}
