#!/usr/bin/env bash
# Builds the signed Android APK of The Wayfarer's Road and publishes it so phones get the Update pop-up.
# Same scheme as the Website-Business apps (android/build.sh there):
#   - signed with the SAME key, website-business.jks, restored from its Cloudflare R2 backup
#     (bucket website-business-sites, _keys/android-signing.tar) by Website-Business's signing-key.sh;
#   - uploaded with the SAME Cloudflare token (CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID) to R2,
#     next to a version.json the game's updater reads (scripts/updater.gd).
# The game's files go in the public bucket `wayfarers-road` (no login in the game; no business data in it).
#
# Usage: tools/build_android.sh [--app wayfarer|pokemon] [--bump] [--no-upload]
#   --app        which app (default wayfarer). "pokemon" = the separate "Pokémon" app: export preset "Android Pokemon"
#                (feature tag pokemon, com.pokemon.world), version in game/pokemon_version.cfg, published under
#                pokemon/ in the bucket (pokemon/pokemon.apk + pokemon/version.json). Same signing key.
#   --bump       raise version code by 1 and the patch number of the name, in game/version.cfg
#   --no-upload  build only
#   --notes "…"  "What's in it" lines shown in the update pop-up (one item per line)
# Needs: GODOT (Godot 4.5.1 binary), ANDROID_HOME (platform-tools, build-tools;35.x, platforms;android-35),
#        Godot 4.5.1 export templates installed, Java 17+, npx (wrangler).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
GAME="$ROOT/game"
GODOT="${GODOT:-$HOME/tools/godot}"
ANDROID_HOME="${ANDROID_HOME:-$HOME/tools/android-sdk}"
KEYDIR="${KEYDIR:-$HOME/.website-business-keys}"
BUCKET="wayfarers-road"
PUBLIC_URL="https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev"
BIZ="${WEBSITE_BUSINESS_DIR:-$ROOT/../website-business}"
UPLOAD=1; BUMP=0; NOTES=""; APP=wayfarer
while [ $# -gt 0 ]; do case "$1" in --bump) BUMP=1 ;; --no-upload) UPLOAD=0 ;; --notes) NOTES="$2"; shift ;; --app) APP="$2"; shift ;; esac; shift; done
case "$APP" in
  wayfarer) VCFG="$GAME/version.cfg"; PRESET="Android"; APKNAME="wayfarers-road.apk"; PREFIX=""; TAG="WR" ;;
  pokemon)  VCFG="$GAME/pokemon_version.cfg"; PRESET="Android Pokemon"; APKNAME="pokemon.apk"; PREFIX="pokemon/"; TAG="PK" ;;
  *) echo "--app wayfarer|pokemon" >&2; exit 1 ;;
esac

# 1. The signing key (restore from R2 if this container doesn't have it; never make a new one here).
if [ ! -f "$KEYDIR/website-business.jks" ]; then
  [ -f "$BIZ/android/signing-key.sh" ] || { echo "Signing key missing and $BIZ/android/signing-key.sh not found" >&2; exit 1; }
  (cd "$BIZ" && KEYDIR="$KEYDIR" bash android/signing-key.sh)
fi

# 2. Version: one source per app (game/version.cfg or game/pokemon_version.cfg) → version.gd + that app's export preset.
VC=$(grep -oE '^code=[0-9]+' "$VCFG" | cut -d= -f2)
VN=$(grep -oE '^name="[^"]+"' "$VCFG" | cut -d'"' -f2)
if [ "$BUMP" = 1 ]; then
  VC=$((VC+1)); VN="$(echo "$VN" | awk -F. '{printf "%d.%d.%d", $1, $2, $3+1}')"
  printf '[version]\ncode=%s\nname="%s"\n' "$VC" "$VN" > "$VCFG"
fi
sed -i -E "s/^const CODE_$TAG := .*/const CODE_$TAG := $VC/; s/^const NAME_$TAG := .*/const NAME_$TAG := \"$VN\"/" "$GAME/scripts/version.gd"
python3 - "$GAME/export_presets.cfg" "$PRESET" "$VC" "$VN" <<'PY'
import re, sys
f, preset, vc, vn = sys.argv[1:5]
parts = re.split(r'(?m)^(?=\[preset\.\d+\]$)', open(f).read())
for i, p in enumerate(parts):
    if re.search(r'(?m)^name="%s"$' % re.escape(preset), p):
        p = re.sub(r'(?m)^version/code=.*$', 'version/code=%s' % vc, p)
        parts[i] = re.sub(r'(?m)^version/name=.*$', 'version/name="%s"' % vn, p)
