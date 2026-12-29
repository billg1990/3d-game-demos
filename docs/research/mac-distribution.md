# Bringing agent-made games to a Mac, without a Mac

Status: 29 December 2026, before the first run on the owner's computer. **Nothing described as built here has ever been started
on a Mac.** The only results from one are from 28 December: an older build of demo 01 on a rented (hosted) Mac.

The question: a team of agents works in a Linux container. The player owns a MacBook with Apple Silicon and is not a
developer. How do three games get from here to there, and how much can be checked on the way? Two of the games are made
with the Godot engine; the third is a web page. The player's own instructions are in [run-on-mac.md](../run-on-mac.md),
the commands for agents in [tools/mac-builds](../../tools/mac-builds/README.md). The first round, for demo 01 alone, is
in [its build notes](../../demos/01-solar-system/docs/research-macos-build.md).

**How to read the evidence**

| Label | Meaning |
|---|---|
| **T** | Tested or measured in this repository's Linux container |
| **M** | Measured on a hosted Mac (macOS 26.7.3, virtual Apple M1) on 28 December, with demo 01 only |
| **R** | Not tested. Read in source code or in the files themselves |
| **S** | Not tested. From a web search excerpt of the vendor's own page |
| **K** | General knowledge, not checked. **Everything about how macOS 15 or 26 behaves towards a player is K unless it says M** |

**Terms used below**

- *Signature*: checksums inside a program that let macOS notice changes. *Developer ID*: a signature with a paid Apple
  certificate. *Ad-hoc*: a signature without any name. *Linker-signed*: the simplest ad-hoc form, added by the tool
  that builds the program; it covers the program file and not the app folder around it.
- *Notarization*: Apple scans the app and vouches for it. Needs a Developer ID.
- *Quarantine*: the mark that a browser puts on downloads. *Gatekeeper*: the part of macOS that checks marked apps.
- *Electron*: a ready-made program that contains the browser engine Chromium and shows a web page as an app.
- *Overlay*: our few files, laid over the official Electron app.
- *Pack*: the file with all of a Godot game's data.

## 1. Summary

1. **All three games build into Apple Silicon apps on Linux, with one command, in about five minutes (T).** No Mac, no
   paid account, no CI service.
2. **The player pastes one line into Terminal.** A script downloads the app, compares checksums, unpacks and starts
   it. Files fetched this way carry no quarantine mark, so Gatekeeper should have nothing to say (K; M for a copy of
   demo 01 whose mark had been removed).
3. **The built files lie in the repository itself.** This is the simplest route that needs no decision from the owner. Its price is a
   history that grows by about 236 MB with every full rebuild.
4. **A web game does not need its own Mac toolchain.** Our 14 MB overlay plus the unchanged official Electron
   download make the app, and the player's Mac puts them together. Whether macOS starts the result is the biggest open question.
5. **Without the hosted Mac we lost the two strongest checks.** More Linux checks do not replace them. The next real
   evidence is the owner's first try.

| Path | What the owner does | Friction | Status |
|---|---|---|---|
| **Built files in the repository, one line in Terminal** (chosen) | Paste a line | Low | Works against stand-ins on Linux (T); never on a Mac |
| The same script from a clone | `git clone`, then one line | Medium | The same (T) |
| Zip through the browser | Download, unpack, allow the app in System Settings | Medium; demo 02 comes in parts, demo 03 needs assembling | Not offered |
| Run from source | Install Godot or Node, prepare, start | High | Tested on Linux (T) |
| GitHub Release, Pages, notarized app, agents on the Mac | See section 3 | | Need the owner's decision |

### Numbers of the current build

The final build of 29 December 2026, 18:31 UTC, from commit `c6b2299d7a`. Rounded sizes elsewhere in this document come from it,
except those of apps that we did not ship. The machine was otherwise idle; a rehearsal on a busy one took 7 to 10 minutes.

