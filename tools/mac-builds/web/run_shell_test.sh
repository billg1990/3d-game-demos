#!/usr/bin/env bash
# Plays demo 03 inside the shell that the Mac app uses, on Linux Electron with software drawing.
#
#   run_shell_test.sh <electron-linux-x64.zip> <overlay.zip> <new work folder> <folder with node_modules/playwright>
#
# The program folder is the official Linux download; resources/app comes from the overlay, byte for byte. Everything a
# test needs (no sandbox, software drawing, remote control) is on the command line only. Leaves pictures and logs in
# the work folder. Prints "ok", "SKIPPED" and "FAIL" lines; exit code 1 after a failure.
set -euo pipefail
(($# == 4)) || { sed -n '2,/^set /{/^set /!s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"; exit 2; }
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
electron_zip=$1 overlay=$2 work=$3 modules=$4

if ! command -v xvfb-run >/dev/null || [[ $(uname -sm) != 'Linux x86_64' ]]; then
  echo 'SKIPPED the game in the real shell: needs xvfb-run on Linux x86_64'
  exit 0
fi

mkdir "$work" "$work/program" "$work/overlay"
unzip -q "$electron_zip" -d "$work/program"
unzip -q "$overlay" -d "$work/overlay"
cp -R "$work/overlay/Contents/Resources/app" "$work/program/resources/app"
[[ -f $work/program/resources/default_app.asar ]] || { echo 'FAIL    default_app.asar is missing in the download'; exit 1; }

code=0
timeout 900 xvfb-run -a -s '-screen 0 1600x1000x24' node "$here/shell_test.mjs" "$work" "$modules" 2>"$work/stderr.txt" || code=$?
if ((code)); then
  ((code == 124)) && echo 'FAIL    the test took longer than 15 minutes'
  echo "FAIL    the game in the real shell (exit code $code); see $work/stderr.txt and $work/program.log"
  tail -n 15 "$work/stderr.txt"
  exit 1
fi
