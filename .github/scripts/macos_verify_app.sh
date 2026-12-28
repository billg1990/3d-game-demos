#!/usr/bin/env bash
# Checks an exported macOS app with Apple's own tools, on a macOS CI runner. One stage per call, so
# that each stage is its own workflow step and one failure does not hide the others.
#
#   macos_verify_app.sh <stage>
#
# Stages, in the order the workflow runs them:
#   machine      print the macOS version, chip and GPU of the runner
#   unpack       unpack $APP_ZIP the way Finder does, into two separate copies
#   static       architectures, file type, Info.plist
#   signature    codesign --verify; the real answer to "is the signature made on Linux valid?"
#   gatekeeper   what macOS says about the app without and with a browser's quarantine mark
#   doubleclick  start the app through LaunchServices, as a double-click does, and take pictures
#   resign       only when `signature` failed: sign again on this Mac and pack a second zip
#   crashes      copy crash reports, if there are any, to the evidence
#
# Environment: APP_ZIP    the zip made by export_macos.sh
#              WORK       scratch folder; `unpack` creates $WORK/app and $WORK/quarantine
#              EVIDENCE   folder for logs and pictures (uploaded as an artifact)
# Key facts are written twice: to the job summary (for people) and as annotations, because
# annotations can be read through the REST API when logs cannot.
#
# Runs with the bash 3.2 and BSD tools that come with macOS.
set -uo pipefail

: "${APP_ZIP:?}" "${WORK:?}" "${EVIDENCE:?}"
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"
mkdir -p "$WORK" "$EVIDENCE"

# note <notice|warning|error> <title> <message>: one annotation and one line in the summary
note() {
	printf '::%s title=%s::%s\n' "$1" "$2" \
		"$(printf '%s\n' "$3" | sed 's/%/%25/g' | awk 'NR > 1 { printf "%%0A" } { printf "%s", $0 }')"
	printf -- '- **%s** (%s): %s\n' "$2" "$1" \
		"$(printf '%s\n' "$3" | awk 'NR > 1 { printf "<br>" } { printf "%s", $0 }')" >>"$SUMMARY"
}

# details <title> <file>: a folded block in the summary with the whole file
details() {
	# shellcheck disable=SC2016  # the backticks are Markdown
	printf '\n<details><summary>%s</summary>\n\n```\n%s\n```\n\n</details>\n\n' "$1" "$(cat "$2")" >>"$SUMMARY"
}

# find_app <folder>: the single .app in it
find_app() {
	local apps
	apps="$(find "$1" -maxdepth 1 -name '*.app' -type d 2>/dev/null)"
	if [[ -z "$apps" || "$(printf '%s\n' "$apps" | wc -l)" -ne 1 ]]; then
		echo "expected exactly one .app in $1, found: ${apps:-none}" >&2
		return 1
	fi
	printf '%s\n' "$apps"
}

# program_of <app>: the main executable, named by Info.plist
program_of() {
	printf '%s/Contents/MacOS/%s\n' "$1" "$(plutil -extract CFBundleExecutable raw -o - "$1/Contents/Info.plist")"
}

stage_machine() {
	local display
	{
		sw_vers
		echo "machine: $(uname -m), $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) CPUs"
		system_profiler SPDisplaysDataType
	} >"$EVIDENCE/machine.txt" 2>&1
	cat "$EVIDENCE/machine.txt"
	# The hosted runner printed nothing here in the first run; the launch test names the GPU instead.
	display="$(grep -E 'Chipset Model|Metal|Resolution' "$EVIDENCE/machine.txt" | sed 's/^ *//')"
	note notice "Runner" "macOS $(sw_vers -productVersion) ($(sw_vers -buildVersion)), $(uname -m), $(sysctl -n machdep.cpu.brand_string)
${display:-system_profiler names no display}"
	details "Runner hardware" "$EVIDENCE/machine.txt"
}

