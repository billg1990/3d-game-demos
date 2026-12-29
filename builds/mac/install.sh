#!/bin/bash
# Installs the 3D game demos on a Mac with Apple Silicon (M1 or newer).
#
#   curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 02
#   bash builds/mac/install.sh 02          (from a copy of the repository on this Mac)
#
# Instead of 02: 01, 02, 03, 03-browser or all. Options: --no-open, --dest <folder>.
#
# What it does: gets the app (from the internet, or from the folder this script lies in), compares its
# checksum, unpacks it in a temporary folder and moves it to "3D Game Demos" in your home folder.
# It never asks for a password and writes nowhere else. To uninstall, drag that folder to the Trash.
#
# Written for the bash 3.2 and the BSD tools that come with macOS; nothing has to be installed first.
# Everything is inside functions and the last line starts them, so half a download of this file does nothing.

set -u
set -o pipefail

BASE_URL='https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac'
CATALOG_SHA256='3d3cc9b1c2d61741ef49d857b5ebeee7872513d53dd44e2456ecc371842552c8'
VERSION='c6b2299d7a (2026-12-29 18:31 UTC)'
FOLDER_NAME='3D Game Demos'

SELF="${BASH_SOURCE[0]:-}"   # empty when the script is fed through a pipe
WORK=''       # temporary folder for downloads and unpacking
HOLD=''       # short-lived folder beside the apps, used while the new app replaces the old one
TARGET=''     # full path of the app being installed
APP=''        # its folder name, for example "Solar System.app"
KEY=''        # the demo being installed
DONE_APPS=''  # what this run has installed so far
FINISHED=0

say() { printf '%s\n' "$*"; }

die() {
  printf '\nPROBLEM: %s\n' "$*" >&2
  exit 1
}

# Runs whenever the script ends, also after Control-C or an error: puts the old app back if the
# exchange was interrupted, and removes the temporary folders.
cleanup() {
  local status=$?
  trap - EXIT
  trap '' HUP INT TERM
  if [ -n "$HOLD" ]; then
    if [ -e "$HOLD/old/$APP" ] && [ ! -e "$TARGET" ] && ! mv "$HOLD/old/$APP" "$TARGET"; then
      say "Your older copy of the app is in this folder: $HOLD/old" >&2
    else
      rm -rf "${HOLD:?}"
    fi
  fi
  if [ -n "$WORK" ]; then rm -rf "${WORK:?}"; fi
  if [ "$FINISHED" != 1 ]; then
    {
      say ""
      say "The installation did not finish. An older copy of the app, if you had one, is still there."
      if [ -n "$DONE_APPS" ]; then say "Installed before the problem:$DONE_APPS"; fi
      if [ "$KEY" = 03 ]; then
        say "You can try the browser version instead: the same line with 03-browser at the end."
      fi
      say "Please copy everything in this window and send it to the agents."
    } >&2
    if [ "$status" = 0 ]; then status=1; fi
  fi
  exit "$status"
}

usage() {
  say "Usage: install.sh <01|02|03|03-browser|all> [--no-open] [--dest <folder>]"
  say "  01 Solar System, 02 Forest Warrior, 03 Forest FPS, 03-browser Forest FPS in the web browser"
}

megabytes() { printf '%s MB' "$((($1 + 999999) / 1000000))"; }

# fetch <address> <file> <bar|quiet>: up to three tries, a stalled connection counts as a failure.
fetch() {
  local try look='-#'
  if [ "$3" = quiet ]; then look='-sS'; fi
  for try in 1 2 3; do
    rm -f "$2"
    if curl -fL "$look" --connect-timeout 20 --speed-limit 1000 --speed-time 60 -o "$2" "$1"; then
      return 0
    fi
    if [ "$try" != 3 ]; then
      say "  The download did not work. Trying again in a moment ..."
      sleep 3
    fi
  done
  return 1
}

# check_sum <file> <expected SHA-256> <name for the message>
check_sum() {
  local got
  got=$(shasum -a 256 < "$1" 2>/dev/null | cut -d ' ' -f 1)
  if [ -z "$got" ]; then got=$(openssl dgst -sha256 -r < "$1" 2>/dev/null | cut -d ' ' -f 1); fi
  if [ -z "$got" ]; then
    die "This Mac has neither of the two programs that can check a download (shasum, openssl)."
  fi
  if [ "$got" != "$2" ]; then
    say "  expected $2" >&2
    say "  got      $got" >&2
    die "The file $3 is not what it should be (its checksum differs), so it is not used." \
      "If new versions were published in the last few minutes, wait ten minutes and try again."
  fi
}

