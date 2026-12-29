#!/usr/bin/env bash
# Build the macOS app of one Godot 4.8 project and check it, on Linux or on a Mac.
#
#   export_macos.sh --project <dir> [options]
#
#   --arch arm64|universal   arm64 (default) is for Apple Silicon, universal also runs on Intel
#   --preset <name>          export preset (default: the first macOS preset with that architecture)
#   --out <dir>              output folder (default: build/macos in the project)
#   --zip-name <file>        name of the zip (default: from the preset's export_path)
#   --debug                  export with the debug template
#   --forbid <text>          no path in the game's pack may contain this text (may be repeated)
# Test run of the exported game data:
#   --skip-runtime-check     do not start the exported game
#   --game-args "<args>"     arguments for the game itself (what follows "--"), split at spaces
#   --drawn-check <mode>     movie (default): record frames and check that the last picture is not empty
#                            first-frame: only run until the game printed --first-frame-text, no picture
#                            none: no drawn run
#   --drawn-frames <n>       frames to draw (default 30)
#   --first-frame-text <t>   line start that the game prints after its first drawn frame; must appear
#   --require-text <t>       text that the game must print in the headless run (may be given several times),
#                            for example the line that says which level files it found
#   --min-picture-kb <n>     the last picture must be bigger than this (default 50; an empty picture has
#                            a few KB, a picture of a game several hundred or more)
#   --picture <file.png>     keep the last picture
#   --json <file>            keep the measured facts and the list of checks of the verifier
#
# The project folder must be imported already (godot --headless --import). Writes the zip and export.log.
# Exit code 0 only if the export and all checks passed; the last line is then "EXPORT OK <absolute zip
# path>". Any ERROR or WARNING line in Godot's output counts as a failure, because Godot itself can exit
# with 0 after an error.
#
# The runtime check starts the game data from the app with Godot's Linux release template: once headless,
# once drawing with a software Vulkan driver. It says nothing about the Mac program, Metal, the signature
# or Gatekeeper. It is skipped when the tools for it are missing.
#
# Environment: GODOT         engine binary, must be 4.8 (default: godot on PATH)
#              GODOT_LOCK    lock file that keeps parallel imports and exports apart
# Missing export templates are downloaded by fetch_godot_templates.py.
set -uo pipefail

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GODOT="${GODOT:-godot}"
LOCK="${GODOT_LOCK:-${TMPDIR:-/tmp}/godot-import.lock}"
PROBLEMS="ERROR|WARNING|Parse Error"
PROJECT=""
ARCH=arm64
PRESET=""
KIND=release
OUT=""
ZIP_NAME=""
FORBID=()
RUNTIME_CHECK=yes
GAME_ARGS=()
DRAWN_CHECK=movie
DRAWN_FRAMES=30
FIRST_FRAME_TEXT=""
REQUIRE_TEXT=()
MIN_PICTURE_KB=50
PICTURE=""
JSON=""

die() { echo "EXPORT FAILED: $*" >&2; exit 1; }
usage() { sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed '$d'; exit 2; }

while [[ $# -gt 0 ]]; do
	case "$1" in
		--debug) KIND=debug; shift; continue ;;
		--skip-runtime-check) RUNTIME_CHECK=no; shift; continue ;;
	esac
	[[ $# -ge 2 && -n "$2" ]] || usage
	case "$1" in
		--project) PROJECT="$2" ;;
		--arch) ARCH="$2" ;;
		--preset) PRESET="$2" ;;
		--out) OUT="$2" ;;
		--zip-name) ZIP_NAME="$2" ;;
		--forbid) FORBID+=(--forbid "$2") ;;
		--game-args) read -r -a GAME_ARGS <<<"$2" ;;
		--drawn-check) DRAWN_CHECK="$2" ;;
		--drawn-frames) DRAWN_FRAMES="$2" ;;
		--first-frame-text) FIRST_FRAME_TEXT="$2" ;;
		--require-text) REQUIRE_TEXT+=("$2") ;;
		--min-picture-kb) MIN_PICTURE_KB="$2" ;;
		--picture) PICTURE="$2" ;;
		--json) JSON="$2" ;;
		*) usage ;;
	esac
	shift 2
