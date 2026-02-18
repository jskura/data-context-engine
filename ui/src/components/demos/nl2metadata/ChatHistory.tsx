import { useRef, useEffect } from 'react';
import UserMessage from './UserMessage.tsx';
import SystemMessage from './SystemMessage.tsx';
import type { ChatGraphData, ChatCitation, ModelClarification } from '../../../api/types.ts';

export interface ChatMessage {
  id: string;
  role: 'user' | 'system';
  content: string;
  graph_data?: ChatGraphData;
  citations?: ChatCitation[];
  confidence?: number;
  follow_ups?: string[];
  technical_details?: string;
  feedback?: 'positive' | 'negative';
  timestamp: Date;
  clarification?: ModelClarification;
  original_question?: string;
}

interface ChatHistoryProps {
  messages: ChatMessage[];
  onFollowUp: (question: string) => void;
  onClarify: (originalQuestion: string, entityId: string) => void;
  onFeedback: (messageId: string, positive: boolean) => void;
  loading?: boolean;
}

export default function ChatHistory({ messages, onFollowUp, onClarify, onFeedback, loading }: ChatHistoryProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  return (
    <div className="flex-1 overflow-auto px-4 py-4">
      {messages.map(msg => {
        if (msg.role === 'user') {
          return <UserMessage key={msg.id} content={msg.content} timestamp={msg.timestamp} />;
        }
        return (
          <SystemMessage
            key={msg.id}
            content={msg.content}
            confidence={msg.confidence}
            citations={msg.citations}
            graphData={msg.graph_data}
            followUps={msg.follow_ups}
            technicalDetails={msg.technical_details}
            timestamp={msg.timestamp}
            clarification={msg.clarification}
            onFollowUp={onFollowUp}
            onClarify={(entityId) => msg.original_question && onClarify(msg.original_question, entityId)}
            onFeedback={(positive) => onFeedback(msg.id, positive)}
          />
        );
      })}

      {loading && (
        <div className="flex justify-start mb-4">
          <div className="rounded-xl bg-[var(--bg-card)] border border-[var(--border)] px-4 py-3">
            <div className="flex items-center gap-2">
              <svg className="animate-spin h-4 w-4 text-blue-500" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
              </svg>
              <span className="text-sm text-[var(--text-muted)]">Thinking...</span>
            </div>
          </div>
        </div>
      )}

      <div ref={bottomRef} />
    </div>
  );
}
