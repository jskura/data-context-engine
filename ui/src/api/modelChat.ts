import client from './client.ts';
import type { ModelChatResponse, ModelStatsResponse } from './types.ts';

export async function sendChatMessage(
  question: string,
  conversation_id?: string,
  role?: string,
): Promise<ModelChatResponse> {
  const { data } = await client.post('/nl2sql/model/chat', {
    message: question,
    conversation_id,
    user_role: role,
  });
  return data;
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
