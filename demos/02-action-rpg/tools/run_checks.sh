#!/usr/bin/env bash
# One command to check the project: import, headless tests, optional pictures.
#
#   tools/run_checks.sh                   import, then every tests/test_*.gd, headless
#   tools/run_checks.sh --shots <dir>     the same, then every tests/shots_*.gd with a real renderer;
#                                         each writes its PNGs to <dir>/<script name without "shots_">/
#   tools/run_checks.sh --only <pattern>  only the scripts whose file name contains <pattern>
#                                         (may be combined with --shots; the import always runs)
#
# A test script may say what it needs in comment lines near its top:
#   ## scene: res://scenes/character_lab.tscn     run it in that scene and not in the game's main scene
#   ## args: --forest-root=res://tests/fixtures/forest/     extra game arguments (several lines allowed)
# A script with several `## args:` lines is run once with all of them together.
#
# Exit code 0 only if everything passed. Any ERROR or WARNING line in Godot's output counts as a
# failure, because Godot itself does not: `godot --import` exits with 0 even when files fail to
# import. Shader errors only show up in the picture runs, since --headless compiles no shaders.
#
# Environment: GODOT         engine binary (default: godot on PATH)
#              GODOT_LOCK    lock file that keeps parallel imports apart
#              SHOTS_ARGS    extra game arguments for the picture runs, e.g. "--only=spawn,river"
# The picture runs need a display; without one they use xvfb-run and a software Vulkan driver.
set -uo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT="${GODOT:-godot}"
LOCK="${GODOT_LOCK:-${TMPDIR:-/tmp}/godot-import.lock}"
LOG="$(mktemp)"
trap 'rm -f "$LOG"' EXIT
FAILED=0
PROBLEMS="ERROR|WARNING|Parse Error|TEST FAILED|^  failed:"
# Jolt prints this now and then when a headless run steps physics as fast as it can on a busy
# machine (2 of 14 runs of one probe). The run goes on and gives the same results.
NOISE="Jolt Physics job system exceeded the maximum number of jobs"

SHOTS=""
ONLY=""
while [[ $# -gt 0 ]]; do
	case "$1" in
		--shots)
			SHOTS="${2:?--shots needs a directory}"
			mkdir -p "$SHOTS"
			SHOTS="$(cd "$SHOTS" && pwd)"
			shift 2 ;;
		--only)
			ONLY="${2:?--only needs a pattern}"
			shift 2 ;;
		*)
			sed -n '2,22p' "${BASH_SOURCE[0]}"
			exit 2 ;;
	esac
done

# macOS has neither flock nor timeout; do without them there.
LOCKED=(); command -v flock >/dev/null && LOCKED=(flock "$LOCK")
limit() { if command -v timeout >/dev/null; then timeout "$@"; else shift; "$@"; fi; }

# check <name> <needs TEST OK: yes|no> <command...>
check() {
	local name="$1" needs_ok="$2" code bad
	shift 2
	"$@" >"$LOG" 2>&1
	code=$?
	bad="$(grep -E "$PROBLEMS" "$LOG" | grep -v "$NOISE")"
	if [[ $code -ne 0 || -n "$bad" ]] || { [[ $needs_ok == yes ]] && ! grep -q '^TEST OK' "$LOG"; }; then
		echo "FAIL  $name (exit code $code)"
		if [[ -n "$bad" ]]; then
			grep -v "$NOISE" "$LOG" | grep -E -A 6 "$PROBLEMS" | head -n 60 | sed 's/^/      /'
		else
			tail -n 20 "$LOG" | sed 's/^/      /'
		fi
		FAILED=1
	else
		echo "ok    $name  $(grep '^TEST OK' "$LOG")"
	fi
}

# The values of all `## <key>: value` lines in the first 30 lines of a script, on one line.
header() { sed -n '1,30p' "$2" | sed -n "s/^## $1: *//p" | tr '\n' ' '; }

import_project() { limit 900 "${LOCKED[@]+"${LOCKED[@]}"}" "$GODOT" --headless --path "$PROJECT" --import; }

# run_headless <script path>
run_headless() {
	local scene args
	scene="$(header scene "$1")"
	args="$(header args "$1")"
	# shellcheck disable=SC2086  # scene and args are lists of words on purpose
	limit 600 "$GODOT" --headless --path "$PROJECT" --fixed-fps 60 $scene \
		-- --run-script="res://tests/$(basename "$1")" $args
}

# run_drawn <script path> <output dir>
run_drawn() {
	local scene args
	scene="$(header scene "$1")"
	args="$(header args "$1")"
	# shellcheck disable=SC2086
	limit 2400 "${DISPLAY_CMD[@]+"${DISPLAY_CMD[@]}"}" "$GODOT" --path "$PROJECT" \
		--rendering-method forward_plus --audio-driver Dummy --fixed-fps 60 --resolution 1280x720 $scene \
		-- --run-script="res://tests/$(basename "$1")" --out="$2" $args ${SHOTS_ARGS:-}
}

check "import" no import_project
for test in "$PROJECT"/tests/test_*.gd; do
	[[ -f "$test" && "$(basename "$test")" == *"$ONLY"* ]] || continue
	check "$(basename "$test")" yes run_headless "$test"
done

if [[ -n "$SHOTS" ]]; then
	DISPLAY_CMD=()
	if [[ "$(uname)" == Linux && -z "${DISPLAY:-}" ]]; then
		DISPLAY_CMD=(xvfb-run -a -s "-screen 0 1280x720x24")
	fi
	for shots in "$PROJECT"/tests/shots_*.gd; do
		[[ -f "$shots" && "$(basename "$shots")" == *"$ONLY"* ]] || continue
		name="$(basename "$shots" .gd)"
		check "$name.gd -> $SHOTS/${name#shots_}" yes run_drawn "$shots" "$SHOTS/${name#shots_}"
	done
fi

exit $FAILED
