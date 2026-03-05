import { useState } from "react";
import type { JoinSuggestion as JoinData } from "../../shared/types";

interface Props {
  join: JoinData;
  onInsert: (sql: string) => void;
}

const SOURCE_STYLES: Record<string, { label: string; bg: string; text: string }> = {
  foreign_key: { label: "FK", bg: "bg-blue-100", text: "text-blue-800" },
  usage_pattern: { label: "USG", bg: "bg-amber-100", text: "text-amber-800" },
  similarity: { label: "SIM", bg: "bg-purple-100", text: "text-purple-800" },
};

export function JoinSuggestion({ join, onInsert }: Props) {
  const [inserted, setInserted] = useState(false);
  const joinSQL = `\nJOIN ${join.to_table}\n  ON ${join.join_condition}`;

  const confidenceColor =
    join.confidence >= 0.9
      ? "text-green-600"
      : join.confidence >= 0.7
        ? "text-yellow-600"
        : "text-gray-400";

  const source = SOURCE_STYLES[join.source] ?? SOURCE_STYLES.similarity;

  const handleInsert = () => {
    onInsert(joinSQL);
    setInserted(true);
    setTimeout(() => setInserted(false), 1000);
  };

  return (
    <div className="flex items-center justify-between p-2 bg-white rounded border border-gray-200 mb-1 hover:border-blue-300 transition-colors">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="font-medium text-[13px] text-gray-900 truncate">
            {join.to_table}
          </span>
          <span className={`text-[11px] font-mono ${confidenceColor}`}>
            {(join.confidence * 100).toFixed(0)}%
          </span>
          <span
            className={`text-[10px] font-medium px-1.5 py-0.5 rounded ${source.bg} ${source.text}`}
          >
            {source.label}
          </span>
        </div>
        <code className="text-[11px] text-gray-500 block truncate mt-0.5">
          {join.join_condition}
        </code>
      </div>
      <button
        onClick={handleInsert}
        className="ml-2 px-2 py-1 text-[12px] bg-blue-50 text-blue-700 rounded hover:bg-blue-100 transition-colors whitespace-nowrap font-medium"
      >
        {inserted ? "\u2713" : "+ JOIN"}
      </button>
    </div>
  );
}
