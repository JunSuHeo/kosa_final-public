import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import type { Screen, SourceUiMessage, StudioScreenMessage } from "./types";

const READY_TIMEOUT_MS = 8000;

// Renders a screen with the source's real UI bundle (docs/source-ui-runtime.md).
// The bundle runs in an opaque-origin sandbox on another origin; until it reports ready,
// or once it fails, `fallback` (the built-in renderer) is what the user sees.
export default function SourceUiFrame({
  url,
  variant,
  screen,
  screens,
  onNavigate,
  fallback,
  protocol,
  required = false,
  error,
}: {
  url: string;
  variant: StudioScreenMessage["variant"];
  screen: Screen;
  screens: Screen[];
  onNavigate?: (screenId: string) => void;
  fallback: ReactNode;
  protocol?: 2;
  required?: boolean;
  error?: string | null;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const readySeen = useRef(false);
  const [ready, setReady] = useState(0);
  const [inlinePreviewInputs, setInlinePreviewInputs] = useState<Record<string, string[]>>({});
  // dead: the bundle never became ready; failedScreen: it reported an error for that screen only.
  const [dead, setDead] = useState(false);
  const [failedScreen, setFailedScreen] = useState<string | null>(null);
  const [failure, setFailure] = useState("");
  const [attempt, setAttempt] = useState(0);
  const navigate = useRef(onNavigate);
  navigate.current = onNavigate;
  const screenId = useRef(screen.id);
  screenId.current = screen.id;
  const message = useMemo<StudioScreenMessage>(() => ({
    type: "studio-screen",
    version: protocol || 1,
    variant,
    screen,
    screens: screens.map(({ id, title, source_screen_id }) => protocol === 2 ? { id, title, source_screen_id } : { id, title }),
  }), [variant, screen, screens, protocol]);
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (!frame.current || event.source !== frame.current.contentWindow) return;
      const data = event.data as SourceUiMessage | null;
      if (data?.type === "studio-ready") {
        readySeen.current = true;
        setInlinePreviewInputs(data.inlinePreviewInputs ?? {});
        setReady((n) => n + 1);
      }
      else if (data?.type === "studio-error") {
        setFailedScreen(screenId.current);
        setFailure(typeof (data as {message?: string}).message === "string" ? (data as {message: string}).message : "원본 화면 대응에 실패했습니다.");
      }
      else if (data?.type === "studio-navigate" && typeof data.screenId === "string") navigate.current?.(data.screenId);
    };
    window.addEventListener("message", onMessage);
    // Counted from mount, not onLoad, so a runtime that never finishes responding still falls back.
    const timer = window.setTimeout(() => {
      if (!readySeen.current) setDead(true);
    }, READY_TIMEOUT_MS);
    return () => {
      window.removeEventListener("message", onMessage);
      window.clearTimeout(timer);
    };
  }, [attempt]);
  useEffect(() => {
    // The frame's origin is opaque, so "*" is the only target that reaches it. The screen is not secret.
    if (ready) frame.current?.contentWindow?.postMessage(message, "*");
  }, [ready, message]);
  const failed = failedScreen === screen.id;
  if (required && (dead || failed || !url || error)) return <div role="alert" className="source-ui-error">
    <p>{error || failure || "원본 화면 응답 시간이 초과됐습니다."}</p>
    {variant === "content" ? <p>상세 화면에서 다시 시도해 주세요.</p> : <button onClick={event => {event.stopPropagation();readySeen.current=false;setReady(0);setDead(false);setFailedScreen(null);setFailure("");setAttempt(n=>n+1);}}>원본 화면 다시 시도</button>}
  </div>;
  if (dead) return <>{fallback}</>;
  const placed = inlinePreviewInputs[screen.source_screen_id ?? ""];
  const outsideInputs = (screen.preview_inputs ?? []).filter(label => !Array.isArray(placed) || !placed.includes(label));
  return (
    <>
    {failed && fallback}
    <iframe
      ref={frame}
      key={attempt}
      className="source-ui-frame"
      src={url}
      title={`원본 UI 화면 ${screen.title}`}
      tabIndex={variant === "content" ? -1 : undefined}
      sandbox="allow-scripts"
      referrerPolicy="no-referrer"
      data-ready={ready > 0}
      style={failed ? { display: "none" } : undefined}
    />
    {!!outsideInputs.length && ready > 0 && !failed && (
      <div className="source-preview-inputs" role="group" aria-label="시안에 추가한 입력란">
        {outsideInputs.map((label) => variant === "content" ? (
          <div className="source-preview-field" key={label}>
            <span>{label}</span>
            <span className="source-preview-input" aria-hidden="true" />
          </div>
        ) : (
          <label className="source-preview-field" key={label}>
            <span>{label}</span>
            <input className="source-preview-input" autoComplete="off" />
          </label>
        ))}
      </div>
    )}
    </>
  );
}
