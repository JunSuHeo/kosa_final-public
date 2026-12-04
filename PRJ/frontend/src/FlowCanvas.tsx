import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ComponentType } from "react";
import { graphlib, layout } from "@dagrejs/dagre";
import {
  Background, BackgroundVariant, BaseEdge, Controls, EdgeLabelRenderer,
  getSmoothStepPath, getViewportForBounds, MarkerType, MiniMap, Panel, ReactFlow, ReactFlowProvider,
  useEdgesState, useNodesInitialized, useNodesState, useReactFlow, useStore,
} from "@xyflow/react";
import type { Edge, EdgeProps, NodeTypes, XYPosition } from "@xyflow/react";
import type { PlanNode } from "./Documents";
import type { Snapshot } from "./types";

type RoutedEdge = Edge<{
  points?: XYPosition[];
  labelX?: number;
  labelY?: number;
  labelWidth?: number;
  labelHeight?: number;
}, "flowRoute">;

function FlowEdge(props: EdgeProps<RoutedEdge>) {
  const points = props.data?.points;
  const [smoothPath, x, y] = getSmoothStepPath(props);
  const path = points?.length
    ? points.map((point, i) => `${i ? "L" : "M"} ${point.x} ${point.y}`).join(" ")
    : smoothPath;
  return <>
    <BaseEdge id={props.id} path={path} markerEnd={props.markerEnd} style={props.style} />
    {props.label && <EdgeLabelRenderer>
      <div className="flow-edge-label" style={{
        width: props.data?.labelWidth,
        transform: `translate(-50%, -50%) translate(${props.data?.labelX ?? x}px, ${props.data?.labelY ?? y}px)`,
      }}>{props.label}</div>
    </EdgeLabelRenderer>}
  </>;
}
const edgeTypes = { flowRoute: FlowEdge };

function FlowViewControls() {
  const { getViewport, getNodes, getEdges, getNodesBounds, setCenter, setViewport } = useReactFlow<PlanNode, RoutedEdge>();
  const initialized = useNodesInitialized();
  const width = useStore(state => state.width), height = useStore(state => state.height);
  const fitted = useRef(false);
  const viewport = (minZoom: number) => {
    const bounds = getNodesBounds(getNodes());
    let left = bounds.x, top = bounds.y, right = bounds.x + bounds.width, bottom = bounds.y + bounds.height;
    for (const edge of getEdges()) {
      for (const point of edge.data?.points ?? []) {
        left = Math.min(left, point.x); right = Math.max(right, point.x);
        top = Math.min(top, point.y); bottom = Math.max(bottom, point.y);
      }
      if (edge.label && edge.data?.labelX !== undefined && edge.data.labelY !== undefined) {
        const { labelX: x, labelY: y, labelWidth: w = 0, labelHeight: h = 0 } = edge.data;
        left = Math.min(left, x - w / 2); right = Math.max(right, x + w / 2);
        top = Math.min(top, y - h / 2); bottom = Math.max(bottom, y + h / 2);
      }
    }
    return getViewportForBounds({ x: left, y: top, width: right - left, height: bottom - top }, width, height, minZoom, 1, 0.15);
  };
  useEffect(() => {
    if (!initialized || fitted.current || !width || !height) return;
    const frame = requestAnimationFrame(() => {
      fitted.current = true;
      const next = viewport(0.05);
      const start = getNodes().find(node => node.data.kind === "start") ?? getNodes()[0];
      if (next.zoom < 0.75 && start) {
        next.zoom = 0.75;
        next.x = 32 - start.position.x * next.zoom;
        next.y = Math.max(64, (height - (start.measured?.height ?? 100) * next.zoom) / 2) - start.position.y * next.zoom;
      }
      void setViewport(next);
    });
    return () => cancelAnimationFrame(frame);
  }, [initialized, width, height, getNodes, setViewport]);
  return <div className="flow-view-controls">
    <Controls showInteractive={false} showFitView={false} />
    <button aria-label="흐름도 전체 보기" onClick={() => void setViewport(viewport(0.05))}>전체 보기</button>
    <button aria-label="흐름도 100% 보기" onClick={() => {
      const node = getNodes().find(node => node.selected) ?? getNodes()[0];
      if (node) void setCenter(node.position.x + (node.measured?.width ?? 260) / 2,
        node.position.y + (node.measured?.height ?? 100) / 2, { zoom: 1 });
      else if (getViewport().zoom !== 1) void setCenter(0, 0, { zoom: 1 });
    }}>100% 보기</button>
  </div>;
}

