import { useState, useCallback, useRef } from 'react';
import { useRole } from '../hooks/useRole.ts';
import ChatHistory from '../components/demos/nl2metadata/ChatHistory.tsx';
import type { ChatMessage } from '../components/demos/nl2metadata/ChatHistory.tsx';
import ChatInput from '../components/demos/nl2metadata/ChatInput.tsx';
import OnboardingCard from '../components/demos/nl2metadata/OnboardingCard.tsx';
import { createReasoningEvent, emitEvents } from '../components/demos/shared/ReasoningEmitter.ts';
import { sendChatMessage } from '../api/modelChat.ts';

export default function DemoNl2Metadata() {
  const { role } = useRole();
  const conversationId = useRef<string | null>(null);
  const sessionId = useRef(crypto.randomUUID());

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);

  const handleSend = useCallback(async (question: string, clarificationEntityId?: string) => {
    // Only add a user bubble when this isn't a silent clarification re-send
    if (!clarificationEntityId) {
      const userMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'user',
        content: question,
        timestamp: new Date(),
      };
      setMessages(prev => [...prev, userMsg]);
    }
    setLoading(true);

    // Emit context_assembly event for the question
    emitEvents([
      createReasoningEvent({
        event_type: 'context_assembly',
        agent_id: 'demo_nl2metadata_v1',
        session_id: sessionId.current,
        user_role: role,
        confidence: 0.5,
        context_snapshot: { question, conversation_id: conversationId.current },
      }),
    ]);

    try {
      const response = await sendChatMessage(question, conversationId.current ?? undefined, role, clarificationEntityId);

      // Track conversation_id returned by backend for multi-turn continuity
      if (response.conversation_id) {
        conversationId.current = response.conversation_id;
      }

      const systemMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'system',
        content: response.answer,
        confidence: response.confidence,
        citations: response.citations,
        graph_data: response.graph_data,
        follow_ups: response.follow_ups,
        technical_details: response.technical_details,
        timestamp: new Date(),
        clarification: response.clarification,
        original_question: question,
      };
      setMessages(prev => [...prev, systemMsg]);
    } catch (err) {
      const errorMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'system',
        content: `Error: ${err instanceof Error ? err.message : 'Failed to get response'}`,
        timestamp: new Date(),
      };
      setMessages(prev => [...prev, errorMsg]);
    } finally {
      setLoading(false);
    }
  }, [role]);

  const handleFollowUp = useCallback((question: string) => {
    // Emit table_selection event for follow-up click
    emitEvents([
      createReasoningEvent({
        event_type: 'table_selection',
        agent_id: 'demo_nl2metadata_v1',
        session_id: sessionId.current,
        user_role: role,
        confidence: 1.0,
        context_snapshot: { follow_up_question: question },
      }),
    ]);

    handleSend(question);
  }, [handleSend, role]);

  const handleClarify = useCallback((originalQuestion: string, entityId: string) => {
    handleSend(originalQuestion, entityId);
  }, [handleSend]);

  const handleFeedback = useCallback((messageId: string, positive: boolean) => {
    setMessages(prev =>
      prev.map(m =>
        m.id === messageId ? { ...m, feedback: positive ? 'positive' : 'negative' } : m,
      ),
    );

    const msg = messages.find(m => m.id === messageId);
    emitEvents([
      createReasoningEvent({
        event_type: 'outcome',
        agent_id: 'demo_nl2metadata_v1',
        session_id: sessionId.current,
        user_role: role,
        confidence: positive ? 1.0 : 0,
        user_accepted: positive,
        context_snapshot: {
          message_id: messageId,
          response_confidence: msg?.confidence,
          entities_referenced: msg?.citations?.map(c => c.entity_id).filter(Boolean) ?? [],
        },
      }),
    ]);
  }, [messages, role]);

  return (
    <div className="flex flex-col h-[calc(100vh-3rem)] max-w-4xl mx-auto">
      <div className="px-6 py-4 border-b border-[var(--border)]">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">NL2 Metadata Explorer</h1>
      </div>

      {messages.length === 0 && !loading ? (
        <div className="flex-1 flex items-center justify-center p-6">
          <OnboardingCard onSelect={handleSend} />
        </div>
      ) : (
        <ChatHistory
          messages={messages}
          onFollowUp={handleFollowUp}
          onClarify={handleClarify}
          onFeedback={handleFeedback}
          loading={loading}
        />
      )}

      <ChatInput onSend={handleSend} disabled={loading} />
    </div>
  );
}
