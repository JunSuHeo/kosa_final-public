import { confirmItems } from "./business-helpers";
import { login } from "./business-helpers";
import { test, expect } from "./server-fixture";
test.beforeEach(async ({ page }) => {
  await login(page);
});
import { begin, businessSource, draft, confirm, readBundle } from "./business-helpers";
import { headers, loginHeaders } from "./server-fixture";
import { execFileSync } from "node:child_process";

test.beforeEach(async ({ request }) => {
  const health = await (await request.get("/health")).json();
  test.skip(
    health.ai_mode !== "mock" || health.auth_mode !== "supabase",
    "isolated mock flow",
  );
});

test("기획자가 두 날짜 카드에서 선택하고 보류한 기준은 반영하지 않는다", async ({ page: admin, browser }) => {
  test.setTimeout(60000);
  const source = await businessSource(admin.request);
  const candidates = await admin.request.get("/api/accounts/assignment-options", { headers });
  const planner = (await candidates.json()).find((account: { loginId: string }) => account.loginId === "user1");
  const assignment = await admin.request.put(`/api/sources/${source.id}/assignments/${planner.id}`, { headers });
  expect(assignment.ok()).toBe(true);
  const page = await browser.newPage();
  await login(page, "/", "user1");
  const plannerHeaders = await loginHeaders(admin.request, "user1");
  const id = await begin(page);
  const bundle = async () => {
    const response = await page.request.get(`/api/projects/${id}`, { headers: plannerHeaders });
    return response.json();
  };
  await page.locator(".draft-action").click();
  await expect.poll(async () => (await bundle()).job?.status, { timeout: 20000 }).toBe("waiting_review");
  const before = await bundle();
  const projectPath = `**/api/projects/${id}`;
  await page.route(projectPath, route => route.fulfill({json: {
    ...before, job: {...before.job, status: "failed", error: "모델 결과가 지정된 응답 형식과 일치하지 않습니다."},
  }}));
  await page.reload();
  await expect(page.getByText("AI가 작성한 내용을 화면에 표시하지 못했어요. 다시 시도해 주세요.", { exact: true })).toBeVisible();
  await expect(page.getByText("모델 결과가 지정된 응답 형식과 일치하지 않습니다.")).toHaveCount(0);
  await page.unroute(projectPath);
  const snapshot = structuredClone(before.proposal.candidate);
  snapshot.planning.policies.push(
    { id: "policy-date-entry", statement: "생산완료예정일 입력값의 필수 여부, 허용 날짜 범위와 기존 계획의 날짜값 처리 방식은 아직 정해지지 않았다.",
      status: "unresolved", origin: "inference", evidence: [], replaces: [] },
  );
  snapshot.planning.traces.push({
    policy_id: "policy-date-entry", requirement_ids: [snapshot.requirements[0].id],
    feature_ids: [], screen_ids: [snapshot.screens[0].id],
  });
  snapshot.planning.gaps = [
    "초안 가정: 요청된 생산완료예정일 입력·저장만 변경하고, 필수 여부나 날짜 범위 검증은 기존 동작과 별도 근거가 확인되기 전까지 추가하지 않는다.",
    "초안 가정: 수정 화면에서 기존 생산완료예정일이 있으면 입력란에 표시하고, 사용자가 변경한 값은 저장 대상으로 다루되 기존 계획의 값이 없을 때의 처리 방식은 미확정으로 남긴다.",
  ];
  const project = process.env.E2E_COMPOSE_PROJECT;
  if (!project || !/^kosa-e2e-[a-z0-9]+$/.test(project)) throw new Error("Run scripts/e2e.sh with an isolated Compose project.");
  const proposalId = before.proposal.id;
  execFileSync("docker", ["exec", "-i", `${project}-api-1`, "/app/.venv/bin/python", "-c", `
import json
import sys
from urllib.parse import urlsplit

from psycopg.types.json import Jsonb
from app import business_review, draft_checklist
from app.config import settings
from app.db import connect
from app.review import review

data = json.load(sys.stdin)
assert settings().ai_mode == "mock" and urlsplit(settings().database_url).hostname == "db"
issues, diff = review(data["base"], data["snapshot"])
raw = draft_checklist.source_items({"candidate": data["snapshot"], "issues": issues, "diff": diff})
groups = [{"members": [row["id"]], "question": row["question"], "options": []} for row in raw]
answers = {row["id"]: {"status": "queued", "answer": "이전 답", "fingerprint": row["fingerprint"]} for row in raw}
answers[business_review.PLAN_KEY] = {"groups": groups, "screen_checks": [], "simulation_reviewed": True, "card_version": 2}
with connect() as c:
    updated = c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,diff=%s,review_answers=%s,job_id=NULL WHERE id=%s AND status='pending'",
                        (Jsonb(data["snapshot"]), Jsonb(issues), Jsonb(diff), Jsonb(answers), data["proposal_id"]))
    assert updated.rowcount == 1
`], {
    input: JSON.stringify({ proposal_id: proposalId, base: before.revision.snapshot, snapshot }),
  });
  await page.reload();
  await page.getByRole("button", { name: "내용 확인", exact: true }).click();
  const entry = page.getByRole("article").filter({ has: page.getByRole("heading", { name: "새 계획을 등록할 때 생산완료예정일 입력이 꼭 필요한가요?" }) });
  const display = page.getByRole("article").filter({ has: page.getByRole("heading", { name: "생산완료예정일이 없는 기존 계획을 수정할 때도 날짜를 입력해야 하나요?" }) });
  await expect(entry.getByText("현재 초안 기준", { exact: true })).toBeVisible();
  await expect(display.getByText("현재 초안 기준", { exact: true })).toBeVisible();
  await expect(page.getByText("선택한 답 · 이전 답", { exact: true })).toHaveCount(0);
  await expect(entry.getByRole("radio", { name: "비워 둬도 돼요" })).not.toBeChecked();
  await expect(display.getByRole("radio", { name: "날짜를 비워 둔 채 저장할 수 있어요" })).toBeVisible();
  await expect(page.getByRole("region", { name: "초안 검토 목록" })
    .getByText(/허용 날짜 범위와 기존 계획의 날짜값 처리/)).toHaveCount(0);
  await expect(entry.getByRole("button", { name: "답 저장" })).toBeDisabled();
  const actionBoxes = await Promise.all(["답 저장", "직접 입력", "나중에 결정"].map(name =>
    entry.getByRole("button", {name, exact: true}).boundingBox()));
  expect(actionBoxes.every(box => box !== null)).toBe(true);
  expect(new Set(actionBoxes.map(box => box!.y)).size).toBe(1);
  await entry.getByRole("button", {name: "직접 입력", exact: true}).click();
  await expect(entry.getByLabel("반영할 업무 기준")).toBeFocused();
  await entry.getByRole("button", {name: "취소", exact: true}).click();
  await display.getByRole("button", { name: "나중에 결정" }).click();
  await expect(display.getByText("결정 보류", { exact: true })).toBeVisible();
  await page.reload();
  await expect(display.getByText("결정 보류", { exact: true })).toBeVisible();
  await entry.getByRole("radio", { name: "비워 둬도 돼요" }).check();
  await entry.getByRole("radio", { name: "입력할 수 있는 날짜에 제한이 있어요" }).check();
  await expect(entry.getByRole("button", { name: "답 저장" })).toBeDisabled();
  await entry.getByLabel("상세 기준 입력").fill("계획일 이후만 허용");
  await entry.getByRole("button", { name: "답 저장" }).click();
  await expect(entry.getByText(/선택한 답.*입력은 선택/)).toBeVisible();
  const confirmation = page.getByRole("button", { name: /현업 확인본(?:으로)? 확정$/ });
  await expect(confirmation).toBeDisabled();
  const apply = page.waitForResponse(response => response.url().endsWith("/review/apply") && response.request().method() === "POST");
  await page.getByRole("button", { name: "변경 1건 반영하기" }).click();
  expect((await apply).ok()).toBe(true);
  await expect.poll(async () => {
    const current = await bundle();
    return { changed: current.proposal.id !== proposalId, error: current.job?.error ?? null };
  }, { timeout: 15000 }).toEqual({ changed: true, error: null });
  const revised = await bundle();
  const entryPolicy = revised.proposal.candidate.planning.policies.find((policy: { id: string }) => policy.id === "policy-date-entry");
  expect(entryPolicy.statement).toContain("계획일 이후만 허용");
  expect(entryPolicy.status).toBe("confirmed");
  expect(revised.proposal.candidate.planning.gaps).toEqual([snapshot.planning.gaps[1]]);
  await expect(display.getByText("결정 보류", { exact: true })).toBeVisible();
});

