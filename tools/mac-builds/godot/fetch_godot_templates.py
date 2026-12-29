#!/usr/bin/env python3
"""Install single Godot export template files without downloading the whole 1.35 GB package.

Usage:
    fetch_godot_templates.py [--godot <binary>] [--version 4.8-stable] [--dest <dir>] [--check] <member>...

    fetch_godot_templates.py macos.zip                 what a macOS export needs
    fetch_godot_templates.py linux_release.x86_64      what the runtime check on Linux needs

The package (.tpz) on the Godot release page is a normal zip file. This script reads its table of
contents and then only the wanted members, with HTTP Range requests. <member> is a file name inside
the package's templates/ folder. A member that is already installed with the right size is skipped.

--version   release tag; the default is asked from the engine (`godot --version`)
--dest      target folder; the default is the folder where Godot itself looks for templates
--print-dest  print the target folder and stop; needs no network
--check     compare installed members with the SHA-256 recorded in this script and stop; needs no network
--godot     engine binary; the default is $GODOT, then `godot` on PATH

Only the Python standard library is used. Proxy and certificate settings come from the environment.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import os
import platform
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

URL = "https://github.com/godotengine/godot/releases/download/{tag}/Godot_v{tag}_export_templates.tpz"
# SHA-256 of members as they were on 2026-12-28 in the package on the release page. Godot publishes a
# checksum only for the whole package, so these are our own record, not Godot's.
KNOWN = {
    "4.8-stable": {
        "macos.zip": "f96640cbbf5c126cd32f021459a08635e184aa04a7d98aabf10cbaec97946197",
        "linux_release.x86_64": "b82e14a8372e07ac58abf333459175bbe2c156e2c66258390dcc7adb4900a535",
        "linux_debug.x86_64": "468475c29585905444a5d2e3bd46eddce28e047f0f1609f2f05a873d8e29616a",
    },
}
CHUNK = 8 << 20
ATTEMPTS = 4


class RangeFile(io.RawIOBase):
    """A remote file that can be read and seeked like a local one."""

    def __init__(self, url: str) -> None:
        self.source_url = url
        self.url = url
        self.pos = 0
        self.fetched = 0
        self.size = 0
        self._request(0, 0)

    def _request(self, first: int, last: int) -> bytes:
        """Return the bytes first..last (both included), with a few retries."""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                request = urllib.request.Request(self.url, headers={"Range": f"bytes={first}-{last}"})
                with urllib.request.urlopen(request, timeout=120) as response:
                    if response.status != 206:
                        raise OSError(f"the server ignored the Range header (HTTP {response.status})")
                    data = response.read()
                    if len(data) != last - first + 1:
                        raise OSError(f"short answer: {len(data)} of {last - first + 1} bytes")
                    self.size = int(response.headers["Content-Range"].split("/")[1])
                    # GitHub redirects to a signed URL that works for about an hour; keep using it.
                    self.url = response.geturl()
                self.fetched += len(data)
                return data
            except (OSError, http.client.HTTPException) as error:
                if isinstance(error, urllib.error.HTTPError) and error.code == 404:
                    raise SystemExit(f"error: not found: {self.source_url}")
                if attempt == ATTEMPTS:
                    raise SystemExit(f"error: download failed after {ATTEMPTS} attempts: {error}")
                print(f"  attempt {attempt} failed ({error}), trying again", file=sys.stderr)
                self.url = self.source_url  # the signed URL may have expired
                time.sleep(2 * attempt)
        raise AssertionError("unreachable")

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self.pos, io.SEEK_END: self.size}[whence]
        self.pos = base + offset
        return self.pos

    def readinto(self, buffer) -> int:  # type: ignore[no-untyped-def]
        length = min(len(buffer), self.size - self.pos)
        if length <= 0:
            return 0
        buffer[:length] = self._request(self.pos, self.pos + length - 1)
        self.pos += length
        return length


def engine_release_tag(godot: str) -> str:
    """Turn `4.8.stable.official.6b1d9928d` into the release tag `4.8-stable`."""
    try:
        output = subprocess.run([godot, "--version"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SystemExit(f"error: cannot run '{godot} --version': {error}. Use --godot or --version.")
    match = re.search(r"^(\d+(?:\.\d+)+)\.(stable|rc\d+|beta\d+|dev\d+)\.(\w+)", output, re.MULTILINE)
    if not match:
        raise SystemExit(f"error: cannot read an engine version from '{output.strip()}'. Use --version.")
    if match[3] == "mono":
        raise SystemExit("error: the .NET build of Godot has its own templates, which this script does not know")
    return f"{match[1]}-{match[2]}"


def default_dest(folder: str) -> Path:
    """The folder where Godot looks for the templates of one version."""
    if platform.system() == "Darwin":
        data = Path.home() / "Library" / "Application Support" / "Godot"
    elif platform.system() == "Windows":
        data = Path(os.environ["APPDATA"]) / "Godot"
    else:
        data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "godot"
    return data / "export_templates" / folder


def install(archive: zipfile.ZipFile, name: str, dest: Path) -> None:
    """Extract templates/<name> to <dest>/<name>, all or nothing."""
    try:
        info = archive.getinfo(f"templates/{name}")
    except KeyError:
        known = sorted(Path(entry).name for entry in archive.namelist())
        raise SystemExit(f"error: no '{name}' in the package. It has: {', '.join(known)}")
    target = dest / name
    if target.is_file() and target.stat().st_size == info.file_size:
        print(f"  {name}: already installed ({info.file_size:,} bytes)")
        return
    partial = dest / f".{name}.{os.getpid()}.part"
    try:
        with archive.open(info) as source, open(partial, "wb") as sink:
            while chunk := source.read(CHUNK):  # zipfile checks the CRC when it reaches the end
                sink.write(chunk)
        partial.chmod(0o755 if name.startswith("linux_") else 0o644)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    print(f"  {name}: installed ({info.file_size:,} bytes, {info.compress_size:,} in the package)")


def check(tag: str, name: str, dest: Path) -> None:
    """Compare one installed member with the recorded checksum."""
    expected = KNOWN.get(tag, {}).get(name)
    if expected is None:
        raise SystemExit(f"error: no checksum recorded for {name} of Godot {tag}")
    digest = hashlib.sha256()
    try:
        with open(dest / name, "rb") as source:
            while chunk := source.read(CHUNK):
                digest.update(chunk)
    except OSError as error:
        raise SystemExit(f"error: cannot read the template: {error}")
    if digest.hexdigest() != expected:
        raise SystemExit(f"error: {dest / name} has SHA-256 {digest.hexdigest()}, expected {expected}")
    print(f"{expected}  {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install single Godot export template files.")
    parser.add_argument("members", nargs="*", metavar="member", help="for example macos.zip")
    parser.add_argument("--godot", default=os.environ.get("GODOT", "godot"), help="engine binary")
    parser.add_argument("--version", help="release tag, for example 4.8-stable")
    parser.add_argument("--dest", type=Path, help="target folder")
    parser.add_argument("--print-dest", action="store_true", help="print the target folder and stop")
    parser.add_argument("--check", action="store_true", help="only compare installed members with recorded checksums")
    args = parser.parse_args()
    if not args.members and not args.print_dest:
        parser.error("name at least one member, for example macos.zip")
    for name in args.members:
        if name != os.path.basename(name) or name.startswith("."):
            parser.error(f"'{name}' is not a plain file name")

    tag = args.version or engine_release_tag(args.godot)
    folder = tag.replace("-", ".")
    dest: Path = args.dest or default_dest(folder)
    if args.print_dest:
        print(dest)
        return
    if args.check:
        for name in args.members:
            check(tag, name, dest)
        return
    dest.mkdir(parents=True, exist_ok=True)
    print(f"Godot {tag} templates -> {dest}")

    started = time.monotonic()
    remote = RangeFile(URL.format(tag=tag))
    try:
        with zipfile.ZipFile(io.BufferedReader(remote, buffer_size=256 << 10)) as archive:
            for name in dict.fromkeys(["version.txt", *args.members]):
                install(archive, name, dest)
    except zipfile.BadZipFile as error:
        raise SystemExit(f"error: damaged download: {error}")
    found = (dest / "version.txt").read_text().strip()
    if found != folder:
        raise SystemExit(f"error: version.txt says '{found}', expected '{folder}'")
    print(f"  fetched {remote.fetched:,} of {remote.size:,} bytes in {time.monotonic() - started:.1f} s")


if __name__ == "__main__":
    main()
