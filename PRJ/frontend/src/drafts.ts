import { useCallback, useState, type Dispatch, type SetStateAction } from "react";

const PREFIX = "hplan-tab-draft.v1:";
export function tabDraftKey(owner: string, kind: string, id: string) {
  return `${PREFIX}${encodeURIComponent(owner)}:${kind}:${id}`;
}
export const DRAFT_SAVE_FAILED = "임시 저장 실패, 현재 화면에만 남습니다.";
// Values whose last sessionStorage write failed stay here for this page session only.
const memoryDrafts = new Map<string, unknown>();
export function tabStorageAvailable() {
  try {
    const probe = `${PREFIX}probe`;
    sessionStorage.setItem(probe, "1");
    sessionStorage.removeItem(probe);
    return true;
  } catch { return false; }
}
export function readTabDraft<T>(key: string, initial: T): T {
  if (memoryDrafts.has(key)) return memoryDrafts.get(key) as T;
  try {
    const value = sessionStorage.getItem(key);
    return value === null ? initial : JSON.parse(value) as T;
  } catch { return initial; }
}
export function tabDraftSaveFailed(key: string) {
  if (memoryDrafts.has(key)) return true;
  // A value that is really stored is saved; only a write that cannot happen now is a failure.
  try { if (sessionStorage.getItem(key) !== null) return false; } catch { /* Tab storage unavailable. */ }
  return !tabStorageAvailable();
}
export function writeTabDraft<T>(key: string, value: T): boolean {
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
    memoryDrafts.delete(key);
    return true;
  } catch {
    memoryDrafts.set(key, structuredClone(value));
    return false;
  }
}
export function removeTabDraft(key: string) {
  memoryDrafts.delete(key);
  try { sessionStorage.removeItem(key); } catch { /* Tab storage unavailable. */ }
}
export function clearTabDrafts(owner?: string) {
  const prefix = owner === undefined ? PREFIX : `${PREFIX}${encodeURIComponent(owner)}:`;
  [...memoryDrafts.keys()].filter(key => key.startsWith(prefix)).forEach(key => memoryDrafts.delete(key));
  try {
    Object.keys(sessionStorage).filter(key => key.startsWith(prefix))
      .forEach(key => sessionStorage.removeItem(key));
  } catch { /* Tab storage unavailable. */ }
}
export function useTabDraft<T>(key: string, initial: T): [T, Dispatch<SetStateAction<T>>, () => void, boolean] {
  const [state, setState] = useState(() => ({ key, value: readTabDraft(key, initial), failed: tabDraftSaveFailed(key) }));
  // A different account, project or question must never inherit the previous input.
  const value = state.key === key ? state.value : readTabDraft(key, initial);
  const setValue: Dispatch<SetStateAction<T>> = useCallback(next => {
    setState(previous => {
      const current = previous.key === key ? previous.value : readTabDraft(key, initial);
      const result = typeof next === "function" ? (next as (value: T) => T)(current) : next;
      return { key, value: result, failed: !writeTabDraft(key, result) };
    });
  }, [key, initial]);
  const clear = useCallback(() => {
    removeTabDraft(key);
    setState({ key, value: initial, failed: tabDraftSaveFailed(key) });
  }, [key, initial]);
  return [value, setValue, clear, state.key === key ? state.failed : tabDraftSaveFailed(key)];
}
