#!/usr/bin/env bash
# Contact sheets of a character: every clip, the treadmill, the game camera's views, the attacks with
# their sweep, and the table of measurements.
#
#   tools/make_contact_sheets.sh --character=<file name, e.g. warrior_kaykit> <out dir> [--sheets=attack,behind]
#       takes the pictures of one character and joins them
#   tools/make_contact_sheets.sh <shots dir> <out dir>
#       only joins pictures that tests/shots_character.gd has taken
#
# <shots dir>/<model>/<sheet>_<nn>.png  ->  <out dir>/<model>__<sheet>.png
# Needs ImageMagick (montage); taking pictures without a screen needs xvfb-run.
set -euo pipefail

USAGE="usage: make_contact_sheets.sh --character=<file name> <out dir> [--sheets=...] | <shots dir> <out dir>"
FIRST="${1:?$USAGE}"
OUT="${2:?$USAGE}"
SIZE="${CELL_WIDTH:-320}"
PROJECT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

if [[ "$FIRST" == --character=* ]]; then
	SHOTS="$OUT/single"
	LAB=res://scenes/character_lab.tscn
	SCREEN=()
	[[ -n "${DISPLAY:-}" || "$(uname)" == Darwin ]] || SCREEN=(xvfb-run -a -s "-screen 0 1280x720x24")
	godot --headless --path "$PROJECT" "$LAB" -- "$FIRST" --metrics | grep -v '^Godot Engine' >"$OUT/${FIRST#--character=}__metrics.txt"
	"${SCREEN[@]}" godot --path "$PROJECT" --rendering-method forward_plus --audio-driver Dummy --fixed-fps 60 \
		"$LAB" -- "$FIRST" --run-script=res://tests/shots_character.gd --out="$SHOTS" "${@:3}"
else
	SHOTS="$FIRST"
fi

for model in "$SHOTS"/*/; do
	name="$(basename "$model")"
	while read -r sheet; do
		# PNG24: without it ImageMagick may write a palette file with visible banding.
		montage -label '%t' "$model$sheet"_[0-9][0-9].png -tile "${COLUMNS_PER_ROW:-6}x" -geometry "${SIZE}x+2+2" \
			-pointsize 11 "PNG24:$OUT/${name}__$sheet.png"
	done < <(find "$model" -name '*_[0-9][0-9].png' -printf '%f\n' | sed 's/_[0-9][0-9]\.png$//' | sort -u)
	echo "$name: $(find "$OUT" -maxdepth 1 -name "${name}__*.png" | wc -l) sheets"
done
