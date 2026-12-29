#!/usr/bin/env bash
# Stand-in for tools/mac-builds/build_godot_demo.sh: <01|02> --source <mode> --out <folder>
exec python3 -I "$(dirname "$0")/make.py" "$1" "$3" "$5"
