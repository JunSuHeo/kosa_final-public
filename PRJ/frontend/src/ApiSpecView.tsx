import { useEffect, useRef, useState, type ReactNode } from "react";
import { Braces, LoaderCircle } from "lucide-react";
import { api, ApiError } from "./api";
import type { ApiEndpoint, ApiSpecResponse, ApiSpecResult, Feature, RouteCheck } from "./types";
import { isDenied, useSharedResource } from "./useSharedResource";

type Field = { name: string; type: string; required: boolean; description: string; location?: string };
const place = (item: { path: string; start_line: number; end_line: number }) =>
  `${item.path}:${item.start_line}-${item.end_line}`;

function Fields({ items }: { items: Field[] }) {
  if (!items.length) return <p className="muted">필드 없음</p>;
  return (
    <div className="table-scroll">
      <table className="api-spec-fields">
        <thead>
          <tr><th>필드</th><th>위치·형식</th><th>설명</th></tr>
        </thead>
        <tbody>
          {items.map((field, index) => (
            <tr key={index}>
              <td><code>{field.name}</code></td>
              <td>{[field.location, field.type, field.required ? "필수" : "선택"].filter(Boolean).join(" · ")}</td>
              <td>{field.description}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Endpoint({ item, check, features }: { item: ApiEndpoint; check?: RouteCheck; features: Feature[] }) {
  const confirmed = item.action !== "create" && check?.status === "confirmed";
  const label =
    item.action === "create"
      ? "새로 제안됨"
      : confirmed
        ? item.action === "modify"
          ? "현재 경로만 분석된 코드의 정적 선언과 일치"
          : "분석된 코드의 정적 선언과 경로 일치"
        : "기존 API로 추정 · 경로 미확인";
  const places = [...new Set([...(confirmed ? check.declarations : []), ...item.evidence].map(place))];
  return (
    <details className={`api-spec-endpoint ${item.action}`} open>
      <summary>
        <span className={`api-method ${item.method.toLowerCase()}`}>{item.method}</span>
        <code className="api-path">{item.path}</code>
        <strong>{item.title}</strong>
        <span className="api-spec-tags">
          {item.action === "modify" && <span className="version-tag">변경 제안</span>}
          <span className={`version-tag ${confirmed ? "confirmed" : item.action === "create" ? "new" : "unconfirmed"}`}>{label}</span>
        </span>
      </summary>
      <div className="api-spec-body">
        <p>{item.description}</p>
        <p className="muted">
          관련 기능: {item.feature_ids.map((id) => features.find((f) => f.id === id)?.title ?? id).join(", ")}
        </p>
        {item.action === "create" ? (
          <p className="access-notice">구현 전 전체 코드에서 기존 API를 확인하세요</p>
        ) : confirmed ? (
          <>
            <p className="access-notice">
              {item.action === "modify" ? "현재 경로(변경 전)" : "분석된 코드의 정적 선언"}에서 메서드와 경로가 일치하는지만 확인했습니다.{item.action === "modify" && " 변경 후 경로는 확인하지 않았습니다."} 실제 동작과 요청·응답은 확인하지 않았습니다. 동적 등록(mount 접두사 등)·분석에서 빠진 파일·설정 접두사는 별도로 확인하세요.
            </p>
            {check.any_method && <p>메서드 제한 없음</p>}
            {check.config_prefix_excluded && <p>설정 파일에서 붙는 경로는 제외</p>}
          </>
        ) : (
          <>
            <p className="access-notice">기존 API인지는 AI의 판단입니다. 구현 전에 코드를 확인하세요.</p>
            {check?.reason === "unknown_evidence" && <p>AI가 제공된 코드 발췌에 없는 근거를 인용해 그 근거를 제외했습니다.</p>}
            {check?.reason === "quote_mismatch" && <p>AI가 인용한 문장이 코드 발췌와 달라 그 근거를 제외했습니다.</p>}
          </>
        )}
        {item.action === "modify" && item.current && (
          <dl className="api-spec-change">
            <dt>현재 경로</dt>
            <dd><code>{`${item.current.method} ${item.current.path}`}</code></dd>
            <dt>변경 후 경로</dt>
            <dd><code>{`${item.method} ${item.path}`}</code></dd>
            <dt>변경 내용</dt>
            <dd>{item.change_summary}</dd>
          </dl>
        )}
        <h4>인증</h4>
        <p>{item.auth}</p>
        <h4>요청</h4>
        <Fields items={item.request_fields} />
        <h4>응답</h4>
        {item.responses.map((response, index) => (
          <div className="api-spec-response" key={index}>
            <p><code className="api-status">{response.status}</code> {response.description}</p>
            <Fields items={response.fields} />
          </div>
        ))}
        {!!places.length && (
          <>
            <h4>코드 위치</h4>
            <ul className="api-spec-places">{places.map((value) => <li key={value}><code>{value}</code></li>)}</ul>
          </>
        )}
      </div>
    </details>
  );
}

function Section({ index, title, children }: { index: number; title: string; children: ReactNode }) {
  return (
    <section className="prd-group api-spec-card">
      <div className="section-heading">
        <span>{String(index).padStart(2, "0")}</span>
        <h2>{title}</h2>
      </div>
      {children}
    </section>
  );
}

const RETRIEVAL = { vector_graph: "벡터 검색 + 코드 관계", keyword_graph: "키워드 + 코드 관계", keyword: "키워드", none: "검색 안 함(기능 없음)",
  consent_scope: "추가 근거 없음(이전 코드 전송 동의 범위)" };
const ACTIONS = [["create", "신규"], ["modify", "변경"], ["reuse", "기존"]] as const;

function Result({ result: { spec, verification, retrieval }, features }: { result: ApiSpecResult; features: Feature[] }) {
  const changes = spec.endpoints.filter(({ action }) => action !== "reuse").length;
  const notes = [["가정", spec.assumptions], ["미결정 사항", spec.open_questions]] as const;
  let index = spec.endpoints.length ? 2 : 1;
  return (
    <>
      <Section index={1} title="변경 요약">
        <div className="api-spec-headline">
          <h3>
            {verification.decision === "none"
              ? "분석된 코드 기준 API 변경 없음"
              : verification.decision === "undetermined"
                ? "API 변경 여부를 판단할 수 없음"
                : `API 변경 ${changes}개`}
          </h3>
          {!!spec.endpoints.length && (
            <span className="api-spec-counts">
              {ACTIONS.map(([action, name]) => (
                <span key={action} className={`api-count ${action}`}>
                  {name} {spec.endpoints.filter((e) => e.action === action).length}
                </span>
              ))}
            </span>
          )}
        </div>
        <p>{verification.reason}</p>
        <p>{spec.summary}</p>
        {retrieval && <p className="muted">추가 근거 검색 경로: {RETRIEVAL[retrieval]}</p>}
      </Section>
      {!!spec.endpoints.length && (
        <Section index={2} title="API 목록">
          {spec.endpoints.map((item) => (
            <Endpoint key={item.id} item={item} check={verification.endpoints[item.id]} features={features} />
          ))}
        </Section>
      )}
      {notes.map(([title, items]) => items.length ? (
        <Section key={title} index={++index} title={title}>
          <ul className="api-spec-notes">{items.map((text, i) => <li key={i}>{text}</li>)}</ul>
        </Section>
      ) : null)}
    </>
  );
}

// Render with a key for the project and version so late responses never reach another spec.
export default function ApiSpecView({
  projectId,
  version,
  title,
  features,
  onDenied,
}: {
  projectId: string;
  version: number;
  title: string;
  features: Feature[];
  onDenied: (error: ApiError) => void;
}) {
  const path = `/api/shared/projects/${encodeURIComponent(projectId)}/revisions/${version}/api-spec`;
  const { data, error, refresh, poll } = useSharedResource<ApiSpecResponse>(path);
  const [requesting, setRequesting] = useState(false);
  const [requestError, setRequestError] = useState<Error | null>(null);
  const active = useRef(false);
  const pending = data?.status === "queued" || data?.status === "running";
  const denied = [error, requestError].find(isDenied) as ApiError | undefined;
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  useEffect(() => {
    setRequesting(false);
    setRequestError(null);
  }, [data]);
  useEffect(() => {
    if (!pending) return;
    const timer = window.setInterval(poll, 1500);
    return () => window.clearInterval(timer);
  }, [pending, poll]);
  useEffect(() => { if (denied) onDenied(denied); }, [denied]);
  if (denied) return null;

  const generate = async () => {
    setRequesting(true);
    setRequestError(null);
    try {
      await api(`${path}/generate`, undefined, "POST");
    } catch (e) {
      if (!active.current) return;
      setRequesting(false);
      setRequestError(e instanceof Error ? e : new Error("명세 생성을 요청하지 못했습니다."));
    }
    if (active.current) refresh();
  };
  return (
    <div className="document-scroll api-spec">
      <div className="document-page api-spec-page">
        <div className="document-cover">
          <span className="eyebrow"><Braces size={13} /> API 명세</span>
          <h1>{title}</h1>
          <p>확정본 v{version} · 개발 인계용 API 정리</p>
        </div>
        {(requestError ?? error) && <p role="alert">{(requestError ?? error)!.message}</p>}
        {!data ? (
          error ? (
            <button className="secondary" onClick={refresh}>다시 시도</button>
          ) : (
            <LoaderCircle className="spin" size={22} />
          )
        ) : data.result ? (
          <Result result={data.result} features={features} />
        ) : (
          <section className="prd-group api-spec-card api-spec-state">
            {pending ? (
              <p role="status"><LoaderCircle className="spin" size={16} /> API 명세를 만드는 중이에요.</p>
            ) : (
              <>
                <p>{data.status === "failed" ? data.error : "이 확인본의 API 명세가 아직 없습니다."}</p>
                {data.blocked_reason && data.blocked_reason !== data.error && <p>{data.blocked_reason}</p>}
                <button className="primary" disabled={!data.can_generate || requesting} onClick={() => void generate()}>
                  {data.status === "failed" ? "다시 생성" : "명세 생성"}
                </button>
              </>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