done
[[ -n "$PROJECT" && "$ARCH" =~ ^(arm64|universal)$ && "$DRAWN_CHECK" =~ ^(movie|first-frame|none)$ ]] || usage
[[ "$DRAWN_FRAMES" =~ ^[1-9][0-9]*$ && "$MIN_PICTURE_KB" =~ ^[0-9]+$ ]] || usage
[[ "$DRAWN_CHECK" != first-frame || -n "$FIRST_FRAME_TEXT" ]] ||
	die "--drawn-check first-frame needs --first-frame-text"
[[ -f "$PROJECT/project.godot" ]] || die "no Godot project in $PROJECT"
PROJECT="$(cd "$PROJECT" && pwd)"

WORK="$(mktemp -d)" || die "cannot make a temporary folder"
trap 'rm -rf "$WORK"' EXIT

# Godot on Linux builds every macOS app in /tmp/<app name>, whatever TMPDIR says and wherever the
# project is, so two exports at the same time destroy each other's files. That needs one lock for the
# whole machine, besides the import lock that the caller can choose.
STAGING_LOCK=/tmp/godot-macos-export.lock

# macOS has neither flock nor timeout; do without them there (so never run two exports at once).
LOCKED=()
command -v flock >/dev/null && LOCKED=(flock -w 1800 "$LOCK" flock -w 1800 "$STAGING_LOCK")
LIMIT=(); command -v timeout >/dev/null && LIMIT=(timeout 600)
plain() { sed $'s/\x1b\\[[0-9;]*m//g' "$1"; }

# problems <log>: print the problem lines of a Godot log; succeeds if there are any
problems() {
	local found
	found="$(plain "$1" | grep -E -A 4 "$PROBLEMS")"
	[[ -n "$found" ]] || return 1
	head -n 60 <<<"$found" | sed 's/^/      /'
	return 0
}

# --- Engine, template and preset ---

command -v python3 >/dev/null || die "python3 is needed"
VERSION="$("$GODOT" --version 2>/dev/null | tail -n 1)"
[[ "$VERSION" == 4.8.* ]] ||
	die "'$GODOT' is version '${VERSION:-unknown}', but this project needs Godot 4.8 (set GODOT)"
TEMPLATES="$(python3 -I "$TOOLS/fetch_godot_templates.py" --godot "$GODOT" --print-dest)" || die "no template folder"

need_template() {
	[[ -s "$TEMPLATES/$1" ]] || python3 -I "$TOOLS/fetch_godot_templates.py" --godot "$GODOT" "$1"
}
need_template macos.zip || die "the macOS export template is missing and could not be downloaded"

CHOICE=(--project "$PROJECT")
if [[ -n "$PRESET" ]]; then CHOICE+=(--preset "$PRESET"); else CHOICE+=(--arch "$ARCH"); fi
FOUND="$(python3 -I "$TOOLS/verify_macos_export.py" --show-preset "${CHOICE[@]}")" || die "no such export preset"
{ read -r PRESET; read -r ARCH; read -r EXPORT_PATH; } <<<"$FOUND"
[[ -n "$ZIP_NAME" ]] || ZIP_NAME="$(basename "$EXPORT_PATH")"
[[ "$ZIP_NAME" == *.zip ]] || die "the preset '$PRESET' has no export_path that ends with .zip (use --zip-name)"

# --- Export ---

[[ -n "$OUT" ]] || OUT="$PROJECT/build/macos"
mkdir -p "$OUT" && OUT="$(cd "$OUT" && pwd)" || die "cannot use the output folder $OUT"
ZIP="$OUT/$ZIP_NAME"
LOG="$OUT/export.log"
# Remove an old zip, so that a failed export cannot leave it behind looking like a success. (Godot
# itself would move it to the desktop's trash.)
rm -f "$ZIP" || die "cannot remove the old $ZIP"

