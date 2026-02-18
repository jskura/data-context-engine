import { useState, useMemo, useEffect } from 'react';
import { ChevronRight, ChevronDown, Search, Sparkles, Database, X } from 'lucide-react';
import CoverageBar from './CoverageBar.tsx';
import type { DatasetCoverage, DraftStatus } from '../../api/types.ts';

interface DatasetGroup {
  datasetId: string;
  tables: {
    entity_id: string;
    name: string;
    has_description: boolean;
    draft_status: DraftStatus | null;
  }[];
  coverage: DatasetCoverage | null;
}

interface WizardTableSelectorProps {
  datasets: DatasetGroup[];
  selectedEntityId: string | null;
  onSelectTable: (entityId: string, tableName: string) => void;
  onGenerateClick: (entityId: string, tableName: string) => void;
  onBatchGenerateClick?: (datasetId: string, entityIds: string[]) => void;
  loading: boolean;
}

export default function WizardTableSelector({
  datasets,
  selectedEntityId,
  onSelectTable,
  onGenerateClick,
  onBatchGenerateClick,
  loading,
}: WizardTableSelectorProps) {
  const [filter, setFilter] = useState('');
  const [expandedDatasets, setExpandedDatasets] = useState<Set<string>>(new Set());

  const filteredDatasets = useMemo(() => {
    if (!filter.trim()) return datasets;
    const lower = filter.toLowerCase();
    return datasets
      .map(ds => ({
        ...ds,
        tables: ds.tables.filter(t => t.name.toLowerCase().includes(lower) || t.entity_id.toLowerCase().includes(lower)),
      }))
      .filter(ds => ds.tables.length > 0 || ds.datasetId.toLowerCase().includes(lower));
  }, [datasets, filter]);

  // Auto-expand dataset groups that have matching tables when filter is active
  useEffect(() => {
    if (filter.trim()) {
      setExpandedDatasets(new Set(filteredDatasets.map(ds => ds.datasetId)));
    }
  }, [filter, filteredDatasets]);

  const toggleDataset = (datasetId: string) => {
    setExpandedDatasets(prev => {
      const next = new Set(prev);
      if (next.has(datasetId)) next.delete(datasetId);
      else next.add(datasetId);
      return next;
    });
  };

  const getStatusColor = (status: DraftStatus | null, hasDescription: boolean) => {
    if (status === 'accepted' || status === 'edited') return 'bg-emerald-500';
    if (status === 'pending') return 'bg-amber-500';
    if (status === 'published') return 'bg-blue-500';
    if (status === 'rejected') return 'bg-red-500';
    if (hasDescription) return 'bg-emerald-500';
    return 'bg-gray-500/40';
  };

  if (loading) {
    return (
      <div className="flex flex-col h-full border-r border-[var(--border)] bg-[var(--bg-surface)]">
        <div className="p-3 border-b border-[var(--border)]">
          <div className="h-8 bg-[var(--bg-card)] animate-pulse rounded-lg" />
        </div>
        <div className="flex-1 p-3 space-y-3">
          {[1, 2, 3, 4].map(i => (
            <div key={i} className="space-y-2">
              <div className="h-5 w-32 bg-[var(--bg-card)] animate-pulse rounded" />
              <div className="h-3 w-full bg-[var(--bg-card)] animate-pulse rounded" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full border-r border-[var(--border)] bg-[var(--bg-surface)]">
      {/* Search */}
      <div className="p-3 border-b border-[var(--border)]">
        <div className="relative">
          <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            value={filter}
            onChange={e => setFilter(e.target.value)}
            placeholder="Filter tables..."
            className="w-full pl-8 pr-3 py-1.5 text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-blue-500/50"
          />
        </div>
      </div>

      {/* Dataset list */}
      <div className="flex-1 overflow-y-auto">
        {filteredDatasets.length === 0 && (
          <div className="p-4 text-center">
            {filter ? (
              <div className="space-y-2">
                <p className="text-sm text-[var(--text-muted)]">
                  No tables matching &lsquo;{filter}&rsquo;
                </p>
                <button
                  onClick={() => setFilter('')}
                  className="inline-flex items-center gap-1 text-xs text-blue-400 hover:text-blue-300 transition-colors"
                >
                  <X size={12} />
                  Clear filter
                </button>
              </div>
            ) : (
              <div className="space-y-2 py-4">
                <Database size={24} className="mx-auto text-[var(--text-muted)] opacity-50" />
                <p className="text-sm text-[var(--text-muted)]">No tables in the graph yet</p>
                <p className="text-xs text-[var(--text-muted)] opacity-70">
                  Run extraction pipelines to discover tables and views
                </p>
              </div>
            )}
          </div>
        )}
        {filteredDatasets.map(ds => {
          const isExpanded = expandedDatasets.has(ds.datasetId);
          const documented = ds.tables.filter(t => t.has_description).length;
          const hasDraft = ds.tables.filter(t => t.draft_status === 'pending').length;
          const total = ds.tables.length;

          const undocumented = ds.tables.filter(t => !t.has_description && t.draft_status !== 'pending' && t.draft_status !== 'accepted' && t.draft_status !== 'edited');

          return (
            <div key={ds.datasetId}>
              {/* Dataset header */}
              <div className="flex items-center group">
                <button
                  onClick={() => toggleDataset(ds.datasetId)}
                  className="flex items-center gap-2 flex-1 px-3 py-2 text-left hover:bg-[var(--bg-card)] transition-colors"
                >
                  {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  <span className="text-sm font-medium text-[var(--text-primary)] flex-1 truncate">
                    {ds.datasetId}
                  </span>
                  <span className="text-xs text-[var(--text-muted)]">{total}</span>
                </button>
                {onBatchGenerateClick && undocumented.length > 0 && (
                  <button
                    onClick={e => {
                      e.stopPropagation();
                      onBatchGenerateClick(
                        ds.datasetId,
                        undocumented.map(t => t.entity_id),
                      );
                    }}
                    title={`Generate descriptions for ${undocumented.length} undocumented tables`}
                    className="opacity-0 group-hover:opacity-100 mr-2 p-1 rounded hover:bg-purple-500/20 text-purple-400 transition-opacity"
                  >
                    <Sparkles size={14} />
                  </button>
                )}
              </div>

              {/* Coverage bar for dataset */}
              {!isExpanded && (
                <div className="px-3 pb-2">
                  <CoverageBar documented={documented} hasDraft={hasDraft} total={total} />
                </div>
              )}

              {/* Table list */}
              {isExpanded && (
                <div className="pb-1">
                  {ds.tables.map(table => {
                    const isSelected = selectedEntityId === table.entity_id;
                    return (
                      <div
                        key={table.entity_id}
                        className={`flex items-center gap-2 px-3 py-1.5 ml-4 cursor-pointer transition-colors group ${
                          isSelected
                            ? 'bg-blue-500/10 border-l-2 border-blue-500'
                            : 'hover:bg-[var(--bg-card)] border-l-2 border-transparent'
                        }`}
                        onClick={() => onSelectTable(table.entity_id, table.name)}
                      >
                        {/* Status dot */}
                        <div className={`w-2 h-2 rounded-full flex-shrink-0 ${getStatusColor(table.draft_status, table.has_description)}`} />
                        <span className="text-sm text-[var(--text-secondary)] truncate flex-1">
                          {table.name}
                        </span>
                        {/* Generate button on hover */}
                        <button
                          onClick={e => { e.stopPropagation(); onGenerateClick(table.entity_id, table.name); }}
                          title="Generate descriptions"
                          className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-blue-500/20 text-blue-400 transition-opacity"
                        >
                          <Sparkles size={14} />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
