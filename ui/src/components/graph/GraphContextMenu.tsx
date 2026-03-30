import { useNavigate } from 'react-router-dom';
import { Sparkles, ExternalLink, Eye, GitBranch, Network, Route, BookOpen } from 'lucide-react';

interface GraphContextMenuProps {
  nodeId: string;
  nodeName: string;
  position: { x: number; y: number };
  draftStatus: string | null;
  onClose: () => void;
  onGenerateDescription: (nodeId: string) => void;
  onShowContext: (nodeId: string) => void;
  onExpandNeighborhood?: (nodeId: string) => void;
  onFindPathsFrom?: (nodeId: string) => void;
  onFindPathsTo?: (nodeId: string) => void;
  pathSourceSelected?: boolean;
  onLinkToGlossaryTerm?: (nodeId: string) => void;
}

export default function GraphContextMenu({
  nodeId,
  nodeName,
  position,
  draftStatus,
  onClose,
  onGenerateDescription,
  onShowContext,
  onExpandNeighborhood,
  onFindPathsFrom,
  onFindPathsTo,
  pathSourceSelected,
  onLinkToGlossaryTerm,
}: GraphContextMenuProps) {
  const navigate = useNavigate();

  return (
    <div
      className="absolute z-30 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-xl py-1 min-w-[220px]"
      style={{ left: position.x, top: position.y }}
    >
      {/* Header */}
      <div className="px-3 py-1.5 text-xs font-medium text-[var(--text-muted)] border-b border-[var(--border)] truncate">
        {nodeName || nodeId}
      </div>

      {/* Wizard actions */}
      <button
        onClick={() => { onGenerateDescription(nodeId); onClose(); }}
        className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
      >
        <Sparkles size={14} className="text-teal-400" />
        Generate Description
      </button>

      <button
        onClick={() => { navigate(`/wizard?entity_id=${encodeURIComponent(nodeId)}`); onClose(); }}
        className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
      >
        <ExternalLink size={14} className="text-blue-400" />
        Open in Wizard
      </button>

      {draftStatus && (
        <button
          onClick={() => { onShowContext(nodeId); onClose(); }}
          className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
        >
          <Eye size={14} className="text-amber-400" />
          Show Generation Context
        </button>
      )}

      {onLinkToGlossaryTerm && (
        <button
          onClick={() => { onLinkToGlossaryTerm(nodeId); onClose(); }}
          className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
        >
          <BookOpen size={14} className="text-[#C4A46C]" />
          Link to Glossary Term...
        </button>
      )}

      <div className="border-t border-[var(--border)] my-0.5" />

      {/* Path actions */}
      {onFindPathsFrom && (
        <button
          onClick={() => { onFindPathsFrom(nodeId); onClose(); }}
          className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
        >
          <Route size={14} className="text-[#C4A46C]" />
          Find Paths From Here
        </button>
      )}

      {onFindPathsTo && (
        <button
          onClick={() => { onFindPathsTo(nodeId); onClose(); }}
          className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
        >
          <Route size={14} className="text-[#C4A46C]" />
          Find Paths To Here
          {pathSourceSelected && (
            <span className="ml-auto text-[10px] text-[#C4A46C]">source set</span>
          )}
        </button>
      )}

      {(onFindPathsFrom || onFindPathsTo) && (
        <div className="border-t border-[var(--border)] my-0.5" />
      )}

      {onExpandNeighborhood && (
        <button
          onClick={() => { onExpandNeighborhood(nodeId); onClose(); }}
          className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
        >
          <GitBranch size={14} className="text-[var(--text-muted)]" />
          Expand Neighborhood
        </button>
      )}

      <button
        onClick={() => { navigate(`/lineage?entity_id=${encodeURIComponent(nodeId)}`); onClose(); }}
        className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
      >
        <Network size={14} className="text-[var(--text-muted)]" />
        View Lineage
      </button>
    </div>
  );
}
