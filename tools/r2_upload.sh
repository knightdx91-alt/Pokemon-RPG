#!/usr/bin/env bash
# Upload every file in a folder to the public R2 bucket under a prefix, 8 at a time, through Cloudflare's REST API
# (env CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID; much faster than wrangler per file).
# Usage: bash tools/r2_upload.sh [-r] <folder> <prefix, e.g. music/v1> [bucket]
#   -r  also every subfolder, keeping relative paths (a staged release's assets/); a top-level manifest.json goes last,
#       after everything else is up, so phones never see a manifest naming files that aren't there yet.
# Without -r only the folder's top-level files go (as before).
set -euo pipefail
REC=0
if [ "${1:-}" = "-r" ]; then REC=1; shift; fi
DIR="$1"; PREFIX="$2"; BUCKET="${3:-wayfarers-road}"
FAILED=$(mktemp)
export PREFIX BUCKET FAILED
LIST=$(mktemp)
if [ "$REC" = 1 ]; then
  (cd "$DIR" && find . -type f ! -name '*.part' | sed 's|^\./||' | grep -vx 'manifest.json' || true) > "$LIST"
else
  (cd "$DIR" && find . -maxdepth 1 -type f ! -name '*.part' | sed 's|^\./||' | grep -vx 'manifest.json' || true) > "$LIST"
fi
put() {
  xargs -P 8 -I{} sh -c '
  f="$0/{}"
  case "{}" in *.json) ct=application/json;; *.ogg) ct=audio/ogg;; *.glb) ct=model/gltf-binary;; *.png) ct=image/png;;
    *.webp) ct=image/webp;; *.jpg) ct=image/jpeg;; *.md) ct=text/markdown;; *) ct=application/octet-stream;; esac
  for i in 1 2 3 4; do
    if curl -sf -X PUT "https://api.cloudflare.com/client/v4/accounts/$CLOUDFLARE_ACCOUNT_ID/r2/buckets/$BUCKET/objects/$PREFIX/{}" \
         -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" -H "Content-Type: $ct" --data-binary @"$f" > /dev/null; then exit 0; fi
    sleep $((i * 2))
  done
  echo "{}" >> "$FAILED"
' "$DIR"
}
put < "$LIST"
# files that failed all four tries (rate limits under load) get up to three more passes after a pause
for pass in 1 2 3; do
  [ -s "$FAILED" ] || break
  sleep $((pass * 10))
  RETRY=$(mktemp); mv "$FAILED" "$RETRY"; : > "$FAILED"
  echo "retrying $(wc -l < "$RETRY") failed files (pass $pass)" >&2
  put < "$RETRY"
  rm -f "$RETRY"
done
if [ -s "$FAILED" ]; then
  echo "STILL FAILED ($(wc -l < "$FAILED")):" >&2; sed 's/^/  /' "$FAILED" >&2
fi
N=$(wc -l < "$LIST")
if [ -f "$DIR/manifest.json" ]; then
  echo manifest.json | put
  N=$((N + 1))
fi
rm -f "$LIST" "$FAILED"
echo "uploaded $N files to $BUCKET/$PREFIX"