# get_file <name> <SHA-256> <where to put it> <bar|quiet>: from the script's own folder or the internet.
get_file() {
  if [ -n "$LOCAL" ]; then
    if [ ! -f "$LOCAL/$1" ]; then
      die "The file $1 is missing from the folder $LOCAL. Get the newest copy of the repository."
    fi
    cp "$LOCAL/$1" "$3" || die "Could not copy $1 to the temporary folder."
  else
    fetch "$BASE_URL/$1" "$3" "$4" ||
      die "Could not download $1. Is this Mac online? The address was $BASE_URL/$1"
  fi
  check_sum "$3" "$2" "$1"
}

# unpack <zip> <new folder> <number of symbolic links in the zip>: Apple's ditto first; if it is missing,
# fails or loses the links, unzip gets a try.
unpack() {
  local tool links
  for tool in ditto unzip; do
    rm -rf "${2:?}"
    mkdir "$2" || die "Could not create a temporary folder."
    if [ "$tool" = ditto ]; then
      ditto -x -k "$1" "$2" || continue
    else
      say "  (ditto did not unpack it completely, using unzip)"
      unzip -q "$1" -d "$2" || continue
    fi
    links=$(find "$2" -type l | wc -l | tr -d ' ')
    if [ "$links" = "$3" ]; then return 0; fi
    say "  ($tool: $links symbolic links, expected $3)"
  done
  die "Could not unpack the download."
}

# check_space <folder> <needed kilobytes>. DEMOS_FREE_KB replaces the measured number in the tests.
check_space() {
  local free="${DEMOS_FREE_KB:-}"
  if [ -z "$free" ]; then
    free=$(df -Pk "$1" 2>/dev/null | awk 'NR > 1 { for (i = 2; i <= NF; i++) if ($i ~ /^[0-9]+%$/) print $(i - 1) }')
  fi
  case "$free" in '' | *[!0-9]*) return 0 ;; esac   # unreadable answer: carry on, a full disk shows later
  if [ "$free" -lt "$2" ]; then
    die "Not enough free disk space: $(megabytes $(($2 * 1024))) needed," \
      "$(megabytes $((free * 1024))) free. Empty the Trash or remove something, then try again."
  fi
}

# app_processes <helpers|others>: what is running from inside the app at $TARGET, one per line.
# "helpers" prints the process numbers of background servers that an app of ours leaves running on purpose
# (the browser version starts itself again with -serve). "others" prints every other command line.
app_processes() {
  local pid cmd
  ps -axww -o pid= -o command= 2>/dev/null | while read -r pid cmd; do
    case "$cmd" in
      "$TARGET/Contents/MacOS/"*" -serve" | "$TARGET/Contents/MacOS/"*" -serve "*)
        if [ "$1" = helpers ]; then say "$pid"; fi ;;
      "$TARGET/Contents/"*)
        if [ "$1" = others ]; then say "$cmd"; fi ;;
    esac
  done
}

refuse_if_running() {
  if [ -n "$(app_processes others)" ]; then
    die "$APP is running. Quit it (click its window, then press Command-Q) and try again."
  fi
}

# Ends the background server of the older copy, which would otherwise go on showing the old game.
# Only processes whose program lies inside the app that is being replaced, and only by their number.
stop_helpers() {
  local pid pids
  pids=$(app_processes helpers)
  if [ -z "$pids" ]; then return 0; fi
  say "Stopping the background part of the older $APP"
  for pid in $pids; do
    case "$pid" in '' | *[!0-9]*) continue ;; esac
    kill "$pid" 2>/dev/null
  done
  sleep 1
  if [ -n "$(app_processes helpers)" ]; then
    die "The older $APP is still running in the background. Restart the Mac, or open the app" \
      "Activity Monitor, search for \"Forest\", quit what it finds, and try again."
  fi
}

