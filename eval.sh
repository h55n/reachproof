#!/bin/bash
# make eval: rebuild every number in the submission from scratch.
# Usage: ./eval.sh [all|train|test] [app-name]
set -euo pipefail
trap 'pkill -f graph-node 2>/dev/null || true' EXIT INT TERM
HERE=$(cd "$(dirname "$0")" && pwd)
export HERE
PY=${PY:-/downloads/venv/bin/python}
WHICH=${1:-all}
ONLY=${2:-}
export REACH_STORE=${REACH_STORE:-hydradb}
export HYDRA_ROOT=${HYDRA_ROOT:-/tmp/hydra-node}
mkdir -p "$HERE/results"

start_node() {
  if [ "$REACH_STORE" != "hydradb" ]; then return 0; fi
  pkill -f graph-node 2>/dev/null || true
  sleep 0.3
  rm -rf "$HYDRA_ROOT"; mkdir -p "$HYDRA_ROOT/store" "$HYDRA_ROOT/cache"
  printf '%s\n' "${HYDRA_TOKEN:-local-dev-auth-token-32-characters-long}" > "$HYDRA_ROOT/auth-token"
  ROOT=$HYDRA_ROOT "$HERE/scripts/run-node.sh"
}
stop_node() { pkill -f graph-node 2>/dev/null || true; }

echo "== scope: $WHICH ${ONLY:-(all apps)}"
$PY "$HERE/split.py" "$WHICH"

$PY "$HERE/list_apps.py" "$WHICH" "$ONLY" | while IFS=: read -r name path; do
  echo "== $name ($path)"
  export REACH_HOME="$HERE/data/$name" REACH_APP="$path"
  mkdir -p "$REACH_HOME"
  start_node
  # Two passes: the first resolves the manifest, the second adds packages that the first pass's staged
  # sources reveal as vendored copies inside a dependency (requests ships urllib3).
  $PY "$HERE/scan.py" "$path"
  $PY "$HERE/getsrc.py"
  $PY "$HERE/layout.py"
  $PY "$HERE/scan.py" "$path"
  $PY "$HERE/getsrc.py"
  $PY "$HERE/layout.py"
  $PY "$HERE/build.py" "$path" unused-store-path
  $PY "$HERE/verify.py" unused-store-path "$path"
  $PY "$HERE/add_bridges.py" unused-store-path "$path"
  $PY "$HERE/audit.py" unused-store-path
  $PY "$HERE/dismiss.py" "$REACH_HOME" "$path"
  stop_node
done

$PY "$HERE/bench_dismiss.py"
$PY "$HERE/freeze.py" "$WHICH"
echo "== results in $HERE/results"
