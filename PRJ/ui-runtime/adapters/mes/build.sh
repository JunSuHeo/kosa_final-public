#!/bin/sh
set -eu
repo_url=$1 commit=$2 work=$3
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
printf '%s' "$repo_url" | grep -Eqx 'https://github.com/uzini-1412/standard-single-process-mes' || exit 1
printf '%s' "$commit" | grep -Eqx '[0-9a-f]{40}' || exit 1
git init -q "$work/repo"
git -C "$work/repo" -c credential.helper= fetch -q --depth=1 --no-tags "$repo_url" "$commit"
git -C "$work/repo" -c advice.detachedHead=false checkout -q --detach FETCH_HEAD
[ "$(git -C "$work/repo" rev-parse HEAD)" = "$commit" ]
rm -rf "$work/repo/.git"
(cd "$here" && sha256sum -c font.sha256)
app="$work/repo/mes_fe"
(cd "$app" && sha256sum -c "$here/toolchain.sha256") || exit 42
if find "$app/src" -type f -name "*.css" -exec grep -El "@(config|plugin)[[:space:]]" {} + | grep -q .; then exit 42; fi
# Install pinned packages; never run source lifecycle scripts or build configuration.
(cd "$app" && npm ci --ignore-scripts --no-audit --no-fund)
rm -rf "$app/.studio-native"
cp -R "$here" "$app/.studio-native"
node "$app/.studio-native/prepare.mjs" "$app" "$work"
node "$app/.studio-native/fixture-test.mjs"
(cd "$app" && STUDIO_OUT_DIR="$work/dist" ./node_modules/.bin/vite build --config .studio-native/vite.config.mjs)
cp "$here/OFL.txt" "$work/dist/OFL-NotoSansKR.txt"
printf validating > "$work/phase"
node "$app/.studio-native/validate.mjs" "$work"
