import { memo, useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowLeft, Network, Settings2 } from "lucide-react";
import {
  Background, BackgroundVariant, Controls, Handle, MiniMap, Position, ReactFlow,
  type Edge, type Node, type NodeProps,
} from "@xyflow/react";
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationNodeDatum } from "d3-force";
import { api, ApiError } from "./api";
import { Brand } from "./BusinessHome";
import type { CodeGraph as Graph, CodeGraphFile, Source } from "./types";

const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const OTHER = "#a3acb9";
const RELATIONS: Record<string, [string, string]> = {
  calls: ["호출", "#2f4b7c"],
  imports: ["가져오기", "#8b95a5"],
  imports_from: ["가져오기", "#8b95a5"],
  references: ["참조", "#c08a2e"],
  inherits: ["상속·구현", "#7b52c7"],
  extends: ["상속·구현", "#7b52c7"],
  implements: ["상속·구현", "#7b52c7"],
  mybatis_mapper: ["MyBatis 매퍼", "#0f8a7e"],
};
const OTHER_RELATION: [string, string] = ["기타 관계", "#c5ccd6"];
const LABELED = 36;

const radius = (file: CodeGraphFile) => Math.min(34, 7 + Math.sqrt(file.degree) * 2.4);
const fileName = (path: string) => path.slice(path.lastIndexOf("/") + 1);
const folder = (path: string) => path.split("/").slice(0, -1).slice(-2).join("/") || "/";

type Group = { key: string; label: string; color: string; files: number };
type Placed = CodeGraphFile & { x: number; y: number; r: number; group: string };
type Sim = SimulationNodeDatum & { id: string; r: number; group: string };

type ColorBy = "community" | "folder";
const topFolder = (path: string) => path.split("/").slice(0, -1).slice(0, 2).join("/") || "/";

