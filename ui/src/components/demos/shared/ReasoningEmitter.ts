import type { ReasoningEvent } from '../../../api/types.ts';
import { emitReasoningEvents } from '../../../api/reasoning.ts';

export function createReasoningEvent(
  overrides: Partial<ReasoningEvent> & { event_type: string; agent_id: string },
): ReasoningEvent {
  return {
    event_id: crypto.randomUUID(),
    chosen_entity_ids: [],
    rejected_entity_ids: [],
    relationship_ids_used: [],
    confidence: 0,
    context_snapshot: {},
    ...overrides,
  };
}

/** Fire-and-forget: emits reasoning events without blocking the UI. */
export function emitEvents(events: ReasoningEvent[]): void {
  emitReasoningEvents(events).catch(() => {
    // Fire-and-forget: never block UI on emission failure
  });
}
