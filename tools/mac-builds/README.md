# Mac builds: from this Linux container to the owner's Mac

For agents and whoever commits. The owner's page is `docs/run-on-mac.md`; reasons and measurements are in
`docs/research/mac-distribution.md`.

There is no CI and no Mac here. Apps for Apple Silicon are built on Linux, stored in `builds/mac/` on `main`, and
fetched by the owner with one line in Terminal. Nothing here was ever run on a Mac.

| File | What it does |
|---|---|
| `config.sh` | Repository, branch (`BUILDS_REF`), folder names, size limits. The only place that knows the address |
| `build.sh` | The one command: runs the builders, collects their results into one folder, tests that folder |
| `build_godot_demo.sh`, `godot/` | Builder of demos 01 and 02 |
| `build_demo03.sh`, `web/` | Builder of demo 03: the files laid over the official Electron app, and the browser version |
| `install.sh` | Pattern of the installer for the Mac. `build.sh` fills in address, version and catalog checksum |
| `tests/` | Tests of `install.sh` and `build.sh` with stand-ins for the macOS programs |

## Commands

```
tools/mac-builds/build.sh all                                    # build what is committed, into builds/mac/
tools/mac-builds/build.sh 02                                     # only demo 02; the others stay as they are
tools/mac-builds/build.sh all --source worktree --out <folder>   # try out uncommitted files; never commit the result
tools/mac-builds/tests/run_tests.sh                              # every test case, on stand-ins (20-60 seconds)
tools/mac-builds/tests/run_tests.sh --builds <folder>            # install everything from a finished folder and compare
```

`build.sh` ends with `BUILDS OK <folder>`. If anything fails before that, the output folder is as it was.

## Publishing

`builds/mac/` is committed on `main` and is not git-ignored. Every published rebuild adds the size of the changed
artifacts to the history for good, so commit only final builds from `--source HEAD`:

```
tools/mac-builds/build.sh all
(cd builds/mac && shasum -a 256 -c SHA256SUMS)
git add builds/mac
git diff --cached --stat        # only builds/mac/**, no file over 95 MB
git commit
git push origin main
```

Then check the published copy from here with the pasted line's own address (the first command must print nothing):

```
. tools/mac-builds/config.sh
curl -fsSL "$BUILDS_BASE_URL/install.sh" | diff - builds/mac/install.sh
curl -fsSL "$BUILDS_BASE_URL/SHA256SUMS" | diff - builds/mac/SHA256SUMS
```

GitHub may serve old files for some minutes after a push. An installer that meets a catalog of another version
refuses it and says to wait ten minutes.

To use another branch, change `BUILDS_REF` in `config.sh` and rebuild (the address is written into `install.sh`).

## How the pieces fit

1. A builder gets `--source` and `--out`, writes its artifact and `<artifact>.build.json` beside it, and prints
   `BUILD OK <paths>` as its last line. `build.sh` stops if the last line, the checksum, the size, a needed field or
   a path inside the zip is wrong.
2. An artifact over 95 MB is cut into parts of 45 MB (`.part01`, ...), because GitHub refuses files over 100 MB.
3. `build.sh` writes:
   - `catalog.txt`, one line per app, part and external file, fields separated by `|` (its first lines explain them);
   - `install.sh`, with the SHA-256 of `catalog.txt` written into it, so that one script vouches for everything;
   - `SHA256SUMS`, `BUILD-INFO.json` (all facts of the builders) and a `README.md` for the folder.
4. On the Mac the installer runs in one of two ways. It finds out by itself: if it is a file with `catalog.txt`
   beside it, it takes the artifacts from that folder, otherwise it downloads them.
   - `curl -fsSL <address>/install.sh | bash -s -- 02`
   - `bash builds/mac/install.sh 02` in a clone
   Demo 03 downloads the official Electron program in both cases (its address and checksum are in the catalog).
5. It unpacks in a temporary folder and moves the finished app to `~/3D Game Demos/`. An older copy is moved aside
   first, put back if anything goes wrong, and deleted last.
6. It refuses to replace an app that is running. One exception: the browser version of demo 03 leaves a small
   server running for two hours on purpose (its own program, started with `-serve`). The installer ends that
   process, and only that one, by its process number, so that a reinstall is not blocked for two hours.
7. Checksums are computed with `shasum`; if a Mac has none, with `openssl`; with neither it stops.

## Rules for changing `install.sh`

- Only what a fresh macOS has: bash 3.2 and BSD tools. No arrays, no `[[ ]]`, no `case` inside `$( )`, plain ASCII.
- A new tool must be added to the list in `tests/run_tests.sh`, which is a decision: does every Mac have it, and does
  the BSD version understand the options? (`kill` is part of bash. `openssl` is linked only in the one test that
  takes `shasum` away.)
- Everything stays inside functions, with `main` on the last line. A script cut off on its way must do nothing.
- After a change run the tests, then break the changed line on purpose and see that a test fails.
- Variables for tests only: `DEMOS_BASE_URL`, `DEMOS_BASE_ZIP_URL`, `DEMOS_FREE_KB`, `DEMOS_PATH`.

## A new container needs

- For `build.sh` and the tests: bash 5, python 3.11 or newer, git, curl, unzip, `shasum` (perl), coreutils, setsid.
  The tests use a port of 8050-8059 on 127.0.0.1.
- For the builders: see the head of each builder (Godot with macOS export templates, node, go, ...).
- Downloads of the builders are kept in `${MAC_BUILDS_CACHE:-~/.cache/3d-game-demos/mac-builds}`. `build.sh` and
  the tests look there for the official Electron zip by size and checksum.

## Known limits

- **Not run with bash 3.2.** None was available here; the rules above, a text check and `shellcheck` stand in for it,
  and the Build manager read the script line by line against bash 3.2 and the BSD tools (29 Dec 2026).
  With one at hand: `INSTALL_BASH=/path/to/bash-3.2 tools/mac-builds/tests/run_tests.sh`. On a Mac `/bin/bash` is one.
- The tests use stand-ins for `ditto`, `xattr`, `open`, `uname`, `sysctl`, `sw_vers`, `id`, `df`, `ps`, `wc`, `mktemp`,
  `cp`, `mv` and `sleep`, written from knowledge of the real ones. How the real ones behave shows only on a Mac.
- Whether macOS starts the apps is outside these tests altogether.
- Apple Silicon only.
