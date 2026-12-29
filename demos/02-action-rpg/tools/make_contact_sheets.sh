#!/usr/bin/env bash
# Joins the single pictures of tests/shots_character.gd into contact sheets, one per clip or strip.
#
#   tools/run_checks.sh --only character --shots <dir>
#   tools/make_contact_sheets.sh <dir>/character <out dir>
#
# <dir>/character/<model>/<sheet>_<nn>.png  ->  <out dir>/<model>__<sheet>.png
# Needs ImageMagick (montage).
set -euo pipefail

SHOTS="${1:?usage: make_contact_sheets.sh <shots dir> <out dir>}"
OUT="${2:?usage: make_contact_sheets.sh <shots dir> <out dir>}"
COLUMNS="${COLUMNS_PER_ROW:-8}"
SIZE="${CELL_WIDTH:-240}"
mkdir -p "$OUT"

for model in "$SHOTS"/*/; do
	name="$(basename "$model")"
	while read -r sheet; do
		# PNG24: without it ImageMagick may write a palette file with visible banding.
		montage -label '%t' "$model$sheet"_[0-9][0-9].png -tile "${COLUMNS}x" -geometry "${SIZE}x+2+2" \
			-pointsize 11 "PNG24:$OUT/${name}__$sheet.png"
	done < <(find "$model" -name '*_[0-9][0-9].png' -printf '%f\n' | sed 's/_[0-9][0-9]\.png$//' | sort -u)
	echo "$name: $(find "$OUT" -name "${name}__*.png" | wc -l) sheets"
done
