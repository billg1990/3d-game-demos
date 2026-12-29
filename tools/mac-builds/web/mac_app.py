#!/usr/bin/env python3
"""The parts of the demo 03 Mac build that handle files, archives and property lists.

    python3 -I mac_app.py <command> --help

    fetch            download a pinned file into the cache (checked by SHA-256) and print its path
    check-dist       the web build is complete enough to pack: page, script, art, no source maps
    make-overlay     zip of the files that turn the official Electron.app into Forest FPS.app
    check-overlay    that zip contains only what it may contain
    assemble         do what the installer does on the Mac, then compare the result with both zips
    make-launcher    the app folder around the browser launcher (still to be signed)
    check-launcher   layout of the finished launcher zip
    facts            write <artifact>.build.json

Check commands print "ok" and "FAIL" lines and exit with 1 after a failure. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import plistlib
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

LOCK = Path(__file__).resolve().with_name("downloads.lock.json")
APP_NAME = "Forest FPS"
FINAL_APP = "Forest FPS.app"
LAUNCHER_APP = "Forest FPS (Browser).app"
BUNDLE_ID = "io.github.billg1990.demos.forestfps"
ICON = "ForestFPS.icns"
APP_FOLDER = "Contents/Resources/app/"
CATEGORY = "public.app-category.action-games"
MACH_O_64, FAT = 0xFEEDFACF, (0xCAFEBABE, 0xCAFEBABF)
CPU_ARM64 = 0x0100000C
LC_CODE_SIGNATURE = 0x1D
CODE_DIRECTORY = 0xFADE0C02

failures = 0


def check(name: str, passed: bool, seen: object = "") -> bool:
    global failures
    failures += not passed
    print(f"{'ok' if passed else 'FAIL':<8}{name}" + (f": {seen}" if seen != "" and not passed else ""))
    return passed


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def pinned(tool: str, system: str) -> dict:
    return json.loads(LOCK.read_text())[tool][system]


def version_of(game: Path) -> str:
    version = json.loads((game / "package.json").read_text())["version"]
    if not re.fullmatch(r"\d+(\.\d+){0,2}", version):
        sys.exit(f"FAIL    version {version!r} of the game cannot be a macOS bundle version")
    return version


# ---- Downloads -----------------------------------------------------------------------------------


def fetch(options: argparse.Namespace) -> None:
    pin = pinned(options.tool, options.system)
    cache = Path(os.environ.get("MAC_BUILDS_CACHE") or Path.home() / ".cache/3d-game-demos/mac-builds")
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / pin["file"]
    if not (target.is_file() and sha256(target) == pin["sha256"]):
        with tempfile.TemporaryDirectory(dir=cache) as folder:
            part = Path(folder) / "download"
            command = ["curl", "-fsSL", "--retry", "3", "--max-time", "900", "-o", str(part), pin["url"]]
            subprocess.run(command, check=True)
            found = sha256(part)
            if found != pin["sha256"]:
                sys.exit(f"FAIL    {pin['url']} has SHA-256 {found}, expected {pin['sha256']}")
            part.replace(target)
    print(target)


# ---- The game's files ----------------------------------------------------------------------------


def check_dist(options: argparse.Namespace) -> None:
    dist = options.dist
    files = {str(p.relative_to(dist)): p.stat().st_size for p in dist.rglob("*") if p.is_file()}
    size = sum(files.values())
    check("web build has index.html", "index.html" in files)
    for name in ("assets/forest/map.json", "assets/weapons/rifle.glb"):
        check(f"web build has {name}", name in files)
    page = (dist / "index.html").read_text() if "index.html" in files else ""
    named = re.findall(r'(?:src|href)="\./([^"]+)"', page)
    missing = [name for name in named if name not in files]
    check("the page's script and style sheet exist", bool(named) and not missing, missing or "none named")
    check("web build has no source maps", not [name for name in files if name.endswith(".map")])
    links = [str(p) for p in dist.rglob("*") if p.is_symlink()]
    check("web build has no symbolic links", not links, links)
    print(f"info    web build: {len(files)} files, {size:,} bytes")


# ---- Electron overlay ----------------------------------------------------------------------------


def overlay_plist(electron: Path, version: str) -> bytes:
    with zipfile.ZipFile(electron) as archive:
        plist = plistlib.loads(archive.read("Electron.app/Contents/Info.plist"))
    plist.update(
        CFBundleName=APP_NAME,
        CFBundleDisplayName=APP_NAME,
        CFBundleIdentifier=BUNDLE_ID,
        CFBundleShortVersionString=version,
        CFBundleVersion=version,
        CFBundleIconFile=ICON,
        LSApplicationCategoryType=CATEGORY,
    )
    # The checksum of default_app.asar, which is not used, and texts for permissions that are never asked for.
    del plist["ElectronAsarIntegrity"]
    for key in [key for key in plist if key.endswith("UsageDescription")]:
        del plist[key]
    return plistlib.dumps(plist)


def make_overlay(options: argparse.Namespace) -> None:
    game: Path = options.game
    version = version_of(game)
    shell = game / "mac/electron"
    package = json.loads((shell / "package.json").read_text())
    package["version"] = version
    content = {
        "Contents/Info.plist": overlay_plist(options.electron, version),
        f"Contents/Resources/{ICON}": (game / "mac/icon.icns").read_bytes(),
        f"{APP_FOLDER}package.json": json.dumps(package, indent=2).encode() + b"\n",
        f"{APP_FOLDER}{package['main']}": (shell / package["main"]).read_bytes(),
    }
    for path in sorted((game / "dist").rglob("*")):
        if path.is_file():
            content[f"{APP_FOLDER}dist/{path.relative_to(game / 'dist')}"] = path.read_bytes()
    now = time.gmtime()[:6]
    with zipfile.ZipFile(options.zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in content.items():
            entry = zipfile.ZipInfo(name, now)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 3  # Unix, so that the permissions below count
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, data)
    print(f"info    overlay: {len(content)} files, {options.zip.stat().st_size:,} bytes zipped")


def check_overlay(options: argparse.Namespace) -> None:
    with zipfile.ZipFile(options.zip) as archive:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        check("overlay zip is readable", archive.testzip() is None)
        allowed = re.compile(rf"Contents/(Info\.plist|Resources/{re.escape(ICON)}|Resources/app/.+)")
        outside = [n for n in names if not allowed.fullmatch(n) or ".." in n.split("/") or "\\" in n]
        check("overlay holds only Info.plist, the icon and Resources/app/", not outside, outside)
        check("no name appears twice, also ignoring upper and lower case", len({n.lower() for n in names}) == len(names))
        odd = [e.filename for e in entries if e.external_attr >> 16 != stat.S_IFREG | 0o644]
        check("overlay holds plain files with ordinary permissions", not odd, odd)
        needed = [f"{APP_FOLDER}{n}" for n in ("package.json", "main.js", "dist/index.html")]
        check("overlay has the shell and the game", set(needed) <= set(names), needed)
        maps = [n for n in names if n.endswith(".map")]
        check("overlay has no source maps", not maps, maps)


# ---- Assembly, as on the Mac ---------------------------------------------------------------------


def run(*command: object) -> None:
    subprocess.run([str(part) for part in command], check=True)


def assemble(options: argparse.Namespace) -> None:
    """The installer's steps (install.sh does the same on the Mac, with ditto in place of unzip)."""
    folder: Path = options.into
    folder.mkdir()
    # 1. The official zip into an empty folder; symbolic links and permissions must survive.
    run("unzip", "-q", options.electron, "-d", folder / "base")
    # 2. The overlay into another empty folder.
    run("unzip", "-q", options.overlay, "-d", folder / "overlay")
    # 3. Copy the overlay's Contents over the app's Contents. Only Info.plist is replaced.
    run("cp", "-R", f"{folder}/overlay/Contents/.", folder / "base/Electron.app/Contents/")
    # 4. Rename the app folder. Nothing inside is renamed.
    (folder / "base/Electron.app").rename(folder / FINAL_APP)
    compare_app(folder / FINAL_APP, options.electron, options.overlay)


