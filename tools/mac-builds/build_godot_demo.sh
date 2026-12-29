#!/usr/bin/env bash
# Build the Mac app of one Godot demo (01 or 02) on Linux, from a clean copy of its files.
#
#   tools/mac-builds/build_godot_demo.sh <01|02> --source <HEAD|worktree> --out <dir>
#                                        [--work <dir>] [--keep-work]
#
#   --source HEAD       build exactly what is committed (for real builds)
#   --source worktree   build the files as they are on disk now, without those that git ignores
#   --out <dir>         gets <name>-macos-arm64.zip and <name>-macos-arm64.zip.build.json
#   --work <dir>        where to make the scratch folder (default: $TMPDIR or /tmp). It is removed after
#                       a success and kept after a failure.
#   --keep-work         keep it always; it also holds the last picture of the test run, last-frame.png
#
# Steps: copy the files, import them from nothing like a fresh clone does, check that the committed import
# settings were used as they are, export and check the app (godot/export_macos.sh), write the facts file.
# Prints one line per check. Exit code 0 only if all passed; the last line is then "BUILD OK <zip>".
# The demo's own folder is only read.
#
# Environment: GODOT   engine binary, must be 4.8-stable (default: godot on PATH)
# Needs git, python3, flock; xvfb-run and a software Vulkan driver for the test run. Godot's export
# templates are downloaded when missing and compared with recorded checksums.
set -uo pipefail

# What is special about each demo. To add one, add a block here.
demo_settings() {
	case "$1" in
	01)
		FOLDER=demos/01-solar-system
		PRESET="macOS arm64"                     # in the demo's export_presets.cfg
		ZIP_NAME=SolarSystem-macos-arm64.zip
		APP="Solar System.app"
		FIRST_FRAME="Solar System: first frame rendered"   # the game prints this once it has drawn
		FRAMES=30                                # drawn in the test run
		MIN_PICTURE_KB=300                       # its last picture has about 600 KB
		EXTRA=(--game-args "--sim-date=2026-06-01" --forbid alt-realdata)
		;;
	02)
		FOLDER=demos/02-action-rpg
		PRESET="macOS arm64"
		ZIP_NAME=ForestWarrior-macos-arm64.zip
		APP="Forest Warrior.app"
		FIRST_FRAME="Forest Warrior: first frame rendered"
		FRAMES=10                                # two to three seconds each in software
		MIN_PICTURE_KB=1000                      # about 2,700 KB
		# Without game arguments the game starts as for a player. The two texts prove that the exported game
		# found and read its level files: map.json and terrain_height.bin are opened as plain files
		# (FileAccess), which works in an export only if they lie in the pack under their own names.
		EXTRA=(--require-text "Forest: kit res://assets/forest/" --require-text ", 0 model files missing")
		;;
	*) return 1 ;;
	esac
}

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
export GODOT="${GODOT:-godot}"
SOURCE=""
OUT=""
WORK="${TMPDIR:-/tmp}"
KEEP=no
RUN=""
STARTED=$SECONDS

usage() { sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed '$d'; exit 2; }
die() {
	echo "BUILD FAILED: $*" >&2
	[[ -z "$RUN" ]] || echo "The scratch folder is kept: $RUN" >&2
	exit 1
}
# Every line about a check also goes into a file, from which the facts file is made.
say() { printf '%-8s%s\n' "$1" "$2" | tee -a "$RUN/checks.txt"; }

[[ $# -ge 1 ]] && demo_settings "$1" || usage
DEMO="$1"
shift
while [[ $# -gt 0 ]]; do
	case "$1" in
		--source) SOURCE="${2:-}"; shift ;;
		--out) OUT="${2:-}"; shift ;;
		--work) WORK="${2:-}"; shift ;;
		--keep-work) KEEP=yes ;;
		*) usage ;;
	esac
	shift
done
[[ "$SOURCE" == HEAD || "$SOURCE" == worktree ]] && [[ -n "$OUT" && -n "$WORK" ]] || usage
for tool in git python3 flock timeout "$GODOT"; do
	command -v "$tool" >/dev/null || die "$tool is needed"
done

