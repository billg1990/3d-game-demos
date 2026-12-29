#!/usr/bin/env bash
# Tests of the Mac installer and of build.sh, on Linux.
#
#   tests/run_tests.sh                     every case, on small stand-in apps (20-60 seconds)
#   tests/run_tests.sh --builds <folder>   installs everything from a finished builds folder and compares each
#                                          app with its zip files (build.sh runs this after every build)
#
# INSTALL_BASH=/path/to/bash runs the installer with another bash, for example a real 3.2.
#
# The installer sees only the tools in one folder: the stand-ins of shims/ for macOS programs, and links to the
# few standard tools it may use. Anything else ends in "command not found". What this cannot show is how the
# real macOS programs behave; the README lists that.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tools="$(cd "$here/.." && pwd)"
# shellcheck source=../config.sh
source "$tools/config.sh"
bash_for_install="${INSTALL_BASH:-/bin/bash}"

builds=""
if [[ "${1:-}" == --builds ]]; then builds="$(cd "${2:?--builds needs a folder}" && pwd)"; elif [[ $# -gt 0 ]]; then sed -n '2,8p' "$0"; exit 2; fi

scratch="$(mktemp -d "${TMPDIR:-/tmp}/mac-install-test.XXXXXX")"
server_pid=""
finish() {
  if [[ -n "$server_pid" ]]; then kill "$server_pid" 2>/dev/null || true; fi
  rm -rf "${scratch:?}"
}
trap finish EXIT

path="$scratch/tools"
mkdir -p "$path" "$scratch/empty" "$scratch/tmp dir"
cp "$here"/shims/* "$path/"
for tool in awk cat curl cut dirname find mkdir rm shasum tr unzip; do ln -s "$(command -v "$tool")" "$path/$tool"; done
# Where rm is a wrapper that calls the next rm on PATH (some agent environments guard rm that way), it needs that one.
mkdir "$path/next"
next_rm="$(type -ap rm | sed -n 2p)"
if [[ -n "$next_rm" ]]; then ln -s "$next_rm" "$path/next/rm"; fi
SHIM_UNZIP="$(command -v unzip)"
log="$scratch/shim.log"
output="$scratch/output.txt"
requests="$scratch/requests.log"
complaints="$scratch/complaints.txt"   # unknown tools and options, from all runs
rules="$scratch/rules.txt"
: > "$rules"
: > "$requests"
: > "$complaints"

passed=0
failed=0
ok() { passed=$((passed + 1)); echo "ok      $1"; }
bad() { failed=$((failed + 1)); echo "FAIL    $1"; sed 's/^/        | /' "$output" | tail -n "${2:-15}"; }
check() { local name="$1"; shift; if "$@" > /dev/null 2>&1; then ok "$name"; else bad "$name"; fi; }
says() { grep -qF -- "$1" "$output"; }
logged() { grep -qF -- "$1" "$log"; }
not() { ! "$@"; }

# serve <folder>: (re)starts the server on a free port of 8050-8059 and sets $url.
serve() {
  if [[ -n "$server_pid" ]]; then kill "$server_pid" 2>/dev/null || true; wait "$server_pid" 2>/dev/null || true; fi
  rm -f "$scratch/port"
  python3 -I "$here/server.py" "$1" 8050 8059 "$scratch/port" "$requests" "$rules" &
  server_pid=$!
  for _ in $(seq 100); do [[ -s "$scratch/port" ]] && break; sleep 0.1; done
  [[ -s "$scratch/port" ]] || { echo "FAIL    the test server did not start"; exit 1; }
  url="http://127.0.0.1:$(cat "$scratch/port")"
}

# fresh <name>: a new, empty home folder whose name has spaces.
fresh() { home="$scratch/homes/$1 of Ann Lee"; apps="$home/$INSTALL_DIR_NAME"; mkdir -p "$home"; }

# mac [NAME=value ...] -- <command ...>: runs a command as the installer's user would, output to $output.
mac() {
  local settings=()
  while [[ "$1" != -- ]]; do settings+=("$1"); shift; done
  shift
  : > "$log"
  env -i HOME="$home" PATH=/usr/bin:/bin TMPDIR="$scratch/tmp dir" DEMOS_PATH="$path:$path/next" DEMOS_BASE_URL="$url" \
    DEMOS_BASE_ZIP_URL="$base_url" SHIM_LOG="$log" SHIM_UNZIP="$SHIM_UNZIP" "${settings[@]}" "$@" > "$output" 2>&1 && status=0 || status=$?
  grep -E 'command not found|unexpected (argument|option)|unbound variable|syntax error' "$output" >> "$complaints" || true
  return "$status"
}
# piped [NAME=value ...] -- <installer arguments>: the way of the pasted line.
piped() {
  local settings=()
  while [[ "$1" != -- ]]; do settings+=("$1"); shift; done
  shift
  (cd "$scratch/empty" && mac "${settings[@]}" -- "$bash_for_install" -s -- "$@" < "$installer")
}

# tidy: nothing left in the temporary folder, no half-finished folder beside the apps, nothing else in the home.
tidy() {
  [[ -z "$(ls -A "$scratch/tmp dir")" ]] && [[ -z "$(find "$scratch/homes" -name '.installing*')" ]] &&
    [[ -z "$(find "$home" -mindepth 1 -maxdepth 1 ! -name "$INSTALL_DIR_NAME")" ]]
}

field() { awk -F'|' -v kind="$1" -v key="$2" -v n="$3" '$1 == kind && $2 == key { print $n; exit }' "$folder/catalog.txt"; }
app_of() { field demo "$1" 4; }

# whole_zip <key>: the artifact as one file (parts joined), path in $zip.
whole_zip() {
  local name; name="$(field demo "$1" 5)"
  zip="$folder/$name"
  if [[ ! -f "$zip" ]]; then
    zip="$scratch/joined-$name"
    [[ -f "$zip" ]] || cat "$folder/$name".part* > "$zip"
  fi
}
# same_as_zips <key> [<apps folder>]: the installed app holds exactly the files of its zip files.
same_as_zips() {
  local app zip layers
  app="$(app_of "$1")"
  whole_zip "$1"
  layers=("$zip:$app")
  if [[ -n "$(field base "$1" 3)" ]]; then layers=("$base_zip:$(field base "$1" 9)" "$zip:Contents"); fi
  python3 -I "$here/check_tree.py" "${2:-$apps}/$app" "${layers[@]}"
}

# use <builds folder>: everything below works with this folder.
use() {
  folder="$1"
  installer="$folder/install.sh"
  serve "$folder"
}

# find_base: the official Electron zip named in the catalog, from the cache or downloaded into it.
find_base() {
  local address sha bytes cache file
  base_zip="$scratch/none"
  address="$(field base 03 4)"
  if [[ -n "$address" ]]; then
    sha="$(field base 03 5)"
    bytes="$(field base 03 6)"
    cache="${MAC_BUILDS_CACHE:-$HOME/.cache/3d-game-demos/mac-builds}"
    mkdir -p "$cache"
    while IFS= read -r file; do
      if [[ "$(sha256sum < "$file")" == "$sha  -" ]]; then base_zip="$file"; fi
    done < <(find "$cache" -type f -size "${bytes}c")
    if [[ ! -f "$base_zip" ]]; then
      echo "Downloading $address into $cache"
      base_zip="$cache/${address##*/}"
      curl -fsSL --retry 3 -o "$base_zip" "$address"
      [[ "$(sha256sum < "$base_zip")" == "$sha  -" ]] || { echo "FAIL    checksum of $address"; exit 1; }
    fi
  fi
  base_url="file://$base_zip"
}