def zip_files(archive: zipfile.ZipFile, prefix: str) -> dict[str, zipfile.ZipInfo]:
    return {
        entry.filename.removeprefix(prefix): entry
        for entry in archive.infolist()
        if entry.filename.startswith(prefix) and not entry.is_dir()
    }


def compare_app(app: Path, electron: Path, overlay: Path) -> None:
    found = {str(p.relative_to(app)) for p in app.rglob("*") if p.is_symlink() or not p.is_dir()}
    with zipfile.ZipFile(electron) as base, zipfile.ZipFile(overlay) as ours:
        official, added = zip_files(base, "Electron.app/"), zip_files(ours, "")
        replaced = sorted(official.keys() & added.keys())
        check("the overlay replaces only Info.plist", replaced == ["Contents/Info.plist"], replaced)
        extra, missing = found - official.keys() - added.keys(), (official.keys() | added.keys()) - found
        check("the app has every file of both zips and no other", not extra and not missing, [*extra, *missing][:5])
        changed, modes, links = [], [], 0
        for source, entries in ((base, official), (ours, added)):
            for name, entry in entries.items():
                path = app / name
                if name not in found or (source is base and name in added):
                    continue
                mode = entry.external_attr >> 16
                if stat.S_ISLNK(mode):
                    links += 1
                    same = path.is_symlink() and os.readlink(path).encode() == source.read(entry)
                    if not same or not path.exists():
                        changed.append(name)
                    continue
                if path.is_symlink() or path.read_bytes() != source.read(entry):
                    changed.append(name)
                elif (path.stat().st_mode ^ mode) & 0o111:
                    modes.append(name)
    check("all files are byte for byte those of the zips", not changed, changed[:5])
    check(f"{links} symbolic links are intact and lead to files", links > 0 and not changed)
    check("the execute permissions are unchanged", not modes, modes[:5])

    programs = {name: macho(app / name) for name in found if not (app / name).is_symlink()}
    programs = {name: value for name, value in programs.items() if value}
    wrong = [name for name, (cpu, signed) in programs.items() if cpu != CPU_ARM64 or not signed]
    check(f"all {len(programs)} programs and libraries are arm64 and carry a signature", not wrong, wrong)
    plist = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    program = f"Contents/MacOS/{plist['CFBundleExecutable']}"
    # Otherwise our Info.plist would make the official signature invalid. Look again after every Electron update.
    seals = sorted(name for name in found if "_CodeSignature" in name)
    check("the official app folder has no seal that the overlay could break", not seals, seals[:3])
    if program in programs:
        slots = special_slots(app / program)
        check("the main program's signature does not cover Info.plist", slots == 0, f"{slots} special slots")
    check(f"Info.plist names a program that exists ({program})", program in programs and os.access(app / program, os.X_OK))
    icon = app / "Contents/Resources" / plist["CFBundleIconFile"]
    check("Info.plist names an icon that exists", icon.is_file() and icon.read_bytes()[:4] == b"icns")
    package = json.loads((app / APP_FOLDER / "package.json").read_text())
    version = plist["CFBundleShortVersionString"]
    check(f"the version is {package['version']} in both places", version == package["version"], version)
    check("the shell's main file exists", (app / APP_FOLDER / package["main"]).is_file(), package["main"])
    size = sum((app / name).lstat().st_size for name in found)
    print(f"info    {FINAL_APP}: {len(found)} files, {size:,} bytes, macOS {plist['LSMinimumSystemVersion']} or newer")


