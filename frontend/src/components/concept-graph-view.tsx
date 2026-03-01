"use client";

import { useMemo, useState } from "react";
import { GitBranch, Layers, Link2 } from "lucide-react";
import { ConceptDetail, ConceptGraph } from "@/types";

interface ConceptGraphViewProps {
  graph: ConceptGraph;
  concepts: ConceptDetail[];
  search: string;
  mode?: GraphViewMode;
}

export type GraphViewMode = "radial" | "layered";

type NodePos = {
  x: number;
  y: number;
};

const EDGE_STYLES = {
  part_of: {
    stroke: "rgba(129, 140, 248, 0.85)",
    label: "part_of",
    icon: Layers,
  },
  related_to: {
    stroke: "rgba(45, 212, 191, 0.85)",
    label: "related_to",
    icon: Link2,
  },
} as const;

export function ConceptGraphView({ graph, concepts, search, mode = "radial" }: ConceptGraphViewProps) {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const conceptById = useMemo(
    () => new Map(concepts.map((concept) => [concept.id, concept])),
    [concepts],
  );

  const degreeMap = useMemo(() => {
    const degree = new Map<string, number>();
    for (const node of graph.nodes) degree.set(node.id, 0);
    for (const edge of graph.edges) {
      degree.set(edge.source, (degree.get(edge.source) ?? 0) + 1);
      degree.set(edge.target, (degree.get(edge.target) ?? 0) + 1);
    }
    return degree;
  }, [graph.edges, graph.nodes]);

  const positions = useMemo(() => {
    if (mode === "radial") {
      const centerX = 500;
      const centerY = 290;
      const count = graph.nodes.length;
      const radius = Math.max(130, Math.min(260, 110 + count * 10));
      const map = new Map<string, NodePos>();

      if (count === 1) {
        map.set(graph.nodes[0].id, { x: centerX, y: centerY });
        return map;
      }

      graph.nodes.forEach((node, index) => {
        const angle = (index / Math.max(1, count)) * Math.PI * 2 - Math.PI / 2;
        const jitter = (index % 3) * 9;
        map.set(node.id, {
          x: centerX + Math.cos(angle) * (radius + jitter),
          y: centerY + Math.sin(angle) * (radius - jitter),
        });
      });

      return map;
    }

    const adjacency = new Map<string, Set<string>>();
    for (const node of graph.nodes) adjacency.set(node.id, new Set<string>());
    for (const edge of graph.edges) {
      adjacency.get(edge.source)?.add(edge.target);
      adjacency.get(edge.target)?.add(edge.source);
    }

    const rootId = graph.nodes
      .map((n) => ({ id: n.id, degree: adjacency.get(n.id)?.size ?? 0 }))
      .sort((a, b) => b.degree - a.degree)[0]?.id;

    const depth = new Map<string, number>();
    if (rootId) {
      const queue: string[] = [rootId];
      depth.set(rootId, 0);
      while (queue.length) {
        const current = queue.shift()!;
        const currentDepth = depth.get(current) ?? 0;
        for (const next of adjacency.get(current) ?? []) {
          if (!depth.has(next)) {
            depth.set(next, currentDepth + 1);
            queue.push(next);
          }
        }
      }
    }

    let maxDepth = 0;
    for (const d of depth.values()) maxDepth = Math.max(maxDepth, d);
    for (const node of graph.nodes) {
      if (!depth.has(node.id)) {
        maxDepth += 1;
        depth.set(node.id, maxDepth);
      }
    }

    const layers = new Map<number, string[]>();
    for (const node of graph.nodes) {
      const d = depth.get(node.id) ?? 0;
      const row = layers.get(d) ?? [];
      row.push(node.id);
      layers.set(d, row);
    }

    const map = new Map<string, NodePos>();
    const sortedLayerKeys = [...layers.keys()].sort((a, b) => a - b);
    const maxLayer = Math.max(1, sortedLayerKeys.length - 1);
    const left = 110;
    const top = 70;
    const width = 780;
    const height = 430;

    sortedLayerKeys.forEach((layerIndex, idx) => {
      const ids = layers.get(layerIndex) ?? [];
      const x = left + (idx / maxLayer) * width;
      const step = height / Math.max(1, ids.length + 1);
      ids
        .sort((a, b) => (degreeMap.get(b) ?? 0) - (degreeMap.get(a) ?? 0))
        .forEach((id, nodeIndex) => {
          map.set(id, { x, y: top + step * (nodeIndex + 1) });
        });
    });

    return map;
  }, [degreeMap, graph.edges, graph.nodes, mode]);

  const normalizedSearch = search.trim().toLowerCase();

  const matchingNodeIds = useMemo(() => {
    if (!normalizedSearch) return new Set<string>();
    const matches = new Set<string>();
    for (const node of graph.nodes) {
      const detail = conceptById.get(node.id);
      const inName = node.name.toLowerCase().includes(normalizedSearch);
      const inDesc = (detail?.description ?? node.description ?? "").toLowerCase().includes(normalizedSearch);
      if (inName || inDesc) matches.add(node.id);
    }
    return matches;
  }, [conceptById, graph.nodes, normalizedSearch]);

  const selectedNeighbors = useMemo(() => {
    if (!selectedNodeId) return new Set<string>();
    const neighbors = new Set<string>();
    for (const edge of graph.edges) {
      if (edge.source === selectedNodeId) neighbors.add(edge.target);
      if (edge.target === selectedNodeId) neighbors.add(edge.source);
    }
    return neighbors;
  }, [graph.edges, selectedNodeId]);

  const selectedConcept = selectedNodeId ? graph.nodes.find((n) => n.id === selectedNodeId) ?? null : null;

  const selectedLinks = useMemo(() => {
    if (!selectedNodeId) return [];
    return graph.edges.filter((edge) => edge.source === selectedNodeId || edge.target === selectedNodeId);
  }, [graph.edges, selectedNodeId]);

  return (
    <section className="rounded-2xl border border-white/10 backdrop-blur-xl p-4 md:p-5" style={{ background: "rgba(255,255,255,0.04)" }}>
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
        <div>
          <p className="text-sm font-semibold text-white/80 flex items-center gap-2"><GitBranch className="h-4 w-4 text-indigo-400" /> Concept network</p>
          <p className="text-xs text-white/35 mt-0.5">
            {mode === "layered"
              ? "Layered map: core concepts appear left, linked details spread right."
              : "Radial map: click a node to inspect direct links and relationship types."}
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs text-white/35">
          <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-full bg-indigo-400" /> part_of</span>
          <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-full bg-teal-400" /> related_to</span>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_280px] gap-4">
        <div className="rounded-xl border border-white/10 overflow-hidden" style={{ background: "rgba(10,10,24,0.55)" }}>
          <svg viewBox="0 0 1000 580" className="w-full h-[420px] md:h-[520px]">
            {graph.edges.map((edge, idx) => {
              const source = positions.get(edge.source);
              const target = positions.get(edge.target);
              if (!source || !target) return null;

              const isSelectedEdge = selectedNodeId ? edge.source === selectedNodeId || edge.target === selectedNodeId : false;
              const isSearchEdge = normalizedSearch
                ? matchingNodeIds.has(edge.source) || matchingNodeIds.has(edge.target)
                : false;

              let opacity = 0.45;
              if (selectedNodeId && !isSelectedEdge) opacity = 0.1;
              if (normalizedSearch && !isSearchEdge) opacity = Math.min(opacity, 0.15);
              if (isSelectedEdge || isSearchEdge) opacity = 0.95;

              return (
                <line
                  key={`${edge.source}-${edge.target}-${idx}`}
                  x1={source.x}
                  y1={source.y}
                  x2={target.x}
                  y2={target.y}
                  stroke={EDGE_STYLES[edge.edge_type].stroke}
                  strokeWidth={Math.max(1.2, Math.min(3.8, 1 + edge.weight * 2))}
                  strokeOpacity={opacity}
                />
              );
            })}

            {graph.nodes.map((node) => {
              const pos = positions.get(node.id);
              if (!pos) return null;
              const degree = degreeMap.get(node.id) ?? 0;
              const baseRadius = 16 + Math.min(10, degree * 1.4);
              const isSelected = selectedNodeId === node.id;
              const isNeighbor = selectedNeighbors.has(node.id);
              const isMatch = normalizedSearch ? matchingNodeIds.has(node.id) : false;

              let opacity = 0.88;
              if (selectedNodeId && !isSelected && !isNeighbor) opacity = 0.28;
              if (normalizedSearch && !isMatch) opacity = Math.min(opacity, 0.35);
              if (isSelected || isMatch) opacity = 1;

              return (
                <g key={node.id} onClick={() => setSelectedNodeId((prev) => (prev === node.id ? null : node.id))} className="cursor-pointer">
                  <circle
                    cx={pos.x}
                    cy={pos.y}
                    r={baseRadius + (isSelected ? 4 : 0)}
                    fill={isSelected ? "rgba(139,92,246,0.95)" : "rgba(99,102,241,0.9)"}
                    fillOpacity={opacity}
                    stroke={isMatch ? "rgba(45,212,191,0.95)" : "rgba(255,255,255,0.75)"}
                    strokeWidth={isSelected ? 2.5 : 1.5}
                  />
                  <text
                    x={pos.x}
                    y={pos.y + baseRadius + 14}
                    textAnchor="middle"
                    fontSize="12"
                    fill="rgba(255,255,255,0.88)"
                    style={{ pointerEvents: "none" }}
                    className="select-none"
                  >
                    {node.name.length > 22 ? `${node.name.slice(0, 20)}…` : node.name}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>

        <div className="rounded-xl border border-white/10 p-4" style={{ background: "rgba(255,255,255,0.04)" }}>
          {selectedConcept ? (
            <div className="space-y-3">
              <p className="text-sm font-semibold text-white/85">{selectedConcept.name}</p>
              <p className="text-xs text-white/45 leading-relaxed">{conceptById.get(selectedConcept.id)?.description || selectedConcept.description || "No description available."}</p>
              <p className="text-xs text-white/35">{selectedLinks.length} direct link{selectedLinks.length !== 1 ? "s" : ""}</p>
              <div className="space-y-2 max-h-[300px] overflow-auto pr-1">
                {selectedLinks.map((edge, index) => {
                  const to = edge.source === selectedConcept.id ? edge.target : edge.source;
                  const toNode = graph.nodes.find((n) => n.id === to);
                  const Icon = EDGE_STYLES[edge.edge_type].icon;
                  return (
                    <div key={`${to}-${index}`} className="rounded-lg border border-white/10 p-2.5" style={{ background: "rgba(255,255,255,0.03)" }}>
                      <p className="text-xs text-white/70 flex items-center gap-1.5"><Icon className="h-3 w-3" /> {toNode?.name ?? "Unknown"}</p>
                      <p className="text-[11px] text-white/35 mt-1">{EDGE_STYLES[edge.edge_type].label}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="h-full min-h-[140px] flex items-center justify-center text-center px-3">
              <p className="text-xs text-white/35 leading-relaxed">Select a concept node to inspect its connected concepts and relationship types.</p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
