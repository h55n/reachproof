#!/bin/bash
# Reproduction entrypoint. Delegates to eval.sh at the repo root, where the pipeline lives.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
exec "$HERE/../eval.sh" "${1:-all}" "${2:-}"
