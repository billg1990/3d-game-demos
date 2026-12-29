## Run on a Mac

An older build of this game was checked and started on a GitHub-hosted Apple Silicon Mac (macOS 26) on
28 December 2026. The build you get today was made the same way but has never been on a Mac, and nobody
has tried the steps below on a real desktop. If a step does not match what you see, tell the agents. What was
tested and what was not is listed in [research-macos-build.md](research-macos-build.md#6-still-unverified).

There are two ways. **Option A** installs the finished app. **Option B** runs the game from its source
files.

### What you need

| | |
|---|---|
| macOS | 13 or later on Apple Silicon (M1 or newer). The app does not run on Intel Macs |
| Option A | about 61 MB to download, 104 MB unpacked |
| Option B | about 440 MB to download, because the project holds all demos and their finished apps; about 1 GB on disk |

To see which chip you have: Apple menu > About This Mac. "Chip: Apple M..." is Apple Silicon,
"Processor: Intel..." is Intel.

### Option A: install the app

One line in Terminal does it. The line, the first start, and what to do when macOS or the installer complains
are on the page for all demos: **[Try the three demos on your Mac](../../../docs/run-on-mac.md)**.

On the hosted Mac, a slow virtual machine, the game took about a minute to appear at its first start and
about 10 seconds at its second. If the window stays empty at first, wait two minutes before you force it to quit.

### Option B: run it from source

Godot is the free program this game is made with. Its Mac version is approved by Apple, so macOS only
asks the usual "downloaded from the internet" question.

1. Download Godot **4.8** and unpack it:
   [Apple Silicon](https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_macos.arm64.zip)
   or
   [Intel](https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_macos.x86_64.zip)
   ([release page](https://github.com/godotengine/godot/releases/tag/4.8-stable)). Move `Godot.app` to
   Applications and open it once.
2. Get this project. On <https://github.com/billg1990/3d-game-demos>, click Code > Download ZIP and
   unpack it.
3. In Godot, click **Import**, choose the file `demos/01-solar-system/project.godot`, leave "Edit Now"
   ticked, and click **Import**.
4. The Godot editor opens and prepares the pictures and models. Wait until the progress box is gone;
   this happens only the first time.
5. Click the **Play** button (the triangle at the top right) or press Command+B.

Next time, select "Solar System" in Godot's project list and click **Run**.

**The same in Terminal**, after step 1:

```
git clone https://github.com/billg1990/3d-game-demos.git
cd 3d-game-demos
/Applications/Godot.app/Contents/MacOS/Godot --headless --path demos/01-solar-system --import
/Applications/Godot.app/Contents/MacOS/Godot --path demos/01-solar-system
```

The third line prepares the files. Do not skip it the first time: without it the game cannot start.

`brew install --cask godot` also installs Godot, but in whatever version is current. This project is
made for 4.8.

### Controls

The game shows its controls when it starts; press H to see them again. They are also in the
[game README](../README.md#controls).

### If something goes wrong

Messages of the installer, warnings of macOS, and how to remove the app are covered on
[the page for all demos](../../../docs/run-on-mac.md#6-if-something-goes-wrong). For this game:

- **"Solar System is damaged and can't be opened":** a file is missing or was changed on the way. Install it
  again. If the message stays, tell the agents and use option B.
- **"Not supported on this Mac", or a crossed-out icon:** check the macOS version and the chip against the
  table. The app is for Apple Silicon only. On an Intel Mac use option B; nobody has tried that.
- **Black or empty window, or it closes at once:** an empty window can be the slow first start, so wait a
  minute or two. If it stays empty: with option B, first make sure the preparation step
  (4, or the third Terminal line) has finished. If that is not it, start the game from Terminal and send
  the agents everything it prints. For the app:

  ```
  ~/"3D Game Demos/Solar System.app/Contents/MacOS/Solar System"
  ```

- **What it leaves on your Mac:** the game has no save files. Godot keeps logs and a graphics cache in
  `~/Library/Application Support/Godot/app_userdata/Solar System/`.
- **Remove it:** move the app and that folder to the Trash. For option B, also `Godot.app` and the
  project folder.