# Puts the finished app $1 in place of an older one. The old app is only moved aside once the new one lies
# complete on the same disk, and it is deleted last.
swap_in() {
  HOLD=$(mktemp -d "$DEST/.installing.XXXXXX") || die "Could not write to the folder $DEST."
  mkdir "$HOLD/new" "$HOLD/old" || die "Could not write to the folder $DEST."
  mv "$1" "$HOLD/new/$APP" || die "Could not move the app to $DEST."
  if [ -e "$TARGET" ] || [ -L "$TARGET" ]; then
    mv "$TARGET" "$HOLD/old/$APP" ||
      die "macOS did not let Terminal replace the older $APP. Drag it from $DEST to the Trash, then try again."
  fi
  mv "$HOLD/new/$APP" "$TARGET" || die "Could not move the app to $DEST."
  if ! rm -rf "${HOLD:?}"; then
    # A folder whose name starts with a dot is invisible in Finder, so give the leftover a visible name.
    if mv "$HOLD" "$DEST/Old copy, please delete ($$)" 2>/dev/null; then
      say "Note: macOS did not let Terminal delete the older copy. It is now in the folder"
      say "  \"Old copy, please delete ($$)\" inside \"$DEST\". Drag that folder to the Trash."
    else
      say "Note: could not delete the older copy in the hidden folder $HOLD"
    fi
  fi
  HOLD=''
}

