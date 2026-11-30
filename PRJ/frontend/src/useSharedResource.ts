import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";

export const isDenied = (error: unknown) =>
  error instanceof ApiError && [401, 403, 404].includes(error.status);
export const isUnauthorized = (error: unknown) =>
  error instanceof ApiError && error.status === 401;

type Resource<T> = { data: T | null; error: ApiError | Error | null };

export function useSharedResource<T>(path: string | null, intervalMs = 30_000) {
  const [state, setState] = useState<Resource<T> & { path: string | null }>({
    path,
    data: null,
    error: null,
  });
  const load = useRef((_onlyIfIdle: boolean) => {});
  const refresh = useCallback(() => load.current(false), []);
  // Timers must not cancel a response slower than their interval. The API proxy ends stalled requests.
  const poll = useCallback(() => load.current(true), []);
  useEffect(() => {
    setState({ path, data: null, error: null });
    if (!path) return;
    let controller: AbortController | undefined;
    const request = async () => {
      controller?.abort();
      const { signal } = (controller = new AbortController());
      try {
        const data = await api<T>(path, undefined, undefined, signal);
        if (signal.aborted) return;
        // Keep the same object when nothing changed so canvases are not rebuilt on every poll.
        setState((previous) => ({
          path,
          data: JSON.stringify(previous.data) === JSON.stringify(data) ? previous.data : data,
          error: null,
        }));
      } catch (e) {
        if (signal.aborted) return;
        const error = e instanceof Error ? e : new Error("기획을 불러오지 못했습니다.");
        setState((previous) => ({
          path,
          data: isDenied(error) ? null : previous.data,
          error,
        }));
      } finally {
        if (controller?.signal === signal) controller = undefined;
      }
    };
    load.current = (onlyIfIdle) => {
      if (!onlyIfIdle || !controller) void request();
    };
    refresh();
    const timer = window.setInterval(poll, intervalMs);
    window.addEventListener("focus", refresh);
    return () => {
      controller?.abort();
      load.current = () => {};
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [path, intervalMs, refresh, poll]);
  // The state still belongs to the previous path during the first render after a change.
  const { data, error }: Resource<T> =
    state.path === path ? state : { data: null, error: null };
  return { data, error, refresh, poll };
}
