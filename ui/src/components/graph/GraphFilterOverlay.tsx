import { useState } from 'react';
import { Filter, ChevronDown, ChevronRight } from 'lucide-react';

interface GraphFilterOverlayProps {
  entityTypes: string[];
  relationshipTypes: string[];
  selectedEntityTypes: string[];
  selectedRelationshipTypes: string[];
  minConfidence: number;
  onEntityTypesChange: (types: string[]) => void;
  onRelationshipTypesChange: (types: string[]) => void;
  onMinConfidenceChange: (value: number) => void;
}

export default function GraphFilterOverlay({
  entityTypes,
  relationshipTypes,
  selectedEntityTypes,
  selectedRelationshipTypes,
  minConfidence,
  onEntityTypesChange,
  onRelationshipTypesChange,
  onMinConfidenceChange,
}: GraphFilterOverlayProps) {
  const [expanded, setExpanded] = useState(true);

  const toggleEntityType = (t: string) => {
    onEntityTypesChange(
      selectedEntityTypes.includes(t)
        ? selectedEntityTypes.filter(x => x !== t)
        : [...selectedEntityTypes, t]
    );
  };

  const toggleRelType = (t: string) => {
    onRelationshipTypesChange(
      selectedRelationshipTypes.includes(t)
        ? selectedRelationshipTypes.filter(x => x !== t)
        : [...selectedRelationshipTypes, t]
    );
  };

  return (
    <div className="absolute top-4 left-4 z-10 w-56 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] shadow-lg">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-2 p-3 text-sm font-medium text-[var(--text-primary)]"
      >
        <Filter size={14} />
        Filters
        {expanded ? <ChevronDown size={14} className="ml-auto" /> : <ChevronRight size={14} className="ml-auto" />}
      </button>

      {expanded && (
        <div className="px-3 pb-3 space-y-3 max-h-80 overflow-y-auto">
          {entityTypes.length > 0 && (
            <div>
              <div className="text-xs font-medium text-[var(--text-muted)] uppercase mb-1">Entity Types</div>
              {entityTypes.map(t => (
                <label key={t} className="flex items-center gap-2 py-0.5 text-xs text-[var(--text-secondary)] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedEntityTypes.length === 0 || selectedEntityTypes.includes(t)}
                    onChange={() => toggleEntityType(t)}
                    className="rounded border-[var(--border)]"
                  />
                  {t}
                </label>
              ))}
            </div>
          )}

          {relationshipTypes.length > 0 && (
            <div>
              <div className="text-xs font-medium text-[var(--text-muted)] uppercase mb-1">Relationship Types</div>
              {relationshipTypes.map(t => (
                <label key={t} className="flex items-center gap-2 py-0.5 text-xs text-[var(--text-secondary)] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedRelationshipTypes.length === 0 || selectedRelationshipTypes.includes(t)}
                    onChange={() => toggleRelType(t)}
                    className="rounded border-[var(--border)]"
                  />
                  {t}
                </label>
              ))}
            </div>
          )}

          <div>
            <div className="text-xs font-medium text-[var(--text-muted)] uppercase mb-1">
              Min Confidence: {minConfidence.toFixed(1)}
            </div>
            <input
              type="range"
              min={0}
              max={1}
              step={0.1}
              value={minConfidence}
              onChange={e => onMinConfidenceChange(parseFloat(e.target.value))}
              className="w-full"
            />
          </div>
        </div>
      )}
    </div>
  );
}
