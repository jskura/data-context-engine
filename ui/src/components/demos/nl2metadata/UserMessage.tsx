interface UserMessageProps {
  content: string;
  timestamp: Date;
}

export default function UserMessage({ content, timestamp }: UserMessageProps) {
  return (
    <div className="flex justify-end mb-4">
      <div className="max-w-[80%]">
        <div className="rounded-xl rounded-br-sm bg-blue-500/10 border border-blue-500/20 px-4 py-3">
          <p className="text-sm text-[var(--text-primary)]">{content}</p>
        </div>
        <div className="text-right mt-1">
          <span className="text-[10px] text-[var(--text-muted)]">
            {timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
          </span>
        </div>
      </div>
    </div>
  );
}