def macho(path: Path) -> tuple[int, bool] | None:
    """Processor type and whether there is a code signature; None if the file is not a 64-bit Mach-O."""
    with path.open("rb") as file:
        head = file.read(32)
        if len(head) < 32:
            return None
        if struct.unpack(">I", head[:4])[0] in FAT and path.suffix != ".class":
            return 0, False  # several processors in one file: not what we expect in an arm64 download
        magic, cpu, _, _, count, size, _, _ = struct.unpack("<8I", head)
        if magic != MACH_O_64:
            return None
        commands = file.read(size)
    offset, signed = 0, False
    for _ in range(count):
        command, length = struct.unpack_from("<2I", commands, offset)
        signed |= command == LC_CODE_SIGNATURE
        offset += length
    return cpu, signed


def special_slots(path: Path) -> int | None:
    """How many things besides its own bytes (Info.plist, sealed files...) the program's signature covers."""
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 16)[0]
    offset = 32
    for _ in range(count):
        command, length, start = struct.unpack_from("<3I", data, offset)
        if command == LC_CODE_SIGNATURE:
            for index in range(struct.unpack_from(">I", data, start + 8)[0]):
                blob = start + struct.unpack_from(">I", data, start + 12 + 8 * index + 4)[0]
                if struct.unpack_from(">I", data, blob)[0] == CODE_DIRECTORY:
                    return struct.unpack_from(">I", data, blob + 24)[0]
        offset += length
    return None


# ---- Browser launcher ----------------------------------------------------------------------------


def make_launcher(options: argparse.Namespace) -> None:
    game: Path = options.game
    version = version_of(game)
    contents = options.into / LAUNCHER_APP / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    (contents / "Resources").mkdir()
    program = contents / "MacOS/ForestFPSBrowser"
    shutil.copyfile(options.program, program)
    program.chmod(0o755)
    shutil.copyfile(game / "mac/icon.icns", contents / "Resources" / ICON)
    plist = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleDisplayName": "Forest FPS (Browser)",
        "CFBundleExecutable": program.name,
        "CFBundleIconFile": ICON,
        "CFBundleIdentifier": f"{BUNDLE_ID}.browser",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "Forest FPS (Browser)",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSApplicationCategoryType": CATEGORY,
        "LSMinimumSystemVersion": "13.0",
        "LSUIElement": True,  # no Dock icon: the program has no window of its own
        "NSHighResolutionCapable": True,
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(plist))