test_finished_folder() {
  local key keys
  use "$1"
  find_base
  check "SHA256SUMS verifies" bash -c 'cd "$1" && shasum -a 256 -c SHA256SUMS' _ "$folder"
  check "every file is named in SHA256SUMS" bash -c \
    'cd "$1" && for f in *; do [[ $f == SHA256SUMS ]] || grep -q "  $f\$" SHA256SUMS || exit 1; done' _ "$folder"
  check "the installer has the address of config.sh and no open places" bash -c \
    'grep -qF "BASE_URL='\''$2'\''" "$1" && ! grep -q "@@[A-Z]" "$1"' _ "$installer" "$BUILDS_BASE_URL"
  keys="$(awk -F'|' '$1 == "demo" { print $2 }' "$folder/catalog.txt")"
  for key in $keys; do
    fresh "each"
    piped -- "$key" && status=0 || status=$?
    if [[ "$status" == 0 ]] && same_as_zips "$key" > "$scratch/compared.txt" 2>&1; then
      ok "pasted line, $key: $(cat "$scratch/compared.txt")"
    else
      cat "$scratch/compared.txt" >> "$output" 2>/dev/null || true
      bad "pasted line, $key"
    fi
    check "pasted line, $key: started, downloaded mark removed, tidy" \
      bash -c 'grep -qxF "open $2" "$1" && grep -qF "xattr -dr com.apple.quarantine " "$1"' _ "$log" "$apps/$(app_of "$key")"
    check "pasted line, $key: nothing left behind" tidy
    rm -rf "${apps:?}"
  done
  fresh "local"
  : > "$requests"
  (cd "$scratch/empty" && mac -- "$bash_for_install" "$installer" all --no-open) && status=0 || status=$?
  check "from the folder itself, all: ends well" [ "$status" = 0 ]
  for key in $keys; do check "from the folder itself, all: $key is complete" same_as_zips "$key"; done
  check "from the folder itself: no download of our own files" [ ! -s "$requests" ]
  check "from the folder itself: nothing opened with --no-open" not logged "open "
  check "from the folder itself: nothing left behind" tidy
  rm -rf "${apps:?}"
}

