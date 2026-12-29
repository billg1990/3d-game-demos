# Mac builds of the demos

Apps for a Mac with Apple Silicon, built on Linux by `tools/mac-builds/build.sh`, version c6b2299d7a (2026-12-29 18:31 UTC).
Generated files: do not edit them here. **We had no Mac to start any of these apps on.**

## Install

Open the app Terminal, paste one line, press Return:

```
curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 01
curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 02
curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 03
curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 03-browser
curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- all
```

Or, from a copy of this repository on the Mac (`git clone`), in its folder:

```
bash builds/mac/install.sh 01
```

The apps go to the folder `3D Game Demos` in your home folder. To remove one, drag it to the Trash.

## Files

| Key | App | File | Size | Download in all | Source | Built (UTC) |
|---|---|---|---|---|---|---|
| 01 | Solar System.app | `SolarSystem-macos-arm64.zip` | 60.9 MB | 60.9 MB | commit `c6b2299d7a` | 2026-12-29T18:28:27Z |
| 02 | Forest Warrior.app | `ForestWarrior-macos-arm64.zip` in 4 parts | 143.7 MB | 143.7 MB | commit `c6b2299d7a` | 2026-12-29T18:29:37Z |
| 03 | Forest FPS.app | `ForestFPS-electron-overlay.zip` | 14.3 MB | 135.4 MB | commit `c6b2299d7a` | 2026-12-29T18:31:42Z |
| 03-browser | Forest FPS (Browser).app | `ForestFPS-Browser-macos-arm64.zip` | 17.0 MB | 17.0 MB | commit `c6b2299d7a` | 2026-12-29T18:31:42Z |

- `install.sh`: the installer; `catalog.txt`: its list of files, sizes and checksums.
- `SHA256SUMS`: check with `shasum -a 256 -c SHA256SUMS`. `BUILD-INFO.json`: everything the builders recorded.
- SHA-256 of `SolarSystem-macos-arm64.zip`: `34a3d11f37fc842b9765f2d337bc6dde7eaf6d9bcd4a7f1e8d7865d575522595`
- SHA-256 of `ForestWarrior-macos-arm64.zip`: `74c12ae17ed9a4cdbe40f98d4e96ec1b1445cba83bd80369663ebd2053e8c4a1` (joined: `cat ForestWarrior-macos-arm64.zip.part* > ForestWarrior-macos-arm64.zip`)
- Demo 03 also downloads the official [electron-v45.8.2-darwin-arm64.zip](https://github.com/electron/electron/releases/download/v45.8.2/electron-v45.8.2-darwin-arm64.zip) (121.2 MB, SHA-256 `4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e`); the zip here holds only our files for it.
- SHA-256 of `ForestFPS-electron-overlay.zip`: `6c15387b6989a748832076a8821cc4ffc51ae8c78417a9f881be7a3e2c67761c`
- SHA-256 of `ForestFPS-Browser-macos-arm64.zip`: `3f9d4dcc3035951d6c025e513f70fd499e63fee16da10e5cce88efac4a33a6e3`

## Not checked on a Mac

01 Solar System:

- whether macOS accepts the signature of this file (codesign, Gatekeeper); its checksums were recomputed here with our own reader
- that the app starts on a Mac; only its game data was run, with Godot's Linux program
- drawing with Metal on an Apple graphics chip, and that the picture looks the same as here
- how long the first start takes and how smoothly the game runs
- Retina display, window and full screen, mouse, trackpad and keyboard on a Mac

02 Forest Warrior:

- whether macOS accepts the signature of this file (codesign, Gatekeeper); its checksums were recomputed here with our own reader
- that the app starts on a Mac; only its game data was run, with Godot's Linux program
- drawing with Metal on an Apple graphics chip, and that the picture looks the same as here
- how long the first start takes and how smoothly the game runs
- Retina display, window and full screen, mouse, trackpad and keyboard on a Mac

03 Forest FPS:

- macOS starts Forest FPS.app: official Electron programs, a changed Info.plist, no seal over the app folder
- drawing on the Mac's graphics chip, and its speed
- pointer capture, Esc, full screen, trackpad and keyboard on a Mac
- sound
- menu bar, Dock icon, About panel and save dialogs on a Mac

03-browser Forest FPS (Browser):

- macOS accepts the app's signature and starts it
- it opens the browser on a Mac, and a second start finds the first
- the game in Safari (never run there)
- drawing on the Mac's graphics chip, its speed, and sound
