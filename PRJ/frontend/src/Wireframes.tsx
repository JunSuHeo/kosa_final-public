import { useWireInteraction, WireFeedback } from "./SimulationView";
import SourceUiFrame from "./SourceUiFrame";
import { BusinessFrame, blockRegion, designStyle, isBusinessScreen } from "./ScreenLayout";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode, RefObject } from "react";
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  LayoutTemplate,
  Monitor,
  MousePointer2,
  Plus,
  Settings2,
  Smartphone,
  Trash2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type {
  Block,
  BlockType,
  Screen,
  Snapshot,
  DesignProfile,
  UiRuntime,
} from "./types";
type Update = (fn: (s: Snapshot) => void) => void;
const blockLabels: Record<BlockType, string> = {
  heading: "제목",
  text: "본문",
  input: "입력 필드",
  button: "버튼",
  card: "정보 카드",
  list: "목록",
  stat: "지표",
  navigation: "탐색 메뉴",
  table: "업무 표",
};
export function WirePage({
  screen,
  selectedBlock,
  onSelect,
  onNavigate,
  interactive = false,
  designProfile,
  changedIds = [],
  renderControl,
}: {
  screen: Screen;
  selectedBlock?: string;
  onSelect?: (id: string) => void;
  onNavigate?: (id: string) => void;
  interactive?: boolean;
  designProfile?: DesignProfile;
  changedIds?: string[];
  renderControl?: (block: Block) => ReactNode;
}) {
  const activate = (block: Block) => {
    if (interactive && block.target_screen_id)
      onNavigate?.(block.target_screen_id);
    else onSelect?.(block.id);
  };
  const style = designStyle(designProfile, screen);
  // A grid change preview is drawn from blocks; new inputs of the same decision are listed under it.
  const gridInputs = screen.grid_preview_block_id ? (screen.preview_inputs ?? []).filter(
    (label) => !screen.blocks.some((block) => block.type === "input" && block.label === label),
  ) : [];
  const renderStatic = (block: Block) => (
    <div
      key={block.id}
      tabIndex={
        onSelect || (interactive && block.target_screen_id) ? 0 : undefined
      }
      role={
        onSelect || (interactive && block.target_screen_id)
          ? "button"
          : undefined
      }
      aria-label={
        onSelect && !(interactive && block.target_screen_id)
          ? `요소 선택 ${block.label}`
          : interactive && block.target_screen_id
            ? block.label
            : undefined
      }
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          activate(block);
        }
      }}
      className={`wire-block wire-${block.type} ${selectedBlock === block.id ? "block-selected" : ""} ${changedIds.includes(block.id) ? "block-changed" : ""} ${interactive && block.target_screen_id ? "can-navigate" : ""}`}
      onClick={(e) => {
        e.stopPropagation();
        activate(block);
      }}
    >
      {changedIds.includes(block.id) && (
        <span className="changed-marker">수정됨</span>
      )}
      {block.type === "navigation" ? (
        <>
          <strong>{block.label}</strong>
          <span>{block.content}</span>
        </>
      ) : block.type === "heading" ? (
        <>
          <h1>{block.label}</h1>
          {block.content && <p>{block.content}</p>}
        </>
      ) : block.type === "input" ? (
        <>
          <label>{block.label}</label>
          {block.presentation?.control === "select" ? <select className="source-control" aria-label={block.label} disabled><option>{block.content || "선택해 주세요"}</option>{block.presentation.options.map((v, i) => <option key={i}>{v}</option>)}</select>
            : block.presentation?.control === "textarea" ? <textarea className="source-control" aria-label={block.label} value={block.content} disabled />
              : block.presentation?.control ? <input className="source-control" aria-label={block.label} type={block.presentation.control} placeholder={block.content || "입력해 주세요"} disabled />
                : <div className="fake-input">{block.content || "입력해 주세요"}</div>}
        </>
      ) : block.type === "button" ? (
        <div className="wire-button-surface">
          {block.label}
          {!screen.presentation && <ArrowUpRight size={15} />}
        </div>
      ) : block.type === "table" ? (
        <>
          <h3>{block.label}</h3>
          <div className="wire-table-scroll">
            <table>
              <thead>
                <tr>
                  {block.columns?.map((column, i) => (
                    <th key={i} style={block.column_widths?.[i] ? { minWidth: block.column_widths[i], width: block.column_widths[i] } : undefined}>{column}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {block.rows?.map((row, i) => (
                  <tr key={i}>
                    {row.map((cell, j) => (
                      <td key={j}>{cell}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : block.type === "list" ? (
        <>
          <h3>{block.label}</h3>
          {block.content
            .split("\n")
            .filter(Boolean)
            .map((text, i) => (
              <div className="wire-list-item" key={i}>
                <span className="wire-checkbox" />
                {text}
                <ChevronRight size={13} />
              </div>
            ))}
        </>
      ) : block.type === "stat" ? (
        <>
          <span>{block.label}</span>
          <strong>{block.content}</strong>
        </>
      ) : (
        <>
          <h3>{block.label}</h3>
          <p>{block.content}</p>
        </>
      )}
    </div>
  );
  const render = (block: Block) => {
    const control = renderControl?.(block);
    if (control) return <div key={block.id} className={`wire-block wire-${block.type} ${changedIds.includes(block.id) ? "block-changed" : ""}`}>
      {changedIds.includes(block.id) && <span className="changed-marker">수정됨</span>}
      {control}
    </div>;
    return renderStatic(block);
  };
  return (
    <div
      style={style}
      className={`wire-page ${isBusinessScreen(screen) ? "business-wire" : ""} ${screen.device} layout-${screen.layout || "form"} shell-${designProfile?.shell || "plain"}`}
    >
      <div className="wire-browser">
        <i />
        <i />
        <i />
        <span>업무 화면 · {screen.title}</span>
      </div>
      {isBusinessScreen(screen) ? <BusinessFrame screen={screen} renderBlock={render} /> : <div className="wire-page-body">
        {["navigation", "header", "filters", "content", "detail", "actions"].map(
          (area) => {
            const blocks = screen.blocks.filter(
              (block) => blockRegion(block) === area,
            );
            return blocks.length ? (
              <div className={`wire-region wire-region-${area}`} key={area}>
                {blocks.map(render)}
              </div>
            ) : null;
          },
        )}
      </div>}
      {!!gridInputs.length && (
        <div className="source-preview-inputs" role="group" aria-label="시안에 추가한 입력란">
          {gridInputs.map((label) => (
            <div className="source-preview-field" key={label}>
              <span>{label}</span>
              <span className="source-preview-input" aria-hidden="true" />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function ScreenThumbnail({
  screen,
  screens,
  designProfile,
  uiRuntime,
}: {
  screen: Screen;
  screens: Screen[];
  designProfile?: DesignProfile;
  uiRuntime?: UiRuntime | null;
}) {
  const wire = <WirePage screen={screen} designProfile={designProfile} />;
  const viewport = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState<{
    width: number;
    height: number;
    scale: number;
  } | null>(null);
  useEffect(() => {
    const frame = viewport.current!;
    const page = content.current!;
    const measure = () => {
      const width = page.offsetWidth,
        height = page.offsetHeight;
      const availableWidth = frame.clientWidth - 24,
        availableHeight = frame.clientHeight - 24;
      if (
        width <= 0 ||
        height <= 0 ||
        availableWidth <= 0 ||
        availableHeight <= 0
      )
        return;
      const scale = Math.min(
        1,
        availableWidth / width,
        availableHeight / height,
      );
      setFit((previous) =>
        previous?.width === width &&
        previous.height === height &&
        previous.scale === scale
          ? previous
          : { width, height, scale },
      );
    };
    const observer = new ResizeObserver(measure);
    observer.observe(frame);
    observer.observe(page);
    measure();
    return () => observer.disconnect();
  }, []);
  return (
    <div
      ref={viewport}
      className="thumbnail-viewport"
      data-screen-id={screen.id}
    >
      <div
        className="thumbnail-fit"
        style={{
          width: fit ? fit.width * fit.scale : 0,
          height: fit ? fit.height * fit.scale : 0,
          visibility: fit ? "visible" : "hidden",
        }}
      >
        <div
          ref={content}
          className="thumbnail-scale"
          style={{ transform: `scale(${fit?.scale ?? 1})` }}
        >
          {uiRuntime ? (
            <SourceUiFrame protocol={uiRuntime.protocol} required={uiRuntime.required} error={uiRuntime.error} url={uiRuntime.url} variant="content" screen={screen} screens={screens} fallback={wire} />
          ) : wire}
        </div>
      </div>
    </div>
  );
}

function productionGridRuntime(screen: Screen, runtime?: UiRuntime | null) {
  const table = screen.blocks.find(block => block.type === "table" && block.id === screen.grid_preview_block_id);
  if (!table || !runtime?.catalog?.some(entry => entry.id === screen.source_screen_id && entry.production_plan_grid)) return null;
  if (!runtime.url) return runtime;
  const url = new URL(runtime.url, window.location.href);
  url.searchParams.set("grid_preview", "1");
  return { ...runtime, url: url.href };
}

function ScreenPreviewCard({
  screen, index, section, screens, designProfile, runtime, onOpen,
}: {
  screen: Screen;
  index: number;
  section?: string;
  screens: Screen[];
  designProfile?: DesignProfile;
  runtime?: UiRuntime | null;
  onOpen: () => void;
}) {
  const [view, setView] = useState<"original" | "changed">("changed");
  const sourceId = screen.source_screen_id || screen.reference_screen_ids?.[0];
  const comparable = runtime?.protocol === 2 && !!sourceId;
  const original = comparable && view === "original";
  const displayed = original ? {
    ...screen,
    source_screen_id: sourceId,
    title: runtime.catalog?.find((entry) => entry.id === sourceId)?.title || screen.title,
    native_changes: [],
    preview_inputs: [],
  } : screen;
  const displayedRuntime = original || (
    !screen.grid_preview_block_id && (!screen.reference_screen_ids?.length || !!screen.source_screen_id)
  ) ? runtime : productionGridRuntime(screen, runtime);

  return (
    <article className="wire-thumbnail">
      <button className="thumbnail-open" onClick={onOpen} aria-label={`${screen.title} 상세 보기`}>
        <div className="thumbnail-caption">
          <span><small>{String(index + 1).padStart(2, "0")}</small>{screen.title}</span>
          {screen.device === "mobile" ? <Smartphone size={15} /> : <Monitor size={15} />}
        </div>
        <ScreenThumbnail
          key={original ? "original" : "changed"}
          screen={displayed}
          screens={screens}
          designProfile={designProfile}
          uiRuntime={displayedRuntime}
        />
        <div className="thumbnail-footer">
          <span>{section}</span>
          <ArrowUpRight size={15} />
        </div>
      </button>
      {comparable && (
        <div className="thumbnail-comparison" role="group" aria-label={`${screen.title} 화면 비교`}>
          <button className="small" aria-pressed={original} onClick={() => setView("original")}>원본</button>
          <button className="small" aria-pressed={!original} onClick={() => setView("changed")}>변경 후</button>
        </div>
      )}
    </article>
  );
}

const defaultZoom = 65;

function WireSheet({ zoom, mobileScale, sheetRef, children }: {
  zoom: number;
  mobileScale: number;
  sheetRef: RefObject<HTMLDivElement | null>;
  children: ReactNode;
}) {
  const [size, setSize] = useState({ width: 0, height: 0 });
  useLayoutEffect(() => {
    const page = sheetRef.current!;
    const measure = () => {
      const width = page.offsetWidth, height = page.offsetHeight;
      setSize(previous => previous.width === width && previous.height === height
        ? previous : { width, height });
    };
    const observer = new ResizeObserver(measure);
    observer.observe(page);
    measure();
    return () => observer.disconnect();
  }, []);
  return (
    <div
      className="wire-sheet-fit"
      style={{
        "--wire-width": `${size.width}px`,
        "--wire-height": `${size.height}px`,
        "--desktop-wire-scale": zoom / 100,
        "--mobile-wire-scale": mobileScale,
      } as CSSProperties}
    >
      <div ref={sheetRef} className="wire-sheet">
        {children}
      </div>
    </div>
  );
}

export default function Wireframes({
  snapshot,
  editing,
  update,
  onSelectItem,
  onFlow,
  focusId,
  screenPreviews,
  uiRuntime: projectRuntime,
  previousSnapshot,
  changedBlockIds,
  readOnly = false,
  onSimulationRequest,
}: {
  snapshot: Snapshot;
  uiRuntime?: UiRuntime | null;
  onSimulationRequest?: (text: string, screenId: string) => Promise<boolean>;
  screenPreviews?: Record<string, string>;
  previousSnapshot?: Snapshot;
  changedBlockIds?: string[];
  editing: boolean;
  update: Update;
  onSelectItem: (id: string) => void;
  onFlow: () => void;
  focusId?: string | null;
  readOnly?: boolean;
}) {
  const [selected, setSelected] = useState<string | null>(null);
  const [showSource, setShowSource] = useState(false);
  const [showWire, setShowWire] = useState<boolean | null>(null);
  const [blockId, setBlockId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(defaultZoom);
  const [fit, setFit] = useState(defaultZoom);
  const canvasRef = useRef<HTMLDivElement>(null);
  const sheetRef = useRef<HTMLDivElement>(null);
  const [preview, setPreview] = useState(false);
  const [properties, setProperties] = useState(() => window.innerWidth > 900);
  useEffect(() => {
    if (selected && !snapshot.screens.some((s) => s.id === selected)) {
      setSelected(null);
      setBlockId(null);
    }
  }, [snapshot.screens, selected]);
  useEffect(() => {
    if (!focusId) return;
    const target = snapshot.screens.find(
      (s) => s.id === focusId || s.blocks.some((b) => b.id === focusId),
    );
    if (target) {
      setSelected(target.id);
      setBlockId(target.id === focusId ? null : focusId);
      setPreview(false);
      setShowSource(false);
      setShowWire(null);
    }
  }, [focusId, snapshot.screens]);
  const screen = snapshot.screens.find((s) => s.id === selected);
  const cited = screen?.reference_screen_ids;
  const uiRuntime = cited?.length && !screen?.source_screen_id ? null : projectRuntime;
  const gridPreview = !!screen?.grid_preview_block_id;
  const sourcePreview = !cited?.length && screen ? screenPreviews?.[screen.id] : undefined;
  const displayingSource = !uiRuntime?.required && !!sourcePreview && showSource && !editing;
  const displayingRuntime = !!uiRuntime && ((uiRuntime.required && !gridPreview)
    || (!(showWire ?? gridPreview) && !displayingSource && !editing));
  const changedRuntime = screen && !editing && !displayingSource && !displayingRuntime
    ? productionGridRuntime(screen, uiRuntime) : null;
  const renderedRuntime = displayingRuntime ? uiRuntime : changedRuntime;
  const block = uiRuntime?.required && !gridPreview ? undefined : screen?.blocks.find((b) => b.id === blockId);
  useEffect(() => {
    const canvas = canvasRef.current;
    const page = sheetRef.current?.firstElementChild as HTMLElement | null;
    if (!canvas || !page) return;
    const measure = () => {
      if (canvas.clientWidth && page.offsetWidth) {
        setFit(Math.min(defaultZoom, (canvas.clientWidth - 24) / page.offsetWidth * 100));
      }
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [screen?.id, screen?.device, displayingSource, displayingRuntime]);
  const index = snapshot.screens.findIndex((s) => s.id === selected);
  const pick = (id: string) => {
    setSelected(id);
    setBlockId(null);
    setShowSource(false);
    setShowWire(null);
    setProperties(window.innerWidth > 900);
  };
  const editBlock = (patch: Partial<Block>) =>
    update((s) => {
      const b = s.screens
        .find((w) => w.id === selected)
        ?.blocks.find((b) => b.id === blockId);
      if (b) {
        if (patch.type && patch.type !== b.type) {
          b.source_element_id = null;
          b.presentation = null;
        }
        Object.assign(b, patch);
      }
    });
  const addBlock = () => {
    if (!screen) return;
    const id = "block-" + crypto.randomUUID().slice(0, 8);
    update((s) =>
      s.screens
        .find((w) => w.id === screen.id)!
        .blocks.push({
          id,
          type: "text",
          label: "새 항목",
          content: "내용을 입력해 주세요.",
          target_screen_id: null,
        }),
    );
    setBlockId(id);
  };
  const shift = (direction: number) => {
    if (!screen || !block) return;
    update((s) => {
      const items = s.screens.find((w) => w.id === screen.id)!.blocks;
      const i = items.findIndex((x) => x.id === block.id),
        j = i + direction;
      if (j >= 0 && j < items.length)
        [items[i], items[j]] = [items[j], items[i]];
    });
  };
  const interaction = useWireInteraction(snapshot, screen, pick);
  const detailWire = screen && (
    <WirePage
      screen={screen}
      designProfile={snapshot.design_profile}
      changedIds={
        changedBlockIds ||
        (previousSnapshot?.screens.length
          ? screen.blocks
              .filter((b) => {
                const old = previousSnapshot.screens
                  .flatMap((s) => s.blocks)
                  .find((item) => item.id === b.id);
                return (
                  !old ||
                  JSON.stringify(old) !== JSON.stringify(b)
                );
              })
              .map((b) => b.id)
          : [])
      }
      selectedBlock={blockId || undefined}
      onSelect={
        !preview && !readOnly
          ? (id) => {
              setBlockId(id);
              setProperties(true);
              onSelectItem(id);
            }
          : undefined
      }
      interactive={!editing || preview}
      renderControl={editing ? undefined : interaction.renderBlock}
      onNavigate={pick}
    />
  );
  return (
    <>
      <div className="view-toolbar">
        <div className="wire-view-title">
          {screen ? (
            <button
              className="text-button"
              onClick={() => {
                setSelected(null);
                setBlockId(null);
                setPreview(false);
              }}
            >
              <ArrowLeft size={15} />
              전체 화면
            </button>
          ) : (
            <span>
              <LayoutTemplate size={16} /> 화면 설계
            </span>
          )}
          {screen && (
            <>
              <span className="toolbar-divider" />
              <strong>{screen.title}</strong>
            </>
          )}
        </div>
        <div className="toolbar-actions">
          {screen && (sourcePreview || uiRuntime) && (!uiRuntime?.required || gridPreview) && !editing && (
            <div className="segmented" aria-label="화면 보기 방식">
              {sourcePreview && (
                <button
                  className={displayingSource ? "active" : ""}
                  aria-pressed={displayingSource}
                  onClick={() => {
                    setPreview(false);
                    setShowSource(true);
                  }}
                >
                  기존 화면
                </button>
              )}
              {uiRuntime && (
                <button
                  className={displayingRuntime ? "active" : ""}
                  aria-pressed={displayingRuntime}
                  onClick={() => {
                    setPreview(false);
                    setShowSource(false);
                    setShowWire(false);
                  }}
                >
                  원본 UI
                </button>
              )}
              <button
                className={!displayingSource && !displayingRuntime ? "active" : ""}
                aria-pressed={!displayingSource && !displayingRuntime}
                onClick={() => {
                  setShowSource(false);
                  setShowWire(true);
                }}
              >
                화면 시안
              </button>
            </div>
          )}
          {screen && !displayingSource && (
            <>
              {editing && !displayingRuntime && <button
                className={`secondary small ${preview ? "is-active" : ""}`}
                onClick={() => {
                  setPreview(!preview);
                  setBlockId(null);
                }}
              >
                <MousePointer2 size={13} />
                {preview ? "미리보기 종료" : "미리보기"}
              </button>}
              {editing && !preview && (
                <button
                  className="icon-button"
                  aria-label="화면 속성 패널"
                  aria-pressed={properties}
                  onClick={() => setProperties(!properties)}
                >
                  <Settings2 size={15} />
                </button>
              )}
              <button
                className="icon-button"
                aria-label="와이어프레임 축소"
                onClick={() => setZoom(Math.max(40, zoom - 10))}
              >
                <ZoomOut size={16} />
              </button>
              <span className="zoom-value">{zoom}%</span>
              <button
                className="icon-button"
                aria-label="와이어프레임 확대"
                onClick={() => setZoom(Math.min(120, zoom + 10))}
              >
                <ZoomIn size={16} />
              </button>
            </>
          )}
          <span className="toolbar-count">
            {screen
              ? `${index + 1} / ${snapshot.screens.length}`
              : `${snapshot.screens.length}개 화면`}
          </span>
        </div>
      </div>
      <div className="wire-workspace">
        <div className="wire-canvas dot-background" ref={canvasRef}>
          {!screen ? (
            <>
              <div className="wire-gallery-heading">
                <span className="eyebrow">화면 시안</span>
                <h2>업무에 필요한 화면을 확인해 보세요.</h2>
                <p>
                  {readOnly
                    ? "화면을 선택해 세부 구성을 확인해 보세요."
                    : "화면을 선택해 세부 구성을 확인하고 다듬어 보세요."}
                </p>
              </div>
              <div className="wire-gallery">
                {snapshot.screens.map((w, i) => (
                  <ScreenPreviewCard
                    key={w.id}
                    screen={w}
                    index={i}
                    section={snapshot.flow.nodes.find((node) => node.id === w.node_id)?.section}
                    screens={snapshot.screens}
                    designProfile={snapshot.design_profile}
                    runtime={projectRuntime}
                    onOpen={() => pick(w.id)}
                  />
                ))}
              </div>
            </>
          ) : (
            <>
              {displayingSource ? (
                <section
                  className="wire-source-preview"
                  aria-label="로컬 소스 화면"
                >
                  <div>
                    {snapshot.source_context?.name} 소스 화면 · 테스트 데이터
                  </div>
                  <iframe
                    key={sourcePreview}
                    src={sourcePreview}
                    title={`소스 화면 ${screen.title}`}
                    sandbox="allow-scripts allow-same-origin allow-downloads"
                    referrerPolicy="no-referrer"
                  />
                </section>
              ) : (
                <div className="wire-single">
                  <WireSheet
                    zoom={zoom}
                    mobileScale={Math.max(0.25, (fit + zoom - defaultZoom) / 100)}
                    sheetRef={sheetRef}
                  >
                    {renderedRuntime ? (
                      <SourceUiFrame
                        key={renderedRuntime.url}
                        protocol={renderedRuntime.protocol}
                        required={renderedRuntime.required}
                        error={renderedRuntime.error}
                        url={renderedRuntime.url}
                        variant="full"
                        screen={gridPreview && displayingRuntime ? { ...screen, native_changes: [], preview_inputs: [] } : screen}
                        screens={snapshot.screens}
                        onNavigate={(id) => snapshot.screens.some((s) => s.id === id) && pick(id)}
                        fallback={detailWire}
                      />
                    ) : detailWire}
                  </WireSheet>
                </div>
              )}
              <div className="wire-pagination">
                <button
                  className="icon-button"
                  aria-label="이전 화면"
                  disabled={index <= 0}
                  onClick={() => pick(snapshot.screens[index - 1].id)}
                >
                  <ChevronLeft size={17} />
                </button>
                <span>{screen.title}</span>
                {gridPreview && !displayingRuntime && <small>그리드 변경 시안 · 가상 데이터</small>}
                {!!cited?.length && <small>신규 시안 · 참고 화면 {cited.map(id => projectRuntime?.catalog?.find(entry => entry.id === id)?.title || id).join(", ")}</small>}
                {screen.presentation && <small className="source-ui-basis">{screen.presentation.coverage === "matched_source" ? "기존 화면 구성 참고" : "공통 화면 구성 참고"}</small>}
                <button
                  className="icon-button"
                  aria-label="다음 화면"
                  disabled={index >= snapshot.screens.length - 1}
                  onClick={() => pick(snapshot.screens[index + 1].id)}
                >
                  <ChevronRight size={17} />
                </button>
              </div>
              {!editing && !displayingSource && !displayingRuntime && snapshot.planning && <>
                {interaction.message && <p className="simulation-result" role="status">{interaction.message}</p>}
                {!readOnly && onSimulationRequest && <WireFeedback key={screen.id} screen={screen}
                  message={interaction.message} onRequest={onSimulationRequest} />}
              </>}
              {editing && preview && !displayingSource && (
                <div className="preview-notice">
                  <MousePointer2 size={13} /> 연결된 버튼을 눌러 화면 이동을
                  확인하세요.
                </div>
              )}
            </>
          )}
        </div>
        {screen && editing && !displayingSource && !preview && properties && (
          <aside className="wire-inspector">
            <div className="panel-heading">
              <strong>{block ? "요소 속성" : "화면 속성"}</strong>
              <button
                className="icon-button"
                aria-label="속성 패널 닫기"
                onClick={() => {
                  setBlockId(null);
                  setProperties(false);
                }}
              >
                <X size={15} />
              </button>
            </div>
            <div className="inspector-body">
              {block ? (
                <>
                  <h3>{blockLabels[block.type]}</h3>
                  <label className="property-label">
                    항목 종류
                    <select
                      disabled={!editing}
                      value={block.type}
                      onChange={(e) =>
                        editBlock({
                          type: e.target.value as BlockType,
                          ...(e.target.value === "table"
                            ? { columns: ["항목", "내용"], column_widths: [], rows: [] }
                            : { columns: [], column_widths: [], rows: [] }),
                        })
                      }
                    >
                      {Object.entries(blockLabels).map(([type, label]) => (
                        <option key={type} value={type}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="property-label">
                    표시 텍스트
                    <input
                      aria-label="요소 표시 텍스트"
                      disabled={!editing}
                      value={block.label}
                      onChange={(e) => editBlock({ label: e.target.value })}
                    />
                  </label>
                  <label className="property-label">
                    내용
                    <textarea
                      aria-label="요소 내용"
                      disabled={!editing}
                      value={block.content}
                      onChange={(e) => editBlock({ content: e.target.value })}
                    />
                  </label>
                  <label className="property-label">
                    연결할 화면
                    <select
                      disabled={!editing}
                      value={block.target_screen_id || ""}
                      onChange={(e) =>
                        editBlock({ target_screen_id: e.target.value || null })
                      }
                    >
                      <option value="">화면 이동 없음</option>
                      {snapshot.screens.map((w) => (
                        <option key={w.id} value={w.id}>
                          {w.title}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="property-label">
                    화면 영역
                    <select disabled={!editing} value={blockRegion(block)} onChange={(e) => editBlock({ region: e.target.value as Block["region"] })}>
                      <option value="header">화면 제목</option>
                      <option value="navigation">업무 메뉴</option>
                      <option value="filters">조회 조건</option>
                      <option value="actions">업무 버튼</option>
                      <option value="content">본문</option>
                      <option value="detail">상세 영역</option>
                    </select>
                  </label>
                  {block.type === "table" && (
                    <>
                      <label className="property-label">
                        표 열 제목
                        <textarea
                          aria-label="표 열 제목"
                          disabled={!editing}
                          value={(block.columns || []).join(", ")}
                          onChange={(e) => {
                            const columns = e.target.value
                              .split(",")
                              .map((v) => v.trim());
                            editBlock({
                              columns,
                              column_widths: columns.map((_, i) => block.column_widths?.[i] || 120),
                              rows: (block.rows || []).map((row) =>
                                columns.map((_, i) => row[i] || ""),
                              ),
                            });
                          }}
                        />
                      </label>
                      <label className="property-label">
                        표 내용 (행별 입력, 쉼표로 구분)
                        <textarea
                          aria-label="표 내용"
                          disabled={!editing}
                          value={(block.rows || [])
                            .map((row) => row.join(", "))
                            .join("\n")}
                          onChange={(e) =>
                            editBlock({
                              rows: e.target.value.split("\n").map((row) => {
                                const cells = row
                                  .split(",")
                                  .map((v) => v.trim());
                                return (block.columns || []).map(
                                  (_, i) => cells[i] || "",
                                );
                              }),
                            })
                          }
                        />
                      </label>

                    </>
                  )}
                  {editing && !uiRuntime?.required && (
                    <div className="block-actions">
                      <button
                        className="secondary small"
                        aria-label="요소 위로"
                        onClick={() => shift(-1)}
                      >
                        <ArrowUp size={15} />
                      </button>
                      <button
                        className="secondary small"
                        aria-label="요소 아래로"
                        onClick={() => shift(1)}
                      >
                        <ArrowDown size={15} />
                      </button>
                      <button
                        className="secondary small danger-text"
                        aria-label="요소 삭제"
                        onClick={() => {
                          update((s) => {
                            const w = s.screens.find(
                              (w) => w.id === screen.id,
                            )!;
                            w.blocks = w.blocks.filter(
                              (b) => b.id !== block.id,
                            );
                          });
                          setBlockId(null);
                        }}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  )}
                </>
              ) : (
                <>
                  <span className="eyebrow">화면</span>
                  <h2>{screen.title}</h2>
                  {!readOnly && !uiRuntime?.required && (
                    <>
                      <label className="property-label">
                        화면 제목
                        <input
                          aria-label="화면 제목 편집"
                          disabled={!editing}
                          value={screen.title}
                          onChange={(e) =>
                            update((s) => {
                              s.screens.find((w) => w.id === screen.id)!.title =
                                e.target.value;
                            })
                          }
                        />
                      </label>
                      <label className="property-label">
                        디바이스
                        <select
                          disabled={!editing}
                          value={screen.device}
                          onChange={(e) =>
                            update((s) => {
                              s.screens.find((w) => w.id === screen.id)!.device = e
                                .target.value as Screen["device"];
                            })
                          }
                        >
                          <option value="desktop">데스크톱 웹</option>
                          <option value="mobile">모바일</option>
                        </select>
                      </label>
                      <label className="property-label">
                        화면 배치
                        <select disabled={!editing} value={screen.layout || "form"} onChange={(e) => update((s) => {
                          s.screens.find((w) => w.id === screen.id)!.layout = e.target.value as Screen["layout"];
                        })}>
                          <option value="form">입력형</option>
                          <option value="list">목록형</option>
                          <option value="detail">상세형</option>
                          <option value="dashboard">대시보드</option>
                          <option value="workspace">업무 화면</option>
                          <option value="master_detail">업무 본문·상세 분할</option>
                        </select>
                      </label>
                    </>
                  )}
                  <button className="link-card" onClick={onFlow}>
                    업무 흐름에서 확인
                    <ArrowUpRight size={14} />
                  </button>
                  {!readOnly && <div className="property-tip">
                    <MousePointer2 size={18} />
                    <p>
                      화면 안의 요소를 선택하면 대화에 태그가 붙습니다. 원하는
                      변경을 설명할 수 있어요.
                    </p>
                  </div>}
                </>
              )}
            </div>
            {editing && uiRuntime?.required && screen && <section className="native-edit" aria-label="원본 UI 직접 편집">
              <p>원본 화면을 유지합니다. 지원하지 않는 요소 편집은 대화에서 수정 내용을 전달해 주세요.</p>
              <label>변경할 라벨<select value="" onChange={event=>{
                const element=uiRuntime.catalog?.find(entry=>entry.id===screen.source_screen_id)?.elements.find(entry=>entry.id===event.target.value);
                if(element) update(value=>{const target=value.screens.find(entry=>entry.id===screen.id)!;target.native_changes=[...(target.native_changes||[]).filter(change=>change.element_id!==element.id||change.operation!=="label"),{element_id:element.id,operation:"label",label:element.label}];});
              }}><option value="">원본 요소 선택</option>{uiRuntime.catalog?.find(entry=>entry.id===screen.source_screen_id)?.elements.filter(entry=>entry.operations.includes("label")).map(entry=><option key={entry.id} value={entry.id}>{entry.label}</option>)}</select></label>
              {screen.native_changes?.filter(change=>change.operation==="label").map(change=><label key={change.element_id}>변경 라벨<input value={change.label||""} maxLength={160} onChange={event=>update(value=>{const target=value.screens.find(entry=>entry.id===screen.id)!.native_changes!.find(entry=>entry.element_id===change.element_id&&entry.operation==="label")!;target.label=event.target.value;})}/></label>)}
            </section>}
            {editing && !uiRuntime?.required && (
              <div className="inspector-footer">
                <button
                  className="secondary"
                  onClick={addBlock}
                  disabled={screen.blocks.length >= 24}
                >
                  <Plus size={15} />
                  요소 추가
                </button>
              </div>
            )}
          </aside>
        )}
      </div>
    </>
  );
}
