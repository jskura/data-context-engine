import { useMemo } from 'react';
import GraphCanvas from '../../graph/GraphCanvas.tsx';
import type { ChatGraphData } from '../../../api/types.ts';
import type cytoscape from 'cytoscape';

interface InlineGraphProps {
  data: ChatGraphData;
}

export default function InlineGraph({ data }: InlineGraphProps) {
  const elements: cytoscape.ElementDefinition[] = useMemo(() => {
    const nodes = data.nodes.map(n => ({
      data: {
        id: n.id,
        label: n.label,
        entity_type: n.type,
        source_system: '',
        ...(n.properties ?? {}),
      },
    }));

    const edges = data.edges.map((e, i) => ({
      data: {
        id: `edge-${i}`,
        source: e.source,
        target: e.target,
        relationship_type: e.type,
        label: e.label ?? e.type,
        confidence: 1,
      },
    }));

    return [...nodes, ...edges];
  }, [data]);

  if (elements.length === 0) return null;

  return (
    <div className="h-48 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden my-3">
      <GraphCanvas elements={elements} layout="dagre" />
    </div>
  );
}
