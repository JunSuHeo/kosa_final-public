#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
studio_dir=$(pwd)
mkdir -p .research
run_dir=$(mktemp -d "$studio_dir/.research/e2e.XXXXXXXX")
project="kosa-e2e-$(basename "$run_dir" | cut -d. -f2 | tr '[:upper:]' '[:lower:]')"
STUDIO_REPOSITORY_HOST_ROOT="$run_dir/repositories"
E2E_FIXTURE_REPO=search-fixture
export STUDIO_REPOSITORY_HOST_ROOT E2E_FIXTURE_REPO
compose() {
  docker compose --project-directory "$studio_dir" --env-file "$studio_dir/.env.example" -p "$project" \
    -f "$studio_dir/compose.yaml" -f "$studio_dir/infra/test.compose.yaml" \
    -f "$studio_dir/infra/e2e.compose.yaml" \
    -f "$studio_dir/infra/repositories.compose.yaml" "$@"
}
started=false
cleanup() {
  result=$?
  trap - EXIT
  if [ "$started" = true ]; then
    if [ "$result" -ne 0 ]; then
      compose ps || true
      compose logs --no-color --tail=100 auth api worker > "$run_dir/services.log" 2>&1 || true
    fi
    if ! compose down -v --rmi local; then
      echo "Cleanup failed. Fixture retained at $run_dir" >&2
      exit 1
    fi
  fi
  if [ "$result" -ne 0 ]; then
    echo "E2E evidence retained at $run_dir" >&2
  else
    rm -rf "$run_dir"
  fi
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

fixture="$STUDIO_REPOSITORY_HOST_ROOT/$E2E_FIXTURE_REPO"
mkdir -p "$fixture" "$run_dir/frontend"
git -C "$fixture" init -q
printf '%s\n' 'export function fixtureSearch() { return "fixture result"; }' > "$fixture/search.ts"
printf '%s\n' ':root { --brand-primary: #0c7a6b; --background: #ffffff; --surface: #f1f7f5; --text: #172033; } .sidebar { border-radius: 4px; gap: 12px; font-family: Arial, sans-serif; }' > "$fixture/theme.css"
git -C "$fixture" add search.ts theme.css
git -C "$fixture" -c user.name=Fixture -c user.email=fixture@example.invalid commit -qm fixture

# Per-run npm and Playwright outputs allow two checks from the same checkout.
cp -R frontend/tests frontend/package.json frontend/package-lock.json frontend/playwright.config.ts "$run_dir/frontend/"
mkdir -p "$run_dir/ui-runtime"
export E2E_NATIVE_ARCHIVE="$studio_dir/infra/native-ui-bundles.tgz"
cp -R ui-runtime/generic ui-runtime/mes-plan-labels.js ui-runtime/mes-grid-preview.js "$run_dir/ui-runtime/"
cd "$run_dir/frontend"
npm ci
if [ "${GITHUB_ACTIONS:-}" = true ]; then
  npx playwright install --with-deps chromium
else
  npx playwright install chromium
fi
started=true
compose up --build --detach --wait --wait-timeout 120 db auth api worker web
endpoint=$(compose port web 80)
export E2E_BASE_URL="http://$endpoint"
auth_endpoint=$(compose port auth 8000)
export E2E_AUTH_URL="http://$auth_endpoint"
export E2E_COMPOSE_PROJECT="$project"
printf 'E2E project %s at %s\n' "$project" "$E2E_BASE_URL"
if [ "$#" -gt 0 ]; then
  npm run test:e2e -- "$@"
else
  npm run test:e2e -- tests/native-source-bridge.spec.ts tests/mes-grid-preview.spec.ts tests/mes-plan-labels.spec.ts tests/ui-activation.spec.ts tests/code-graph.spec.ts tests/source-ui-runtime.spec.ts tests/required-planning.spec.ts tests/pdf-planning.spec.ts tests/simulation.spec.ts tests/studio.spec.ts tests/source-planning.spec.ts tests/source-assignments.spec.ts tests/shared-projects.spec.ts tests/shared-api-spec.spec.ts tests/users.spec.ts tests/login.spec.ts tests/supabase-accounts.spec.ts tests/workflow-review.spec.ts tests/business-journey.spec.ts tests/app-drafts.spec.ts tests/app-journey-regressions.spec.ts tests/workspace-width.spec.ts tests/workspace-layout.spec.ts tests/visual-fit.spec.ts
fi
