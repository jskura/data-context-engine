import { useState } from 'react';
import { ThumbsUp, ThumbsDown } from 'lucide-react';

interface MessageFeedbackProps {
  onFeedback: (positive: boolean) => void;
}

export default function MessageFeedback({ onFeedback }: MessageFeedbackProps) {
  const [submitted, setSubmitted] = useState<boolean | null>(null);

  const handleFeedback = (positive: boolean) => {
    setSubmitted(positive);
    onFeedback(positive);
  };

  if (submitted !== null) {
    return (
      <span className={`text-xs ${submitted ? 'text-green-400' : 'text-red-400'}`}>
        {submitted ? 'Thanks!' : 'Noted'}
      </span>
    );
  }

  return (
    <div className="flex items-center gap-1">
      <button
        onClick={() => handleFeedback(true)}
        className="p-1 rounded hover:bg-green-500/10 text-[var(--text-muted)] hover:text-green-400 transition-colors"
        title="Helpful"
      >
        <ThumbsUp size={12} />
      </button>
      <button
        onClick={() => handleFeedback(false)}
        className="p-1 rounded hover:bg-red-500/10 text-[var(--text-muted)] hover:text-red-400 transition-colors"
        title="Not helpful"
      >
        <ThumbsDown size={12} />
      </button>
    </div>
  );
}