test("초안 문서로 이동·강조하고 수정 대화와 확인본 저장을 이어간다", async ({
  page,
}) => {
  const id = await begin(page);
  await expect(page.getByRole("tab")).toHaveCount(0);
  await draft(page);
  const before = await readBundle(page, id);
  await expect(
    page.getByRole("button", { name: "아직 확인본이 없어요", exact: true }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "내용 확인", exact: true }).click();
  await expect(
    page.getByRole("tab", { name: "기획 내용", exact: true }),
  ).toHaveAttribute("aria-selected", "true");
  await expect(
    page
      .locator(".snapshot-switch")
      .getByRole("button", { name: "작성 중인 초안" }),
  ).toHaveClass(/active/);
  await expect(page.locator(".business-review")).toContainText(
    "이번에 정리한 업무",
  );
  await expect(page.locator(".review-guide > h4")).toHaveText([
    "1기획 내용",
    "2담당자·처리 순서·업무 규칙",
    "3업무 흐름",
    "4화면 시안",
  ]);
  await expect(page.locator(".review-diff")).not.toHaveAttribute("open", "");
  await expect(page.locator(".diff-counts")).toBeHidden();
  await page
    .locator(".review-guide")
    .first()
    .getByText("문서에 담긴 내용", { exact: true })
    .click();
  const item = page.locator(".review-document-item").first();
  const section = before.proposal.candidate.prd.sections[0];
  await item.getByRole("button", { name: "내용 보기", exact: true }).click();
  await expect(page.locator(".prd-field.review-focused")).toContainText(
    section.title,
  );
  await expect(page.locator(".prd-group").first()).toHaveCSS(
    "background-color",
    "rgb(255, 255, 255)",
  );
  await expect(page.locator(".prd-field.review-focused p")).toHaveCSS(
    "color",
    "rgb(51, 65, 85)",
  );
  await item
    .getByRole("button", { name: "이 내용 수정하기", exact: true })
    .click();
  await expect(page.locator(".mention")).toContainText(section.title);
  await page
    .getByLabel("AI 수정 요청 입력")
    .fill("현업 담당자가 반려 사유를 확인한 후 보완하도록 해 주세요.");
  await page
    .getByRole("button", { name: "AI 수정 요청", exact: true })
    .click();
  await expect(page.locator(".review-chat-card")).not.toHaveAttribute("data-proposal-id", before.proposal.id);
  await expect(page.locator(".review-chat-card")).toContainText("수정안이 준비됐어요");
  await confirm(page);
  await expect(page.locator(".business-review")).toContainText(
    "마지막으로 저장한 업무 내용이에요",
  );
  await expect(
    page.getByRole("button", { name: "현업 확인본으로 확정", exact: true }),
  ).toHaveCount(0);
  await expect
    .poll(async () => (await readBundle(page, id)).project.current_version)
    .toBe(1);
  await page.screenshot({
    path: "test-results/hplan-document-review.png",
    fullPage: true,
  });
});

