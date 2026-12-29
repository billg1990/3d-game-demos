#!/usr/bin/env bash
# Build the macOS app and check it, on Linux or on a Mac.
#
#   tools/export_macos.sh [--arch universal|arm64] [--debug] [--out <dir>] [--skip-runtime-check]
#
#   --arch                 universal (default) runs on Apple Silicon and Intel, arm64 is smaller
#   --debug                export with the debug template
#   --out                  output folder (default: build/macos in the project, ignored by git)
#   --skip-runtime-check   do not start the exported game
#
# Writes <out>/SolarSystem-macos-<arch>.zip and <out>/export.log. Exit code 0 only if the export and
# all checks passed; the last line is then "EXPORT OK <absolute zip path>". Any ERROR or WARNING line
# in Godot's output counts as a failure, because Godot itself can exit with 0 after an error.
#
# The work is done by tools/mac-builds/godot/export_macos.sh at the top of this repository, which all
# Godot demos share; it explains the checks, the runtime check on Linux and the environment variables
# GODOT and GODOT_LOCK. This file only holds what is special about this demo.
set -uo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SHARED="$PROJECT/../../tools/mac-builds/godot/export_macos.sh"
ARCH=universal
OUT="$PROJECT/build/macos"
MORE=()

usage() { sed -n '2,17p' "${BASH_SOURCE[0]}"; exit 2; }

while [[ $# -gt 0 ]]; do
	case "$1" in
		--arch) ARCH="${2:-}"; [[ "$ARCH" == universal || "$ARCH" == arm64 ]] || usage; shift ;;
		--out) OUT="${2:-}"; [[ -n "$OUT" ]] || usage; shift ;;
		--debug | --skip-runtime-check) MORE+=("$1") ;;
		*) usage ;;
	esac
	shift
done
[[ -f "$SHARED" ]] ||
	{ echo "EXPORT FAILED: $SHARED is missing; this demo needs the whole repository for its Mac build" >&2; exit 1; }

exec bash "$SHARED" --project "$PROJECT" --arch "$ARCH" --out "$OUT" --zip-name "SolarSystem-macos-$ARCH.zip" \
	--forbid alt-realdata --game-args "--sim-date=2026-06-01" ${MORE[@]+"${MORE[@]}"}
