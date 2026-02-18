import { useRef, useEffect } from 'react';
import ChatMessage from './ChatMessage.tsx';
import type { ChatEvent, ContextSnapshotData } from '../../api/conversationalAnalytics.ts';

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  text?: string;
  events?: ChatEvent[];
  loading?: boolean;
  context_snapshot?: ContextSnapshotData | null;
}

interface Props {
  messages: Message[];
}

export default function ChatThread({ messages }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  if (messages.length === 0) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center space-y-2">
          <div className="text-4xl">💬</div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Ask a Question</h2>
          <p className="text-sm text-[var(--text-muted)] max-w-md">
            Select an agent and ask questions about your data using natural language.
            The agent uses knowledge graph context for accurate answers.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
      {messages.map((msg) => (
        <ChatMessage
          key={msg.id}
          role={msg.role}
          text={msg.text}
          events={msg.events}
          loading={msg.loading}
          context_snapshot={msg.context_snapshot}
        />
      ))}
      <div ref={bottomRef} />
    </div>
  );
}