test("수정안과 삭제 내용을 마지막 확인본과 비교하고 모바일 문서에서 안내로 돌아간다", async ({
  page,
}) => {
  const id = await begin(page);
  await draft(page);
  await confirm(page);
  const before = await readBundle(page, id);
  const snapshot = structuredClone(before.revision.snapshot);
  const removed = snapshot.prd.sections.pop();
  snapshot.prd.sections[0].content =
    "담당자가 발주 반려 이유를 확인하고 보완 후 다시 요청합니다.";
  const response = await page.request.post(`/api/projects/${id}/proposals`, {
    headers,
    data: { base_version: 1, snapshot },
  });
  expect(response.ok()).toBeTruthy();
  await page.reload();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByLabel("기획 도구").selectOption("review");
  await expect(page.locator(".review-changed")).toContainText(
    "마지막 확인본에서 달라진 내용",
  );
  await expect(page.locator(".review-changed")).toContainText(removed.title);
  await expect(page.locator(".review-changed")).toContainText(removed.content);
  await page
    .locator(".review-guide")
    .first()
    .getByRole("button", { name: "내용 보기", exact: true })
    .first()
    .click();
  await expect(page.locator(".side-panel")).toBeHidden();
  await expect(page.locator(".prd-field.review-focused")).toContainText(
    "담당자가 발주 반려 이유",
  );
  await page
    .getByRole("button", { name: "확인 안내로 돌아가기", exact: true })
    .click();
  await expect(page.locator(".side-panel")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  await page.screenshot({
    path: "test-results/hplan-review-mobile.png",
    fullPage: true,
  });
  await confirmItems(page);
  await page
    .getByRole("button", { name: "현업 확인본으로 확정", exact: true })
    .click();
  await expect
    .poll(async () => (await readBundle(page, id)).project.current_version)
    .toBe(2);
});

test("연결 오류는 기술 원문 대신 해결 행동을 안내하고 실패해도 초안을 보존한다", async ({
  page,
}) => {
  const id = await begin(page);
  await draft(page);
  const before = await readBundle(page, id);
  const snapshot = structuredClone(before.proposal.candidate);
  snapshot.screens[0].blocks.find(
    (b: { type: string }) => b.type === "button",
  ).target_screen_id = "missing-screen";
  const response = await page.request.post(`/api/projects/${id}/proposals`, {
    headers,
    data: { base_version: 0, base_proposal_id: before.proposal.id, snapshot },
  });
  expect(response.ok()).toBeTruthy();
  await page.reload();
  await page.getByRole("button", { name: "내용 확인", exact: true }).click();
  await expect(page.locator(".draft-checklist")).toContainText("이 버튼을 누르면 어느 화면으로 이동해야 하나요?");
  await expect(page.getByRole("button", { name: "IT 상세 검토", exact: true })).toBeDisabled();
  await expect(page.locator(".business-review")).toBeVisible();
  await confirmItems(page);
  await expect(
    page.getByRole("button", { name: "현업 확인본으로 확정", exact: true }),
  ).toBeDisabled();
  const blocked = await readBundle(page, id);
  await page.getByRole("button", {name: "이동 연결 해제", exact: true}).click();
  await expect(page.getByText("반영 대기", {exact: true})).toBeVisible();
  await page.reload();
  await page.getByRole("button", {name: "내용 확인", exact: true}).click();
  await expect(page.getByText("선택한 답 · 이동 연결 해제")).toBeVisible();
  const path = `**/api/projects/${id}/proposals/${blocked.proposal.id}/review/apply`;
  await page.route(path, route => route.fulfill({status: 503, json: {detail: "반영 요청을 다시 시도해 주세요."}}));
  await page.getByRole("button", {name: "변경 1건 반영하기"}).click();
  await expect(page.getByRole("alert")).toContainText("반영 요청을 다시 시도해 주세요.");
  await page.unroute(path);
  await page.getByRole("button", {name: "변경 1건 반영하기"}).click();
  await expect(page.locator(".business-review")).not.toHaveAttribute("data-proposal-id", blocked.proposal.id);
  await expect(page.getByRole("heading", {name: "답을 반영한 결과"})).toBeVisible();
  const result = await readBundle(page, id);
  expect(result.project.current_version).toBe(0);
  expect(result.ai_revision.used).toBe(false);
  await confirmItems(page);
  await page.getByRole("button", {name: "현업 확인본으로 확정"}).click();
  await expect.poll(async () => (await readBundle(page, id)).project.current_version).toBe(1);
});
