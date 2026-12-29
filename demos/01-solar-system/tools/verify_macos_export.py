#!/usr/bin/env python3
"""Check the exported Solar System app as far as that is possible without a Mac.

Usage:
    verify_macos_export.py <zip or .app folder> [--arch universal|arm64] [--project <dir>]
                           [--json <file>] [--any-app]

Prints one line per check and ends with "VERIFY OK" or "VERIFY FAILED"; the exit code is 0 only if
every check passed.

--project   Godot project the app was exported from (default: the folder above tools/)
--any-app   only the checks that hold for every signed app, also one that was not made by this project

The work is done by tools/mac-builds/godot/verify_macos_export.py at the top of this repository, which
all Godot demos share. Its first lines describe what is checked and all options.
"""

import os
import sys

TOOLS = os.path.dirname(os.path.realpath(__file__))
SHARED = os.path.join(TOOLS, "..", "..", "..", "tools", "mac-builds", "godot", "verify_macos_export.py")
# assets/alt-realdata may hold textures made from NASA maps, for comparison only; they are not in git.
DEFAULTS = ["--project", os.path.dirname(TOOLS), "--forbid", "alt-realdata"]

if __name__ == "__main__":
    if not os.path.isfile(SHARED):
        sys.exit(f"error: {os.path.normpath(SHARED)} is missing; this demo needs the whole repository for its Mac build")
    sys.stdout.flush()
    # A --project on the command line comes later than the default and wins.
    os.execv(sys.executable, [sys.executable, "-I", SHARED, *DEFAULTS, *sys.argv[1:]])
