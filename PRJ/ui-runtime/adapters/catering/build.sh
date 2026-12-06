#!/bin/sh
# Catering adapter: React 18 + Mantine 7 frontend with yarn.lock.
# Usage: build.sh <checked-out-repo-dir> <out-dir>
# Installs the target's locked dependencies with lifecycle scripts disabled, then
# builds this adapter's entry against the target's src with Vite, in throwaway
# containers. The install step needs the registry; the build step has no network.
set -eu

fail() { echo "catering/build.sh: $*" >&2; exit 1; }
[ "$#" -eq 2 ] || fail "usage: build.sh <checked-out-repo-dir> <out-dir>"
here=$(cd "$(dirname "$0")" && pwd)
frontend=$(cd "$1/frontend" && pwd) || fail "no frontend/ directory"
mkdir -p "$2"
out=$(cd "$2" && pwd)
[ -f "$frontend/yarn.lock" ] || fail "frontend/yarn.lock is required"
image=${UI_RUNTIME_NODE_IMAGE:-node:24-bookworm-slim}

rm -rf "$frontend/.studio-adapter"
mkdir "$frontend/.studio-adapter"
cp -R "$here/index.html" "$here/vite.config.mjs" "$here/src" "$frontend/.studio-adapter/"

run() {
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$frontend:/work" -w /work "$@"
}
run "$image" yarn install --frozen-lockfile --ignore-scripts --non-interactive --no-progress --cache-folder /tmp/yarn-cache
run --network none -v "$out:/out" -e STUDIO_OUT_DIR=/out "$image" \
  node node_modules/vite/bin/vite.js build --config .studio-adapter/vite.config.mjs --logLevel warn
