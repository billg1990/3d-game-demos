#!/usr/bin/env bash
# One command to check the project: import, headless tests, optional screenshots.
#
#   tools/run_checks.sh                 import, tests/smoke_test.gd and every tests/test_*.gd, headless
#   tools/run_checks.sh --shots <dir>   the same, then the picture tour (tests/shots_core.gd) as PNGs
#
# Exit code 0 only if everything passed. Any ERROR or WARNING line in Godot's output counts as a
# failure, because Godot itself does not: `godot --import` exits with 0 even when files fail to
# import. Shader errors only show up in the picture tour, since --headless compiles no shaders.
#
# Environment: GODOT         engine binary (default: godot on PATH)
#              GODOT_LOCK    lock file that keeps parallel imports apart
#              SHOTS_ARGS    extra game arguments for the tour, e.g. "--only=overview,earth"
# The picture tour needs a display; without one it uses xvfb-run and a software Vulkan driver.
set -uo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT="${GODOT:-godot}"
LOCK="${GODOT_LOCK:-${TMPDIR:-/tmp}/godot-import.lock}"
LOG="$(mktemp)"
trap 'rm -f "$LOG"' EXIT
FAILED=0
PROBLEMS="ERROR|WARNING|Parse Error|TEST FAILED|^  failed:"

SHOTS=""
if [[ "${1:-}" == "--shots" ]]; then
	SHOTS="${2:?--shots needs a directory}"
	mkdir -p "$SHOTS"
	SHOTS="$(cd "$SHOTS" && pwd)"
elif [[ $# -gt 0 ]]; then
	sed -n '2,17p' "${BASH_SOURCE[0]}"
	exit 2
fi

# macOS has neither flock nor timeout; do without them there.
LOCKED=(); command -v flock >/dev/null && LOCKED=(flock "$LOCK")
limit() { if command -v timeout >/dev/null; then timeout "$@"; else shift; "$@"; fi; }

# check <name> <needs TEST OK: yes|no> <command...>
check() {
	local name="$1" needs_ok="$2" code bad
	shift 2
	"$@" >"$LOG" 2>&1
	code=$?
	bad="$(grep -E "$PROBLEMS" "$LOG")"
	if [[ $code -ne 0 || -n "$bad" ]] || { [[ $needs_ok == yes ]] && ! grep -q '^TEST OK' "$LOG"; }; then
		echo "FAIL  $name (exit code $code)"
		if [[ -n "$bad" ]]; then
			grep -E -A 6 "$PROBLEMS" "$LOG" | head -n 60 | sed 's/^/      /'
		else
			tail -n 20 "$LOG" | sed 's/^/      /'
		fi
		FAILED=1
	else
		echo "ok    $name  $(grep '^TEST OK' "$LOG")"
	fi
}

import_project() { limit 600 "${LOCKED[@]+"${LOCKED[@]}"}" "$GODOT" --headless --path "$PROJECT" --import; }
run_test() { limit 300 "$GODOT" --headless --path "$PROJECT" -- --run-script="$1" "${@:2}"; }

check "import" no import_project
for test in "$PROJECT"/tests/smoke_test.gd "$PROJECT"/tests/test_*.gd; do
	[[ -f "$test" ]] || continue
	check "$(basename "$test")" yes run_test "res://tests/$(basename "$test")"
done
check "smoke_test.gd without art" yes run_test res://tests/smoke_test.gd --assets-root=res://none/

if [[ -n "$SHOTS" ]]; then
	DISPLAY_CMD=()
	if [[ "$(uname)" == Linux && -z "${DISPLAY:-}" ]]; then
		DISPLAY_CMD=(xvfb-run -a -s "-screen 0 1280x720x24")
	fi
	# shellcheck disable=SC2086  # SHOTS_ARGS is a list of arguments on purpose
	check "shots_core.gd -> $SHOTS" yes limit 1800 "${DISPLAY_CMD[@]+"${DISPLAY_CMD[@]}"}" \
		"$GODOT" --path "$PROJECT" --audio-driver Dummy --fixed-fps 60 --resolution 1280x720 \
		-- --run-script=res://tests/shots_core.gd --sim-date=2026-12-28 --out="$SHOTS" ${SHOTS_ARGS:-}
fi

exit $FAILED
