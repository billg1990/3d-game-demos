# Shipping a Godot game to a Mac from a Linux container

Question: an agent team that has only a Linux container wants to give someone a 3D game for their Mac.
How does it do that, and how much of it can it check?

State on 2026-12-28. Engine: Godot 4.8-stable (commit 6b1d9928d). Steps for the player are in
[run-on-mac.md](run-on-mac.md).

> **Nothing described here has run on a Mac.** The GitHub Actions workflow has been written and partly
> tested on Linux, but it has never run on GitHub. Statements about how macOS behaves are marked
> "general knowledge" unless we measured something. The open points are in [section 6](#6-still-unverified).

## 1. Summary

**Building is solved; proof on a Mac is missing.** One command on Linux turns the project into a signed
`Solar System.app` in about 40 seconds. We can check the file closely and run the game data inside it on
Linux. We cannot show on Linux that macOS accepts the signature or that the game draws with Metal,
Apple's graphics system.

The recommended path:

1. Export on Linux with `tools/export_macos.sh`: both chip types in one app, ad-hoc signed.
2. Let the script check the result (signature, contents, a short run of the game data).
3. Push. GitHub Actions repeats the export and tests the app on a hosted Apple Silicon Mac.
4. Look at that run's frames and warnings. When they are good, publish a release by tag.
5. Until a build exists, run the project from source in the Godot editor.

| Path | What the owner does | Friction | Status |
|---|---|---|---|
| CI build, workflow artifact | Sign in to GitHub, download the zip, allow the app once | Medium; artifacts expire after 30 days | Workflow written, never run |
| CI build, GitHub Release | Download the zip and allow it once, or paste one Terminal line | Low | Release script tested with a stand-in for `gh`; no release exists |
| Run from source in the editor | Install Godot, get the project, import, press Play | Medium, but no build and no warning about an unverified app | Import and start tested on Linux from a clean copy; not on a Mac |
| Local export by agents | Nothing; but the zip stays in the container | No way to hand it over by itself | Works on Linux, both chip variants |
| Agents work on the owner's Mac through Remote Control | Share a folder once | Would give real test results | Not set up |
| Notarized build | Nothing special, the app just opens | None for the player | Not possible without a paid Apple Developer account |
| DMG disk image | Open it, drag the app | Does not remove the warning | Not tried; the usual tools need a Mac |
| Web export | Open a link | Different renderer | Not explored |

## 2. The pipeline as built

Paths are relative to the repository root.

| File | What it does |
|---|---|
| [`demos/01-solar-system/export_presets.cfg`](../export_presets.cfg) | Two presets, `macOS` (universal: Apple Silicon and Intel) and `macOS arm64` |
| [`demos/01-solar-system/tools/export_macos.sh`](../tools/export_macos.sh) | The one command: fetch the template, export, verify, test-run |
| [`demos/01-solar-system/tools/fetch_godot_templates.py`](../tools/fetch_godot_templates.py) | Downloads single files out of Godot's 1.35 GB template package |
| [`demos/01-solar-system/tools/verify_macos_export.py`](../tools/verify_macos_export.py) | Checks the finished zip or app, without Godot and without a Mac |
| [`.github/workflows/demo-01-solar-system-macos.yml`](../../../.github/workflows/demo-01-solar-system-macos.yml) | Export on Linux, test on macOS, release on request |
| [`.github/scripts/install_godot_linux.sh`](../../../.github/scripts/install_godot_linux.sh) | Installs the Godot editor on the runner and checks its SHA-512 |
| [`.github/scripts/macos_verify_app.sh`](../../../.github/scripts/macos_verify_app.sh) | Checks with Apple's own tools: `codesign`, `spctl`, `lipo`, `open` |
| [`.github/scripts/macos_launch_test.py`](../../../.github/scripts/macos_launch_test.py) | Starts the game, records frames, judges the result |
| [`.github/scripts/publish_macos_release.sh`](../../../.github/scripts/publish_macos_release.sh) | Creates or updates the GitHub Release |

### Run it

```
demos/01-solar-system/tools/export_macos.sh                 # universal
demos/01-solar-system/tools/export_macos.sh --arch arm64    # Apple Silicon only, smaller
```

It needs `godot` 4.8 on the PATH (or `GODOT=<path>`) and Python 3. The output is
`demos/01-solar-system/build/macos/SolarSystem-macos-<arch>.zip`, which git ignores. The last line is
`EXPORT OK <path>` and the exit code is 0 only if every check passed. The test run also needs `xvfb-run`
and a software Vulkan driver (`mesa-vulkan-drivers`); without them it prints `SKIPPED`.

### Times and sizes

Measured on 4 shared CPUs. The first two columns are from the project folder with imported assets. The
last is a later version, with the Earth textures added, exported from a clean copy that also had to
import everything.

| | universal | arm64 | universal, clean copy, later |
|---|---|---|---|
| Time including all checks | 32.8 s | 26.6 s | 40.0 s |
| Zip | 85,502,265 bytes | 54,827,041 bytes | 90,509,201 bytes |
| Unpacked | 176,643,898 bytes | 98,113,619 bytes | 181,679,466 bytes |
| Program | 149,260,672 bytes | 70,730,464 bytes | 149,260,672 bytes |
| Game data (`.pck`) | 26,916,020 bytes, 115 files | the same | 31,951,588 bytes, 123 files |
| Verifier | 57 checks ok | 40 checks ok | 57 checks ok |

The engine is most of the size. Our game adds about 32 MB.

According to the exported `Info.plist`, the app needs macOS 13 on Apple Silicon and macOS 11 on Intel.

### Fetching only the needed template

An export needs a prebuilt engine for the target, the "export template". Godot ships all targets in one
1.35 GB file, which is a normal zip. The fetcher reads its table of contents with HTTP Range requests and
then only the wanted entry:

| Download | Size | Time here |
|---|---|---|
| `macos.zip` only | 118 MB | 3.1 s |
| `linux_release.x86_64` only (for the test run) | 30 MB | 2.3 s |
| The whole package | 1,351 MB | 21.4 s |

On this fast connection the time saved is small. The gain in disk space and cache size is larger.

### What the workflow does

| Event | Export on Linux | Test on macOS | Release |
|---|---|---|---|
| Push that touches the demo, this workflow or `.github/scripts/` | yes | yes | no |
| Tag `solar-system-v*` | yes | yes | yes, if both pass |
| Manual run | yes | yes | only with `publish_release` and a valid `release_tag` |

The macOS job runs on `macos-26` (arm64). It does **not** go red when the renderer fails, because the
runner has only a virtual GPU; it writes a warning instead. So a green run does not prove that the game
draws, and a tag can publish a release in that state. Read the "Launch test" annotation and look at the
pictures in the `macos-evidence` artifact.

What was tested without GitHub: `actionlint` and `shellcheck` are clean; the `run:` steps of the export
job passed on a clean copy (export 65 s, project checks 70 s). The package installation, the cache and
GitHub's own actions (checkout, upload, download) were not run. The launch test passed on Linux with the
Linux template; the scripts for Apple's tools ran only against stand-ins.

## 3. Signing without an Apple Developer account

**Ad-hoc signing** seals the app with checksums but names no developer. It shows that the files belong
together, not who made them. We use Godot's built-in signer (`codesign/codesign=1`), which runs on Linux.

### Measured here

Read from the files with our own parser. The comparison is the official Godot editor for macOS, which is
signed with a Developer ID and carries a stapled notarization ticket (`Contents/CodeResources`).

| | Our app | Godot editor |
|---|---|---|
| Kind | ad-hoc | Developer ID, notarized |
| Flags | 0x10002: ad-hoc, hardened runtime | 0x10000: hardened runtime |
| Hashes | SHA-256 and SHA-1 | SHA-256 |
| Identifier | `io.github.billg1990.demos.solarsystem` | `org.godotengine.godot` |
| Team id | none | 6K46PWY5DM |
| Certificate block (CMS) | empty | 9,057 bytes |
| Entitlements (special permissions) | none | 7 |

- Both halves of the universal program are signed, and all hashes match: 17,049 pages for arm64 and
  18,917 for x86_64, plus Info.plist, the resource list and the entitlements.
- Three resource files are sealed: the game data, the icon and the privacy manifest. A change to
  any of them breaks the seal; we tested this with one changed bit in the game data.
- Godot always sets the hardened runtime flag (`editor/export/codesign.cpp`), although Apple requires it
  only for notarization. We expect no effect on a plain GDScript game. Native plugins or .NET need extra
  entitlements; Godot's exporter adds them itself. We did not test that.
- Godot's template already carries a signature before our export touches it. "It has a signature"
  therefore proves nothing; check the identifier and the resource seal.

### Measured on the macOS runner

Nothing yet. The workflow is set up to record `codesign --verify --deep --strict`, the verdict of
Gatekeeper with and without the download mark, and two launches.

### General knowledge, not verified by us

- Apple Silicon refuses to run arm64 code with no signature. An ad-hoc signature is enough to run
  locally.
- Browsers attach the mark `com.apple.quarantine` to downloads, and unpacking passes it on to the app.
  Gatekeeper then blocks an app that is not notarized. The problem is the mark together with the missing
  notarization, not the app itself.

| Situation | What the player sees | Way past it |
|---|---|---|
| macOS 15 and later | "Apple could not verify ..." | Open once, then System Settings > Privacy & Security > Open Anyway |
| macOS 13 and 14 | A similar warning | Right-click > Open > Open |
| Mark removed with `xattr -dr com.apple.quarantine` | No warning | |
| Downloaded with `curl` in Terminal | No warning, there is no mark | |
| Signature broken | "is damaged and can't be opened" | Download again; do not re-zip the app |

## 4. Verification without a Mac

From weakest to strongest. Every rung catches something that the one before misses.

| Rung | Catches | Cannot catch | Cost | State |
|---|---|---|---|---|
| 1. Export exit code and log | Missing template, wrong option; script errors, but only if the log is searched | Anything Godot does not report | 26 s | done |
| 2. Structure and Info.plist | Lost execute permission, wrong id, version or chip type, missing icon | A bad signature | under 1 s, with rungs 3 and 4 | done |
| 3. Signature parser | Any changed, missing or added file; a program with a foreign signature | Whether Apple's tools agree with our reading | see 2 | done |
| 4. Contents of the `.pck` | Missing or damaged assets and scripts, test files shipped by mistake | Code that crashes | see 2 | done |
| 5. Game data with the Linux release template, on software Vulkan | Crashes at start, missing resources, shader errors | The Mac program, Metal, signature, real speed | a few seconds | done |
| 6. Apple's tools on a hosted Mac | A signature that macOS rejects | Rendering | a workflow run | written, not run |
| 7. Launch and frames on a hosted Mac | A program that does not start; perhaps Metal errors | Real GPU, display, trackpad, dialogs | a workflow run | written, not run |
| 8. The owner's Mac | Everything that matters | | the owner's time | not done |

**Why we trust the parser (rung 3).**

- It accepts the official Godot editor, which it was not written for: 31,609 page hashes and 75 sealed
  files match (`verify_macos_export.py <editor zip> --any-app`).
- It rejects damaged copies of our own app: one changed bit in the program or in the game data, an edited
  version number, a lost execute permission, a file added after signing, a removed icon, an exchanged
  program, a truncated zip.
- It also caught a real case. Four Earth textures were added to the project after an export; the check
  then reported that the old zip lacked them.

**What rung 5 showed.** The data from the app ran 120 frames headless and 30 frames with drawing. The last
frame was identical, pixel for pixel, to the same frame of the project run from source. It also caught a
planted crash at start-up that exported without any complaint.

**Run from source, tested on Linux with a clean copy** (no `.godot/` folder):

| Step | Result |
|---|---|
| Start without importing | Script errors (`Identifier "AssetLibrary" not declared`), no game, and still exit code 0 |
| `--headless --import` | 11 s, 31 MB in `.godot/`, no errors or warnings, no source file changed |
| Second import | 4 s |
| Start after the import | Runs, no errors, both headless and with drawing |
| First opening in the graphical editor (45 s, then stopped) | Imports by itself, no errors, and the game then starts; but rewrites `project.godot` and 4 `.import` files |

## 5. What failed or surprised us

**Godot 4.8**

- **Exit code 0 does not mean success.** With a script that does not parse, or an image that cannot be
  imported, the export still ended with 0. The script searches the log for `ERROR` and `WARNING`.
- **Two exports at once destroy each other.** Godot builds every macOS app in `/tmp/<app name>`, ignores
  `TMPDIR`, and does not care that the projects are separate copies. One of our
  exports failed with `Can't open file for writing at path "/tmp/Solar System/..."`, most likely because
  another agent was exporting at that moment. The script now takes
  a lock for the whole machine. On a Mac there is no `flock`, so do not run two exports there.
- **A killed release build loses its log.** It does not flush its output. With the output in a file we got
  0 bytes, and the game's own `godot.log` was also empty. On a terminal, the first line came after 0.03 s.
  The launch test therefore uses a pseudo-terminal, and we ask the owner to start the game from Terminal
  if it crashes, not to send the log file.
- **A release template does not accept a pack by option.** `--main-pack` aborts. The pack must be called
  `<program name>.pck` and lie next to a real copy of the program, not a symbolic link.
- **`--resolution` does not change the size of recorded frames.** `--write-movie` used the project's window
  size, 1600x900.
- **The shader baker does nothing for macOS from Linux.** The zip had the same size with it on or off. The
  engine source explains it: baking needs a real graphics device and Apple's Metal compiler. The first
  start on a Mac may therefore stutter a little.
- **The default signer depends on the machine:** ad-hoc on Linux, Xcode on a Mac. The preset names it.
- **Export options have no descriptions** in the 4.8 class reference. The answers are in the source,
  `platform/macos/export/export_plugin.cpp`.
- **There is no universal macOS editor download in 4.8**, only `arm64` and `x86_64`. Instructions must ask
  for the chip type. Exported games can still be universal.
- **Play is Command+B on a Mac, not F5** (`editor/run/editor_run_bar.cpp`). Most instructions name F5.
- **Metal is for Apple Silicon only.** On an Intel Mac, Godot switches to Vulkan
  (`platform/macos/display_server_macos.mm`), a path nobody here has tested.
- **Opening the project in the editor changes files**, also `project.godot`, where it drops our comments.
  After that, `git pull` can complain; `git restore .` in the demo folder undoes it, together with any
  other uncommitted change there. The Terminal route changes nothing.

**Tools around it**

- **`rcodesign` 0.29.0 cannot check Godot's signature.** It stops with `error with plist DER encoding`, and
  its `verify` reports `CMS error: missing further values`. We suspect the old form in which Godot writes
  empty entitlements, but did not prove it. This is why we wrote a parser.
- **Artifacts lose the execute permission.** `actions/upload-artifact` does not keep Unix permissions
  (general knowledge), so upload the finished zip, never the `.app` folder. With `archive: false` the
  owner gets that zip and not a zip inside a zip. In return, `download-artifact` v8 unpacks any artifact
  that is a zip, unless `skip-decompress: true` is set.
- **A push can be refused because of the workflow file.** GitHub wants an extra permission for files in
  `.github/workflows/` (general knowledge; no push has been tried yet). If that happens, the owner can
  add that one file on the website.
- **Most of the web was blocked** in our container; `github.com` was not. The engine source from there
  answered nearly every question better than the documentation would have.

## 6. Still unverified

To tick off on a hosted runner or a real Mac.

**A workflow run can show**

- [ ] The push with the workflow file is accepted, and the run starts
- [ ] `codesign --verify --deep --strict` accepts the signature made on Linux
- [ ] The program starts on Apple Silicon
- [ ] Metal starts and the frames look like the ones from Linux (the runner's virtual GPU may prevent this)
- [ ] Starting the app through macOS (`open`) works
- [ ] `xattr -dr` removes the mark and leaves the signature valid
- [ ] The artifact is one zip named `SolarSystem-macos-universal.zip`
- [ ] A release can be created, and the download line in [run-on-mac.md](run-on-mac.md) works

**Only the owner's Mac can show**

- [ ] The warnings and buttons match the instructions, on the macOS version in use
- [ ] The `curl` route opens without a warning
- [ ] The game runs smoothly and looks right on the real GPU and Retina display
- [ ] Trackpad, keyboard and window or full-screen behaviour feel right
- [ ] The first start does not stutter badly
- [ ] The editor route works: `Godot.app` opens, Import, Play, Command+B
- [ ] The program path `/Applications/Godot.app/Contents/MacOS/Godot` is right after moving the app there
- [ ] Logs are in `~/Library/Application Support/Godot/app_userdata/Solar System/` (the path is pieced
      together from the engine source and the folder seen on Linux)
- [ ] `brew install --cask godot` works, and which version it installs

**Nice to know**

- [ ] The game runs on an Intel Mac
- [ ] `export_macos.sh` runs on a Mac. It avoids newer shell features, but was not tested with the old
      bash 3.2 and Python 3.9 that Macs come with

## 7. For the next demos

**Reuse**

- The presets and `fetch_godot_templates.py`, for any Godot demo. The fetcher also gets other targets.
- `verify_macos_export.py`. It reads the expected id and version from the project, so it should work for
  other Godot demos; not tried. The app and signature checks hold for any engine (`--any-app`), the `.pck`
  checks only for Godot.
- The shape of the workflow: build on Linux, hand over one zip, judge on a real Mac, release only by tag.
- The habit of breaking a good build on purpose to see whether the checks notice.

**Change**

- **The "latest release" link breaks with the second demo.** GitHub's `releases/latest` means the newest
  release of the whole repository. Once another demo is released, link to the exact tag instead.
- **Require a passed launch test for releases**, once one real run shows that the runner can render.
- **With another engine**, check first whether it can export for macOS from Linux at all, whether it signs
  there, and whether its project can be written without a graphical editor. If it needs a Mac to build,
  move the export job to the macOS runner; the test and release steps can stay.

**Ask the owner once**

- To share a folder on the Mac through Remote Control. Agents could then test on the real machine, which
  would close most of section 6.
- Whether installs without a warning are worth a paid Apple Developer account. For a demo with one player
  they are not.

**Mobile** (general knowledge, not findings): Android apps can be built and signed on Linux, and a phone can
install the file directly. iOS needs a Mac with Xcode for the build, and signing with an Apple account; a
hosted macOS runner could do the build, and handing it to testers needs the paid account. Android is the
easier first mobile target for this setup.
