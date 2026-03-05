import { useState } from "react";
import type { TableSearchResult, ColumnSuggestion } from "../../shared/types";
import { ColumnList } from "./ColumnList";

interface Props {
  table: TableSearchResult;
  columns: ColumnSuggestion[];
  onDeepDive: () => void;
}

export function TableCard({ table, columns, onDeepDive }: Props) {
  const [expanded, setExpanded] = useState(true);

  const confidenceColor =
    table.confidence >= 0.9
      ? "bg-green-600"
      : table.confidence >= 0.7
        ? "bg-yellow-600"
        : "bg-gray-400";

  return (
    <div className="bg-white rounded border border-gray-200 mb-2 hover:border-blue-300 transition-colors">
      {/* Header - always visible */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full text-left p-2.5 flex items-start gap-2"
      >
        <span className="text-gray-400 text-[14px] mt-0.5 select-none">
          {expanded ? "\u25BE" : "\u25B8"}
        </span>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="font-medium text-[13px] text-gray-900 truncate">
              {table.name}
            </span>
            <span
              className={`inline-block w-2 h-2 rounded-full ${confidenceColor} shrink-0`}
              title={`Confidence: ${(table.confidence * 100).toFixed(0)}%`}
            />
          </div>
          {table.description && (
            <p className="text-[12px] text-gray-500 truncate mt-0.5">
              {table.description}
            </p>
          )}
        </div>
      </button>

      {/* Expanded content */}
      {expanded && (
        <div className="px-2.5 pb-2.5 border-t border-gray-100">
          {columns.length > 0 && <ColumnList columns={columns} />}
          <button
            onClick={onDeepDive}
            className="text-[12px] text-blue-600 hover:underline mt-1.5"
          >
            Deep Dive &#x2197;
          </button>
        </div>
      )}
    </div>
  );
}