test_script_text() {
  local script="$tools/install.sh" command='(^|[;&|(!]|then|do|if)[[:space:]]*'
  LC_ALL=C grep -nP '[^\x00-\x7F]' "$script" > "$output" || true
  check "install.sh is plain ASCII" [ ! -s "$output" ]
  # Things bash 3.2 does not know, programs a fresh macOS does not have, and options only GNU tools have.
  grep -vE '^[[:space:]]*#' "$script" | grep -nE \
    -e "$command(declare|typeset|mapfile|readarray|coproc|wait|readlink|realpath|stat|sha256sum|timeout|flock|python3?|perl|jq|git|brew|sudo|seq|xargs|date|head|tail|sed|grep)[[:space:]]" \
    -e 'local -[nAg]|\$\{[a-zA-Z_]+(,|\^|@)|&>>|\|&|\[\[|;;&|;&|printf .%\(|/Applications|\$\{!' > "$output" || true
  check "install.sh uses nothing of bash 4 or GNU, and no tool outside its list" [ ! -s "$output" ]
  # shellcheck disable=SC2016  # a pattern, nothing to expand
  grep 'rm -rf' "$script" | grep -E 'rm -rf .*"\$([A-Za-z0-9_]+|\{[A-Za-z0-9_]+\})' > "$output" || true
  check "every rm -rf in install.sh stops on an empty name" [ ! -s "$output" ]
}

# build_standins <out> [NAME=value ...] <build.sh arguments>
build_standins() {
  local out="$1" settings=(); shift
  while [[ "$1" == *=* ]]; do settings+=("$1"); shift; done
  env MAC_BUILDERS_DIR="$here/standins" WHOLE_MAX_BYTES=100000 PART_BYTES=60000 \
    TMPDIR="$scratch" "${settings[@]}" "$tools/build.sh" "$@" --out "$out" > "$output" 2>&1
}
listing() { (cd "$1" && sha256sum -- *); }

