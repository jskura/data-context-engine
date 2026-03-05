import { useState } from "react";
import type { ColumnSuggestion } from "../../shared/types";

interface Props {
  columns: ColumnSuggestion[];
  initialVisible?: number;
}

function getColumnRole(col: ColumnSuggestion): {
  label: string;
  bg: string;
  text: string;
} {
  if (col.relevance_score >= 1.0) return { label: "Key", bg: "bg-blue-100", text: "text-blue-800" };
  if (col.relevance_score >= 0.9) return { label: "Key", bg: "bg-blue-100", text: "text-blue-800" };
  if (col.data_type?.match(/FLOAT|NUMERIC|DECIMAL|INT/i) && !col.name.endsWith("_id"))
    return { label: "Msr", bg: "bg-green-100", text: "text-green-800" };
  if (col.sample_values?.length > 0 && col.sample_values.length <= 20)
    return { label: "Dim", bg: "bg-yellow-100", text: "text-yellow-800" };
  return { label: "Attr", bg: "bg-gray-100", text: "text-gray-600" };
}

export function ColumnList({ columns, initialVisible = 6 }: Props) {
  const [showAll, setShowAll] = useState(false);
  const visible = showAll ? columns : columns.slice(0, initialVisible);
  const remaining = columns.length - initialVisible;

  return (
    <div className="mt-1.5">
      <div className="space-y-0.5">
        {visible.map((col) => {
          const role = getColumnRole(col);
          return (
            <div
              key={col.canonical_id}
              className="flex items-center gap-1.5 py-0.5"
            >
              <span
                className={`text-[10px] font-medium px-1.5 py-0.5 rounded ${role.bg} ${role.text} w-[28px] text-center shrink-0`}
              >
                {role.label}
              </span>
              <span className="text-[11px] font-mono text-gray-900 truncate">
                {col.name}
              </span>
              <span className="text-[11px] font-mono text-gray-400 ml-auto shrink-0">
                {col.data_type}
              </span>
            </div>
          );
        })}
      </div>
      {!showAll && remaining > 0 && (
        <button
          onClick={() => setShowAll(true)}
          className="text-[11px] text-blue-600 hover:underline mt-1"
        >
          +{remaining} more columns
        </button>
      )}
    </div>
  );
}