def check_launcher(options: argparse.Namespace) -> None:
    with zipfile.ZipFile(options.zip) as archive, tempfile.TemporaryDirectory() as folder:
        names = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
        outside = [name for name in names if not name.startswith(f"{LAUNCHER_APP}/Contents/")]
        check(f"launcher zip holds only {LAUNCHER_APP}", not outside, outside)
        plist = plistlib.loads(archive.read(f"{LAUNCHER_APP}/Contents/Info.plist"))
        name = f"{LAUNCHER_APP}/Contents/MacOS/{plist['CFBundleExecutable']}"
        check("its program can be executed", bool(archive.getinfo(name).external_attr >> 16 & 0o111))
        program = Path(archive.extract(name, folder))
        found = macho(program)
        check("its program is arm64 and signed", found == (CPU_ARM64, True), found)
        check("it shows no Dock icon and has its own identifier", plist["LSUIElement"] and plist["CFBundleIdentifier"] == f"{BUNDLE_ID}.browser")


# ---- Facts ---------------------------------------------------------------------------------------

NOT_VERIFIED = {
    "overlay": [
        "macOS starts Forest FPS.app: official Electron programs, a changed Info.plist, no seal over the app folder",
        "drawing on the Mac's graphics chip, and its speed",
        "pointer capture, Esc, full screen, trackpad and keyboard on a Mac",
        "sound",
        "menu bar, Dock icon, About panel and save dialogs on a Mac",
    ],
    "launcher": [
        "macOS accepts the app's signature and starts it",
        "it opens the browser on a Mac, and a second start finds the first",
        "the game in Safari (never run there)",
        "drawing on the Mac's graphics chip, its speed, and sound",
    ],
}


def output_of(*command: str) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def facts(options: argparse.Namespace) -> None:
    artifact: Path = options.artifact
    overlay = options.kind == "overlay"
    lock = json.loads(LOCK.read_text())
    checks, skipped = [], []
    for file in options.checks:
        for line in file.read_text().splitlines():
            status, _, text = line.partition(" ")
            if status == "ok":
                checks.append({"name": text.strip(), "status": "ok", "detail": ""})
            elif status == "SKIPPED":
                name, _, reason = text.strip().partition(": ")
                checks.append({"name": name, "status": "skipped", "detail": reason})
                skipped.append(f"{name} (could not be checked in this build: {reason})")
    tools = {"node": output_of("node", "--version"), "npm": output_of("npm", "--version"), "python": platform.python_version()}
    if overlay:
        tools["electron"] = lock["electron"]["version"]
    else:
        tools |= {"go": output_of("go", "version"), "rcodesign": lock["rcodesign"]["version"]}
    result = {
        "artifact": artifact.name,
        "bytes": artifact.stat().st_size,
        "sha256": sha256(artifact),
        "app": FINAL_APP if overlay else LAUNCHER_APP,
        "bundle_id": BUNDLE_ID if overlay else f"{BUNDLE_ID}.browser",
        "version": version_of(options.game),
        "demo": "03",
        "source": {
            "mode": options.mode,
            "commit": options.commit,
            "dirty": options.dirty == "true",
            "build_scripts_dirty": options.tools_dirty == "true",
        },
        "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tools": tools,
        "checks": checks,
        "not_verified": NOT_VERIFIED[options.kind] + skipped,
    }
    if overlay:
        pin = lock["electron"]["darwin-arm64"]
        result["base"] = {"url": pin["url"], "sha256": pin["sha256"], "bytes": pin["bytes"], "unpacked_app": "Electron.app"}
        result["final_app"] = FINAL_APP
    artifact.with_name(f"{artifact.name}.build.json").write_text(json.dumps(result, indent=2) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True, metavar="command")

    def command(name: str, function, **arguments: dict) -> None:
        sub = commands.add_parser(name)
        sub.set_defaults(function=function)
        for argument, settings in arguments.items():
            sub.add_argument(argument, **settings)

    path, needed = {"type": Path}, {"type": Path, "required": True}
    text = {"required": True}
    command("fetch", fetch, tool={}, system={})
    command("check-dist", check_dist, dist=path)
    command("make-overlay", make_overlay, **{"--game": needed, "--electron": needed, "--zip": needed})
    command("check-overlay", check_overlay, zip=path)
    command("assemble", assemble, **{"--electron": needed, "--overlay": needed, "--into": needed})
    command("make-launcher", make_launcher, **{"--game": needed, "--program": needed, "--into": needed})
    command("check-launcher", check_launcher, zip=path)
    command("facts", facts, **{
        "--artifact": needed, "--game": needed, "--kind": {"required": True, "choices": list(NOT_VERIFIED)},
        "--checks": {"type": Path, "nargs": "+", "required": True},
        "--mode": text, "--commit": text, "--dirty": text, "--tools-dirty": text,
    })
    options = parser.parse_args()
    options.function(options)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
