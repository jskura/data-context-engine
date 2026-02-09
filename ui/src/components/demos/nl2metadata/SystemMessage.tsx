import { useState } from 'react';
import { ChevronRight, ChevronDown } from 'lucide-react';
import type { ChatCitation, ChatGraphData } from '../../../api/types.ts';
import InlineGraph from './InlineGraph.tsx';
import FollowUpChips from './FollowUpChips.tsx';
import MessageFeedback from './MessageFeedback.tsx';

interface SystemMessageProps {
  content: string;
  confidence?: number;
  citations?: ChatCitation[];
  graphData?: ChatGraphData;
  followUps?: string[];
  technicalDetails?: string;
  timestamp: Date;
  onFollowUp: (question: string) => void;
  onFeedback: (positive: boolean) => void;
}

export default function SystemMessage({
  content,
  confidence,
  citations,
  graphData,
  followUps,
  technicalDetails,
  timestamp,
  onFollowUp,
  onFeedback,
}: SystemMessageProps) {
  const [showDetails, setShowDetails] = useState(false);

  const confidenceColor = (confidence ?? 0) >= 0.8
    ? 'text-green-400'
    : (confidence ?? 0) >= 0.5
      ? 'text-amber-400'
      : 'text-red-400';

  return (
    <div className="flex justify-start mb-4">
      <div className="max-w-[90%]">
        <div className="rounded-xl rounded-bl-sm bg-[var(--bg-card)] border border-[var(--border)] px-4 py-3">
          {/* Main content */}
          <div className="text-sm text-[var(--text-primary)] whitespace-pre-wrap">{content}</div>

          {/* Citations */}
          {citations && citations.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-2">
              {citations.map((c, i) => (
                <span key={i} className="px-1.5 py-0.5 rounded bg-[var(--bg-surface)] text-[10px] text-[var(--text-muted)]">
                  ({c.source}{c.confidence != null ? `, ${c.confidence.toFixed(2)}` : ''})
                </span>
              ))}
            </div>
          )}

          {/* Inline graph */}
          {graphData && graphData.nodes.length > 0 && (
            <InlineGraph data={graphData} />
          )}

          {/* Technical details */}
          {technicalDetails && (
            <div className="mt-2">
              <button
                onClick={() => setShowDetails(!showDetails)}
                className="flex items-center gap-1 text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors"
              >
                {showDetails ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                Technical Details
              </button>
              {showDetails && (
                <pre className="mt-1 text-xs text-[var(--text-muted)] bg-[var(--bg-surface)] rounded p-2 overflow-auto max-h-32 whitespace-pre-wrap">
                  {technicalDetails}
                </pre>
              )}
            </div>
          )}

          {/* Follow-up suggestions */}
          {followUps && (
            <FollowUpChips suggestions={followUps} onSelect={onFollowUp} />
          )}

          {/* Footer: feedback + confidence + timestamp */}
          <div className="flex items-center justify-between mt-3 pt-2 border-t border-[var(--border)]">
            <MessageFeedback onFeedback={onFeedback} />
            <div className="flex items-center gap-3">
              {confidence != null && (
                <span className={`text-xs font-mono ${confidenceColor}`}>
                  {(confidence * 100).toFixed(0)}%
                </span>
              )}
              <span className="text-[10px] text-[var(--text-muted)]">
                {timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
