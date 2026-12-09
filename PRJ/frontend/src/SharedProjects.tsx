import { useEffect, useState } from "react";
import { FileText, LoaderCircle } from "lucide-react";
import type { Identity } from "./accounts";
import type { SharedSource, SharedSummary } from "./types";
import { reviewProgressText } from "./reviewProgress";
import { isUnauthorized, useSharedResource } from "./useSharedResource";

const statusLabel = (project: SharedSummary) =>
  ({
    confirmed: `확인본 v${project.current_version}`,
    draft: "작성 중",
    preparing: "초안 준비 중",
  })[project.status];

export default function SharedProjects({
  identity,
  onOpen,
  onOpenShared,
  onError,
}: {
  identity: Identity;
  onOpen: (id: string, confirmed: boolean) => void;
  onOpenShared: (id: string, itReview: boolean) => void;
  onError: (e: unknown) => void;
}) {
  const [selected, setSelected] = useState("");
  const developer = identity.account.role === "DEVELOPER";
  const sources = useSharedResource<SharedSource[]>("/api/shared/sources");
  const source = sources.data?.find(({ id }) => id === selected) ?? (developer ? undefined : sources.data?.[0]);
  const projects = useSharedResource<SharedSummary[]>(
    source ? `/api/shared/sources/${encodeURIComponent(source.id)}/projects` : developer ? "/api/shared/projects" : null,
  );
  const error = sources.error ?? projects.error;
  const unauthorized = [sources.error, projects.error].find(isUnauthorized);
  useEffect(() => {
    if (unauthorized) onError(unauthorized);
  }, [unauthorized, onError]);
  return (
    <section className="shared-plans" aria-label="프로젝트 기획">
      <div className="projects-heading">
        <h2>프로젝트 기획</h2>
        {(source || developer) && (
          <div className="plan-filters">
            <select
              aria-label="프로젝트 선택"
              value={source?.id ?? ""}
              onChange={(e) => setSelected(e.target.value)}
            >
              {developer && <option value="">전체 현업 확정본</option>}
              {sources.data?.map(({ id, name }) => (
                <option key={id} value={id}>{name}</option>
              ))}
            </select>
          </div>
        )}
      </div>
      {error && <p className="access-notice" role="status">{error.message}</p>}
      {projects.data?.length ? (
        <div className="shared-plan-list">
          {projects.data.map((project) => (
            <button
              key={project.id}
              disabled={project.status === "preparing"}
              onClick={() =>
                project.mine && identity.account.role !== "DEVELOPER"
                  ? onOpen(project.id, project.status === "confirmed")
                  : onOpenShared(project.id, developer && project.current_version > 0)
              }
            >
              <div className="shared-plan-title">
                <strong>{project.title}</strong>
                {developer && project.review_progress && <small>IT 상세 검토 · {reviewProgressText(project.review_progress)}</small>}
              </div>
              <span>{project.author_name}</span>
              <span className="version-tag">{statusLabel(project)}</span>
            </button>
          ))}
        </div>
      ) : projects.data || (!developer && sources.data && !source) ? (
        <div className="home-empty">
          <FileText size={26} />
          <p>{source ? "아직 작성된 기획이 없어요." : developer ? "아직 현업 확정본이 없어요." : "배정된 프로젝트가 없어요."}</p>
        </div>
      ) : (
        !error && (
          <p><LoaderCircle className="spin" size={16} /> 기획을 불러오는 중이에요.</p>
        )
      )}
    </section>
  );
}
