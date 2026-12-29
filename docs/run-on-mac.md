# Try the three demos on your Mac

This page is for the owner of this repository. No programming knowledge is needed.

> **Please read this first.** The apps were built by AI agents on Linux. **Not one of these builds has ever been
> started on a Mac.** They pass every check we can do without one, but some things may not work. Whatever you
> see is useful to us, also "it did not start". An older build of Solar System did start on a rented Mac in a data centre.
> The other two games have never been near a Mac.

| | Demo | What it is | Key for the install line |
|---|---|---|---|
| 1 | **Solar System** | Fly a camera around the planets | `01` |
| 2 | **Forest Warrior** | A knight with a sword in a forest, seen from behind | `02` |
| 3 | **Forest FPS** | The same forest, seen through your own eyes, with a rifle and steel targets | `03` |

**In a hurry?** Install demo 3, press **Benchmark**, and send us the result. Then start the other two and tell us
whether they run.

## 1. Before you start

- A Mac with Apple Silicon (your 2025 MacBook Pro has it) and macOS 13 or newer.
- An internet connection, and about 1 GB of free disk space while installing.
- Plug in the charger, so that saving power does not slow the games down.

Sizes of the finished apps, built on 29 December 2026 from commit `c6b2299d7a`:

| App | To download | On your disk |
|---|---|---|
| Solar System | 61 MB | 104 MB |
| Forest Warrior | 144 MB | 188 MB |
| Forest FPS | 135 MB | 288 MB |
| Forest FPS (Browser), only if needed | 17 MB | 23 MB |
| All four | 357 MB | 602 MB |

## 2. Install and start

1. Open the app **Terminal**: press Command+Space, type `Terminal`, press Return. A window for typing commands opens.
2. Copy **one** of these lines, paste it into that window with Command+V, and press Return.

   Demo 1, Solar System:

   ```
   curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 01
   ```

   Demo 2, Forest Warrior:

   ```
   curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 02
   ```

   Demo 3, Forest FPS:

   ```
   curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 03
   ```

   Demo 3 in the web browser. Only if the line above does not work, or to see the game in Safari:

   ```
   curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- 03-browser
   ```

   All four apps at once. This opens the folder with the apps and starts none of them:

   ```
   curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | bash -s -- all
   ```

3. Wait. You see progress bars, then "checksum OK", "Installed: ...", "Done.", and the game starts.

**What the line does.** It downloads the app from this repository, and for demo 3 also the official Electron
program from its makers' GitHub page (Electron is a web browser without the browser's buttons; the game runs inside it).
It checks that every file arrived undamaged, and unpacks the app into the folder `3D Game Demos` in your home folder. Then it
starts the game. It never asks for your password.

**To play again later:** in Finder choose Go > Home, open the folder `3D Game Demos`, and double-click the game.

**To update a game:** quit it and paste the same line again. The new copy replaces the old one.

**To read the script before you run it:** this shows it and changes nothing. Space turns the page, Q ends.

```
curl -fsSL https://raw.githubusercontent.com/billg1990/3d-game-demos/main/builds/mac/install.sh | less
```

### The second way: from a copy of the repository

Use this if you want the whole project on your Mac anyway, for example to go on working on it with an AI agent there.
It downloads roughly 400 MB. In Terminal:

```
git clone https://github.com/billg1990/3d-game-demos.git && cd 3d-game-demos
bash builds/mac/install.sh 02
```

Instead of `02` use any key from above. The apps come from your copy; only demo 3 still downloads Electron. If macOS
offers to install "command line developer tools" at the first line, accept, wait until that is done, and paste the line again.

## 3. The games

For every game, please note two times with your phone's stopwatch: from the start until the first picture, the **first**
time and the **second** time you open it. A screenshot is Shift+Command+3; the picture lands on your desktop.

### Demo 1: Solar System

**What you should see first:** the planets around the Sun, with a panel of controls in front. The window may stay black
before that. On the rented Mac, a slow machine, the first start took about a minute and the second about 10
seconds. Yours should be faster. **Give it two minutes before you force it to quit.**

| Input | What happens |
|---|---|
| 1 to 8, 9, 0 | Fly to a planet, the Moon, the Sun |
| Drag, two-finger scroll, pinch | Look around, zoom |
| Space | Stop or continue time |
| F, then W A S D | Fly freely. Esc gives the pointer back |
| H | Show or hide the list of controls |
| Option+Return | Full screen |
| Command+Q | Quit |