echo "Exporting '$PRESET' ($KIND) with Godot $VERSION"
${LOCKED[@]+"${LOCKED[@]}"} ${LIMIT[@]+"${LIMIT[@]}"} \
	"$GODOT" --headless --path "$PROJECT" "--export-$KIND" "$PRESET" "$ZIP" >"$LOG" 2>&1
CODE=$?
if problems "$LOG"; then
	die "Godot reported problems (exit code $CODE), full log: $LOG"
fi
if [[ $CODE -ne 0 || ! -s "$ZIP" ]]; then
	tail -n 20 "$LOG"
	die "Godot exit code $CODE, full log: $LOG"
fi
echo "ok      export"

# --- Checks ---

python3 -I "$TOOLS/verify_macos_export.py" "$ZIP" --project "$PROJECT" --preset "$PRESET" --arch "$ARCH" \
	--template "$TEMPLATES/macos.zip" ${FORBID[@]+"${FORBID[@]}"} --json "$WORK/verify.json" ||
	die "the exported app did not pass the checks: $ZIP"

has_software_vulkan() {
	local file
	[[ -n "${VK_DRIVER_FILES:-}${VK_ICD_FILENAMES:-}" ]] && return 0
	for file in /usr/share/vulkan/icd.d/lvp_icd*.json /etc/vulkan/icd.d/lvp_icd*.json; do
		[[ -e "$file" ]] && return 0
	done
	return 1
}

# Print why the runtime check cannot run here; prints nothing if it can.
runtime_check_obstacle() {
	if [[ $RUNTIME_CHECK == no ]]; then
		echo "--skip-runtime-check"
	elif [[ "$(uname -s)" != Linux ]]; then
		echo "only possible on Linux"
	elif [[ -z "$TEMPLATE" ]]; then
		echo "no Linux template for $(uname -m)"
	elif ! command -v xvfb-run >/dev/null; then
		echo "xvfb-run is not installed"
	elif ! has_software_vulkan; then
		echo "no software Vulkan driver (package mesa-vulkan-drivers)"
	fi
}

# run_game <name> <command...>: run the exported game, fail on any problem in its output
run_game() {
	local name="$1" code
	shift
	# With its own data folder the game finds no settings of an earlier run.
	XDG_DATA_HOME="$WORK/data" ${LIMIT[@]+"${LIMIT[@]}"} "$@" >"$WORK/game.log" 2>&1
	code=$?
	if problems "$WORK/game.log" || [[ $code -ne 0 ]]; then
		tail -n 20 "$WORK/game.log" >&2
		die "the exported game failed ($name, exit code $code)"
	fi
	echo "ok      runtime: $name"
}

TEMPLATE=""
case "$(uname -m)" in
	x86_64) TEMPLATE="linux_$KIND.x86_64" ;;
	aarch64) TEMPLATE="linux_$KIND.arm64" ;;
esac
OBSTACLE="$(runtime_check_obstacle)"
if [[ -n "$OBSTACLE" ]]; then
	echo "SKIPPED runtime check: $OBSTACLE"