install_demo() {
  local kind key a b c d e f g need program new
  local title='' file='' sha='' bytes=0 unpacked=0 links=0
  local base_file='' base_url='' base_sha='' base_bytes=0 base_unpacked=0 base_links=0 base_app=''
  KEY=$1
  APP=''
  while IFS='|' read -r kind key a b c d e f g; do
    if [ "$key" != "$KEY" ]; then continue; fi
    case "$kind" in
      demo) title=$a APP=$b file=$c sha=$d bytes=$e unpacked=$f links=$g ;;
      base) base_file=$a base_url=$b base_sha=$c base_bytes=$d base_unpacked=$e base_links=$f base_app=$g ;;
    esac
  done < "$CATALOG"
  case "$APP" in
    '') die "Demo $KEY is not in the list of finished builds yet." ;;
    */* | .*) die "The list of builds names a strange app folder: $APP" ;;
  esac
  TARGET="$DEST/$APP"

  say ""
  say "== $title =="
  refuse_if_running
  need=$(((bytes * 2 + base_bytes + unpacked + base_unpacked) / 1024 + 200000))
  check_space "$WORK" "$need"
  check_space "$DEST" "$need"

  if [ -n "$LOCAL" ]; then say "Reading the app from $LOCAL"; else say "Downloading the app ($(megabytes "$bytes"))"; fi
  : > "$WORK/app.zip" || die "Could not write to the temporary folder."
  # A large app is stored in parts, listed in order. Descriptor 3 keeps the list apart from normal input.
  while IFS='|' read -r kind key a b c <&3; do
    if [ "$kind" != part ] || [ "$key" != "$KEY" ]; then continue; fi
    say "  part $a ($(megabytes "$c"))"
    get_file "$a" "$b" "$WORK/part" bar
    cat "$WORK/part" >> "$WORK/app.zip" || die "Could not join the parts of the download. Is the disk full?"
    rm -f "$WORK/part"
  done 3< "$CATALOG"
  if [ -s "$WORK/app.zip" ]; then
    check_sum "$WORK/app.zip" "$sha" "$file"
  else
    get_file "$file" "$sha" "$WORK/app.zip" bar
  fi
  say "  checksum OK"

  say "Unpacking"
  unpack "$WORK/app.zip" "$WORK/unpacked" "$links"
  new="$WORK/unpacked/$APP"
  if [ -n "$base_file" ]; then
    # This demo runs inside Electron: the official, unchanged program from its own site plus our few files.
    say "Downloading the official Electron program ($(megabytes "$base_bytes"))"
    base_url="${DEMOS_BASE_ZIP_URL:-$base_url}"
    fetch "$base_url" "$WORK/base.zip" bar ||
      die "Could not download $base_file. Is this Mac online? The address was $base_url"
    check_sum "$WORK/base.zip" "$base_sha" "$base_file"
    say "  checksum OK"
    say "Putting the app together"
    unpack "$WORK/base.zip" "$WORK/base" "$base_links"
    if [ ! -d "$WORK/unpacked/Contents" ] || [ ! -d "$WORK/base/$base_app/Contents" ]; then
      die "The downloaded files do not have the expected folders."
    fi
    cp -R "$WORK/unpacked/Contents/." "$WORK/base/$base_app/Contents/" || die "Could not put the app together."
    new="$WORK/base/$APP"
    mv "$WORK/base/$base_app" "$new" || die "Could not rename the app."
  fi

  program=''
  for a in "$new/Contents/MacOS"/*; do
    if [ -f "$a" ] && [ -x "$a" ]; then program=$a; fi
  done
  if [ -z "$program" ] || [ ! -f "$new/Contents/Info.plist" ]; then
    die "The unpacked app is not complete."
  fi
  # Files fetched by a browser carry a "downloaded" mark that makes macOS refuse the app. Usually there is none.
  xattr -dr com.apple.quarantine "$new" > /dev/null 2>&1 || true

  refuse_if_running
  stop_helpers
  swap_in "$new"
  rm -rf "${WORK:?}/app.zip" "${WORK:?}/base.zip" "${WORK:?}/unpacked" "${WORK:?}/base"
  DONE_APPS="$DONE_APPS $APP;"
  say "Installed: $TARGET"
}

main() {
  local want='' open_it=1 machine demos kind key rest demo
  if [ -z "${BASH_VERSION:-}" ]; then say "Please start this script with bash."; exit 1; fi
  # Only the tools that come with macOS, whatever else is installed. (The tests put stand-ins here.)
  PATH="${DEMOS_PATH:-/usr/bin:/bin:/usr/sbin:/sbin}"
  export PATH
  DEST="${HOME:-}/$FOLDER_NAME"
  while [ $# -gt 0 ]; do
    case "$1" in
      1 | 2 | 3) want="0$1" ;;
      01 | 02 | 03 | 03-browser | all) want=$1 ;;
      --no-open) open_it=0 ;;
      --dest)
        if [ $# -lt 2 ] || [ -z "$2" ]; then usage; exit 2; fi
        case "$2" in /*) DEST=$2 ;; *) DEST="$PWD/$2" ;; esac
        shift ;;
      *) say "I do not know \"$1\"."; usage; exit 2 ;;
    esac
    shift
  done
  if [ -z "$want" ]; then usage; exit 2; fi

  trap cleanup EXIT
  trap 'say ""; say "Stopped."; exit 130' HUP INT TERM

  say "3D game demos, installer version $VERSION"
  case "$BASE_URL" in @@*) die "This is the unfinished pattern of the installer. Use the one in builds/mac/." ;; esac
  BASE_URL="${DEMOS_BASE_URL:-$BASE_URL}"
  if [ "$(uname -s)" != Darwin ]; then die "These apps are for a Mac. This computer runs $(uname -s)."; fi
  machine=$(uname -m)
  # A Terminal that runs in Intel mode (Rosetta) says x86_64 on Apple Silicon too; hw.optional.arm64 tells.
  if [ "$machine" != arm64 ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" != 1 ]; then
    die "These apps need a Mac with Apple Silicon (M1 or newer). This Mac has an Intel processor ($machine)."
  fi
  say "macOS $(sw_vers -productVersion 2>/dev/null), $machine"
  if [ "$(id -u)" = 0 ]; then die "Please run this without sudo: no administrator rights are needed."; fi
  case "$DEST" in "/$FOLDER_NAME") die "Your home folder is not known here (HOME is empty). Use --dest <folder>." ;; esac

  LOCAL=''
  if [ -n "$SELF" ] && [ -f "$SELF" ]; then
    LOCAL=$(CDPATH='' cd -- "$(dirname -- "$SELF")" && pwd) || LOCAL=''
    if [ ! -f "$LOCAL/catalog.txt" ]; then LOCAL=''; fi
  fi
  WORK=$(mktemp -d "${TMPDIR:-/tmp}/3d-game-demos.XXXXXX") || die "Could not create a temporary folder."
  mkdir -p "$DEST" || die "Could not create the folder $DEST."
  CATALOG="$WORK/catalog.txt"
  get_file catalog.txt "$CATALOG_SHA256" "$CATALOG" quiet

  demos=$want
  if [ "$want" = all ]; then
    demos=''
    while IFS='|' read -r kind key rest; do
      if [ "$kind" = demo ]; then demos="$demos $key"; fi
    done < "$CATALOG"
  fi
  for demo in $demos; do install_demo "$demo"; done

  say ""
  say "Done. To start a game later: in Finder choose Go > Home, open the folder \"$FOLDER_NAME\" and double-click the game."
  if [ "$DEST" != "${HOME:-}/$FOLDER_NAME" ]; then say "(You chose another folder: $DEST)"; fi
  say "To remove a game, drag it from that folder to the Trash."
  if [ "$open_it" = 1 ] && [ "$want" = all ]; then
    open "$DEST" || say "Finder did not open the folder. It is here: $DEST"
  elif [ "$open_it" = 1 ]; then
    say "Starting $APP now. The first start can take a minute."
    if ! open "$TARGET"; then
      FINISHED=1
      say "PROBLEM: the app is installed, but macOS did not start it. Try a double-click in Finder."
      say "Please copy everything in this window and send it to the agents."
      exit 1
    fi
  fi
  FINISHED=1
}

main ${1+"$@"} < /dev/null
