import type { BatchTableResponse, ColumnSuggestion } from "../../shared/types";
import { ColumnList } from "./ColumnList";

interface Props {
  tableName: string;
  tableData: BatchTableResponse;
  onBack: () => void;
  onInsert: (sql: string) => void;
}

export function DeepDivePanel({ tableName, tableData, onBack, onInsert }: Props) {
  const table = tableData.table.results[0];
  const columns = tableData.columns?.suggestions ?? [];
  const joins = tableData.joins?.joins ?? [];

  return (
    <div className="h-screen flex flex-col bg-[#f8f9fa] text-sm">
      {/* Header */}
      <header className="px-3 py-2 bg-white border-b border-gray-200 flex items-center gap-2">
        <button
          onClick={onBack}
          className="text-gray-500 hover:text-gray-700 text-[14px]"
        >
          &#x2190; Back
        </button>
        <span className="font-semibold text-[14px] text-gray-900">
          {tableName}
        </span>
      </header>

      {/* Content */}
      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
        {/* Table info */}
        {table && (
          <div>
            {table.description && (
              <p className="text-[12px] text-gray-600">{table.description}</p>
            )}
            <div className="flex items-center gap-2 mt-1 text-[11px] text-gray-400">
              {table.dataset_name && <span>{table.dataset_name}</span>}
              {table.schema_name && <span>&middot; {table.schema_name}</span>}
            </div>
          </div>
        )}

        {/* All columns */}
        {columns.length > 0 && (
          <section>
            <h3 className="text-[11px] font-medium text-gray-500 uppercase tracking-wide mb-1">
              Columns ({columns.length})
            </h3>
            <div className="bg-white rounded border border-gray-200 p-2.5">
              <ColumnList columns={columns} initialVisible={100} />
            </div>
          </section>
        )}

        {/* Joins */}
        {joins.length > 0 && (
          <section>
            <h3 className="text-[11px] font-medium text-gray-500 uppercase tracking-wide mb-1">
              Available Joins ({joins.length})
            </h3>
            {joins.map((join, i) => (
              <div
                key={i}
                className="p-2 bg-white rounded border border-gray-200 mb-1"
              >
                <div className="flex items-center gap-1.5">
                  <span className="font-medium text-[13px] text-gray-900">
                    {join.to_table}
                  </span>
                  <span className="text-[11px] text-gray-400 font-mono">
                    {(join.confidence * 100).toFixed(0)}%
                  </span>
                </div>
                <code className="text-[11px] text-gray-500 block mt-0.5">
                  {join.join_condition}
                </code>
                <button
                  onClick={() =>
                    onInsert(
                      `\nJOIN ${join.to_table}\n  ON ${join.join_condition}`
                    )
                  }
                  className="text-[11px] text-blue-600 hover:underline mt-1"
                >
                  + Insert JOIN
                </button>
              </div>
            ))}
          </section>
        )}
      </div>
    </div>
  );
}
