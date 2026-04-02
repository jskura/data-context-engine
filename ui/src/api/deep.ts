import client from './client.ts';
import type {
  ContextGenerationRequest,
  ContextGenerationResponse,
  ContextSearchResponse,
  ContextSearchSSEEvent,
} from './types.ts';

export async function generateContext(
  request: ContextGenerationRequest,
): Promise<ContextGenerationResponse> {
  const { data } = await client.post('/deep/context/generate', request, { timeout: 30000 });
  return data;
}

export async function contextSearch(params: {
  question: string;
  user_role?: string;
  max_tables?: number;
  timeout?: number;
}): Promise<ContextSearchResponse> {
  const { data } = await client.post('/deep/context-search', {
    question: params.question,
    user_role: params.user_role,
    max_tables: params.max_tables ?? 10,
    timeout: params.timeout ?? 60,
    stream: false,
  }, { timeout: 90000 });
  return data;
}

/**
 * Stream context search events via SSE.
 * Returns an async generator yielding SSE events.
 */
export async function* contextSearchStream(params: {
  question: string;
  user_role?: string;
  max_tables?: number;
  timeout?: number;
}): AsyncGenerator<ContextSearchSSEEvent> {
  const baseURL = client.defaults.baseURL || '/api/v1';
  const response = await fetch(`${baseURL}/deep/context-search`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question: params.question,
      user_role: params.user_role,
      max_tables: params.max_tables ?? 10,
      timeout: params.timeout ?? 60,
      stream: true,
    }),
  });

  if (!response.ok) {
    throw new Error(`Context search failed: ${response.statusText}`);
  }

  const reader = response.body?.getReader();
  if (!reader) throw new Error('No response body');

  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';

    let currentEventType = '';
    for (const line of lines) {
      if (line.startsWith('event: ')) {
        currentEventType = line.slice(7).trim();
      } else if (line.startsWith('data: ') && currentEventType) {
        try {
          const data = JSON.parse(line.slice(6));
          yield {
            event_type: currentEventType as ContextSearchSSEEvent['event_type'],
            data,
            timestamp: Date.now() / 1000,
          };
        } catch {
          // Skip malformed JSON
        }
        currentEventType = '';
      }
    }
  }
}
