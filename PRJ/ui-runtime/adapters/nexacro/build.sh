#!/usr/bin/env bash
# Studio UI runtime adapter for Nexacro sources.
# Usage: build.sh <checked-out-repo-dir> <out-dir>
# Reads the repository as untrusted data and writes a static preview frame to <out-dir>.
set -euo pipefail
if [ "$#" -ne 2 ]; then
  echo "usage: build.sh <checked-out-repo-dir> <out-dir>" >&2
  exit 64
fi
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 -I "$here/build.py" "$1" "$2"
