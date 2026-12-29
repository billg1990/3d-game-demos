#!/usr/bin/env bash
# Rebuild the route C baselines: build_all.sh WORKDIR   (WORKDIR outside the repo; about 65 MB of downloads on first run)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; work="${1:?usage: build_all.sh WORKDIR}"; py="${PY:-/opt/venvs/asset-pipeline/bin/python}"
mkdir -p "$work"; work="$(cd "$work" && pwd)"
"$py" -I "$here/fetch_sources.py" "$work/src"
"$py" -I "$here/build_kaykit.py" --src "$work/src/Knight.glb" --out "$work/out"
"$py" -I "$here/build_quaternius.py" --src "$work/src" --out "$work/out"
sha256sum "$work"/out/*.glb
