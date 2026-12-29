"""Download the two CMU motion-capture takes of this probe into a folder outside the repository.

    python fetch_cmu.py DIR        (about 1.3 MB, from GitHub, pinned commit, sha256 checked)
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

BASE = "https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/09a07f54f3bbb58797325f009282d0b2048a2871/"
FILES = {
    "data/035/35_26.bvh": "4080728a8030266c4c6844168afde02af879817efc8f747409f9aead61cc8da9",  # run/jog
    "data/002/02_08.bvh": "6b0e2dfc0d3f5085851952673c295057e3586961ec91a78f8ea52ec7b2ba85da",  # swordplay
    "READMEFIRST.txt": "8e6fe2e640b3728ef2e43e722cb5ae9cdf0010028c0517c4226ed165f9037930",     # usage rights
}


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for path, wanted in FILES.items():
        data = urllib.request.urlopen(BASE + path, timeout=60).read()
        found = hashlib.sha256(data).hexdigest()
        if found != wanted:
            raise SystemExit(f"{path}: sha256 {found}, expected {wanted}")
        (folder / Path(path).name).write_bytes(data)
        print("ok", path, len(data))


if __name__ == "__main__":
    main()