stage_unpack() {
	local copy
	for copy in app quarantine; do
		rm -rf "${WORK:?}/$copy"
		mkdir -p "$WORK/$copy"
		ditto -x -k "$APP_ZIP" "$WORK/$copy" || { note error "Unpack" "ditto cannot unpack the zip"; return 1; }
		find_app "$WORK/$copy" || { note error "Unpack" "no single .app in the zip"; return 1; }
	done
	note notice "App zip" "$(basename "$APP_ZIP"): $(($(wc -c <"$APP_ZIP") / 1000000)) MB, SHA-256 $(shasum -a 256 "$APP_ZIP" | cut -d ' ' -f 1)"
}

stage_static() {
	local app program plist archs failed=0
	app="$(find_app "$WORK/app")" || return 1
	plist="$app/Contents/Info.plist"
	program="$(program_of "$app")"
	archs="$(lipo -archs "$program")" || failed=1
	{
		file "$program"
		ls -l "$program"
		plutil -lint "$plist" || failed=1
		plutil -p "$plist"
	} >"$EVIDENCE/static.txt" 2>&1
	cat "$EVIDENCE/static.txt"
	[[ -x "$program" ]] || { echo "the program has no execute permission"; failed=1; }
	[[ " $archs " == *" arm64 "* ]] || { echo "no arm64 code"; failed=1; }
	if [[ $failed -eq 0 ]]; then
		note notice "Bundle" "Architectures: $archs. Info.plist is valid, program is executable."
	else
		note error "Bundle" "Static checks failed. Architectures: ${archs:-unknown}. $(plutil -lint "$plist" 2>&1)"
	fi
	details "Program and Info.plist" "$EVIDENCE/static.txt"
	return $failed
}

stage_signature() {
	local app code facts
	app="$(find_app "$WORK/app")" || return 1
	codesign --verify --deep --strict --verbose=4 "$app" >"$EVIDENCE/codesign-verify.txt" 2>&1
	code=$?
	codesign -dvvv --entitlements - "$app" >"$EVIDENCE/codesign-details.txt" 2>&1
	cat "$EVIDENCE/codesign-verify.txt" "$EVIDENCE/codesign-details.txt"
	facts="$(grep -E '^(Identifier|Signature|TeamIdentifier|CodeDirectory)' "$EVIDENCE/codesign-details.txt")"
	if [[ $code -eq 0 ]]; then
		note notice "codesign VALID" "Apple's codesign accepts the signature that Godot made on Linux.
$facts"
	else
		note error "codesign REJECTED" "codesign --verify gave exit code $code: $(tail -n 5 "$EVIDENCE/codesign-verify.txt")
$facts"
	fi
	details "codesign --verify" "$EVIDENCE/codesign-verify.txt"
	details "codesign -dvvv" "$EVIDENCE/codesign-details.txt"
	return $code
}

# assess <app>: Gatekeeper's verdict on one line
assess() {
	local text code
	text="$(spctl --assess --type execute -vv "$1" 2>&1)"
	code=$?
	printf 'exit code %d: %s\n' "$code" "$(printf '%s' "$text" | sed "s#$WORK/##g" | tr '\n' ' ')"
}

# Uses its own copy of the app, so nothing here can disturb the launch test.
stage_gatekeeper() {
	local app before marked after left again
	app="$(find_app "$WORK/quarantine")" || return 1
	before="$(assess "$app")"
	# The same mark that a browser download gets, on every file, as Archive Utility leaves it.
	xattr -r -w com.apple.quarantine "0083;$(printf '%x' "$(date +%s)");Safari;" "$app"
	marked="$(xattr -r "$app" | grep -c com.apple.quarantine)"
	after="$(assess "$app")"
	# The command from our instructions for the owner; test that it does what we say.
	xattr -dr com.apple.quarantine "$app"
	left="$(xattr -r "$app" | grep -c com.apple.quarantine)"
	if codesign --verify --deep --strict "$app"; then again="still valid"; else again="BROKEN"; fi
	{
		spctl --status 2>&1
		echo "without quarantine: $before"
		echo "with quarantine ($marked files marked): $after"
		echo "after 'xattr -dr com.apple.quarantine': $left marks left, signature $again"
	} >"$EVIDENCE/gatekeeper.txt"
	cat "$EVIDENCE/gatekeeper.txt"
	note notice "Gatekeeper" "$(cat "$EVIDENCE/gatekeeper.txt")
A rejection is expected here: the app is not notarized."
	[[ "$left" -eq 0 && "$again" == "still valid" ]]
}