[All controls](../demos/01-solar-system/README.md#controls)

**Look at this:**

1. Press 3, then 6. Is the flight smooth, and is the planet lit and in the middle?
2. Drag, scroll and pinch. Too fast, too slow, or fine?
3. Press W to fly, and look around with the trackpad. Does the view jump or jerk?
4. Is the text large enough to read?
5. Press Command+Q. Does the app close at once? On Linux it sometimes hung.

There is no sound in this game; that is not a fault. The [longer list](../demos/01-solar-system/docs/research-engine.md#manual-test-on-the-mac) has ten steps.

**Send back:** the two start times, a screenshot, and your answers. This game cannot show its speed on the screen. If
it stutters, quit it and start it from Terminal with this line. It prints the frames per second (FPS) once a second; copy
a few of those lines.

```
~/"3D Game Demos/Solar System.app/Contents/MacOS/Solar System" --print-fps
```

### Demo 2: Forest Warrior

**What you should see first:** a knight from behind on a sunny meadow, a list of keys at the lower left, and "Click to
play". Nobody knows how long the first start takes on a Mac. It may be a minute or more, as with demo 1.

| Input | What happens |
|---|---|
| Click | Start; after that, swing the sword |
| Mouse, or one finger on the trackpad | Look around |
| W A S D, Shift | Run, sprint |
| X | Switch between walking and running |
| Space | Jump |
| C | Next warrior |
| V | Look over his shoulder |
| G | Graphics: Low, Medium, High |
| I | Show the numbers, with the frames per second |
| Option+Return | Full screen (macOS may keep F11 for itself) |
| Esc, Command+Q | Give the pointer back, quit |

[All controls](../demos/02-action-rpg/README.md#controls)

**Look at this:**

1. Walk to a wooden post and click twice quickly. Does it feel like a hit?
2. Do his feet slide over the ground when he runs?
3. Run into the river, then cross at the bridge. Do you get stuck anywhere?
4. Run among the trees for a minute. Is the camera pleasant?
5. Press C several times. Which warrior looks best to you, and which worst? They were made in different ways, and this comparison is what the
   demo is for.

There is no sound in this game either. The game's own page has a [fuller tour](../demos/02-action-rpg/README.md#what-to-look-at).

**Send back:** the two start times, your answers, and three screenshots of the numbers: press I, stand still for ten
seconds, take the picture, press G for the next graphics level, and repeat. The first line says "FPS". Around 60 or
more is good, below 30 is too slow.

### Demo 3: Forest FPS

**What you should see first:** the title "Forest FPS" over a darkened forest, with the yellow button "Click to play". How long
loading takes on a Mac is not known.

| Input | What happens |
|---|---|
| Mouse or trackpad | Look around |
| W A S D, Shift, Space | Move, sprint, jump |
| Click | Fire |
| Hold E, two-finger click, or Ctrl+click | Aim |
| R | Reload |
| G | Graphics: one level lower with each press; after Low comes High |
| M | Sound on or off |
| The key left of 1, or F3 | Show the numbers, with the frames per second |
| Esc | Pause. The pointer comes back |

[All controls](../demos/03-forest-fps/README.md#controls)

**Look at this:**

1. **First the benchmark**, a speed test that plays by itself for about a minute: click the link **Benchmark** on the start panel, or
   choose Game > Run Benchmark in the menu bar. Leave the window in front. Then press **Copy results** and paste the
   text into your message to us. If you do only one thing on this whole page, do this.
2. Play on the graphics level that it recommends. Does anything stutter, above all at the first shot and the first
   reload?
3. **Listen.** Nobody has ever heard this game. Does the shot sound like a rifle? Can you hear the river and the birds?
4. Press R and watch the reload. Does the rifle move believably?

The game's own [checklist](../demos/03-forest-fps/docs/first-run-on-a-mac.md) goes into more detail. It was written for the
browser; in the app, the same steps work without one.

**The menu bar** has what a browser would offer:

| Menu | Use |
|---|---|
| Game > Restart | Load the game again. Where the game says "Reload the page", it means this |
| Game > Save Diagnostics... | Saves a text file for us. **Send it whenever something is wrong** |
| View > Toggle Full Screen | Full screen on or off (macOS may word it "Enter Full Screen") |

**Send back:** the benchmark text, the two start times, your answers, and the diagnostics file if something was wrong.

**The browser version.** Use "Forest FPS (Browser)" if the app does not start, or if you want to try the game in Safari, where it has never
run. It opens the game in your normal web browser and has no window of its own. Double-click it again and
the page opens again. A small helper keeps running unseen and hands the page to your browser. It
answers only your own Mac and ends by itself two hours after the page was last loaded.

## 4. What to send back

Copy this, fill in what you can, and paste it into the chat with the agents. "Fine" is an answer.

```
Mac and macOS version (Apple menu > About This Mac):

Demo 1  started: yes/no   first start: __ s   second start: __ s
        smooth?           what looked wrong:
Demo 2  started: yes/no   first start: __ s   second start: __ s
        FPS on Low / Medium / High:           what looked or felt wrong:
Demo 3  started: yes/no   first start: __ s   second start: __ s
        benchmark text:
        sound:            what looked or felt wrong:
Messages from macOS or Terminal (copy the text or take a screenshot):
```

## 5. If macOS refuses to open an app

With the lines above this should not happen. macOS warns about apps that a **web browser** has
downloaded, because the browser marks them as downloaded; Terminal does not. So you need this section only if you fetched a zip in
your browser, or if we are wrong.

We have not seen these messages on a screen; they are from general knowledge and Apple's help pages, and the wording may differ.

**"Apple could not verify ..." or "Not Opened".** Expected for a browser download: Apple vouches only for apps from
paid developer accounts, and this project has none. Do not click "Move to Trash".

- **macOS 15 or newer:** close the message with Done. Open System Settings > Privacy & Security, scroll down to the
  message about the app, click **Open Anyway**, and confirm.
- **macOS 13 or 14:** right-click the app, choose **Open**, then **Open** again.
- **Or remove the mark in Terminal,** then open the app as usual. For demo 1; for another game change the name:

  ```
  xattr -dr com.apple.quarantine ~/"3D Game Demos/Solar System.app"
  ```

**"... is damaged and can't be opened".** Usually a file is missing or was changed on its way. Paste the install
line again. If the message stays, please tell us: it may mean that macOS does not accept how we built the app.

## 6. If something goes wrong

**While installing.** The installer explains problems in a line that starts with `PROBLEM:`. An older copy of the game
is kept. When in doubt, copy everything in the Terminal window and send it to us.

| You see | What to do |
|---|---|
| `The requested URL returned error: 404` and nothing else | The finished apps are not on GitHub yet. Ask the agents |
| `Could not download ...` | Check the internet connection and paste the line again |
| `... is not what it should be (its checksum differs)` | The file arrived damaged, or we published a new version a moment ago. Wait ten minutes and try again |
| `Not enough free disk space` | Empty the Trash or remove something, then try again |
| `... is running` | Click the game, press Command+Q, and paste the line again |
| `macOS did not let Terminal replace the older ...` | Drag the old game from `3D Game Demos` to the Trash and paste the line again |
| `the app is installed, but macOS did not start it` | Double-click it in Finder. Send us the message that appears |
| Demo 3 does not install or start | Try the browser version, key `03-browser` |

**When a game does not start, closes, or stays black.** Wait two minutes. Then start it from Terminal with its line
below, and send us everything that it prints.

```
~/"3D Game Demos/Solar System.app/Contents/MacOS/Solar System"
```

```
~/"3D Game Demos/Forest Warrior.app/Contents/MacOS/Forest Warrior"
```

```
FORESTFPS_LOG=1 ~/"3D Game Demos/Forest FPS.app/Contents/MacOS/Electron"
```

```
~/"3D Game Demos/Forest FPS (Browser).app/Contents/MacOS/ForestFPSBrowser"
```

**When a game stutters.** In demos 2 and 3 press G until the graphics are on Low. Leave full screen and make the
window smaller. Please tell us; we need to know.

**To remove everything.** Drag the folder `3D Game Demos` to the Trash. The games also leave settings and logs in three
folders. In Finder press Shift+Command+G, paste one of these, press Return, and drag the folder to the Trash:

```
~/Library/Application Support/Godot/app_userdata/Solar System
~/Library/Application Support/Godot/app_userdata/Forest Warrior
~/Library/Application Support/Forest FPS
```

The browser version keeps its settings in your browser.

## 7. What has been checked, and what has not

| | Demo 1 | Demo 2 | Demo 3, app | Demo 3, browser |
|---|---|---|---|---|
| Built from the published files, and the contents compared with them | yes | yes | yes | yes |
| Game run on Linux, drawn slowly without a graphics chip | yes, 30 pictures | yes, 10 pictures | yes, a test program played it | yes, in Chromium |
| Run on a rented Mac, by a program | an older build, 28 December | never | never | never |
| **This build started on any Mac** | **never** | **never** | **never** | **never** |
| Accepted by macOS on a normal desktop | not known | not known | not known | not known |
| Speed on a real graphics chip | not known | not known | not known | not known |
| Trackpad, full screen, text size on your display | never tried | never tried | never tried | never tried |
| Sound | has none | has none | never heard | never heard |
| Safari | - | - | - | never tried |

The numbers of pictures are those of the automatic test of every build; the games were also tested at length while they
were made. **The installer** passes 139 tests on Linux, where small stand-ins play the part of the Mac's own programs. It has never run on a
Mac, nor with the old version of its script language (bash 3.2) that Macs have. If the very first step fails, that is the likely reason.

How all this works, and what else we could have done, is in the [research note](research/mac-distribution.md).

## 8. Other ways

- **Run demo 1 or 2 from its source files** with Godot, the free program they were made with. Godot's Mac version
  is approved by Apple. See [demo 1](../demos/01-solar-system/docs/run-on-mac.md#option-b-run-it-from-source) and
  [demo 2](../demos/02-action-rpg/README.md#run-it-from-source).
- **Run demo 3 from its source files** in Chrome or Safari. This needs the free program Node: see
  [its page](../demos/03-forest-fps/README.md#run-it).
- **Let agents test on your Mac.** If you share one folder with them through Remote Control, they could build and
  try the games there. This would answer most of the open questions. It is your decision, as are the
  [other options](research/mac-distribution.md#3-getting-the-files-to-the-mac).