else
	need_template "$TEMPLATE" || die "the Linux export template is missing and could not be downloaded"
	# A template has no option to name a pack. It opens <its own name>.pck in its own folder, and it
	# looks through symbolic links to find that folder, so the program must be a real copy.
	cp "$TEMPLATES/$TEMPLATE" "$WORK/game" && chmod +x "$WORK/game" || die "cannot copy the template"
	python3 -I - "$ZIP" "$WORK/game.pck" <<-'PYTHON' || die "cannot unpack the game data"
		import shutil, sys, zipfile
		with zipfile.ZipFile(sys.argv[1]) as app:
		    name = next(n for n in app.namelist() if n.endswith(".pck"))
		    with app.open(name) as source, open(sys.argv[2], "wb") as target:
		        shutil.copyfileobj(source, target)
	PYTHON
	AFTER=(); [[ ${#GAME_ARGS[@]} -eq 0 ]] || AFTER=(-- "${GAME_ARGS[@]}")
	run_game "120 frames headless" "$WORK/game" --headless --quit-after 120
	for TEXT in ${REQUIRE_TEXT[@]+"${REQUIRE_TEXT[@]}"}; do
		grep -qF -- "$TEXT" <<<"$(plain "$WORK/game.log")" ||
			{ tail -n 20 "$WORK/game.log" >&2; die "the exported game did not print '$TEXT' (headless run)"; }
		echo "ok      runtime: the game says '$TEXT'"
	done
	DRAW=(xvfb-run -a -s "-screen 0 640x360x24" "$WORK/game" --rendering-driver vulkan
		--audio-driver Dummy --resolution 640x360 --fixed-fps 30)
	case "$DRAWN_CHECK" in
	none)
		echo "SKIPPED runtime: drawn frames (--drawn-check none)" ;;
	first-frame)
		run_game "$DRAWN_FRAMES frames drawn with Vulkan" "${DRAW[@]}" \
			--quit-after "$DRAWN_FRAMES" ${AFTER[@]+"${AFTER[@]}"}
		echo "SKIPPED runtime: the last picture is not empty (--drawn-check first-frame)" ;;
	movie)
		mkdir "$WORK/frames"
		# The path must be absolute. Godot looks for the folder of a relative one inside the game's
		# pack and crashes when it is not there (exit code 139).
		run_game "$DRAWN_FRAMES frames drawn with Vulkan" "${DRAW[@]}" \
			--write-movie "$WORK/frames/frame.png" --quit-after "$DRAWN_FRAMES" ${AFTER[@]+"${AFTER[@]}"}
		FRAME="$(find "$WORK/frames" -name '*.png' | sort | tail -n 1)"
		[[ -n "$FRAME" ]] || die "the exported game drew no picture"
		[[ -z "$PICTURE" ]] || cp "$FRAME" "$PICTURE" || die "cannot write $PICTURE"
		BYTES=$(($(wc -c <"$FRAME")))
		[[ $BYTES -gt $((MIN_PICTURE_KB * 1000)) ]] ||
			die "the last picture of the exported game looks empty ($BYTES bytes)"
		echo "ok      runtime: the last picture is not empty ($((BYTES / 1000)) KB)" ;;
	esac
	if [[ -n "$FIRST_FRAME_TEXT" && "$DRAWN_CHECK" != none ]]; then
		LINE="$(plain "$WORK/game.log" | grep -F "$FIRST_FRAME_TEXT" | head -n 1)"
		[[ -n "$LINE" ]] || { tail -n 20 "$WORK/game.log" >&2; die "the game never printed '$FIRST_FRAME_TEXT'"; }
		echo "ok      runtime: the game says '$LINE'"
	fi
fi

# --- Summary ---

[[ -z "$JSON" ]] || cp "$WORK/verify.json" "$JSON" || die "cannot write $JSON"
python3 -I - "$ZIP" "$WORK/verify.json" <<-'PYTHON' || die "cannot write the summary"
	import hashlib, json, sys
	facts = json.load(open(sys.argv[2]))["facts"]
	first = facts["signatures"][0]
	print()
	print(f"zip            {sys.argv[1]}")
	print(f"size           {facts['zip_bytes']:,} bytes")
	print(f"SHA-256        {hashlib.sha256(open(sys.argv[1], 'rb').read()).hexdigest()}")
	print(f"app            {facts['app']}, {first['identifier']}")
	print(f"architectures  {', '.join(facts['architectures'])} ({facts['executable_bytes']:,} bytes)")
	print(f"signature      {', '.join(first['flags'])}; not notarized")
	print(f"game data      {facts['pack_bytes']:,} bytes, {facts['pack_files']} files")
	print()
PYTHON
echo "EXPORT OK $ZIP"
