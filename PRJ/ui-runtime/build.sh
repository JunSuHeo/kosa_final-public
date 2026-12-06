#!/bin/sh
# Build a source UI bundle for Studio's screen mockups.
# Usage: build.sh <adapter> <repo-url> <commit-sha> <snapshot-id> <out-root>
# Fetches <repo-url> at the pinned commit into a disposable directory, then runs
# adapters/<adapter>/build.sh <repo-dir> <out-dir>. The finished bundle replaces
# <out-root>/<snapshot-id>/ in one rename. See PRJ/docs/source-ui-runtime.md.
set -eu

fail() { echo "build.sh: $*" >&2; exit 1; }
[ "$#" -eq 5 ] || fail "usage: build.sh <adapter> <repo-url> <commit-sha> <snapshot-id> <out-root>"
adapter=$1 repo_url=$2 commit=$3 snapshot=$4 out_root=$5
printf '%s' "$adapter" | grep -Eqx '[a-z0-9-]+' || fail "invalid adapter name"
printf '%s' "$repo_url" | grep -Eqx 'https://[A-Za-z0-9.-]+/[A-Za-z0-9._/-]+' || fail "repo URL must be https without credentials"
printf '%s' "$commit" | grep -Eqx '[0-9a-f]{40}' || fail "commit must be a full 40-character SHA"
printf '%s' "$snapshot" | grep -Eqx '[A-Za-z0-9-]+' || fail "invalid snapshot id"
here=$(cd "$(dirname "$0")" && pwd)
adapter_build="$here/adapters/$adapter/build.sh"
[ -x "$adapter_build" ] || fail "unknown adapter: $adapter"

mkdir -p "$out_root"
out_root=$(cd "$out_root" && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/studio-ui-runtime.XXXXXX")
staging="$out_root/.staging-$snapshot-$$"
trap 'rm -rf "$work" "$staging"' EXIT

# Credentials come from GITHUB_TOKEN or the gh CLI through a credential helper,
# so no token reaches argv, the remote URL, .git/config or the logs.
if [ -n "${GITHUB_TOKEN:-}" ]; then
  helper='!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f'
elif command -v gh >/dev/null 2>&1; then
  helper='!gh auth git-credential'
else
  helper=''
fi
repo="$work/repo"
git init -q "$repo"
GIT_TERMINAL_PROMPT=0 git -C "$repo" -c credential.helper= -c "credential.helper=$helper" \
  fetch -q --depth 1 --no-tags "$repo_url" "$commit"
git -C "$repo" -c advice.detachedHead=false checkout -q --detach FETCH_HEAD
[ "$(git -C "$repo" rev-parse HEAD)" = "$commit" ] || fail "fetched commit does not match $commit"
rm -rf "$repo/.git"

mkdir -p "$staging"
"$adapter_build" "$repo" "$staging"

[ -f "$staging/index.html" ] || fail "adapter produced no index.html"
[ -z "$(find "$staging" -name '*.map' -print -quit)" ] || fail "bundle contains source maps"
if grep -Eq '(src|href)="(https?:)?//' "$staging/index.html"; then fail "index.html references an absolute URL"; fi
rm -rf "${out_root:?}/$snapshot"
mv "$staging" "$out_root/$snapshot"
echo "built $out_root/$snapshot/index.html"
