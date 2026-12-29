#!/usr/bin/env python3
"""Install single Godot export template files without downloading the whole 1.35 GB package.

    fetch_godot_templates.py macos.zip                 what a macOS export needs
    fetch_godot_templates.py linux_release.x86_64      what the runtime check on Linux needs

The work is done by tools/mac-builds/godot/fetch_godot_templates.py at the top of this repository,
which all Godot demos share; this file passes its arguments on. See there for the other options.
"""

import os
import sys

SHARED = os.path.join(os.path.dirname(os.path.realpath(__file__)),
                      "..", "..", "..", "tools", "mac-builds", "godot", "fetch_godot_templates.py")

if __name__ == "__main__":
    if not os.path.isfile(SHARED):
        sys.exit(f"error: {os.path.normpath(SHARED)} is missing; this demo needs the whole repository for its Mac build")
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, "-I", SHARED, *sys.argv[1:]])
