#!/usr/bin/env python3
"""Compare a Godot project before and after `godot --headless --import`.

Usage:
    check_import.py <project as it was> <the same project after the import>

Godot keeps the import settings of every picture and model in a file beside it (`rock.glb.import`), and
these files belong in git. When one is missing or does not fit the engine, Godot writes its own version
without a word and exits with 0. The game is then built with other settings than it was tested with.

Fails if Godot wrote an .import file that was not there, changed an import setting, could not import a
file, or changed any other file of the project. Changes without effect on the result (a new uid, a new
.uid file) are only mentioned. Prints one line per check (ok, FAIL, warn); exit code 0 if none failed.

Only the Python standard library is used.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path


def listing(root: Path) -> dict[str, Path]:
    files = {}
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = [name for name in subfolders if name != ".godot"]
        for name in names:
            path = Path(folder) / name
            files[path.relative_to(root).as_posix()] = path
    return files


def settings(path: Path) -> dict[str, str]:
    """What decides the result of an import: the importer and everything under [params]."""
    found, section, key = {}, "", ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if re.fullmatch(r"\[\w+\]", line):
            section, key = line, ""
        elif section == "[remap]" and line.startswith(("importer=", "type=")) or section == "[params]" and line:
            match = re.match(r"([\w/.]+)=(.*)", line)
            if match:
                key = match[1]
                found[key] = match[2]
            elif key:
                found[key] += "\n" + line  # a value over several lines
    return found


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    before, after = listing(Path(sys.argv[1])), listing(Path(sys.argv[2]))
    project = Path(sys.argv[2])
    failed = False

    def check(problems: list[str], good: str, bad: str) -> None:
        nonlocal failed
        failed |= bool(problems)
        print(f"FAIL    {bad}:" if problems else f"ok      {good}")
        for problem in problems:
            print(f"        {problem}")

    imports = sorted(name for name in after if name.endswith(".import"))
    broken = []
    for name in imports:
        text = after[name].read_text(encoding="utf-8")
        results = re.search(r"^dest_files=\[(.*)\]", text, re.MULTILINE)
        paths = re.findall(r'"res://(.*?)"', results[1]) if results else []
        missing = [path for path in paths if not (project / path).is_file()]
        if re.search(r"^valid=false", text, re.MULTILINE):
            broken.append(f"{name} says valid=false")
        elif missing:
            broken.append(f"{name}: no {missing[0]}")
    check(broken, f"import: all {len(imports)} assets were imported", "import: assets that could not be imported")

    check([name for name in imports if name not in before], "import: no .import file was missing",
          "import: .import files that were missing, so Godot used default settings (commit them)")
    changed, harmless = [], []
    for name in imports:
        if name not in before or before[name].read_bytes() == after[name].read_bytes():
            continue
        old, new = settings(before[name]), settings(after[name])
        keys = [key for key in {**old, **new} if old.get(key) != new.get(key)]
        changed += [f"{name}: {key} was {old.get(key, 'not there')}, Godot wrote {new.get(key, 'nothing')}" for key in keys]
        if not keys:
            harmless.append(name)
    check(changed, "import: Godot changed no import setting", "import: settings that Godot changed")

    others = sorted(name for name in before if not name.endswith(".import"))
    check([f"{name} ({'changed' if name in after else 'gone'})" for name in others
           if name not in after or before[name].read_bytes() != after[name].read_bytes()]
          + [f"{name} (gone)" for name in before if name.endswith(".import") and name not in after],
          "import: no other project file was changed", "import: project files that Godot changed")

    if harmless:
        print(f"warn    import: rewritten without a changed setting: {', '.join(harmless)}")
    new = sorted(name for name in after if name not in before and not name.endswith(".import"))
    if new:
        print(f"warn    import: new files that should be in git: {', '.join(new)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
