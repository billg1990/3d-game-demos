"""Copies the forest kit into the demos that use it.

    python tools/forest-kit/sync_kit.py            # copy what changed
    python tools/forest-kit/sync_kit.py --check    # only report differences, exit code 1 if there are any
    python tools/forest-kit/sync_kit.py --source DIR --target DIR [--target DIR2]      # for tests

Source: shared/forest-kit/ without sample/. Every target gets `.kit-files`, the list of files this script put there.
Only files on that list are ever deleted. Whatever else lies in the target (Godot's *.import and *.uid files, notes, a
file somebody added by hand) is never changed or deleted, only mentioned; Godot removes orphaned sidecars itself.
Standard library only.
"""
from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "shared" / "forest-kit"
TARGETS = [ROOT / "demos" / "02-action-rpg" / "assets" / "forest", ROOT / "demos" / "03-forest-fps" / "public" / "assets" / "forest"]
LIST = ".kit-files"
SKIP_DIRS = {"sample", "__pycache__"}
SIDECARS = (".import", ".uid")
LIMIT = 15_000_000


def kit_files(source):
    out = []
    for p in sorted(source.rglob("*")):
        rel = p.relative_to(source)
        if p.is_symlink():
            raise SystemExit(f"refusing to copy a symbolic link: {rel}")
        if p.is_file() and rel.parts[0] not in SKIP_DIRS and not any(s.startswith(".") for s in rel.parts) and p.suffix not in SIDECARS + (".pyc",):
            out.append(rel.as_posix())
    return out


def read_list(target):
    f = target / LIST
    names = f.read_text().split("\n") if f.exists() else []
    return [n for n in names if n and not Path(n).is_absolute() and ".." not in Path(n).parts]      # never leave the target


def plan(source, target, files):
    """-> (to copy, to delete)"""
    copy = [f for f in files if not (target / f).is_file() or not filecmp.cmp(source / f, target / f, shallow=False)]
    stale = [f for f in read_list(target) if f not in files and (target / f).is_file()]
    return copy, stale


def sync(source, target, files, check):
    copy, stale = plan(source, target, files)
    for f in copy:
        print(f"  {'differs' if (target / f).exists() else 'new    '} {f}")
    for f in stale:
        print(f"  stale   {f}")
    known = set(files) | set(read_list(target)) | {LIST}
    alien = [p.relative_to(target).as_posix() for p in sorted(target.rglob("*")) if p.is_file()] if target.exists() else []
    alien = [f for f in alien if f not in known]
    side = [f for f in alien if f.endswith(SIDECARS)]
    if side:
        print(f"  left alone: {len(side)} Godot sidecar file(s)")
    for f in alien:
        if f not in side:
            print(f"  left alone: {f} (not from the kit)")
    if check:
        return len(copy) + len(stale)
    for f in copy:
        (target / f).parent.mkdir(parents=True, exist_ok=True)
        part = target / (f + ".part")          # a half-written file seen by a running Godot import stays marked as broken
        shutil.copyfile(source / f, part)
        part.replace(target / f)
    for f in stale:
        (target / f).unlink()
        folder = (target / f).parent
        while folder != target and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    target.mkdir(parents=True, exist_ok=True)
    text = "\n".join(files) + "\n"
    if not (target / LIST).exists() or (target / LIST).read_text() != text:
        (target / LIST).write_text(text)
    return len(copy) + len(stale)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--source", type=Path, default=SOURCE)
    ap.add_argument("--target", type=Path, action="append")
    a = ap.parse_args()
    files = kit_files(a.source)
    if "map.json" not in files:
        print(f"no map.json in {a.source}")
        return 1
    total = sum((a.source / f).stat().st_size for f in files)
    print(f"kit: {len(files)} files, {total / 1e6:.2f} MB (limit {LIMIT / 1e6:.0f} MB)")
    if total > LIMIT:
        print("kit is over its size limit, nothing copied")
        return 1
    changes = 0
    for t in a.target or TARGETS:
        print(t)
        n = sync(a.source, t, files, a.check)
        print(f"  {n} difference(s)" if a.check else f"  {n} change(s) applied")
        changes += n
    return 1 if a.check and changes else 0


if __name__ == "__main__":
    sys.exit(main())