test_build() {
  local out="$scratch/builds/mac" before fault demo
  build_standins "$out" all && status=0 || status=$?
  check "build.sh all: ends well" [ "$status" = 0 ]
  check "build.sh all: last line" bash -c '[[ "$(tail -n 1 "$1")" == "BUILDS OK $2" ]]' _ "$output" "$out"
  check "build.sh: the large artifact is stored in parts only" \
    bash -c 'cd "$1" && [[ $(ls ForestWarrior*.part* | wc -l) == 4 && ! -e ForestWarrior-macos-arm64.zip ]]' _ "$out"
  before="$(listing "$out")"
  for fault in exit lastline facts path program; do
    demo=02; build_standins "$out" STANDIN_FAULT=$fault STANDIN_TEXT=two $demo && status=0 || status=$?
    check "build.sh with a faulty builder ($fault): stops, folder unchanged" \
      [ "$status" != 0 -a "$before" = "$(listing "$out")" ]
  done
  echo mine > "$out/note.txt"
  build_standins "$out" STANDIN_TEXT=two --source worktree 01 && status=0 || status=$?
  check "build.sh 01 again: ends well" [ "$status" = 0 ]
  check "build.sh 01 again: only demo 01 changed" bash -c \
    'diff <(grep -E "Forest" <<< "$1") <(cd "$2" && sha256sum -- *Forest*) && ! grep -qF "$(cd "$2" && sha256sum SolarSystem-macos-arm64.zip)" <<< "$1"' \
    _ "$before" "$out"
  check "build.sh leaves a file it did not make alone" grep -qx mine "$out/note.txt"
  check "a worktree build is marked as not final" bash -c \
    'grep -q "^\*\*TEST BUILD, not final" "$1/README.md" && grep -q "^demo|01|Solar System (TEST BUILD, not final)|" "$1/catalog.txt"' _ "$out"
  rm "$out/note.txt"
}

old_app() { mkdir -p "$apps/$1/Contents/MacOS"; echo "old copy" > "$apps/$1/Contents/MacOS/old"; }
is_old() { [[ "$(cat "$apps/$1/Contents/MacOS/old" 2>/dev/null)" == "old copy" ]]; }
# refuses <case> <text the user must see>: after a failed run with an old Forest Warrior in place.
refuses() {
  local name="$1" text="$2"
  check "$name: fails" [ "$status" != 0 ]
  check "$name: says why" says "$text"
  check "$name: asks to send the text to the agents" says "copy everything in this window and send it"
  check "$name: the old app is untouched, nothing left behind" bash -c 'exit "$1"' _ "$(is_old "Forest Warrior.app" && tidy && echo 0 || echo 1)"
}
# expect_refusal <case> <text> [NAME=value ...] : runs demo 02 over an old copy and expects a failure.
expect_refusal() {
  local name="$1" text="$2"; shift 2
  fresh "$name"
  old_app "Forest Warrior.app"
  piped "$@" -- 02 && status=0 || status=$?
  refuses "$name" "$text"
  check "$name: nothing is started" not logged "open "
}