mkdir -p "$OUT" "$WORK" && OUT="$(cd "$OUT" && pwd)" && WORK="$(cd "$WORK" && pwd)" || die "cannot make the folders"
ZIP="$OUT/$ZIP_NAME"
# A failed build must not leave the result of an earlier one behind.
rm -f "$ZIP" "$ZIP.build.json" || die "cannot remove the old $ZIP"
RUN="$(mktemp -d "$WORK/build-godot-$DEMO.XXXXXX")" || die "cannot make a scratch folder in $WORK"
# The import and the export of our own copy disturb nobody; the machine-wide export lock is separate.
export GODOT_LOCK="$RUN/godot.lock"

# --- The files ---

COMMIT="$(git -C "$REPO" rev-parse HEAD)" || die "$REPO is not a git repository"
CHANGED="$(git -C "$REPO" status --porcelain --untracked-files=all -- "$FOLDER")" || die "git status failed"
mkdir "$RUN/source"
if [[ "$SOURCE" == HEAD ]]; then
	git -C "$REPO" archive HEAD "$FOLDER" | tar -xf - -C "$RUN/source" || die "cannot take $FOLDER from HEAD"
	DIRTY=false
	[[ -z "$CHANGED" ]] ||
		say warn "source: $(wc -l <<<"$CHANGED") file(s) in $FOLDER differ from HEAD on disk and are NOT in this build"
else
	# A file that was deleted on disk is still in git's list.
	git -C "$REPO" ls-files -z --cached --others --exclude-standard -- "$FOLDER" |
		(cd "$REPO" && while IFS= read -r -d '' name; do [[ -e "$name" ]] && printf '%s\0' "$name"; done) |
		tar -C "$REPO" --null --no-recursion -T - -cf - | tar -xf - -C "$RUN/source" || die "cannot copy $FOLDER"
	DIRTY=false
	[[ -z "$CHANGED" ]] || DIRTY=true
fi
BEFORE="$RUN/source/$FOLDER"
for name in project.godot export_presets.cfg; do
	[[ -f "$BEFORE/$name" ]] || die "$FOLDER/$name is not there (--source $SOURCE)"
done
[[ ! -e "$BEFORE/.godot" ]] || die "$FOLDER/.godot must not be in git"
say ok "source: $(find "$BEFORE" -type f | wc -l) files of $FOLDER, $SOURCE, commit ${COMMIT:0:12}$([[ $DIRTY == true ]] && echo " with changes")"
cp -R "$BEFORE" "$RUN/project" || die "cannot copy the project"

# --- Export templates ---

VERSION="$("$GODOT" --version 2>/dev/null | tail -n 1)"
TEMPLATES=(macos.zip)
[[ "$(uname -m)" == x86_64 ]] && TEMPLATES+=(linux_release.x86_64)
FETCH=(python3 -I "$HERE/godot/fetch_godot_templates.py" --godot "$GODOT")
FOLDER_T="$("${FETCH[@]}" --print-dest)" || die "'$GODOT' is no Godot release that we know"
for name in "${TEMPLATES[@]}"; do
	[[ -s "$FOLDER_T/$name" ]] || "${FETCH[@]}" "$name" || die "cannot download the export template $name"
done
"${FETCH[@]}" --check "${TEMPLATES[@]}" >"$RUN/templates.txt" || die "an export template is not the one we know"
say ok "templates: ${TEMPLATES[*]} for Godot $VERSION have the recorded checksums"

# --- Import ---

# Godot can exit with 0 after a failed import, so its output is searched as well. The second run must
# find nothing left to do or to complain about.
for round in first second; do
	timeout 900 "$GODOT" --headless --path "$RUN/project" --import >"$RUN/import-$round.log" 2>&1
	CODE=$?
	if [[ $CODE -ne 0 ]] || grep -qE "ERROR|WARNING|Parse Error" "$RUN/import-$round.log"; then
		grep -E -A 4 "ERROR|WARNING|Parse Error" "$RUN/import-$round.log" | head -n 60 | sed 's/^/        /'
		say FAIL "import: $round run, exit code $CODE, log $RUN/import-$round.log"
		die "Godot could not import the project without problems"
	fi
	say ok "import: $round run without errors or warnings"
done
python3 -I "$HERE/godot/check_import.py" "$BEFORE" "$RUN/project" | tee -a "$RUN/checks.txt" ||
	die "the import changed the project (see above); the committed files are not what the game was tested with"