# Starts the copy whose quarantine mark was added and removed again, like the owner's would be.
# A picture every 10 s, because the start alone can take a minute on a runner (63 s to the first frame
# in the first run), and the game's log cannot tell us when it began to draw: it arrives only at exit.
# Expect the first pictures to show no game; the last ones should.
stage_doubleclick() {
	local app opener started=$SECONDS seconds=0 next=10 stopped="" code picture pictures=0 screen="" log="$EVIDENCE/doubleclick.log"
	app="$(find_app "$WORK/quarantine")" || return 1
	: >"$log"
	open -n -W --stdout "$log" --stderr "$log" "$app" --args --quit-after 1200 &
	opener=$!
	while kill -0 "$opener" 2>/dev/null; do
		sleep 1
		seconds=$((SECONDS - started))
		if [[ $seconds -ge $next ]]; then
			next=$((next + 10))
			picture="$EVIDENCE/doubleclick-$(printf '%03d' "$seconds")s.png"
			screencapture -x "$picture" && pictures=$((pictures + 1))
			[[ -n "$screen" ]] || screen="$(sips -g pixelWidth -g pixelHeight "$picture" 2>/dev/null |
				awk '/pixel/ { printf "%s%s", sep, $2; sep = "x" }')"
		fi
		if [[ $seconds -ge 180 && -z "$stopped" ]]; then
			stopped=", stopped by the time limit"
			pkill -f "$app/Contents/MacOS/"
			sleep 3
			kill "$opener" 2>/dev/null
		fi
	done
	wait "$opener"
	code=$?
	seconds=$((SECONDS - started))
	cat "$log"
	if [[ $code -eq 0 && -z "$stopped" ]] && grep -q 'Using Device' "$log"; then
		note notice "Double-click launch OK" "open exit code $code after $seconds s. $(grep -m 1 'Using Device' "$log")
$(grep -m 1 'first frame rendered' "$log")
Screen ${screen:-unknown}, $pictures pictures, one every 10 s. Nobody has looked at them: open the evidence artifact."
		return 0
	fi
	note warning "Double-click launch NOT CONFIRMED" "open exit code $code after $seconds s$stopped. Log: $(tail -n 5 "$log")"
	return 1
}

stage_resign() {
	local app zip="$WORK/SolarSystem-macos-universal-resigned.zip"
	app="$(find_app "$WORK/app")" || return 1
	if codesign --force --deep --sign - "$app" && codesign --verify --deep --strict --verbose=4 "$app"; then
		rm -f "$zip"
		ditto -c -k --keepParent "$app" "$zip" || return 1
		note warning "RE-SIGNED COPY" "Do not use the normal zip of this run: its signature is not valid. Use the artifact $(basename "$zip"), signed again on this Mac."
	else
		note error "Re-signing failed" "codesign could not sign the app on the runner either."
		return 1
	fi
}

stage_crashes() {
	local report found=0
	for report in "$HOME/Library/Logs/DiagnosticReports/Solar System"*; do
		[[ -f "$report" ]] || continue
		cp "$report" "$EVIDENCE/" && found=$((found + 1))
	done
	echo "crash reports: $found"
	[[ $found -eq 0 ]] || note warning "Crash reports" "$found crash report(s) are in the evidence artifact."
}

case "${1:-}" in
	machine | unpack | static | signature | gatekeeper | doubleclick | resign | crashes) "stage_$1" ;;
	*)
		sed -n '2,26p' "${BASH_SOURCE[0]}"
		exit 2
		;;
esac
