#!/usr/bin/env bash
# Renders the pictures of docs/screenshots again (1280x720 JPEG). Run it after a visible change.
#
#   tools/make_screenshots.sh
#
# Needs ImageMagick. Without a display it uses xvfb-run and a software Vulkan driver.
# Environment: GODOT   engine binary (default: godot on PATH)
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT="${GODOT:-godot}"
OUT="$PROJECT/docs/screenshots"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

DISPLAY_CMD=()
if [[ "$(uname)" == Linux && -z "${DISPLAY:-}" ]]; then
	DISPLAY_CMD=(xvfb-run -a -s "-screen 0 1280x720x24")
fi
LIMIT=(); command -v timeout >/dev/null && LIMIT=(timeout 600)

# Few frames per second of game time, because the panels need almost a second to fade in.
"${LIMIT[@]+"${LIMIT[@]}"}" "${DISPLAY_CMD[@]+"${DISPLAY_CMD[@]}"}" \
	"$GODOT" --path "$PROJECT" --audio-driver Dummy --fixed-fps 10 --resolution 1280x720 \
	-- --run-script=res://tests/shots_core.gd --readme --sim-date=2026-12-28 --out="$WORK" |
	tee "$WORK/log"
grep -q '^TEST OK' "$WORK/log"

mkdir -p "$OUT"
touch "$OUT/.gdignore"  # keeps Godot from importing the pictures as textures
for picture in "$WORK"/*.png; do
	convert "$picture" -strip -quality 88 "$OUT/$(basename "$picture" .png).jpg"
done
du -sh "$OUT"