# --- Export, with all its checks ---

# tests/ and docs/ are forbidden here as well, in case someone shortens the preset's exclude_filter.
"$HERE/godot/export_macos.sh" --project "$RUN/project" --preset "$PRESET" --out "$RUN/export" \
	--zip-name "$ZIP_NAME" --drawn-frames "$FRAMES" --first-frame-text "$FIRST_FRAME" \
	--forbid tests/ --forbid docs/ --min-picture-kb "$MIN_PICTURE_KB" --picture "$RUN/last-frame.png" --json "$RUN/verify.json" \
	${EXTRA[@]+"${EXTRA[@]}"} | tee -a "$RUN/checks.txt" || die "the export or one of its checks failed"

# --- Facts ---

mv "$RUN/export/$ZIP_NAME" "$ZIP" || die "cannot write $ZIP"
python3 -I - "$ZIP" "$RUN" "$DEMO" "$SOURCE" "$COMMIT" "$DIRTY" "$VERSION" "$APP" "$((SECONDS - STARTED))" \
	<<-'PYTHON' || die "cannot write $ZIP.build.json"
	import datetime, hashlib, json, platform, re, sys
	from pathlib import Path

	target, run, demo, mode, commit, dirty, version, app, seconds = sys.argv[1:]
	target, run = Path(target), Path(run)
	facts = json.loads((run / "verify.json").read_text())["facts"]
	if facts["app"] != app or facts["architectures"] != ["arm64"]:
	    sys.exit(f"unexpected result: {facts['app']}, {facts['architectures']}")
	checks, notes = [], []
	for line in (run / "checks.txt").read_text().splitlines():
	    status, text = line[:8].strip(), line[8:]
	    if status == "ok":
	        checks.append({"name": text, "status": "ok", "detail": ""})
	    elif status == "SKIPPED":
	        name, _, reason = text.partition(": ")
	        checks.append({"name": name, "status": "skipped", "detail": reason})
	    elif status == "warn":
	        notes.append(text)
	not_verified = [f"skipped here: {c['name']}: {c['detail']}" for c in checks if c["status"] == "skipped"] + [
	    "whether macOS accepts the signature of this file (codesign, Gatekeeper); its checksums were recomputed "
	    "here with our own reader",
	    "that the app starts on a Mac; only its game data was run, with Godot's Linux program",
	    "drawing with Metal on an Apple graphics chip, and that the picture looks the same as here",
	    "how long the first start takes and how smoothly the game runs",
	    "Retina display, window and full screen, mouse, trackpad and keyboard on a Mac",
	]
	templates = {name: digest for digest, name in
	             (line.split() for line in (run / "templates.txt").read_text().splitlines())}
	result = {
	    "artifact": target.name,
	    "bytes": target.stat().st_size,
	    "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
	    "app": facts["app"],
	    "bundle_id": facts["identifier"],
	    "version": facts["version"],
	    "minimum_macos": facts["signatures"][0]["minimum_macos"],
	    "demo": demo,
	    "source": {"mode": mode, "commit": commit, "dirty": dirty == "true"},
	    "built_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
	    "build_seconds": int(seconds),
	    "tools": {"godot": version, "godot_templates": facts["engine"], "template_sha256": templates,
	              "python": platform.python_version()},
	    "app_facts": {"program_bytes": facts["executable_bytes"], "game_data_bytes": facts["pack_bytes"],
	                  "game_data_files": facts["pack_files"], "included_files": facts.get("included_files", []),
	                  "architectures": facts["architectures"], "signature": facts["signatures"][0]["flags"],
	                  "cdhash": facts["signatures"][0]["cdhash"]},
	    "checks": checks,
	    "notes": notes,
	    "not_verified": not_verified,
	}
	Path(f"{target}.build.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
	skipped = sum(c["status"] == "skipped" for c in checks)
	print(f"{len(checks) - skipped} checks ok, {skipped} skipped, {seconds} s; facts in {target}.build.json")
PYTHON

if [[ $KEEP == yes ]]; then
	echo "The scratch folder is kept: $RUN"
else
	rm -rf "$RUN"
fi
echo "BUILD OK $ZIP"
