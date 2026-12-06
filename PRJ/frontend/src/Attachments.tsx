import { useEffect, useRef, useState } from "react";
import { FileText, LoaderCircle, Paperclip, X } from "lucide-react";
import { api, ApiError, download } from "./api";
import type { Attachment } from "./types";

export function AttachmentCards({ files, onRemove, disabled }: {
  files: Attachment[]; onRemove?: (id: string) => Promise<void>; disabled?: boolean;
}) {
  const [error, setError] = useState("");
  return <div className="attachment-list">
    {files.map((file) => <div className="attachment-card" key={file.id}>
      <div><FileText size={16} /><strong>{file.filename}</strong>
        <small>{(file.size_bytes / 1024 / 1024).toFixed(1)}MB · {file.page_count}쪽</small>
        {onRemove ? <button type="button" className="icon-button" aria-label={`${file.filename} 제거`} disabled={disabled}
          onClick={() => { void onRemove(file.id).catch((e: Error) => setError(e.message)); }}><X size={14} /></button>
          : <button type="button" className="text-button" onClick={() => { void download(`/api/attachments/${file.id}/content`).catch((e: Error) => setError(e.message)); }}>원본 다운로드</button>}
      </div>
      {!onRemove && <>
        {file.status === "analyzing" && <p>PDF 분석 중</p>}
        {file.error && <p role="alert">{file.error}</p>}
        {file.analysis && <details><summary>분석 요약</summary><p>{file.analysis.summary}</p>
          {file.analysis.pages.map((page) => <div key={page.page}><strong>{page.page}쪽</strong>
            <p>{[...page.requirements, ...page.visuals].join("\n") || page.text}</p>
            {!!page.uncertainties.length && <p>확인 필요: {page.uncertainties.join(" / ")}</p>}</div>)}
        </details>}
      </>}
    </div>)}
    {error && <p role="alert">{error}</p>}
  </div>;
}

export function AttachmentPicker({ files, onChange, disabled, onBusy }: {
  files: Attachment[]; onChange: (files: Attachment[]) => void; disabled?: boolean; onBusy: (busy: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const mounted = useRef(true);
  const latest = useRef({ files, onChange, onBusy });
  latest.current = { files, onChange, onBusy };
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  // Resolve expired drafts and refresh metadata without storing file bytes in browser storage.
  useEffect(() => {
    let active = true;
    void Promise.all(files.map(async (file) => {
      try { return await api<Attachment>(`/api/attachments/${file.id}`); }
      catch (e) { if (e instanceof ApiError && e.status === 404) return null; throw e; }
    })).then((results) => {
      if (!active) return;
      if (results.some((file) => !file)) {
        latest.current.onChange(results.filter((file): file is Attachment => !!file));
        setError("만료되었거나 사용할 수 없는 PDF를 제거했습니다. 다시 첨부해 주세요.");
      }
    }).catch((e: Error) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [files.map((file) => file.id).join(",")]);
  const add = async (selected: File[]) => {
    if (busy || disabled) return;
    setError("");
    if (files.length + selected.length > 3) { setError("PDF는 한 번에 최대 3개까지 첨부할 수 있습니다."); return; }
    if (selected.some((file) => !file.name.toLowerCase().endsWith(".pdf") || file.size > 10 * 1024 * 1024)) {
      setError("PDF 파일만 첨부할 수 있습니다. 파일당 최대 10MB·30쪽입니다."); return;
    }
    setBusy(true); onBusy(true);
    let accepted = [...files];
    try {
      for (const file of selected) {
        const data = new FormData();
        data.set("id", crypto.randomUUID()); data.set("file", file);
        const uploaded = await api<Attachment>("/api/attachments", data);
        accepted = [...accepted, uploaded];
        if (mounted.current) latest.current.onChange(accepted);
      }
    } catch (e) { if (mounted.current) setError((e as Error).message); }
    finally { if (mounted.current) { setBusy(false); latest.current.onBusy(false); } }
  };
  return <div className="attachment-picker">
    <AttachmentCards files={files} disabled={disabled || busy} onRemove={async (id) => {
      setBusy(true); onBusy(true);
      try {
        await api(`/api/attachments/${id}`, undefined, "DELETE");
        if (mounted.current) latest.current.onChange(latest.current.files.filter((file) => file.id !== id));
      } finally { if (mounted.current) { setBusy(false); latest.current.onBusy(false); } }
    }} />
    <input ref={input} type="file" accept="application/pdf,.pdf" multiple hidden aria-label="PDF 파일 선택" disabled={disabled || busy}
      onChange={(event) => { const selected = Array.from(event.target.files || []); event.target.value = ""; void add(selected); }} />
    <button type="button" className="secondary small" disabled={disabled || busy || files.length >= 3} onClick={() => input.current?.click()}>
      {busy ? <LoaderCircle size={14} className="spin" /> : <Paperclip size={14} />} {busy ? "PDF 업로드 중" : "PDF 첨부"}
    </button><small>최대 3개 · 파일당 10MB·30쪽</small>
    {error && <p role="alert">{error}</p>}
  </div>;
}
