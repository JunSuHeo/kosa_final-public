#!/usr/bin/env bash
# build.sh <checked-out-repo-dir> <out-dir>
# Builds the iDempiere-look renderer. The target repo is read as data; nothing in it runs.
set -euo pipefail
if [ "$#" -ne 2 ]; then
  echo "usage: $0 <checked-out-repo-dir> <out-dir>" >&2
  exit 2
fi
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec node "$here/build.mjs" "$1" "$2"
