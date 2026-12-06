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
}: {
  url: string;
  variant: StudioScreenMessage["variant"];
  screen: Screen;
  screens: Screen[];
  onNavigate?: (screenId: string) => void;
  fallback: ReactNode;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const readySeen = useRef(false);
  const [ready, setReady] = useState(0);
  const [failed, setFailed] = useState(false);
  const navigate = useRef(onNavigate);
  navigate.current = onNavigate;
  const message = useMemo<StudioScreenMessage>(() => ({
    type: "studio-screen",
    version: 1,
    variant,
    screen,
    screens: screens.map(({ id, title }) => ({ id, title })),
  }), [variant, screen, screens]);
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (!frame.current || event.source !== frame.current.contentWindow) return;
      const data = event.data as SourceUiMessage | null;
      if (data?.type === "studio-ready") {
        readySeen.current = true;
        setReady((n) => n + 1);
      }
      else if (data?.type === "studio-error") setFailed(true);
      else if (data?.type === "studio-navigate" && typeof data.screenId === "string") navigate.current?.(data.screenId);
    };
    window.addEventListener("message", onMessage);
    return () => {
      window.removeEventListener("message", onMessage);
      window.clearTimeout(timer.current);
    };
  }, []);
  useEffect(() => {
    // The frame's origin is opaque, so "*" is the only target that reaches it. The screen is not secret.
    if (ready) frame.current?.contentWindow?.postMessage(message, "*");
  }, [ready, message]);
  if (failed) return <>{fallback}</>;
  return (
    <iframe
      ref={frame}
      className="source-ui-frame"
      src={url}
      title={`원본 UI 화면 ${screen.title}`}
      sandbox="allow-scripts"
      referrerPolicy="no-referrer"
      loading="lazy"
      data-ready={ready > 0}
      onLoad={() => {
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => {
          if (!readySeen.current) setFailed(true);
        }, READY_TIMEOUT_MS);
      }}
    />
  );
}
