#!/bin/sh
# Start a local HydraDB graph-node and wait until it answers /readyz.
# Binary resolution order: $HYDRA_BIN, a local image extraction in vendor/, then docker.
ROOT=${ROOT:-/tmp/hydra-node}
HERE=$(cd "$(dirname "$0")/.." && pwd)
BIN=${HYDRA_BIN:-$HERE/vendor/hydradb-image-rootfs/usr/local/bin/graph-node}
LOADER=${HYDRA_LOADER:-$HERE/vendor/hydradb-image-rootfs/lib64/ld-linux-x86-64.so.2}
LIBS=${HYDRA_LIBS:-$HERE/vendor/hydradb-image-rootfs/usr/lib/x86_64-linux-gnu:$HERE/vendor/hydradb-image-rootfs/lib/x86_64-linux-gnu}

export CLOUD_PROVIDER=local LOCAL_PATH=$ROOT/store GRAPH_NAMESPACE=default GRAPH_ID=default \
  GRAPH_CELL_ID=cell-0 GRAPH_CELLS=cell-0 GRAPH_DATA_PATH=data GRAPH_ALLOW_PLAINTEXT=true \
  GRAPH_AUTH_TOKEN_FILE=$ROOT/auth-token GRAPH_DATA_CACHE_BYTES=67108864 GRAPH_DATA_CACHE_DIR=$ROOT/cache \
  GRAPH_NODE_ID=node-0 GRAPH_BOLT_ADDR=127.0.0.1:17687 GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:17687 \
  GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:17687 GRAPH_HTTP_ADDR=127.0.0.1:18443 \
  GRAPH_ADMIN_ADDR=127.0.0.1:19091 RUST_MIN_STACK=33554432 GRAPH_USAGE_REPORT_ENABLED=false RUST_LOG=error

# First run on a clean clone: pull the graph-node binary out of the published container image (no docker needed).
if [ ! -x "$BIN" ] && ! command -v docker >/dev/null 2>&1; then
  "$HERE/scripts/fetch-image.sh" >&2
fi

if [ -x "$BIN" ] && [ -x "$LOADER" ]; then
  ($LOADER --library-path "$LIBS" "$BIN" > "$ROOT/node.log" 2>&1 &)
elif command -v docker >/dev/null 2>&1; then
  docker rm -f hydradb >/dev/null 2>&1 || true
  docker run -d --name hydradb -p 127.0.0.1:17687:7687 -p 127.0.0.1:18443:8443 -p 127.0.0.1:19091:9090 \
    -v "$ROOT/store:/data" -v "$ROOT/auth-token:/run/secrets/auth-token:ro" \
    -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
    -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
    -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:17687 -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:17687 \
    -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
    ghcr.io/hydra-db/hydradb:0.5.0 >/dev/null
else
  echo "no HydraDB binary and no docker; run scripts/fetch-image.sh" >&2
  exit 1
fi

for i in $(seq 1 40); do sleep 0.5; curl -s -m 2 http://127.0.0.1:19091/readyz >/dev/null && exit 0; done
echo "node did not become ready" >&2; tail -5 "$ROOT/node.log" 2>/dev/null; exit 1
