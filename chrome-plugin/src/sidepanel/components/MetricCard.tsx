import { useState } from "react";

interface Props {
  term: string;
  definition: string | null;
  sqlExpression: string | null;
  confidence: number;
  onCopy: (sql: string) => void;
}

export function MetricCard({ term, definition, sqlExpression, confidence, onCopy }: Props) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    if (sqlExpression) {
      navigator.clipboard.writeText(sqlExpression);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    }
  };

  return (
    <div className="p-2.5 bg-white rounded border border-gray-200 mb-1 hover:border-blue-300 transition-colors">
      <div className="flex items-center justify-between">
        <span className="font-medium text-[13px] text-gray-900">
          &ldquo;{term}&rdquo;
        </span>
        {confidence >= 0.9 && (
          <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-green-50 text-green-700">
            Governed
          </span>
        )}
      </div>
      {definition && (
        <p className="text-[12px] text-gray-500 mt-0.5">{definition}</p>
      )}
      {sqlExpression && (
        <div className="mt-1.5">
          <code className="text-[11px] font-mono text-gray-700 bg-gray-50 px-2 py-1 rounded block">
            {sqlExpression}
          </code>
          <button
            onClick={handleCopy}
            className="text-[11px] text-gray-500 hover:text-gray-700 mt-1 flex items-center gap-1"
          >
            {copied ? "Copied!" : "Copy SQL \u{1F4CB}"}
          </button>
        </div>
      )}
    </div>
  );
}
