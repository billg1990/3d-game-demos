#!/usr/bin/env bash
# Builds demo 03 (Forest FPS, a web game) for Apple Silicon Macs, on Linux.
#
#   tools/mac-builds/build_demo03.sh --source <HEAD|worktree> --out <dir> [--work <dir>]
#
#   --source HEAD       build what is committed; worktree: build the files as they are on disk now
#   --out               gets the artifacts and a <artifact>.build.json with facts about each
#   --work              scratch folder (default: a new one, removed on success, kept on failure)
#
# Artifacts:
#   ForestFPS-electron-overlay.zip       files to lay over the official Electron.app
#   ForestFPS-Browser-macos-arm64.zip    "Forest FPS (Browser).app", a small server that opens the browser
#
# One line per check: "ok ...", "SKIPPED ..." or "FAIL ...". The last line is "BUILD OK <files>".
# Needs: git, node 22, python3, go, zip, unzip, flock; for the run in the real shell also xvfb-run and Playwright.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
WEB=$HERE/web
DEMO=demos/03-forest-fps
OVERLAY=ForestFPS-electron-overlay.zip
LAUNCHER=ForestFPS-Browser-macos-arm64.zip
export MAC_BUILDS_CACHE=${MAC_BUILDS_CACHE:-$HOME/.cache/3d-game-demos/mac-builds}
export GOMAXPROCS=2

usage() { sed -n '2,/^set /{/^set /!s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"; }
die() { printf 'FAIL    %s\n' "$*" >&2; exit 1; }
step() { printf -- '-- %s (%ss)\n' "$*" "$SECONDS"; }

source_mode='' out='' work=''
while (($#)); do
  case $1 in
    --source | --out | --work)
      (($# >= 2)) || die "$1 needs a value"
      case $1 in
        --source) source_mode=$2 ;;
        --out) out=$2 ;;
        --work) work=$2 ;;
      esac
      shift 2 ;;
    -h | --help) usage; exit 0 ;;
    *) die "unknown option $1 (see --help)" ;;
  esac
done
[[ $source_mode == HEAD || $source_mode == worktree ]] || die '--source must be HEAD or worktree'
[[ -n $out ]] || die '--out is missing'
for tool in git node npm python3 go zip unzip tar flock; do
  command -v "$tool" >/dev/null || die "$tool is not installed"
done

mkdir -p "$out"
out=$(cd "$out" && pwd)
own_work=0
if [[ -z $work ]]; then
  work=$(mktemp -d "${TMPDIR:-/tmp}/mac-demo03.XXXXXX")
  own_work=1
else
  mkdir -p "$work"
  work=$(cd "$work" && pwd)
  [[ -z $(ls -A "$work") ]] || die "the work folder $work is not empty"
fi
finish() {
  local code=$?
  if ((code)); then
    printf 'BUILD FAILED; the work folder is kept: %s\n' "$work" >&2
  elif ((own_work)); then
    rm -rf -- "$work"
  fi
}
trap finish EXIT

app=(python3 -I "$WEB/mac_app.py")

# Runs a command that prints check lines; keeps them for the facts file of one artifact.
checked() {
  local list=$work/checks-$1.txt
  shift
  "$@" 2>&1 | tee -a "$list" # pipefail: a failing check stops the build
}

step "snapshot ($source_mode)"
mkdir "$work/src"
if [[ $source_mode == HEAD ]]; then
  git -C "$REPO" archive HEAD "$DEMO" | tar -x -C "$work/src"
else
  # Tracked and new files, without ignored ones and without files that are deleted on disk.
  (cd "$REPO" && git ls-files -z --cached --others --exclude-standard -- "$DEMO" |
    while IFS= read -r -d '' file; do [[ -e $file ]] && printf '%s\0' "$file"; done |
    tar -c --null --files-from=- | tar -x -C "$work/src")
fi
game=$work/src/$DEMO
[[ -f $game/mac/electron/main.js ]] || die "$DEMO/mac/ is not in this source ($source_mode); is it committed?"

step 'packages'
(cd "$game" && timeout 900 npm ci --prefer-offline --ignore-scripts --no-audit --no-fund --loglevel=error)

