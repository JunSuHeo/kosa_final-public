import { expect, test } from "@playwright/test";
import type { Job } from "../src/types";

test("필수 질문을 함께 보여주고 부분 답변을 제출하며 상세 생성 요청을 이어간다", async ({ page }) => {
  const id = "22222222-2222-4222-8222-222222222223";
  const target = { key: "target", title: "어느 화면을 바꿀까요?", options: ["발주 목록", "입고 목록"] };
  const change = { key: "change", title: "화면에서 무엇을 확인할까요?", options: ["납품 상태", "담당 지점"] };
  const reference = { key: "round:reference", title: "어느 원본 화면에서 파생할까요?", options: ["계약 목록", "발주 목록"] };
  const baseJob: Job = { id: "discussion", base_version: 0, status: "completed", stage: "done", kind: "discuss", usage: [], questions: [], answers: {}, request: "", error: null, partial: {} };
  const discussion = (id: string, questions: typeof target[]): Job => ({
    ...baseJob, id, prompt_version: "business.v9", partial: { discussion: { questions } },
  });
  const waiting: Job = {
    ...baseJob, id: "generation", prompt_version: "business.v10", kind: "generate", status: "awaiting_answers",
    stage: "readiness", questions: [reference], partial: { critical_questions: true, question_round: "round" },
  };
  const identity = { account: { id: "worker", loginId: "worker", name: "업무 담당자", role: "USER1", active: true }, policy: { USER1: { "plans.read": true, "plans.edit": true } } };
  const project = {
    id, title: "발주 업무", idea: "발주 업무를 개선해 주세요.", current_version: 0, start_mode: "conversation",
    conversation_brief: { current_work: "발주 목록", problem: "", desired_change: "", rules: [], open_questions: [] },
  };
  const revision = { version: 0, snapshot: {
    prd: { title: project.title, sections: [], roles: [], platforms: [], assumptions: [] },
    requirements: [], features: [], flow: { nodes: [], edges: [] }, screens: [],
  } };
  let job = discussion("first", [target, change]);
  const submitted: unknown[] = [];
  await page.route("**/health", route => route.fulfill({ json: { auth_mode: "supabase", ai_mode: "mock", status: "ok" } }));
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/login") return route.fulfill({ json: { access_token: "fixture", refresh_token: "refresh", expires_in: 3600, identity } });
    if (path === "/api/auth/me") return route.fulfill({ json: identity });
    if (path === "/api/projects") return route.fulfill({ json: [project] });
    if (path === `/api/projects/${id}`) return route.fulfill({
      json: { project, job, messages: [], revision, proposal: null, revisions: [], ai_revision: { has_draft: false, used: false } },
    });
    if (path.endsWith("/jobs")) {
      const request = route.request().postDataJSON();
      submitted.push(request);
      job = request.kind === "generate" ? waiting : job.id === "first" ? discussion("second", [change]) : discussion("third", []);
      return route.fulfill({ json: job });
    }
    if (path.endsWith("/answers")) {
      submitted.push(route.request().postDataJSON());
      job = { ...waiting, status: "running" };
      return route.fulfill({ json: job });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto(`/?project=${id}`);
  await page.getByLabel("아이디", { exact: true }).fill("worker");
  await page.getByLabel("비밀번호", { exact: true }).fill("fixture-password");
  await page.getByRole("button", { name: "로그인", exact: true }).click();

  const cards = page.getByLabel("업무 확인 질문", { exact: true });
  const generate = page.locator(".draft-action");
  const submit = page.getByRole("button", { name: "답변 보내기", exact: true });
  await expect(cards).toHaveCount(2);
  await expect(generate).toBeDisabled();
  await cards.first().getByRole("button", { name: "발주 목록", exact: true }).click();
  await expect(submit).toBeEnabled();
  await page.reload();
  await expect(cards.first().getByRole("button", { name: "발주 목록", exact: true })).toHaveAttribute("aria-pressed", "true");
  await submit.click();
  await expect(cards).toHaveCount(1);
  expect(submitted[0]).toMatchObject({ request: `${target.title}\n답변: 발주 목록` });
  await cards.getByRole("button", { name: "직접 입력", exact: true }).click();
  await cards.getByLabel("질문 직접 답변").fill("배송 예정일");
  await submit.click();
  await expect(generate).toBeEnabled();
  expect(submitted[1]).toMatchObject({ request: `${change.title}\n답변: 배송 예정일` });

  await generate.click();
  const group = page.getByLabel("상세 기획 필수 질문", { exact: true });
  await expect(group).toBeVisible();
  await group.getByRole("button", { name: "계약 목록", exact: true }).click();
  await group.getByRole("button", { name: "답변 보내기", exact: true }).click();
  await expect(group).toHaveCount(0);
  expect(submitted.slice(2)).toEqual([
    expect.objectContaining({ kind: "generate" }),
    { base_version: 0, question_round: "round", answers: { [reference.key]: "계약 목록" } },
  ]);
});
