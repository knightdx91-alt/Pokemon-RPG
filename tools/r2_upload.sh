#!/usr/bin/env bash
# Upload every file in a folder to the public R2 bucket under a prefix, 8 at a time, through Cloudflare's REST API
# (env CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID; much faster than wrangler per file).
# Usage: bash tools/r2_upload.sh <folder> <prefix, e.g. music/v1> [bucket]
set -euo pipefail
DIR="$1"; PREFIX="$2"; BUCKET="${3:-wayfarers-road}"
export PREFIX BUCKET
ls "$DIR" | grep -v '\.part$' | xargs -P 8 -I{} sh -c '
  f="$0/{}"
  case "{}" in *.json) ct=application/json;; *.ogg) ct=audio/ogg;; *.glb) ct=model/gltf-binary;; *.png) ct=image/png;; *) ct=application/octet-stream;; esac
  for i in 1 2 3 4; do
    if curl -sf -X PUT "https://api.cloudflare.com/client/v4/accounts/$CLOUDFLARE_ACCOUNT_ID/r2/buckets/$BUCKET/objects/$PREFIX/{}" \
         -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" -H "Content-Type: $ct" --data-binary @"$f" > /dev/null; then exit 0; fi
    sleep $((i * 2))
  done
  echo "FAILED {}" >&2
' "$DIR"
echo "uploaded $(ls "$DIR" | wc -l) files to $BUCKET/$PREFIX"