step 'web build'
(cd "$game" && timeout 600 npx --no-install vite build --outDir dist --emptyOutDir --sourcemap false --logLevel warn)
checked both "${app[@]}" check-dist "$game/dist"
(cd "$game" && node scripts/asset-audit.mjs --dist dist) >"$work/audit.txt" 2>&1 ||
  { cat "$work/audit.txt"; die "the game's asset audit found errors"; }
tail -n 3 "$work/audit.txt"
checked both echo "ok      the game's asset and size audit passes on the built files"

step 'pinned downloads'
electron_mac=$("${app[@]}" fetch electron darwin-arm64)
electron_linux=$("${app[@]}" fetch electron linux-x64)
rcodesign_archive=$("${app[@]}" fetch rcodesign linux-x64)

step 'Electron overlay'
"${app[@]}" make-overlay --game "$game" --electron "$electron_mac" --zip "$work/$OVERLAY"
checked overlay "${app[@]}" check-overlay "$work/$OVERLAY"
checked overlay "${app[@]}" assemble --electron "$electron_mac" --overlay "$work/$OVERLAY" --into "$work/mac"

step 'the overlay on Linux Electron: play the game in the real shell'
checked overlay "$WEB/run_shell_test.sh" "$electron_linux" "$work/$OVERLAY" "$work/shell-test" "$game"

step 'browser launcher'
launcher_source=$game/mac/browser-launcher
cp -R "$game/dist" "$launcher_source/dist"
version=$(node -p 'JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")).version' "$game/package.json")
go_build() { # <system> <processor> <output>
  (cd "$launcher_source" && env CGO_ENABLED=0 GOOS="$1" GOARCH="$2" GOFLAGS=-mod=mod GOPROXY=off GOTOOLCHAIN=local \
    timeout 900 go build -p 2 -trimpath -ldflags "-s -w -X main.version=$version" -o "$3" .)
}
go_build linux amd64 "$work/launcher-linux"
# The test needs fixed ports; a second build at the same time waits.
checked launcher flock -w 900 /tmp/mac-demo03-ports.lock \
  node "$WEB/test_launcher.mjs" "$work/launcher-linux" "$game/dist" "$game"
go_build darwin arm64 "$work/launcher-mac"
tar -xzf "$rcodesign_archive" -C "$work" --strip-components=1 --wildcards '*/rcodesign'
"${app[@]}" make-launcher --game "$game" --program "$work/launcher-mac" --into "$work/launcher"
bundle="$work/launcher/Forest FPS (Browser).app"
"$work/rcodesign" sign "$bundle" >"$work/rcodesign.txt" 2>&1 || { cat "$work/rcodesign.txt"; die 'rcodesign failed'; }
(cd "$work/launcher" && zip -q -9 -y -r "$work/$LAUNCHER" "Forest FPS (Browser).app")
checked launcher "${app[@]}" check-launcher "$work/$LAUNCHER"
checked launcher python3 -I "$REPO/demos/01-solar-system/tools/verify_macos_export.py" "$work/$LAUNCHER" --any-app --arch arm64

step 'facts'
dirty=false
[[ $source_mode == HEAD || -z $(git -C "$REPO" status --porcelain -- "$DEMO") ]] || dirty=true
tools_dirty=false
[[ -z $(git -C "$REPO" status --porcelain -- tools/mac-builds) ]] || tools_dirty=true
for artifact in "$OVERLAY" "$LAUNCHER"; do
  kind=overlay
  [[ $artifact == "$OVERLAY" ]] || kind=launcher
  mv -f "$work/$artifact" "$out/$artifact"
  "${app[@]}" facts --artifact "$out/$artifact" --kind "$kind" --game "$game" \
    --checks "$work/checks-both.txt" "$work/checks-$kind.txt" \
    --mode "$source_mode" --commit "$(git -C "$REPO" rev-parse HEAD)" --dirty "$dirty" --tools-dirty "$tools_dirty"
done
printf 'BUILD OK %s %s\n' "$out/$OVERLAY" "$out/$LAUNCHER"
