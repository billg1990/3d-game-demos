## Run on a Mac

These steps were written without access to a Mac, and the game has not been started on one yet. If a
step does not match what you see, tell the agents. What was tested and what was not is listed in
[research-macos-build.md](research-macos-build.md#6-still-unverified).

There are two ways. **Option A** is a normal app download, once a build exists. **Option B** runs the
game from its source files and does not need a build.

### What you need

| | |
|---|---|
| macOS | 13 or later on Apple Silicon (M1 or newer). The app itself allows macOS 11 on Intel Macs. |
| Option A | about 90 MB to download, 180 MB unpacked |
| Option B | about 100 MB to download, 200 MB on disk |

To see which chip you have: Apple menu > About This Mac. "Chip: Apple M..." is Apple Silicon,
"Processor: Intel..." is Intel.

### Option A: download the app

**1. Get the zip** from one of these places:

- **Releases page:** <https://github.com/billg1990/3d-game-demos/releases>. Download
  `SolarSystem-macos-universal.zip`. If the page is empty, nothing has been released yet.
- **Latest automatic build:** sign in to GitHub and open the
  [build page](https://github.com/billg1990/3d-game-demos/actions/workflows/demo-01-solar-system-macos.yml).
  Click the newest run with a green tick, scroll down to Artifacts, and download
  `SolarSystem-macos-universal.zip`. Builds are deleted after 30 days.

If neither page has a zip, use option B.

**2. Unpack it.** Double-click the zip (Safari may already have done this). You get `Solar System.app`.
You can move it to Applications.

**3. Allow it, the first time only.** macOS will say that it could not verify the app. This is
expected: Apple only vouches for apps from paid developer accounts, and this project has none. Do not
click "Move to Trash".

- **macOS 15 or later:** open the app once and close the warning with Done. Go to System Settings >
  Privacy & Security, scroll down to the message about "Solar System", click **Open Anyway**, and
  confirm.
- **macOS 13 or 14:** right-click the app, choose **Open**, then **Open** again.
- **Or in Terminal, on any version:** remove the download mark, then open the app as usual. Change the
  path if you moved the app.

  ```
  xattr -dr com.apple.quarantine ~/Downloads/"Solar System.app"
  ```

**Shortcut without the warning.** Files downloaded in Terminal do not get the download mark. This works
only once a release exists; before that it stops with "error: 404". It puts the game in your home
folder, replaces an older copy there, and opens it:

```
cd ~ && curl -fL -o SolarSystem-macos-universal.zip https://github.com/billg1990/3d-game-demos/releases/latest/download/SolarSystem-macos-universal.zip && rm -rf "Solar System.app" && ditto -x -k SolarSystem-macos-universal.zip . && open "Solar System.app"
```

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
   unpack it. If you see no `demos` folder on that page, first pick the branch that has it in the branch
   menu at the top left.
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
If there is no `demos` folder, add `-b <branch name>` to the first line.

`brew install --cask godot` also installs Godot, but in whatever version is current. This project is
made for 4.8.

### Controls

The game shows its controls when it starts; press H to see them again. They are also in the
[game README](../README.md#controls).

### If something goes wrong

- **"Solar System is damaged and can't be opened":** the download is incomplete or the zip was packed
  again on the way. Download it again. If the message stays, try the `xattr` command above, then
  option B.
- **"Not supported on this Mac", or a crossed-out icon:** check the macOS version against the table. A
  zip with `arm64` in its name runs only on Apple Silicon; take the `universal` one.
- **Black or empty window, or it closes at once:** with option B, first make sure the preparation step
  (4, or the third Terminal line) has finished. If that is not it, start the game from Terminal and send
  the agents everything it prints. For the app (change the path if needed):

  ```
  ~/Downloads/"Solar System.app"/Contents/MacOS/"Solar System"
  ```

- **What it leaves on your Mac:** the game has no save files. Godot keeps logs and a graphics cache in
  `~/Library/Application Support/Godot/app_userdata/Solar System/`.
- **Remove it:** move the app and that folder to the Trash. For option B, also `Godot.app` and the
  project folder.
