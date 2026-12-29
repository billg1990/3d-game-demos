#!/usr/bin/env bash
# Installs the Linux build of the Godot editor for CI, checked against the release's SHA-512 list.
#
#   install_godot_linux.sh <release tag, e.g. 4.8-stable> <folder>
#
# Creates <folder>/godot. Does nothing when it is already there (restored from the cache).
set -euo pipefail

VERSION="${1:?release tag, e.g. 4.8-stable}"
DEST="${2:?destination folder}"
NAME="Godot_v${VERSION}_linux.x86_64"
URL="https://github.com/godotengine/godot/releases/download/${VERSION}"

if [[ ! -x "$DEST/godot" ]]; then
	TMP="$(mktemp -d)"
	trap 'rm -rf "$TMP"' EXIT
	cd "$TMP"
	curl -fsSL --retry 3 -O "$URL/$NAME.zip" -O "$URL/SHA512-SUMS.txt"
	# awk instead of grep, so that the name must match exactly; no match gives an empty list, which fails
	awk -v name="$NAME.zip" '$2 == name' SHA512-SUMS.txt | sha512sum -c -
	unzip -q "$NAME.zip"
	mkdir -p "$DEST"
	install -m 755 "$NAME" "$DEST/godot"
fi
"$DEST/godot" --version
