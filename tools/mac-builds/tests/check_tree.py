"""Compares an installed app with the zip files it came from: every file, link and execute bit, nothing extra.

check_tree.py <installed .app> <zip>:<folder in the zip> [<zip>:<folder> ...]     later zips win over earlier ones
"""
import hashlib
import os
import stat
import sys
import zipfile

app, layers = sys.argv[1], sys.argv[2:]
want = {}
for layer in layers:
    archive, top = layer.rsplit(":", 1)
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            if item.is_dir() or not item.filename.startswith(top + "/"):
                continue
            path = item.filename[len(top) + 1:]
            if top == "Contents":
                path = "Contents/" + path
            mode, data = item.external_attr >> 16, z.read(item)
            if stat.S_ISLNK(mode):
                want[path] = ("link", data.decode(), None)
            else:
                # A file laid over an existing one keeps the mode of the existing one (cp does that).
                executable = want[path][2] if path in want else bool(mode & 0o100)
                want[path] = ("file", hashlib.sha256(data).hexdigest(), executable)
have = {}
for folder, dirs, files in os.walk(app):
    for name in dirs + files:
        full = os.path.join(folder, name)
        path = os.path.relpath(full, app)
        if os.path.islink(full):
            have[path] = ("link", os.readlink(full), None)
        elif os.path.isfile(full):
            with open(full, "rb") as f:
                have[path] = ("file", hashlib.sha256(f.read()).hexdigest(), os.access(full, os.X_OK))
wrong = [f"missing: {p}" for p in want.keys() - have.keys()]
wrong += [f"extra: {p}" for p in have.keys() - want.keys()]
wrong += [f"different: {p}: {have[p]} instead of {want[p]}" for p in want.keys() & have.keys() if want[p] != have[p]]
if wrong or not want:
    sys.exit("\n".join(sorted(wrong)[:10]) or "nothing to compare")
links = sum(v[0] == "link" for v in want.values())
print(f"{len(want)} files identical, {links} of them links, {sum(v[2] is True for v in want.values())} executable")
