#!/usr/bin/env bash
# Stand-in for tools/mac-builds/build_demo03.sh: --source <mode> --out <folder>
exec python3 -I "$(dirname "$0")/make.py" 03 "$2" "$4"
