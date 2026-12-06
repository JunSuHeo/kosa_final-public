let accessToken = sessionStorage.getItem("studio-token") || "";
export function setToken(token: string, persist = true) {
  accessToken = token;
  token && persist
    ? sessionStorage.setItem("studio-token", token)
    : sessionStorage.removeItem("studio-token");
}
let accessGuard: ((path: string, method: string) => Promise<void>) | null =
  null;
export function setAccessGuard(guard: typeof accessGuard) {
  accessGuard = guard;
}
// signal이 있으면 인증 갱신 대기를 abort와 경쟁시킨다. 공용 갱신 promise는 건드리지 않고
// 이 호출만 먼저 AbortError로 빠지며 abort 리스너는 대기가 끝나면 즉시 제거한다. signal이 없으면 기존과 같다.
function waitGuard(path: string, method: string, signal?: AbortSignal) {
  if (!accessGuard || !signal) return accessGuard?.(path, method);
  if (signal.aborted) return Promise.reject(signal.reason);
  let onAbort!: () => void;
  const aborted = new Promise<never>((_, reject) => {
    onAbort = () => reject(signal.reason);
    signal.addEventListener("abort", onAbort, { once: true });
  });
  return Promise.race([accessGuard(path, method), aborted]).finally(() =>
    signal.removeEventListener("abort", onAbort),
  );
}
export async function api<T>(
  path: string,
  body?: unknown,
  method?: string,
  signal?: AbortSignal,
): Promise<T> {
  await waitGuard(path, method || (body === undefined ? "GET" : "POST"), signal);
  const res = await fetch(path, {
    method: method || (body === undefined ? "GET" : "POST"),
    headers: {
      ...(body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    ...(body !== undefined ? { body: body instanceof FormData ? body : JSON.stringify(body) } : {}),
    signal,
  });
  if (!res.ok) {
    let detail = "요청을 처리하지 못했습니다.";
    let code: string | undefined;
    try {
      const data = await res.json();
      if (typeof data.detail?.code === "string") code = data.detail.code;
      detail =
        typeof data.detail === "string"
          ? data.detail
          : typeof data.detail?.message === "string"
            ? data.detail.message
            : "입력한 내용을 확인해 주세요.";
    } catch {
      /* HTTP response without a JSON error */
    }
    throw new ApiError(detail, res.status, code);
  }
  return res.json();
}
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code?: string,
  ) {
    super(message);
  }
}
export async function apiBlob(path: string, signal?: AbortSignal) {
  await waitGuard(path, "GET", signal);
  const response = await fetch(path, { headers: { Authorization: `Bearer ${accessToken}` }, signal });
  if (!response.ok) throw new ApiError("검증 이미지를 읽지 못했습니다.", response.status);
  return response.blob();
}
export async function download(path: string) {
  await accessGuard?.(path, "GET");
  const res = await fetch(path, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!res.ok)
    throw new Error("파일을 다운로드하지 못했습니다. 권한과 파일 상태를 확인해 주세요.");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download =
    decodeURIComponent(res.headers.get("Content-Disposition")?.match(/filename\*=UTF-8''([^;]+)/i)?.[1] || "") ||
    res.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1] ||
    "planning.md";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
