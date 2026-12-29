"""Download the exact CC0 files the route C converters use and check their sha256.

    python fetch_sources.py DEST        (about 65 MB; DEST must be outside the repo)

Every URL is pinned to a commit. Licences and the evidence for them: SOURCES.md.
"""
import hashlib, json, os, shutil, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def main(dest):
    spec = json.load(open(os.path.join(HERE, "sources.json"))); os.makedirs(dest, exist_ok=True); bad = 0
    for repo in spec:
        for path, name, want in repo["files"]:
            out = os.path.join(dest, name)
            if not (os.path.exists(out) and hashlib.sha256(open(out, "rb").read()).hexdigest() == want):
                url = f"https://raw.githubusercontent.com/{repo['repo']}/{repo['commit']}/" + urllib.parse.quote(repo["dir"] + path)
                with urllib.request.urlopen(url) as r, open(out, "wb") as f: shutil.copyfileobj(r, f)
            ok = hashlib.sha256(open(out, "rb").read()).hexdigest() == want
            bad += not ok; print("ok      " if ok else "MISMATCH", name)
    # the packs' glTF files name two textures with the importer's `_png` suffix
    for a, b in (("T_Eye_Normal.png", "T_Eye_Normal_png.png"), ("T_Hair_1_Normal.png", "T_Hair_1_Normal_png.png")):
        shutil.copyfile(os.path.join(dest, a), os.path.join(dest, b))
    sys.exit(1 if bad else 0)


main(sys.argv[1])
