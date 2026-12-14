#!/bin/bash
# HydraDB publishes no release binaries, only a container image. Pull graph-node out of the image over the
# registry HTTP API so the benchmark can run on a machine without docker.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
DEST=${1:-$HERE/vendor/hydradb-image-rootfs}
TAG=${HYDRA_TAG:-0.5.0}
TOKEN=$(curl -fsS "https://ghcr.io/token?scope=repository:hydra-db/hydradb:pull&service=ghcr.io" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
IDX=$(curl -fsS -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json" \
  "https://ghcr.io/v2/hydra-db/hydradb/manifests/$TAG")
DIGEST=$(printf '%s' "$IDX" | python3 -c '
import sys,json
d=json.load(sys.stdin)
for m in d.get("manifests",[]):
    p=m.get("platform",{})
    if p.get("os")=="linux" and p.get("architecture")=="amd64":
        print(m["digest"]); break')
MAN=$(curl -fsS -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.manifest.v1+json" \
  "https://ghcr.io/v2/hydra-db/hydradb/manifests/$DIGEST")
mkdir -p "$DEST"
printf '%s' "$MAN" | python3 -c '
import sys,json
for l in json.load(sys.stdin)["layers"]: print(l["digest"])' | while read -r layer; do
  echo "layer $layer"
  curl -fsSL -H "Authorization: Bearer $TOKEN" "https://ghcr.io/v2/hydra-db/hydradb/blobs/$layer" | tar -xz -C "$DEST" 2>/dev/null || true
done
echo "graph-node at $DEST/usr/local/bin/graph-node"