export function FlowCanvas({ flow, selected, onSelect, editing, nodeTypes, Card, onMove }: {
  flow: Snapshot["flow"];
  selected: string | null;
  onSelect: (id: string) => void;
  editing: boolean;
  nodeTypes: NodeTypes;
  Card: ComponentType<{ data: PlanNode["data"]; selected: boolean; measuring?: boolean }>;
  onMove: (id: string, x: number, y: number) => void;
}) {
  const measurement = useRef<HTMLDivElement>(null);
  const [nodes, setNodes, onNodesChange] = useNodesState<PlanNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<RoutedEdge>([]);
  const [ready, setReady] = useState(false);
  const nodeData = (node: Snapshot["flow"]["nodes"][number]) => ({ label: node.title, kind: node.type, subtitle: node.section });

  useLayoutEffect(() => {
    const container = measurement.current!;
    let previous = "";
    const measure = () => {
      const cards = [...container.querySelectorAll<HTMLElement>(".flow-card-measure")];
      const labels = [...container.querySelectorAll<HTMLElement>(".flow-measure-label")];
      const size = (element: HTMLElement) => {
        const rect = element.getBoundingClientRect();
        return { width: Math.ceil(rect.width), height: Math.ceil(rect.height) };
      };
      const cardSizes = cards.map(size), labelSizes = labels.map(size);
      const signature = JSON.stringify([cardSizes, labelSizes]);
      if (signature === previous) return;
      previous = signature;
      const graph = new graphlib.Graph({ multigraph: true });
      const nodeIds = new Set(flow.nodes.map(node => node.id));
      graph.setGraph({ rankdir: "LR", nodesep: 64, edgesep: 48, ranksep: 96, marginx: 32, marginy: 32 });
      flow.nodes.forEach((node, i) => graph.setNode(node.id, cardSizes[i]));
      flow.edges.forEach((edge, i) => {
        // Proposals with broken references remain reviewable; never create implicit graph nodes.
        if (!nodeIds.has(edge.source) || !nodeIds.has(edge.target)) return;
        graph.setEdge(edge.source, edge.target, {
          width: edge.label ? labelSizes[i].width + 24 : 0,
          height: edge.label ? labelSizes[i].height + 24 : 0,
          labelpos: "c",
        }, edge.id);
      });
      if (!editing && flow.nodes.length) layout(graph);
      setNodes(flow.nodes.map((node, i) => {
        const placed = graph.node(node.id);
        return {
          id: node.id, type: "plan", data: nodeData(node),
          position: editing ? { x: node.x, y: node.y } : {
            x: placed.x - cardSizes[i].width / 2,
            y: placed.y - cardSizes[i].height / 2,
          },
        };
      }));
      setEdges(flow.edges.flatMap((edge, i) => {
        if (!nodeIds.has(edge.source) || !nodeIds.has(edge.target)) return [];
        const placed = graph.edge({ v: edge.source, w: edge.target, name: edge.id });
        return {
          ...edge, type: "flowRoute", markerEnd: { type: MarkerType.ArrowClosed },
          style: { stroke: "#64748b", strokeWidth: 1.6 },
          data: {
            ...(!editing ? { points: placed.points, labelX: placed.x, labelY: placed.y } : {}),
            labelWidth: labelSizes[i].width,
            labelHeight: labelSizes[i].height,
          },
        };
      }));
      setReady(true);
    };
    measure();
    const observer = new ResizeObserver(measure);
    container.querySelectorAll(".flow-card-measure, .flow-measure-label").forEach(element => observer.observe(element));
    return () => observer.disconnect();
  }, [flow, editing, setNodes, setEdges]);

  return <ReactFlowProvider><div className={`graph-canvas flow-diagram ${editing ? "flow-manual" : "flow-automatic"}`}>
    <div className="flow-measurements" ref={measurement} aria-hidden="true">
      {flow.nodes.map(node => <Card key={node.id} data={nodeData(node)} selected={false} measuring />)}
      {flow.edges.map(edge => <div key={edge.id} className="flow-edge-label flow-measure-label">{edge.label}</div>)}
    </div>
    <FlowViewControls />
    {ready && <ReactFlow
      nodes={nodes.map(node => ({ ...node, selected: node.id === selected }))}
      edges={edges}
      nodeTypes={nodeTypes}
      edgeTypes={edgeTypes}
      onNodesChange={onNodesChange}
      onEdgesChange={onEdgesChange}
      onNodeClick={(_, node) => onSelect(node.id)}
      onPaneClick={() => onSelect("")}
      onNodeDragStop={(_, node) => {
        if (editing) onMove(node.id, Math.round(node.position.x), Math.round(node.position.y));
      }}
      nodesDraggable={editing}
      nodesConnectable={false}
      edgesReconnectable={false}
      deleteKeyCode={null}
      fitView
      fitViewOptions={{ padding: 0.2, minZoom: 0.75, maxZoom: 1 }}
      minZoom={0.05}
      maxZoom={1.8}
      colorMode="light"
      attributionPosition="bottom-left"
    >
      <Background color="#c7d3e4" gap={22} size={1} variant={BackgroundVariant.Dots} />
      <MiniMap pannable zoomable nodeColor={node => node.data.kind === "decision" ? "#f2d78e" : "#b7cdef"} maskColor="rgba(226, 232, 240, 0.6)" />
      {!flow.nodes.length && <Panel position="top-center" className="flow-empty">아직 업무 흐름이 없습니다.</Panel>}
    </ReactFlow>}
    <div className="canvas-legend">
      <span className="legend-dot purple" />화면
      <span className="legend-dot amber" />분기
      <span className="legend-dot" />행동
      <span className="legend-hint">배경 드래그로 이동 · 스크롤로 확대{editing ? " · 카드 드래그로 배치" : ""}</span>
    </div>
  </div></ReactFlowProvider>;
}
