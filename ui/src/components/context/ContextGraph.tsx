import { useMemo } from 'react';
import type cytoscape from 'cytoscape';
import GraphCanvas from '../graph/GraphCanvas.tsx';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import type { ContextPackage } from '../../api/types.ts';

interface ContextGraphProps {
  contextPackage: ContextPackage;
}

export default function ContextGraph({ contextPackage }: ContextGraphProps) {
  const { open: openEntity } = useEntityDetail();

  const elements = useMemo((): cytoscape.ElementDefinition[] => {
    const nodes: cytoscape.ElementDefinition[] = [];
    const edges: cytoscape.ElementDefinition[] = [];
    const nodeIds = new Set<string>();

    // Add business concept nodes
    for (const concept of contextPackage.business_concepts ?? []) {
      const id = `concept:${concept.concept}`;
      if (nodeIds.has(id)) continue;
      nodeIds.add(id);
      nodes.push({
        group: 'nodes',
        data: {
          id,
          label: concept.concept,
          entity_type: concept.type || 'dimension',
          source_system: 'context',
          relationship_count: 1,
        },
      });
    }

    // Add metric definition nodes
    for (const metric of contextPackage.metric_definitions ?? []) {
      const id = `metric:${metric.name}`;
      if (nodeIds.has(id)) continue;
      nodeIds.add(id);
      nodes.push({
        group: 'nodes',
        data: {
          id,
          label: metric.label || metric.name,
          entity_type: 'dbt_metric',
          source_system: 'semantic',
          relationship_count: metric.measures.length + metric.dimensions.length,
        },
      });

      // Connect concept → metric if a matching concept exists
      const conceptId = `concept:${metric.name}`;
      if (nodeIds.has(conceptId)) {
        edges.push({
          group: 'edges',
          data: {
            source: conceptId,
            target: id,
            relationship_type: 'RESOLVES_TO',
            confidence: metric.relevance_score,
          },
        });
      }
    }

    // Add table nodes
    for (const table of contextPackage.recommended_tables ?? []) {
      const id = table.canonical_id || `table:${table.name}`;
      if (nodeIds.has(id)) continue;
      nodeIds.add(id);
      nodes.push({
        group: 'nodes',
        data: {
          id,
          label: table.name,
          entity_type: 'table',
          source_system: 'physical',
          relationship_count: table.columns.length,
          discovery_source: table.discovery_source || 'keyword',
        },
      });
    }

    // Edges: semantic mappings (concept → table via model_references)
    for (const mapping of contextPackage.semantic_mappings ?? []) {
      const conceptId = `concept:${mapping.concept.concept}`;
      if (!nodeIds.has(conceptId)) continue;
      for (const modelRef of mapping.model_references ?? []) {
        const tableNode = (contextPackage.recommended_tables ?? []).find(
          t => t.canonical_id === modelRef || t.name === modelRef,
        );
        if (tableNode) {
          const tableId = tableNode.canonical_id || `table:${tableNode.name}`;
          if (nodeIds.has(tableId)) {
            edges.push({
              group: 'edges',
              data: {
                source: conceptId,
                target: tableId,
                relationship_type: 'MAPS_TO',
                confidence: mapping.confidence,
              },
            });
          }
        }
      }
    }

    // Edges: join paths between tables
    for (const jp of contextPackage.join_paths ?? []) {
      for (let i = 0; i < jp.tables.length - 1; i++) {
        const srcTable = (contextPackage.recommended_tables ?? []).find(
          t => t.canonical_id === jp.tables[i] || t.name === (jp.table_names?.[i] ?? ''),
        );
        const tgtTable = (contextPackage.recommended_tables ?? []).find(
          t => t.canonical_id === jp.tables[i + 1] || t.name === (jp.table_names?.[i + 1] ?? ''),
        );
        if (srcTable && tgtTable) {
          const srcId = srcTable.canonical_id || `table:${srcTable.name}`;
          const tgtId = tgtTable.canonical_id || `table:${tgtTable.name}`;
          if (nodeIds.has(srcId) && nodeIds.has(tgtId)) {
            edges.push({
              group: 'edges',
              data: {
                source: srcId,
                target: tgtId,
                relationship_type: 'JOINS',
                confidence: jp.path_confidence,
              },
            });
          }
        }
      }
    }

    return [...nodes, ...edges];
  }, [contextPackage]);

  if (elements.length === 0) {
    return (
      <div className="h-[300px] flex items-center justify-center text-sm text-[var(--text-muted)] border border-[var(--border)] rounded-xl bg-[var(--bg-card)]">
        No graph data to display
      </div>
    );
  }

  return (
    <div className="h-[400px]">
      <GraphCanvas
        elements={elements}
        layout="dagre"
        onNodeClick={(nodeId) => {
          // Only open entity detail for real entities (not concept: prefix)
          if (!nodeId.startsWith('concept:')) {
            openEntity(nodeId);
          }
        }}
      />
    </div>
  );
}
