#!/usr/bin/env bash
# The script check tools/build_android.sh runs before a build, on its own: start the game and EVERY scene in game/scenes
# headless for a few frames and fail on any script error. Run it before pushing script changes (a scene that only
# another scene's base class broke won't show up when you test just the scene you worked on).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; GAME="$ROOT/game"; GODOT="${GODOT:-$HOME/tools/godot}"
"$GODOT" --headless --path "$GAME" --import >/dev/null 2>&1 || true
CHECK="$("$GODOT" --headless --path "$GAME" --quit-after 30 2>&1 || true)"
CHECK="$CHECK
$("$GODOT" --headless --path "$GAME" -s ../tools/check_scripts.gd 2>&1 || true)"
for SCN in "$GAME"/scenes/*.tscn; do
  CHECK="$CHECK
$("$GODOT" --headless --path "$GAME" "res://scenes/$(basename "$SCN")" --quit-after 10 2>&1 || true)"
done
if echo "$CHECK" | grep -qE "SCRIPT ERROR|Parse Error|Failed to load script|Failed to instantiate an autoload"; then
  echo "$CHECK" | grep -E -A2 "SCRIPT ERROR|Parse Error|Failed to" | head -40
  echo "Script errors."; exit 1
fi
echo "all $(ls "$GAME"/scenes/*.tscn | wc -l) scenes load"