| Key | App | Stored files | Bytes in the repository | Extra download | Installed bytes | Build time |
|---|---|---|---|---|---|---|
| 01 | Solar System | 1 | 60,895,898 | - | 104,203,883 | 41 s |
| 02 | Forest Warrior | 4 parts | 143,738,247 | - | 187,551,802 | 70 s |
| 03 | Forest FPS | 1 | 14,259,759 | 121,176,633 (Electron) | 287,500,401 | 126 s, together with the next |
| 03-browser | Forest FPS (Browser) | 1 | 16,970,279 | - | 23,162,162 | |
| | All | 7 | 235,864,183 | 121,176,633 | 602,418,248 | 4 min 27 s with tests |

## 2. What changed since demo 01

Demo 01 was built by GitHub Actions, which also lent us a Mac for a few minutes. The owner has since asked for no GitHub
Actions on this repository, because the demos are experiments and should not use up their minutes. GitHub's documentation
says that [standard runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) are free for public repositories (S), but the wish stands and the workflow is
[kept only as a reference](../../demos/01-solar-system/docs/ci-disabled/README.md).

The [first round's ladder of checks](../../demos/01-solar-system/docs/research-macos-build.md#4-verification-without-a-mac),
from weakest to strongest, now looks like this:

| Rung | Demo 01, 28 December | Now |
|---|---|---|
| 1 to 4: export log, structure, signature, contents | yes | yes, stricter, for all apps |
| 5: run the game data with a Linux program | yes | yes; demo 03 in the Linux version of the same Electron |
| 6: Apple's own tools on a hosted Mac | passed | **gone** |
| 7: start the app on a hosted Mac | passed | **gone** |
| 8: the owner's Mac | not done | not done |

What rungs 6 and 7 had taught us, and Linux could not have:

- Apple's `codesign` accepts the signature that Godot makes on Linux, and computes the same fingerprint as our own reader (M).
- The app starts, draws through Metal, Apple's graphics system, and quits cleanly (M).
- **The first start is very slow, the second is not.** In the last workflow run the first picture came after 61.8 s, and
  after 10.1 s when the same copy was started again (M,
  [run 52412123107](https://github.com/billg1990/3d-game-demos/actions/runs/52412123107), read from its annotations).
  This fits the suspicion that the first start compiles graphics code and stores it. It is one measurement on a
  slow virtual machine, and it is why the owner's page asks for both times.

## 3. Getting the files to the Mac

GitHub [warns about files over 50 MiB](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)
in a repository and refuses files over 100 MiB (S). Demo 02 is 144 MB.

| Option | For | Against | Needs from the owner |
|---|---|---|---|
| **Files in the repository on `main`** (chosen) | Works today with the rights the agents have; also works from a clone | Large files must be cut into parts; every full rebuild adds about 236 MB to the history for good; every clone downloads that | Nothing |
| Git LFS (large files stored beside the repository) | Keeps the history small | [Free quota](https://docs.github.com/en/billing/concepts/product-billing/git-lfs) of 10 GiB storage and 10 GiB traffic (S); a clone needs an extra tool; not tried | A yes |
| GitHub Release | Made for this: files up to 2 GiB, no limit on traffic (S); history stays small; works in a browser | Publishing, which needs the owner's explicit yes; browser downloads bring the Gatekeeper warning | A yes |
| GitHub Pages, demo 03 only | A link, nothing to install, no signature question | Makes the game public; browser only; not tried | A yes |
| Build on the Mac by script | No large files; locally built programs are not quarantined (K) | Installs Godot or Node there; more steps that nobody has tested | Patience |
| Agents work on the owner's Mac through Remote Control | **The only option that gives real tests** | Needs the Mac to be on and a folder to be shared. None is shared today (T) | A shared folder |
| Apple Developer ID and notarization | Opens like any other app, however it was downloaded | 99 USD a year (K); no paid services wanted | Money and an account |

**How we keep the cost down.** Workers build into scratch folders. Only final builds from a commit go into `builds/mac/`, once. An
artifact of up to 95 MB is stored whole, a larger one in parts of 45 MB that the installer joins. `build.sh 02`
replaces only one game (144 MB instead of 236).

**When to change the route.** After three more full rebuilds a clone would pass one gigabyte (calculated from about 380 MB with the first builds). A
Release would then be the better home: the address in `tools/mac-builds/config.sh` is the only place that knows where
the files are.

## 4. Quarantine and Gatekeeper

The warning "Apple could not verify ..." needs two things at once: the quarantine mark, and an app that is not
notarized. We cannot change the second without paying. So the route avoids the first: `curl` in Terminal sets no mark
(K), and `git clone` sets none either (K). The installer removes a mark if it finds one.

| Statement | Evidence |
|---|---|
| Demo 01, ad-hoc signed on Linux, starts on Apple Silicon | M |
| After its mark was removed with `xattr -dr com.apple.quarantine`, macOS opened it with `open` | M |
| `spctl --assess` rejects the app with and without the mark, and yet it opens. So `spctl` tells whether an app is notarized, not whether it will start | M |
| Files fetched by `curl` carry no mark | K. The hosted test removed a mark; it did not test a `curl` download |
| Apple Silicon refuses programs without any signature | K |
| On macOS 15 and later the way past the warning is System Settings > Privacy & Security > Open Anyway | S, [Apple](https://support.apple.com/en-au/102445) |
| On macOS 13 and 14 it is right-click > Open | K |
| "is damaged and can't be opened" means a broken signature | K |
| Terminal may need the "App Management" permission to replace an app that is already installed | K |

**Three kinds of signature are in play**, and only the first has been on a Mac:

| App | Signature | Seal over the whole app folder |
|---|---|---|
| Solar System, Forest Warrior | Ad-hoc, by Godot's built-in signer | yes |
| Forest FPS | The official Electron programs, linker-signed; not touched by us | **none** |
| Forest FPS (Browser) | Ad-hoc, by the free tool `rcodesign` on Linux | yes |

## 5. Godot games from Linux (demos 01 and 02)

Demo 01's tools became one pipeline for every Godot demo, in [`tools/mac-builds/godot/`](../../tools/mac-builds/godot).
A new demo needs one block of settings and an `export_presets.cfg`.

- **Builds come from a clean copy of the commit**, imported from nothing as in a fresh clone. This proves that nothing is
  missing from git; the builder stopped, for example, until demo 02's new export settings were committed (T).
- **Nothing changed for demo 01.** Old and new pipeline give the same 40 checks and the same signature fingerprint for the same
  copy (T).
- **Files that Godot cannot import must be named.** Demo 02 reads its ground heights from a plain `.bin` file, which
  reaches the app only through `include_filter="*.bin"`. `.json` files were packed without a filter (T).
- **A game can lose its level and still report success.** Without `map.json` the exported demo 02 starts on an empty
  lawn, with exit code 0 and no error line. Without the height file one ERROR line is the only sign (T). The builder
  now compares the pack with every file that scripts and maps name. It also waits for the line in which the game says that it
  loaded the forest with "0 model files missing".
- **Why demo 02 is 2.4 times the size of demo 01.** The engine is the same 71 MB. Demo 02's pack is 116 MB, of
  which 70 MB are five warriors: an import setting stores their textures uncompressed inside the scenes
  (`gltf/embedded_image_handling=3`), and the zip saves only about 1 % of the pack (T). It was the game team's deliberate choice. If size ever matters,
  start there.
- **A crash that was not the game.** The exported demo 02 died after a few seconds while recording test pictures. The
  cause was a relative path for `--write-movie`: Godot 4.8 looks for that folder inside the game and uses the
  missing folder without checking (R). Demo 01 crashes the same way. With an absolute path there was no crash in 10
  runs, seven of which we stopped well past the crash point (T). Players never use this option.
- **Two exports at once destroy each other,** because Godot stages every Mac app in `/tmp/<app name>`. A machine-wide
  lock prevents it.

The builder makes 53 checks for demo 01 and 57 for demo 02. We broke the project or the app in twelve ways to see
whether the checks notice, and they did. Two weak spots remain: "the picture is not empty" is only a file size, and a file name that a script
puts together from parts is not found.

## 6. A web game as a Mac app (demo 03)

The game is a folder of files that a browser must fetch from a web server; a double-click on `index.html` does not work. The
candidates:

| Candidate | Size | Evidence | Verdict |
|---|---|---|---|
| **Official Electron, put together with our overlay on the Mac** | 14 MB from us, 121 MB from Electron's own page | The same shell was played by a test program on Linux (T) | **Shipped** |
| Complete Electron app, built and signed here | 134 MB as zip, 95 MB as `.tar.xz` | Built and signed with `rcodesign` in 2 s (T) | Works technically; not shipped |
| **Small Go program that serves the game to the player's browser** | 17 MB with the game | Its Linux version is tested; the Mac program is only checked as a file (T) | **Shipped as second chance** |
| Wrapper around the Mac's own web engine (Tauri and similar) | A few MB (K) | Not tried. Building for a Mac needs Apple's SDK (K), and the engine is Safari's, in which this game has never run | Rejected by reasoning |
| "Install Node and run two commands" | None | Tested on Linux (T) | For developers |

**Why the overlay route won**

- **The engine is the tested one.** Chromium is the only browser engine the game has ever run in.
- **Nobody has to trust our copy of a browser.** The installer downloads the pinned official file and compares its
  checksum.
- **The official signatures stay as they are.** The build checks that every official program is byte for byte unchanged. Those
  programs are linker-signed, and their signatures do not cover the app's description file (`Info.plist`), so we may
  replace it (R).
- Nothing over 100 MB enters the repository.

**The risk.** An app folder without a seal and with a changed `Info.plist` should start, as unsealed Electron copies do on every
Electron developer's Mac (K). We could not test it. The Go version exists for the case that it does not.

**The complete app, for the record.** `rcodesign` can sign a nested Mac app on Linux. But it skips Electron's four
helper apps without an error, because their `Info.plist` files lack the entry `CFBundleExecutable`. Add it first (T). We did not ship this app because
of its size, and because nobody could check the nested signature on a Mac.

**Keeping a browser quiet**

- The game promises to use no network. Electron tried to reach `redirector.gvt1.com` anyway. It was the spell checker's word
  list, which only the Linux and Windows versions fetch (R). `spellcheck: false` did not stop it; an empty language list did (T).
- Several switches that are often recommended, such as `disable-background-networking`, do not occur in Electron 45.8.2's Mac
  program (R). Blocking every name lookup works: Chromium's own network log then shows no connection at all (T).

**Two traps**

- **The test tool lied about Esc.** Playwright's Esc key did not release the captured pointer, which looked like a
  serious fault. It skips the step in which Chromium handles Esc. A real key works (T).
- **macOS does not start a running app a second time** (K). A plain server app would do nothing on the second
  double-click. So the Go program starts its server separately, opens the browser and ends. The server stops two
  hours after the last request.

## 7. Godot against a web game in a wrapper

| | Godot (demo 02) | Web game in Electron (demo 03) |
|---|---|---|
| Build on Linux | One export command, official templates | Web build, then packing; more parts of our own |
| Our code for the wrapper | None | About 310 lines, and a second program as fallback |
| Download | 144 MB | 135 MB |
| Installed | 188 MB | 288 MB |
| Fixed cost of the engine | 71 MB program | 271 MB unpacked |
| Signature | Built in, sealed; the same kind was accepted on a Mac (M) | Official programs, no seal; never on a Mac |
| What Linux can test | The game data with another program, slowly drawn | The same shell code, including mouse and keys |
| What Linux cannot test | Metal, the Mac program | Metal, the Mac program, sound |
| First start | Slow on the hosted Mac: about a minute (M, demo 01) | Not known |
| What the player gets | A normal app | A normal app, or simply a link if it were hosted |
| Phones | Android from Linux; iPhone needs a Mac (K) | The page opens, but this game has no touch controls |

**Judged:** for a Mac app, Godot is the straighter road. The web game's real strength is the link, and that is the one route we may
not use yet.

## 8. The installer

[`install.sh`](../../tools/mac-builds/install.sh) runs, untested on its target, on somebody else's computer. The rules we
set for it:

1. **Do nothing on half a download.** All work is in functions, and the last line starts them.
2. **One checksum vouches for everything.** The script contains the checksum of a list, and the list contains those
   of all files.
3. **Never leave the player without a game.** The new app is finished in a temporary folder; the old one is moved aside, put back on any
   failure, and deleted last.
4. **Only tools that every Mac has.** No administrator rights, nothing to install first.
5. **Every error is a sentence** that says what to do, and asks the player to send the text.
6. **Two ways in, one script.** It finds out by itself whether its files lie beside it or must be downloaded.

**How it was tested (T).** Small stand-ins replace the Mac's own programs and refuse any option they do not know. A test web
server cuts connections and damages files. 139 checks pass; they include the script cut off at 190 places. Of 20
faults put in on purpose, 19 were noticed; the last was harmless. One run used the real Electron download. While this note was written,
one of ten runs reported one failure among the 139. It ran beside other test servers, its details were not kept, and nine later
runs in a row were clean. The cause is not known.

**What remains unknown.** It has only run with bash 5.2. Macs have bash 3.2, which could not be downloaded here, so the
build manager read the script line by line against it instead. The stand-ins behave as we believe the real programs behave.

## 9. What only the owner's Mac can answer

In the order in which a failure would stop everything else:

- [ ] The installer runs to its end with the Mac's own bash, `ditto`, `cp`, `df`, `ps` and `shasum`.
- [ ] `raw.githubusercontent.com` delivers the files, and they carry no quarantine mark.
- [ ] macOS starts Solar System and Forest Warrior.
- [ ] macOS starts Forest FPS, with its changed `Info.plist` and no seal.
- [ ] Forest FPS (Browser) starts, opens the browser, and does so again on a second double-click.
- [ ] The games draw correctly through Metal, on a Retina display and in full screen.
- [ ] First and second start time of each.
- [ ] Frame rates: demo 03's benchmark, demo 02's numbers on three levels, demo 01's from Terminal.
- [ ] Trackpad, mouse capture, Esc, the Command shortcuts.
- [ ] Demo 03's sound, and the game in Safari.
- [ ] Installing a second time over the first copy, with and without a running game.
- [ ] The warnings and buttons after a browser download match our description.
- [ ] Settings and logs lie where [run-on-mac.md](../run-on-mac.md#6-if-something-goes-wrong) says.

**What would change the picture**

- **A folder shared through Remote Control.** Agents could work through most of this list themselves. This is the most
  useful single step.
- **A yes to a Release or to Pages.** It would end the growth of the repository, and give demo 03 a plain link.
- **A hosted Mac again.** Rungs 6 and 7 would return for all three games. It is off because the owner wants it off.

## 10. For the next demo

```
tools/mac-builds/build.sh all                                    # what is committed, into builds/mac/
tools/mac-builds/build.sh 02 --source worktree --out <folder>    # try out uncommitted files
tools/mac-builds/tests/run_tests.sh                              # test the installer
```

- **A Godot game:** add a block to `demo_settings()` in `build_godot_demo.sh` and an `export_presets.cfg` with the preset "macOS arm64".
  Commit every `.import` file with its asset. Name raw files in `include_filter`. Let the game print one line when the
  first picture is drawn and one when the level is loaded.
- **A web game:** copy the shell in `demos/03-forest-fps/mac/`. Keep all addresses in the page relative. Ask early
  what the page does when the network is closed.
- **Another engine:** find out first whether it can export for macOS from Linux, and what signs the result.
  `verify_macos_export.py --any-app` checks the structure and signature of any Mac app.
- **For all:** give the player a key or a button that shows the speed. Demo 01 has none, and its frame rate must be read
  in Terminal.
- **Break a good build on purpose** before trusting a check. The most instructive failures here ended with exit code 0.
- **Get one run on the real computer in the first hour.** Three demos have been finished without it.
