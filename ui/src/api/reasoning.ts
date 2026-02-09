import client from './client.ts';
import type { ReasoningEvent } from './types.ts';

export async function emitReasoningEvents(events: ReasoningEvent[]): Promise<void> {
  await client.post('/reasoning/events', { events });
}

export async function submitFeedback(feedback: {
  feedback_type: string;
  signal: string;
  source: string;
  entity_id?: string;
  relationship_id?: string;
  details?: Record<string, unknown>;
}): Promise<void> {
  await client.post('/feedback/', feedback);
}
