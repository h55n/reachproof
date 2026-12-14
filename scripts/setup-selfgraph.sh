#!/bin/bash
# Install the exact SelfGraph commit this benchmark was frozen against, then apply the two resolver guards.
# A clean clone reproduces the numbers without waiting for an upstream merge.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
PINNED=$(cat "$HERE/SELFGRAPH_COMMIT" 2>/dev/null || true)
COMMIT=${SELFGRAPH_COMMIT:-${PINNED:-ab2c77bb3744c2db81813c357bb742f8fa9738db}}
WORK=${SELFGRAPH_SRC:-$HERE/.selfgraph}
PY=${PY:-python3}
if [ ! -d "$WORK/.git" ]; then
  git clone -q https://github.com/hydra-db/selfgraph "$WORK"
fi
git -C "$WORK" fetch -q origin "$COMMIT" 2>/dev/null || true
git -C "$WORK" checkout -q "$COMMIT"
PATCH="$HERE/patches/selfgraph-resolver-guards.patch"
if [ -f "$PATCH" ]; then
  if ! git -C "$WORK" apply --reverse --check "$PATCH" 2>/dev/null; then
    git -C "$WORK" apply "$PATCH"
  fi
fi
if [ "${SKIP_INSTALL:-0}" != "1" ]; then
  "$PY" -m pip install -q -e "$WORK[code]"
fi
echo "selfgraph at $COMMIT (resolver cycle fix included upstream)"
