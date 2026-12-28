#!/usr/bin/env bash
# Creates a GitHub Release with the verified app zip, or replaces the zip of an existing release.
# Only the `release` job of the workflow calls this.
#
#   publish_macos_release.sh <zip>
#
# Environment: RELEASE_TAG       tag of the release, solar-system-v...; created if it does not exist
#              EXPECTED_SHA256   hash of the zip that the export job made and the macOS job checked
#              GH_TOKEN, GH_REPO, GITHUB_SHA, GITHUB_STEP_SUMMARY   as usual in GitHub Actions
set -euo pipefail

ZIP="${1:?zip file}"
NAME="$(basename "$ZIP")"
: "${RELEASE_TAG:?}" "${EXPECTED_SHA256:?}" "${GH_REPO:?}" "${GITHUB_SHA:?}"

if [[ ! "$RELEASE_TAG" =~ ^solar-system-v[0-9A-Za-z._-]+$ ]]; then
	echo "::error title=Release::The tag must look like solar-system-v0.1.0"
	exit 1
fi
echo "$EXPECTED_SHA256  $ZIP" | sha256sum -c -

NOTES="$(mktemp)"
trap 'rm -f "$NOTES"' EXIT
cat >"$NOTES" <<NOTES_END
Solar System is a small simulation game: fly a camera through a living Solar System. This is the Mac app, built from commit ${GITHUB_SHA} and checked on a GitHub macOS runner before publishing.

**Needs** macOS 13 or later on Apple Silicon (M1 or newer), or macOS 11 or later on an Intel Mac.

The app is not notarized by Apple, because this project has no Apple Developer account. macOS therefore blocks a copy downloaded with a browser until you allow it. Use any one of these three ways.

**1. Terminal, no warning at all.** Paste this into the Terminal app. It downloads, unpacks and opens the game in your home folder:

\`\`\`
cd ~ && curl -fL -o ${NAME} https://github.com/${GH_REPO}/releases/download/${RELEASE_TAG}/${NAME} && rm -rf "Solar System.app" && ditto -x -k ${NAME} . && open "Solar System.app"
\`\`\`

**2. Browser, then System Settings.** Download \`${NAME}\` below and double-click it to unpack. Open the app once and close the warning. Then go to System Settings > Privacy & Security, scroll down, and click "Open Anyway". (On macOS 14 and earlier: right-click the app, choose Open, then Open again.)

**3. Browser, then one command.** Download and unpack as above, then remove the download mark in Terminal and open the app as usual:

\`\`\`
xattr -dr com.apple.quarantine ~/Downloads/"Solar System.app"
\`\`\`

SHA-256 of the zip: \`${EXPECTED_SHA256}\`
NOTES_END

if gh release view "$RELEASE_TAG" >/dev/null 2>&1; then
	gh release upload "$RELEASE_TAG" "$ZIP" --clobber
	gh release edit "$RELEASE_TAG" --notes-file "$NOTES"
else
	gh release create "$RELEASE_TAG" "$ZIP" --target "$GITHUB_SHA" \
		--title "Solar System for macOS (${RELEASE_TAG#solar-system-})" --notes-file "$NOTES"
fi
LINK="https://github.com/${GH_REPO}/releases/tag/${RELEASE_TAG}"
echo "::notice title=Release published::$LINK"
echo "Release published: $LINK" >>"${GITHUB_STEP_SUMMARY:-/dev/null}"