/** Graphify community or top folder per file. The eight largest groups get a hue, the rest share gray. */
function groupsOf(files: CodeGraphFile[], by: ColorBy) {
  const keyOf = (f: CodeGraphFile) => by === "community" && f.community !== null ? `c${f.community}` : `d${topFolder(f.path)}`;
  const members = new Map<string, CodeGraphFile[]>();
  for (const f of files) members.set(keyOf(f), [...(members.get(keyOf(f)) || []), f]);
  const ordered = [...members.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
  const groups = new Map<string, Group>();
  ordered.forEach(([key, list], i) => {
    const counts = new Map<string, number>();
    for (const f of list) counts.set(folder(f.path), (counts.get(folder(f.path)) || 0) + 1);
    const label = key.startsWith("d") ? key.slice(1) : [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0][0];
    groups.set(key, { key, label, color: i < SERIES.length ? SERIES[i] : OTHER, files: list.length });
  });
  return { keyOf, groups };
}

/** Communities read well only when a handful of them cover most files; fine-grained clusters fall back to folders. */
function defaultColorBy(files: CodeGraphFile[]): ColorBy {
  const { keyOf, groups } = groupsOf(files, "community");
  const colored = files.filter((f) => f.community !== null && groups.get(keyOf(f))!.color !== OTHER).length;
  return colored >= files.length * 0.6 ? "community" : "folder";
}

/** Deterministic force layout: d3 seeds positions in a phyllotaxis spiral and uses a fixed random source. */
function layout(graph: Graph, by: ColorBy) {
  const { keyOf, groups } = groupsOf(graph.files, by);
  const keys = [...groups.keys()];
  const anchors = new Map(keys.map((key, i) => {
    const angle = (i / Math.max(1, keys.length)) * Math.PI * 2;
    const distance = keys.length > 1 ? 320 + 40 * Math.sqrt(keys.length) : 0;
    return [key, { x: Math.cos(angle) * distance, y: Math.sin(angle) * distance }];
  }));
  const nodes: Sim[] = graph.files.map((f) => ({ id: f.path, r: radius(f), group: keyOf(f) }));
  const links = graph.links.map((l) => ({ source: l.source, target: l.target }));
  forceSimulation(nodes)
    .force("link", forceLink<Sim, { source: string; target: string }>(links).id((n) => n.id)
      .distance((l) => ((l.source as unknown as Sim).group === (l.target as unknown as Sim).group ? 80 : 180))
      .strength(0.2))
    .force("charge", forceManyBody<Sim>().strength(-420).distanceMax(500))
    .force("collide", forceCollide<Sim>().radius((n) => n.r + 16).strength(1))
    .force("x", forceX<Sim>((n) => anchors.get(n.group)!.x).strength(0.12))
    .force("y", forceY<Sim>((n) => anchors.get(n.group)!.y).strength(0.12))
    .stop()
    .tick(400);
  const placed = new Map<string, Placed>(graph.files.map((f, i) => [f.path, {
    ...f, x: nodes[i].x!, y: nodes[i].y!, r: nodes[i].r, group: nodes[i].group,
  }]));
  return { placed, groups };
}

type FileNodeData = { file: Placed; color: string; label: boolean; dim: boolean; focus: boolean };
type FileNode = Node<FileNodeData, "file">;

const FileCircle = memo(function FileCircle({ data }: NodeProps<FileNode>) {
  const { file, color, label, dim, focus } = data;
  const size = file.r * 2;
  return (
    <div className={`code-graph-node${dim ? " dim" : ""}${focus ? " focus" : ""}`} style={{ width: size, height: size }}
      title={`${file.path}\n연결 ${file.degree} · 심볼 ${file.symbols}`}>
      <Handle type="target" position={Position.Top} className="code-graph-handle" />
      <span className="code-graph-dot" style={{ background: color }} />
      {label && <span className="code-graph-label">{fileName(file.path)}</span>}
      <Handle type="source" position={Position.Bottom} className="code-graph-handle" />
    </div>
  );
});
const nodeTypes = { file: FileCircle };

function GraphCanvas({ graph }: { graph: Graph }) {
  const [colorBy, setColorBy] = useState<ColorBy>(() => defaultColorBy(graph.files));
  const { placed, groups } = useMemo(() => layout(graph, colorBy), [graph, colorBy]);
  const [hovered, setHovered] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const focus = hovered || pinned;
  const neighbours = useMemo(() => {
    const result = new Map<string, Set<string>>();
    for (const l of graph.links) {
      if (!result.has(l.source)) result.set(l.source, new Set());
      if (!result.has(l.target)) result.set(l.target, new Set());
      result.get(l.source)!.add(l.target);
      result.get(l.target)!.add(l.source);
    }
    return result;
  }, [graph]);
  const labeled = useMemo(() => new Set(graph.files.slice(0, LABELED).map((f) => f.path)), [graph]);
  const near = focus ? new Set([focus, ...(neighbours.get(focus) || [])]) : null;
  const nodes: FileNode[] = [...placed.values()].map((file) => ({
    id: file.path,
    type: "file",
    position: { x: file.x - file.r, y: file.y - file.r },
    width: file.r * 2,
    height: file.r * 2,
    data: {
      file, color: groups.get(file.group)!.color,
      label: near ? near.has(file.path) : labeled.has(file.path),
      dim: !!near && !near.has(file.path), focus: file.path === focus,
    },
    draggable: false,
    zIndex: (near ? near.has(file.path) : labeled.has(file.path)) ? 3 : 1,
  }));
  const edges: Edge[] = graph.links.map((l) => {
    const [, color] = RELATIONS[l.relation] || OTHER_RELATION;
    const active = !!focus && (l.source === focus || l.target === focus);
    return {
      id: `${l.source}|${l.target}|${l.relation}`,
      source: l.source, target: l.target, type: "straight",
      style: {
        stroke: color, strokeWidth: Math.min(4, 1 + Math.log2(l.count)) * (active ? 1.6 : 1),
        opacity: focus ? (active ? 0.95 : 0.06) : 0.4,
      },
      zIndex: active ? 1 : 0,
    };
  });
  const relationLegend = [...new Map(
    [...new Set(graph.links.map((l) => l.relation))].map((r) => RELATIONS[r] || OTHER_RELATION),
  ).entries()];
  const groupLegend = [...groups.values()].filter((g) => g.color !== OTHER);
  const others = groups.size - groupLegend.length;
  return (
    <div className="code-graph-canvas" data-testid="code-graph-canvas">
      <ReactFlow
        key={colorBy} nodes={nodes} edges={edges} nodeTypes={nodeTypes} colorMode="light"
        fitView fitViewOptions={{ padding: 0.06 }} minZoom={0.1} maxZoom={3}
        nodesConnectable={false} nodesDraggable={false} edgesFocusable={false}
        onNodeMouseEnter={(_, n) => setHovered(n.id)} onNodeMouseLeave={() => setHovered(null)}
        onNodeClick={(_, n) => setPinned((current) => (current === n.id ? null : n.id))}
        onPaneClick={() => setPinned(null)}
        proOptions={{ hideAttribution: true }}
      >
        <Background variant={BackgroundVariant.Dots} gap={24} size={1} color="#e6e9ef" />
        <Controls showInteractive={false} position="bottom-left" />
        <MiniMap pannable zoomable position="bottom-right" bgColor="#fff" maskStrokeColor="#c5ccd6"
          nodeColor={(n) => (n as FileNode).data.color} nodeStrokeWidth={0} maskColor="rgba(240,243,248,0.7)" />
      </ReactFlow>
      <aside className="code-graph-legend" aria-label="그래프 범례">
        <div className="code-graph-color" role="group" aria-label="색 기준">
          {([["community", "모듈 그룹"], ["folder", "폴더"]] as const).map(([value, label]) => (
            <button key={value} aria-pressed={colorBy === value} onClick={() => setColorBy(value)}>{label}</button>
          ))}
        </div>
        <strong>{colorBy === "community" ? "모듈 그룹" : "폴더"}</strong>
        <ul>
          {groupLegend.map((g) => (
            <li key={g.key}><span className="swatch" style={{ background: g.color }} />{g.label}<small>{g.files}</small></li>
          ))}
          {others > 0 && <li><span className="swatch" style={{ background: OTHER }} />기타 {others}개 그룹</li>}
        </ul>
        <strong>관계</strong>
        <ul>
          {relationLegend.map(([label, color]) => (
            <li key={label}><span className="line" style={{ background: color }} />{label}</li>
          ))}
        </ul>
        <small className="code-graph-hint">원 크기는 다른 파일과의 연결 수입니다. 파일을 누르면 연결된 파일만 강조합니다.</small>
      </aside>
      {pinned && placed.get(pinned) && (
        <div className="code-graph-focus" role="status">
          <strong>{fileName(pinned)}</strong>
          <span>{pinned}</span>
          <span>연결 {placed.get(pinned)!.degree} · 심볼 {placed.get(pinned)!.symbols} · 이웃 파일 {neighbours.get(pinned)?.size || 0}</span>
        </div>
      )}
    </div>
  );
}

export default function CodeGraphView({
  navigation, accountMenu, onHome, onSettings, onError,
}: {
  navigation: ReactNode;
  accountMenu: ReactNode;
  onHome: () => void;
  onSettings: () => void;
  onError: (e: unknown) => void;
}) {
  const [sources, setSources] = useState<Source[] | null>(null);
  const [sourceId, setSourceId] = useState(new URLSearchParams(location.search).get("source") || "");
  const [graph, setGraph] = useState<Graph | null>(null);
  const [failed, setFailed] = useState("");
  useEffect(() => {
    api<Source[]>("/api/sources")
      .then((all) => {
        const ready = all.filter((s) => s.can_manage !== false && s.knowledge_status === "ready" && s.current_snapshot_id);
        setSources(ready);
        setSourceId((id) => (ready.some((s) => s.id === id) ? id : ready[0]?.id || ""));
      })
      .catch(onError);
  }, [onError]);
  const selected = sources?.find((s) => s.id === sourceId);
  useEffect(() => {
    let active = true;
    setGraph(null);
    setFailed("");
    if (!selected) return;
    api<Graph>(`/api/sources/${selected.id}/snapshots/${selected.current_snapshot_id}/knowledge/graph`)
      .then((result) => active && setGraph(result))
      .catch((e: unknown) => {
        if (e instanceof ApiError && e.status === 401) onError(e);
        else if (active) setFailed(e instanceof Error ? e.message : "코드 그래프를 불러올 수 없습니다.");
      });
    return () => { active = false; };
  }, [selected?.id, selected?.current_snapshot_id]);
  return (
    <div className="code-graph-page">
      <header className="business-header">
        <div className="header-brand">{navigation}<Brand /></div>
        <div className="business-header-actions">
          <button className="secondary" onClick={onSettings}><Settings2 size={16} /> 업무 연결 설정</button>
          <button className="secondary" onClick={onHome}><ArrowLeft size={16} /> 업무 선택으로 돌아가기</button>
          {accountMenu}
        </div>
      </header>
      <section className="code-graph-heading">
        <div>
          <span className="eyebrow">저장소 지식 그래프</span>
          <h1><Network size={24} /> {selected ? selected.name : "코드 그래프"}</h1>
          {selected && graph && (
            <p>
              {selected.repository} · 커밋 <code>{graph.commit_sha.slice(0, 7)}</code> · {graph.graph_version}
            </p>
          )}
        </div>
        {graph && (
          <dl className="code-graph-totals">
            <div><dt>파일</dt><dd>{graph.totals.files.toLocaleString()}</dd></div>
            <div><dt>코드 요소</dt><dd>{graph.totals.nodes.toLocaleString()}</dd></div>
            <div><dt>관계</dt><dd>{graph.totals.edges.toLocaleString()}</dd></div>
          </dl>
        )}
        {sources && sources.length > 0 && (
          <label className="code-graph-picker">
            업무
            <select aria-label="그래프를 볼 업무" value={sourceId} onChange={(e) => {
              setSourceId(e.target.value);
              window.history.replaceState({}, "", `/?view=graph&source=${e.target.value}`);
            }}>
              {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
        )}
      </section>
      {graph?.truncated && (
        <p className="code-graph-note">연결이 많은 파일 {graph.files.length}개만 표시합니다. 전체 {graph.totals.files.toLocaleString()}개 파일 중 일부입니다.</p>
      )}
      {sources?.length === 0 && (
        <div className="home-empty"><p>그래프가 준비된 업무가 없습니다. 업무 연결 설정에서 저장소 지식 인덱스를 포함해 분석해 주세요.</p></div>
      )}
      {failed && <p role="alert" className="code-graph-note">{failed}</p>}
      {graph && (graph.files.length
        ? <GraphCanvas key={`${selected?.id}:${graph.commit_sha}`} graph={graph} />
        : <div className="home-empty"><p>그래프에 표시할 파일이 없습니다.</p></div>)}
    </div>
  );
}