open(f, 'w').write(''.join(parts))
PY

# 3. Godot editor settings: where the Android SDK and Java are.
JAVA_HOME="${JAVA_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")}"
CFG="$HOME/.config/godot"; mkdir -p "$CFG"
cat > "$CFG/editor_settings-4.5.tres" <<TRES
[gd_resource type="EditorSettings" format=3]

[resource]
export/android/android_sdk_path = "$ANDROID_HOME"
export/android/java_sdk_path = "$JAVA_HOME"
export/android/debug_keystore = "$HOME/.android-debug.keystore"
export/android/debug_keystore_user = "androiddebugkey"
export/android/debug_keystore_pass = "android"
TRES
# Godot validates a debug keystore even for release exports; a throwaway one is fine (never ships).
[ -f "$HOME/.android-debug.keystore" ] || keytool -genkeypair -keystore "$HOME/.android-debug.keystore" \
  -alias androiddebugkey -storepass android -keypass android -keyalg RSA -keysize 2048 -validity 10000 \
  -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1

# 4. Export a signed release APK (keystore passed by environment, never written into the project).
mkdir -p "$ROOT/build"
export GODOT_ANDROID_KEYSTORE_RELEASE_PATH="$KEYDIR/website-business.jks"
export GODOT_ANDROID_KEYSTORE_RELEASE_USER="website-business"
export GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD="$(cat "$KEYDIR/password.txt")"
"$GODOT" --headless --path "$GAME" --import >/dev/null 2>&1 || true
# Never ship a script that doesn't load: start the game headless for a few frames and stop on any script error.
CHECK="$("$GODOT" --headless --path "$GAME" --quit-after 30 2>&1 || true)"
for SCN in "$GAME"/scenes/*.tscn; do   # every scene, not just the first one
  CHECK="$CHECK
$("$GODOT" --headless --path "$GAME" "res://scenes/$(basename "$SCN")" --quit-after 10 2>&1 || true)"
done
if echo "$CHECK" | grep -qE "SCRIPT ERROR|Parse Error|Failed to load script|Failed to instantiate an autoload"; then
  echo "$CHECK" | grep -E -A2 "SCRIPT ERROR|Parse Error|Failed to" >&2
  echo "Script errors: not building." >&2; exit 1
fi
"$GODOT" --headless --path "$GAME" --export-release "$PRESET" "$ROOT/build/$APKNAME"
APK="$ROOT/build/$APKNAME"
[ -s "$APK" ] || { echo "Export produced no APK" >&2; exit 1; }
"$(ls -d "$ANDROID_HOME"/build-tools/*/apksigner | sort -V | tail -1)" verify --print-certs "$APK" | grep -E "SHA-256|SHA-1" | head -2
echo "Built $VN ($VC): $(du -h "$APK" | cut -f1)"

# 5. Publish: APK first, then version.json (so a phone never sees a version before its APK exists).
if [ "$UPLOAD" = 1 ]; then
  cd "$BIZ"   # any dir with wrangler available via npx; nothing in it is changed
  npx wrangler r2 object put "$BUCKET/${PREFIX}$APKNAME" --remote --file "$APK" \
    --content-type application/vnd.android.package-archive --cache-control "no-cache"
  python3 - "$VC" "$VN" "$PUBLIC_URL/${PREFIX%/}" "$(stat -c%s "$APK")" "$NOTES" "$(git -C "$ROOT" rev-parse --short HEAD)" "$APKNAME" > "$ROOT/build/version.json" <<'PY'
import json, sys, datetime
vc, vn, base, size, notes, commit = sys.argv[1:7]
print(json.dumps({"versionCode": int(vc), "versionName": vn, "url": base.rstrip("/") + "/" + sys.argv[7],
                  "size": int(size), "notes": notes.strip(), "commit": commit,
                  "uploadedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}))
PY
  # Cloudflare sometimes answers 429 right after the big APK upload: retry with a pause.
  for try in 1 2 3 4 5; do
    npx wrangler r2 object put "$BUCKET/${PREFIX}version.json" --remote --file "$ROOT/build/version.json" \
      --content-type application/json --cache-control "no-cache" && break
    [ "$try" = 5 ] && { echo "version.json upload failed" >&2; exit 1; }
    sleep $((try * 15))
  done
  echo "Published $APP $VN ($VC). Download: $PUBLIC_URL/${PREFIX}$APKNAME"
fi