test_installer() {
  local good="$scratch/builds/mac" part="ForestWarrior-macos-arm64.zip.part02" size n repo
  use "$good"
  find_base

  fresh "all"
  piped -- all && status=0 || status=$?
  check "all: ends well" [ "$status" = 0 ]
  for key in 01 02 03 03-browser; do check "all: $key is complete" same_as_zips "$key"; done
  check "all: opens only the folder" bash -c '[[ "$(grep "^open" "$1")" == "open $2" ]]' _ "$log" "$apps"
  check "all: nothing left behind" tidy

  fresh "second run"
  piped -- 2 && piped -- 02 && status=0 || status=$?
  check "second run, short key 2: ends well" [ "$status" = 0 ]
  check "second run: complete, nothing of the first copy mixed in" same_as_zips 02
  fresh "older copy"
  old_app "Forest Warrior.app"
  piped -- 02 && status=0 || status=$?
  check "older copy: replaced, no old file left" same_as_zips 02
  check "older copy: nothing left behind" tidy

  fresh "other folder"
  piped -- 01 --dest "$home/$INSTALL_DIR_NAME/My  Games (new)" --no-open && status=0 || status=$?
  check "--dest with spaces and brackets" same_as_zips 01 "$apps/My  Games (new)"
  (cd "$home" && mac -- "$bash_for_install" -s -- --dest "$INSTALL_DIR_NAME/here" 01 < "$installer") && status=0 || status=$?
  check "--dest with a relative folder" same_as_zips 01 "$apps/here"

  fresh "usage"
  for n in "" "04" "--dest" "02 --fast"; do
    # shellcheck disable=SC2086  # the words are meant to be split
    piped -- $n && status=0 || status=$?
    check "wrong use '$n': shows the usage, exit 2" [ "$status" = 2 -a -n "$(grep '^Usage' "$output")" ]
  done
  check "wrong use: does nothing" [ -z "$(ls -A "$home")" ]

  # The mac itself.
  expect_refusal "Intel Mac" "Apple Silicon" SHIM_MACHINE=x86_64 SHIM_ARM64=0
  expect_refusal "not a Mac" "This computer runs Linux" SHIM_SYSTEM=Linux
  expect_refusal "sudo" "without sudo" SHIM_UID=0
  expect_refusal "disk nearly full" "Not enough free disk space" SHIM_DF_FREE=1000
  expect_refusal "disk nearly full (override)" "Not enough free disk space" DEMOS_FREE_KB=1000
  fresh "app running"
  old_app "Forest Warrior.app"
  piped SHIM_RUNNING="$apps/Forest Warrior.app/Contents/MacOS/Forest Warrior" -- 02 && status=0 || status=$?
  refuses "app is running" "Forest Warrior.app is running"
  fresh "helper process"
  old_app "Forest Warrior.app"
  piped SHIM_RUNNING="$apps/Forest Warrior.app/Contents/Frameworks/Helper.app/Contents/MacOS/Helper --type=gpu" -- 02 && status=0 || status=$?
  refuses "a helper of the app is running" "Forest Warrior.app is running"
  # The browser version leaves a server running on purpose: the installer ends exactly that process.
  fresh "background server"
  piped -- 03-browser --no-open && status=0 || status=$?
  sleep 300 & n=$!
  sleep 301 & bystander=$!
  piped SHIM_HELPER_PID="$n" -- 03-browser --no-open && status=0 || status=$?
  check "background server of the older copy: installation ends well" [ "$status" = 0 ]
  check "background server of the older copy: says that it stops it" says "Stopping the background part"
  check "background server of the older copy: that process is gone, another one is not" \
    bash -c '! kill -0 "$1" 2>/dev/null && kill -0 "$2"' _ "$n" "$bystander"
  check "background server of the older copy: new app complete" same_as_zips 03-browser
  kill "$bystander" 2>/dev/null || true
  wait "$n" "$bystander" 2>/dev/null || true
  (trap '' TERM; exec sleep 300) & n=$!
  piped SHIM_HELPER_PID="$n" -- 03-browser --no-open && status=0 || status=$?
  check "background server that does not end: refused, says what to do" \
    [ "$status" != 0 -a -n "$(grep 'still running in the background' "$output")" -a -n "$(grep 'Activity Monitor' "$output")" ]
  check "background server that does not end: app still complete, nothing left behind" \
    bash -c 'exit "$1"' _ "$(same_as_zips 03-browser > /dev/null && tidy && echo 0 || echo 1)"
  kill -KILL "$n" 2>/dev/null || true
  wait "$n" 2>/dev/null || true
  # Without shasum the installer uses openssl; without both it stops before unpacking anything.
  mv "$path/shasum" "$scratch/shasum.away"
  ln -s "$(command -v openssl)" "$path/openssl"
  fresh "openssl"
  piped -- 01 --no-open && status=0 || status=$?
  check "no shasum: openssl checks the download, app complete" same_as_zips 01
  cp -R "$good" "$scratch/damaged-openssl"
  printf 'X' | dd of="$scratch/damaged-openssl/SolarSystem-macos-arm64.zip" bs=1 seek=1000 conv=notrunc status=none
  use "$scratch/damaged-openssl"
  fresh "openssl damaged"
  piped -- 01 --no-open && status=0 || status=$?
  check "no shasum: openssl notices a damaged download" [ "$status" != 0 -a -n "$(grep 'checksum differs' "$output")" -a ! -e "$apps/Solar System.app" ]
  use "$good"
  rm "$path/openssl"
  fresh "no checksum tool"
  piped -- 01 --no-open && status=0 || status=$?
  check "neither shasum nor openssl: refused, nothing installed" \
    [ "$status" != 0 -a -n "$(grep 'neither of the two programs' "$output")" -a ! -e "$apps/Solar System.app" ]
  mv "$scratch/shasum.away" "$path/shasum"
  sed -i '/shasum: command not found/d; /openssl: command not found/d' "$complaints"
  fresh "rosetta"
  piped SHIM_MACHINE=x86_64 -- 01 && status=0 || status=$?
  check "Terminal in Intel mode on Apple Silicon: installs" same_as_zips 01

  # The unpacking tools.
  for n in broken nolinks; do
    fresh "ditto $n"
    piped SHIM_DITTO=$n -- 03 && status=0 || status=$?
    check "ditto $n: unzip takes over, app complete" same_as_zips 03
  done
  mv "$path/ditto" "$scratch/ditto.away"
  fresh "no ditto"
  piped -- 03 && status=0 || status=$?
  check "ditto missing: unzip takes over, app complete" same_as_zips 03
  mv "$scratch/ditto.away" "$path/ditto"
  sed -i '/ditto: command not found/d' "$complaints"

  # Downloads.
  echo "cut $part 30000 1" > "$rules"
  fresh "cut once"
  piped -- 02 && status=0 || status=$?
  check "connection lost once: tries again, app complete" same_as_zips 02
  check "connection lost once: says so" says "Trying again"
  echo "cut $part 30000 99" > "$rules"
  expect_refusal "connection lost every time" "Could not download $part"
  : > "$rules"
  expect_refusal "server gone" "Could not download catalog.txt" DEMOS_BASE_URL=http://127.0.0.1:9
  fresh "no electron"
  piped DEMOS_BASE_ZIP_URL="file://$scratch/nothing.zip" -- 03 && status=0 || status=$?
  check "Electron cannot be downloaded: fails, offers the browser version" [ "$status" != 0 -a -n "$(grep 03-browser "$output")" ]
  check "Electron cannot be downloaded: nothing left behind" tidy
  fresh "wrong electron"
  piped DEMOS_BASE_ZIP_URL="file://$good/SolarSystem-macos-arm64.zip" -- 03 && status=0 || status=$?
  check "wrong Electron file: refused" [ "$status" != 0 -a -n "$(grep 'checksum differs' "$output")" -a ! -e "$apps/Forest FPS.app" ]

  # The exchange of old and new.
  expect_refusal "moving into place fails" "Could not move the app" SHIM_MV=fail-new
  expect_refusal "stopped in the middle of the exchange" "Stopped." SHIM_MV=kill
  fresh "open fails"
  piped SHIM_OPEN_STATUS=1 -- 01 && status=0 || status=$?
  check "macOS does not start the app: says it is installed, exit 1" [ "$status" = 1 -a -n "$(grep 'did not start it' "$output")" ]
  check "macOS does not start the app: it is complete" same_as_zips 01

  # Control-C in the middle of a download.
  echo "slow $part 30000" > "$rules"
  : > "$requests"
  fresh "control c"
  old_app "Forest Warrior.app"
  (cd "$scratch/empty" && exec env -i HOME="$home" PATH=/usr/bin:/bin TMPDIR="$scratch/tmp dir" DEMOS_PATH="$path:$path/next" \
    DEMOS_BASE_URL="$url" SHIM_LOG="$log" SHIM_UNZIP="$SHIM_UNZIP" \
    env --default-signal=INT setsid "$bash_for_install" -s -- 02 < "$installer" > "$output" 2>&1) &
  n=$!
  for _ in $(seq 100); do grep -q "$part" "$requests" && break; sleep 0.1; done
  sleep 0.3
  kill -INT -- "-$n"   # the group of the installer started above
  wait "$n" && status=0 || status=$?
  refuses "Control-C during a download" "Stopped."
  : > "$rules"

  # Damaged folders.
  cp -R "$good" "$scratch/damaged"
  printf 'X' | dd of="$scratch/damaged/$part" bs=1 seek=1000 conv=notrunc status=none
  use "$scratch/damaged"
  expect_refusal "damaged part" "The file $part is not what it should be"
  rm "$scratch/damaged/$part"
  expect_refusal "missing part" "Could not download $part"
  fresh "missing part, own folder"
  old_app "Forest Warrior.app"
  mac -- "$bash_for_install" "$installer" 02 && status=0 || status=$?
  refuses "missing part in the own folder" "The file $part is missing from the folder"
  echo "# newer" >> "$scratch/damaged/catalog.txt"
  expect_refusal "installer and catalog from different versions" "wait ten minutes"

  # From a clone, by relative path, in a folder with spaces.
  use "$good"
  repo="$scratch/My Projects/3d-game-demos"
  mkdir -p "$repo/builds"
  cp -R "$good" "$repo/builds/mac"
  : > "$requests"
  fresh "clone"
  (cd "$repo" && mac -- "$bash_for_install" builds/mac/install.sh 02) && status=0 || status=$?
  check "clone, bash builds/mac/install.sh 02: app complete" same_as_zips 02
  (cd "$repo/builds/mac" && mac -- "$bash_for_install" install.sh 01) && status=0 || status=$?
  check "clone, bash install.sh 01 inside the folder: app complete" same_as_zips 01
  (cd "$repo" && mac -- "$bash_for_install" builds/mac/install.sh 03) && status=0 || status=$?
  check "clone, 03: app complete" same_as_zips 03
  check "clone: nothing of ours was downloaded" [ ! -s "$requests" ]
  check "clone: its files are unchanged" [ "$(listing "$good")" = "$(listing "$repo/builds/mac")" ]
  (cd "$repo/builds/mac" && mac -- "$bash_for_install" -s -- 01 < install.sh) && status=0 || status=$?
  check "pasted line inside a clone: downloads" grep -q catalog.txt "$requests"
  mkdir "$scratch/only the script"
  cp "$installer" "$scratch/only the script/"
  : > "$requests"
  fresh "script alone"
  mac -- "$bash_for_install" "$scratch/only the script/install.sh" 01 && status=0 || status=$?
  check "saved script without the other files: downloads, app complete" bash -c 'exit "$1"' _ \
    "$(same_as_zips 01 > /dev/null && grep -q SolarSystem "$requests" && echo 0 || echo 1)"
  fresh "pattern"
  mac -- "$bash_for_install" "$tools/install.sh" 01 && status=0 || status=$?
  check "the pattern in tools/mac-builds refuses to run" [ "$status" != 0 -a -n "$(grep 'unfinished pattern' "$output")" ]

  # The script itself cut off on its way: every length in the last 130 bytes, and 60 lengths before.
  size="$(stat -c %s "$installer")"
  local cut_bad=0 complete=0 whole_installer="$installer"
  installer="$scratch/cut.sh"
  cp "$complaints" "$scratch/complaints.before"   # cut scripts do have syntax errors
  for n in $(seq $((size - 130)) $((size - 1))) $(seq 1 $((size / 60)) $((size - 131))); do
    head -c "$n" "$whole_installer" > "$installer"
    rm -rf "${scratch:?}/homes/cut of Ann Lee"
    fresh "cut"
    piped -- 01 || true
    if [[ -e "$apps/Solar System.app" ]]; then
      complete=$((complete + 1))
      same_as_zips 01 > /dev/null 2>&1 || cut_bad=$((cut_bad + 1))
    elif [[ -n "$(ls -A "$home")" ]]; then
      cut_bad=$((cut_bad + 1))
    fi
    tidy || cut_bad=$((cut_bad + 1))
  done
  installer="$whole_installer"
  mv "$scratch/complaints.before" "$complaints"
  check "script cut off at 190 places: does nothing, or ($complete times) the whole job" [ "$cut_bad" = 0 ]
}

# shellcheck disable=SC2016  # the other bash expands it
"$bash_for_install" -c 'echo "Installer runs with bash $BASH_VERSION"'
if [[ -n "$builds" ]]; then
  test_finished_folder "$builds"
else
  export MAC_BUILDS_CACHE="$scratch/cache"   # the stand-in for the official Electron zip lies there
  test_script_text
  test_build
  test_installer
fi
cp "$complaints" "$output"
check "no run used an unknown tool, option or variable" [ ! -s "$complaints" ]
echo "$passed checks passed, $failed failed"
[[ "$failed" == 0 ]]
