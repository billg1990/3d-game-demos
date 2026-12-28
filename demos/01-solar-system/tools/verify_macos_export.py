#!/usr/bin/env python3
"""Check an exported macOS app as far as that is possible without a Mac.

Usage:
    verify_macos_export.py <zip or .app folder> [--arch universal|arm64] [--project <dir>]
                           [--json <file>] [--any-app]

Prints one line per check and ends with "VERIFY OK" or "VERIFY FAILED"; the exit code is 0 only if
every check passed. Line starts: ok, FAIL, warn (does not fail), info, SKIPPED.

What it checks: the layout of the zip, Info.plist, the Mach-O executable, the code signature (it
recomputes every hash the signature holds), the seal over the other files in the app, and the
contents of the game's .pck file compared with the project folder.

What it cannot check: whether macOS accepts the app. Only `codesign --verify --deep --strict` and
starting the app on a Mac show that.

--arch      architectures the app must have; the default comes from the file name (…-arm64.zip,
            …-universal.zip), and without one only arm64 is required
--project   Godot project the app was exported from (default: the folder above tools/). The expected
            bundle identifier and version are read from its export_presets.cfg.
--json      also write the results and the measured numbers to a file
--any-app   only the checks that hold for every signed app, also one that was not made by this
            project. Used to test this script against an app that Apple has notarized.

Only the Python standard library is used. Runs on Linux and macOS. Sources for the formats: Apple's
cs_blobs.h (xnu) for the signature, core/io/file_access_pack.cpp (Godot 4.8) for the .pck file.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import plistlib
import re
import stat
import struct
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

EXPECTED_ARCHS = {"universal": {"arm64", "x86_64"}, "arm64": {"arm64"}}
CPU_NAMES = {0x0100000C: "arm64", 0x01000007: "x86_64"}
SIZE_NOTE = 100_000_000
HASHES = {1: ("sha1", 20), 2: ("sha256", 32), 3: ("sha256", 20), 4: ("sha384", 48)}
STRENGTH = [1, 3, 2, 4]  # hash types from weakest to strongest, the order the macOS kernel uses
SIGNATURE_FLAGS = {
    0x2: "adhoc", 0x100: "hard", 0x200: "kill", 0x800: "restrict", 0x1000: "enforcement",
    0x2000: "library-validation", 0x10000: "hardened-runtime", 0x20000: "linker-signed",
}
SLOT_NAMES = {1: "Info.plist", 2: "requirements", 3: "CodeResources", 5: "entitlements",
              7: "DER entitlements"}
# Folders that must never be in the game's pack.
FORBIDDEN = ("tests/", "tools/", "docs/", "build/")


class Broken(Exception):
    """The file cannot be parsed any further."""


@dataclass
class Report:
    lines: list[dict[str, str]] = field(default_factory=list)
    facts: dict[str, object] = field(default_factory=dict)

    def add(self, status: str, text: str) -> None:
        self.lines.append({"status": status, "text": text})
        print(f"{status:<8}{text}")

    def check(self, passed: bool, text: str, problem: str = "") -> bool:
        self.add("ok" if passed else "FAIL", text if passed or not problem else f"{text}: {problem}")
        return passed

    @property
    def failures(self) -> int:
        return sum(line["status"] == "FAIL" for line in self.lines)


def some(items: list[str], limit: int = 5) -> str:
    """A short list for a message."""
    more = f" and {len(items) - limit} more" if len(items) > limit else ""
    return ", ".join(items[:limit]) + more


# --- The app, in a zip or in a folder ---------------------------------------------------------------


class Bundle:
    """Files of one .app; paths are relative to the .app folder."""

    def __init__(self, path: Path, report: Report) -> None:
        self.app_name = ""
        self.modes: dict[str, int] = {}
        self._zip: zipfile.ZipFile | None = None
        self._root = path
        if path.is_dir():
            self._open_folder(path, report)
        else:
            self._open_zip(path, report)

    def _open_folder(self, path: Path, report: Report) -> None:
        self.app_name = path.name
        report.check(path.suffix == ".app", f"app folder is named {path.name}", "expected a .app folder")
        for folder, subfolders, files in os.walk(path):
            links = [name for name in subfolders if os.path.islink(os.path.join(folder, name))]
            for name in files + links:
                full = Path(folder) / name
                self.modes[full.relative_to(path).as_posix()] = full.lstat().st_mode
        links = [name for name, mode in self.modes.items() if stat.S_ISLNK(mode)]
        report.check(not links, "no symbolic links in the app", some(links))

    def _open_zip(self, path: Path, report: Report) -> None:
        try:
            self._zip = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile) as error:
            raise Broken(f"cannot open the zip: {error}")
        entries = [info for info in self._zip.infolist() if not info.is_dir()]
        names = [info.filename for info in entries]
        unsafe = [n for n in names if n.startswith("/") or "\\" in n or ".." in n.split("/")]
        links = [i.filename for i in entries if stat.S_ISLNK(i.external_attr >> 16)]
        report.check(not unsafe, "zip paths are all relative and stay inside", some(unsafe))
        report.check(not links, "no symbolic links in the zip", some(links))
        report.check(len(set(names)) == len(names), "no file is in the zip twice")
        tops = sorted({name.split("/")[0] for name in names})
        if not report.check(len(tops) == 1 and tops[0].endswith(".app"),
                            f"zip holds exactly one app ({some(tops)})", "expected one top-level .app"):
            raise Broken("cannot tell which app to check")
        self.app_name = tops[0]
        for info in entries:
            self.modes[info.filename[len(self.app_name) + 1:]] = info.external_attr >> 16

    def read(self, name: str) -> bytes:
        try:
            if self._zip:
                return self._zip.read(f"{self.app_name}/{name}")
            return (self._root / name).read_bytes()
        except (OSError, KeyError, zipfile.BadZipFile) as error:
            raise Broken(f"cannot read {name}: {error}")


# --- Mach-O executable ------------------------------------------------------------------------------


@dataclass
class Slice:
    arch: str
    data: memoryview
    is_executable: bool = False
    platform: int = 0
    minimum_os: tuple[int, int] = (0, 0)
    signature: tuple[int, int] | None = None  # offset, size
    dylibs: list[str] = field(default_factory=list)


def mach_o_slices(data: bytes, report: Report) -> list[Slice]:
    """Split a fat or thin Mach-O file and read the load commands that matter here."""
    view = memoryview(data)
    magic = struct.unpack_from(">I", data)[0]
    parts: list[tuple[int, int, int]] = []  # offset, size, log2(alignment)
    if magic in (0xCAFEBABE, 0xCAFEBABF):
        layout = ">IIIII" if magic == 0xCAFEBABE else ">IIQQII"
        for index in range(struct.unpack_from(">I", data, 4)[0]):
            entry = struct.unpack_from(layout, data, 8 + index * struct.calcsize(layout))
            parts.append((entry[2], entry[3], entry[4]))
        # macOS maps a slice in memory pages, so its start must fit the page size (16 KB on arm64).
        crooked = [str(offset) for offset, _, align in parts if offset % (1 << align) or offset % 0x1000]
        report.check(not crooked, "slices of the universal binary are aligned", some(crooked))
    else:
        parts.append((0, len(data), 14))

    slices = []
    for offset, size, _ in parts:
        body = view[offset:offset + size]
        if len(body) != size:
            raise Broken("the executable is cut off")
        if struct.unpack_from("<I", body)[0] != 0xFEEDFACF:
            raise Broken("the executable is not a 64-bit Mach-O file")
        cpu, _, file_type, command_count = struct.unpack_from("<IIII", body, 4)
        part = Slice(CPU_NAMES.get(cpu, hex(cpu)), body, is_executable=file_type == 2)
        position = 32
        for _ in range(command_count):
            command, length = struct.unpack_from("<II", body, position)
            if command == 0x32:  # LC_BUILD_VERSION
                part.platform, version = struct.unpack_from("<II", body, position + 8)
                part.minimum_os = (version >> 16, version >> 8 & 0xFF)
            elif command == 0x24:  # LC_VERSION_MIN_MACOSX, the older form
                version = struct.unpack_from("<I", body, position + 8)[0]
                part.platform, part.minimum_os = 1, (version >> 16, version >> 8 & 0xFF)
            elif command == 0x1D:  # LC_CODE_SIGNATURE
                part.signature = struct.unpack_from("<II", body, position + 8)
            elif command & 0x7FFFFFFF in (0xC, 0x18, 0x1F):  # LC_LOAD_DYLIB, _WEAK_, _REEXPORT_
                start = position + struct.unpack_from("<I", body, position + 8)[0]
                name = bytes(body[start:position + length]).split(b"\0")[0]
                part.dylibs.append(name.decode(errors="replace"))
            position += length
        slices.append(part)
    return slices


# --- Code signature ---------------------------------------------------------------------------------


@dataclass
class CodeDirectory:
    blob: bytes
    version: int
    flags: int
    identifier: str
    team: str
    hash_type: int
    page_size: int
    code_limit: int
    special: dict[int, bytes]
    code: list[bytes]
    runtime: str


def parse_code_directory(blob: bytes) -> CodeDirectory:
    (version, flags, hash_offset, ident_offset, special_count, code_count, code_limit, hash_size,
     hash_type, _, page_shift) = struct.unpack_from(">7I4B", blob, 8)

    def text(offset: int) -> str:
        return blob[offset:blob.index(b"\0", offset)].decode(errors="replace")

    def slot(index: int) -> bytes:
        value = blob[hash_offset + index * hash_size:hash_offset + (index + 1) * hash_size]
        if len(value) != hash_size:
            raise Broken("the CodeDirectory is cut off")
        return value

    if hash_type not in HASHES or HASHES[hash_type][1] != hash_size:
        raise Broken(f"unknown hash type {hash_type} with size {hash_size}")
    team_offset = struct.unpack_from(">I", blob, 48)[0] if version >= 0x20200 else 0
    limit64 = struct.unpack_from(">Q", blob, 56)[0] if version >= 0x20300 else 0
    runtime = struct.unpack_from(">I", blob, 88)[0] if version >= 0x20500 else 0
    return CodeDirectory(
        blob=blob, version=version, flags=flags, identifier=text(ident_offset),
        team=text(team_offset) if team_offset else "", hash_type=hash_type,
        page_size=1 << page_shift if page_shift else 0, code_limit=limit64 or code_limit,
        special={n: slot(-n) for n in range(1, special_count + 1)},
        code=[slot(n) for n in range(code_count)],
        runtime=f"{runtime >> 16}.{runtime >> 8 & 0xFF}" if runtime else "",
    )


def signature_blobs(part: Slice) -> tuple[list[CodeDirectory], dict[int, bytes]]:
    """The CodeDirectories (strongest hash first) and the other parts, slot number -> blob."""
    assert part.signature
    offset, size = part.signature
    area = bytes(part.data[offset:offset + size])
    if len(area) != size or size < 12:
        raise Broken("the signature is cut off")
    magic, length, count = struct.unpack_from(">III", area)
    if magic != 0xFADE0CC0 or length > size:
        raise Broken(f"no signature found where LC_CODE_SIGNATURE points (magic {magic:#x})")
    directories, blobs = [], {}
    for index in range(count):
        slot, start = struct.unpack_from(">II", area, 12 + index * 8)
        blob = area[start:start + struct.unpack_from(">I", area, start + 4)[0]]
        # Apple's tools put the main CodeDirectory in slot 0 and others in 0x1000 and up. Godot puts
        # both of its CodeDirectories in slot 0. The macOS kernel accepts that: it uses the strongest.
        if slot == 0 or 0x1000 <= slot < 0x1005:
            directories.append(parse_code_directory(blob))
        elif slot in blobs:
            raise Broken(f"signature slot {slot} is there twice")
        else:
            blobs[slot] = blob
    return sorted(directories, key=lambda d: STRENGTH.index(d.hash_type), reverse=True), blobs


def check_signature(part: Slice, info_plist: bytes, resources: bytes, identifier: str,
                    any_app: bool, report: Report) -> dict[str, object]:
    arch = part.arch
    if not report.check(part.signature is not None, f"{arch}: has a code signature"):
        return {}
    directories, blobs = signature_blobs(part)
    if not directories:
        raise Broken(f"{arch}: the signature has no CodeDirectory")
    main = directories[0]
    names = [name for bit, name in SIGNATURE_FLAGS.items() if main.flags & bit]
    cms = len(blobs.get(0x10000, b"")) - 8
    entitlements = plistlib.loads(blobs[5][8:]) if 5 in blobs else None
    kinds = " and ".join(HASHES[d.hash_type][0] for d in directories)
    cdhash = hashlib.new(HASHES[main.hash_type][0], main.blob).hexdigest()[:40]

    report.add("info", f"{arch}: CodeDirectory version {main.version:#x}, flags {main.flags:#x} "
                       f"({', '.join(names) or 'none'}), hashes {kinds}, page size {main.page_size}, "
                       f"runtime {main.runtime or 'none'}, team {main.team or 'none'}")
    report.add("info", f"{arch}: CMS signature {'none' if cms <= 0 else f'{cms} bytes'}, "
                       f"entitlements {entitlements if entitlements is not None else 'none'}, cdhash {cdhash}")
    report.check(not main.flags & 0x20000, f"{arch}: signed after linking, not only by the linker")
    report.check(main.identifier == identifier, f"{arch}: signed as {main.identifier}", f"expected {identifier}")
    types = [d.hash_type for d in directories]
    report.check(2 in types and len(set(types)) == len(types),
                 f"{arch}: has one SHA-256 CodeDirectory, and no kind of hash twice")
    others = [d for d in directories if (d.identifier, d.flags) != (main.identifier, main.flags)]
    report.check(not others, f"{arch}: all {len(directories)} CodeDirectories agree on name and flags")
    if not any_app:
        report.check(bool(main.flags & 0x2), f"{arch}: signature is ad-hoc")
        report.check(cms <= 0 and not main.team, f"{arch}: no certificate and no team id, as ad-hoc needs")

    for directory in directories:
        kind = HASHES[directory.hash_type][0]
        size = HASHES[directory.hash_type][1]

        def digest(data: bytes | memoryview) -> bytes:
            return hashlib.new(kind, data).digest()[:size]

        step = directory.page_size or max(directory.code_limit, 1)
        pages = range(0, directory.code_limit, step)
        covers = directory.code_limit == part.signature[0] and len(pages) == len(directory.code)
        report.check(covers, f"{arch}: {kind} page hashes cover everything before the signature",
                     f"limit {directory.code_limit}, signature at {part.signature[0]}, "
                     f"{len(directory.code)} hashes for {len(pages)} pages")
        wrong = [hex(start) for start, expected in zip(pages, directory.code)
                 if digest(part.data[start:min(start + step, directory.code_limit)]) != expected]
        report.check(not wrong, f"{arch}: all {len(directory.code)} {kind} page hashes match",
                     f"{len(wrong)} wrong, at {some(wrong)}")

        contents = {1: info_plist, 3: resources, **{n: b for n, b in blobs.items() if n < 0x1000}}
        bad = []
        for number in sorted(directory.special.keys() | contents.keys()):
            stored = directory.special.get(number, b"")
            if any(stored) != (number in contents):
                bad.append(f"slot -{number} is {'filled without content' if any(stored) else 'missing'}")
            elif any(stored) and stored != digest(contents[number]):
                bad.append(f"slot -{number} ({SLOT_NAMES.get(number, 'other')}) does not match")
        sealed = ", ".join(SLOT_NAMES.get(n, f"slot -{n}") for n in sorted(contents))
        report.check(not bad, f"{arch}: {kind} hashes of {sealed} match", some(bad))

    return {"arch": arch, "minimum_macos": ".".join(map(str, part.minimum_os)), "flags": names,
            "identifier": main.identifier, "hashes": kinds, "page_size": main.page_size,
            "team": main.team, "cms_bytes": max(cms, 0), "entitlements": entitlements, "cdhash": cdhash}


def check_seal(bundle: Bundle, seal: bytes, executable: str, cache: dict[str, bytes], report: Report) -> None:
    """Compare the files in the app with the list in _CodeSignature/CodeResources."""
    listing = plistlib.loads(seal)
    sealed: dict[str, dict] = listing.get("files2", {})
    wrong, missing, nested = [], [], 0
    for name, entry in sealed.items():
        path = f"Contents/{name}"
        entry = entry if isinstance(entry, dict) else {"hash": entry}
        if "cdhash" in entry:
            nested += 1  # a signed program inside the app; it has its own signature
        elif path not in bundle.modes:
            if not entry.get("optional"):
                missing.append(name)
        elif "hash2" in entry:
            data = cache.get(path) or bundle.read(path)
            if hashlib.sha256(data).digest() != entry["hash2"]:
                wrong.append(name)
        elif "symlink" not in entry:
            wrong.append(f"{name} (no SHA-256)")
    report.check(bool(sealed) and not missing, f"all {len(sealed)} sealed files are there", some(missing))
    report.check(not wrong, "SHA-256 of every sealed file matches", some(wrong))
    if nested:
        report.add("warn", f"{nested} nested signed program(s) were not checked")

    # Added files: everything must be sealed or left out by a rule. macOS always leaves out the
    # signature itself and a stapled notarization ticket (Contents/CodeResources).
    omit = [rule for rule, value in listing.get("rules2", {}).items()
            if isinstance(value, dict) and value.get("omit")]
    omit += [r"^_CodeSignature/", r"^CodeResources$", r"^_MASReceipt/"]
    extra = []
    for path in bundle.modes:
        name = path[len("Contents/"):] if path.startswith("Contents/") else None
        if path == executable or name in sealed:
            continue
        if name is None or not any(re.search(rule, name) for rule in omit):
            extra.append(path)
    report.check(not extra, "no file was added after signing", some(extra))


# --- Godot pack -------------------------------------------------------------------------------------


@dataclass
class Pack:
    engine: str
    files: dict[str, tuple[int, int, bytes]]  # path -> offset, size, MD5
    data: bytes

    def read(self, path: str) -> bytes:
        offset, size, _ = self.files[path]
        return self.data[offset:offset + size]


def parse_pack(data: bytes) -> Pack:
    """Read the file table of a .pck, format 2 to 4 (Godot 4.x)."""
    magic, version, major, minor, patch, flags, base = struct.unpack_from("<4sIIIIIQ", data)
    if magic != b"GDPC" or version not in (2, 3, 4):
        raise Broken(f"not a known .pck file (magic {magic!r}, format {version})")
    if flags & 1:
        raise Broken("the .pck file table is encrypted")
    position = struct.unpack_from("<Q", data, 32)[0] if version >= 3 else 96
    count = struct.unpack_from("<I", data, position)[0]
    position += 4
    files = {}
    for _ in range(count):
        length = struct.unpack_from("<I", data, position)[0]
        name = data[position + 4:position + 4 + length].rstrip(b"\0").decode()
        offset, size, md5, _ = struct.unpack_from("<QQ16sI", data, position + 4 + length)
        files[re.sub("^res://", "", name)] = (base + offset, size, md5)
        position += 4 + length + 36
    return Pack(f"{major}.{minor}.{patch}", files, data)


def excluded(path: str, filters: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in filters)


def expected_in_pack(project: Path, filters: list[str]) -> list[str]:
    """Pack paths that must exist, derived from the project folder."""
    wanted = []
    for folder, subfolders, files in os.walk(project):
        if ".gdignore" in files:
            subfolders.clear()
            continue
        subfolders[:] = [name for name in subfolders if not name.startswith(".")]
        for name in files:
            path = (Path(folder) / name).relative_to(project).as_posix()
            if excluded(path, filters):
                continue
            if name.endswith(".import"):
                importer = re.search(r'^importer="(.*)"', (project / path).read_text(), re.MULTILINE)
                if importer and importer[1] == "keep":
                    wanted.append(path[:-len(".import")])
                elif not importer or importer[1] != "skip":
                    wanted.append(path)
            elif name.endswith((".gd", ".tscn", ".tres", ".gdshader", ".gdshaderinc")) or path.startswith("data/"):
                wanted.append(path)
    return wanted


def check_pack(data: bytes, project: Path | None, filters: list[str], report: Report) -> None:
    pack = parse_pack(data)
    files = pack.files
    report.facts.update(pack_files=len(files), engine=pack.engine)
    report.add("info", f"pack: {len(files)} files, written by Godot {pack.engine}")
    damaged = [name for name, (offset, size, md5) in files.items()
               if offset + size > len(data) or hashlib.md5(data[offset:offset + size]).digest() != md5]
    report.check(not damaged, "pack: MD5 of every file matches", some(damaged))

    unwanted = [n for n in files if n.startswith(FORBIDDEN) or "alt-realdata" in n or excluded(n, filters)]
    report.check(not unwanted, "pack: nothing from tests, tools, docs, build or alt-realdata", some(unwanted))
    compiled = [name for name in files if name.endswith(".gdc")]
    report.check("project.binary" in files and bool(compiled),
                 f"pack: has project.binary and {len(compiled)} compiled scripts")

    # .import and .remap files say where the converted file is; every one of those must be in the pack.
    lost = []
    for name in files:
        if name.endswith((".import", ".remap")):
            targets = re.findall(r'^path(?:\.\w+)?="res://(.*)"', pack.read(name).decode(), re.MULTILINE)
            lost += [f"{name} -> {target}" for target in targets if target not in files]
            if not targets:
                lost.append(f"{name} (points to nothing)")
    report.check(not lost, "pack: every imported or converted file is there", some(lost))

    if project is None:
        report.add("SKIPPED", "pack: comparison with the project folder (no project.godot found)")
        return
    settings = (project / "project.godot").read_text(encoding="utf-8")
    scene = re.search(r'^run/main_scene="res://(.*)"', settings, re.MULTILINE)
    main = scene[1] if scene else "?"
    report.check(main in files or f"{main}.remap" in files, f"pack: has the main scene {main}")
    expected = expected_in_pack(project, filters)
    absent = [name for name in expected if name not in files and f"{name}.remap" not in files]
    imports = sum(name.startswith("assets/") and name.endswith(".import") for name in expected)
    shaders = sum(".gdshader" in name for name in expected)
    report.check(bool(expected) and not absent,
                 f"pack: has all {len(expected)} files expected from the project "
                 f"({imports} imported assets, {shaders} shader files)", some(absent))


# --- All together -----------------------------------------------------------------------------------


def preset_value(project: Path | None, key: str) -> list[str]:
    """All values of one string option in the project's macOS export presets."""
    try:
        text = (project / "export_presets.cfg").read_text(encoding="utf-8") if project else ""
    except OSError:
        text = ""
    return sorted(set(re.findall(rf'^{re.escape(key)}="(.*)"', text, re.MULTILINE)))


def check_info_plist(info: dict, executables: list[str], project: Path | None, any_app: bool, report: Report) -> None:
    name = info.get("CFBundleExecutable")
    report.check(executables == [f"Contents/MacOS/{name}"], f"Info.plist: executable is '{name}'",
                 f"found {some(executables)}")
    report.check(info.get("CFBundlePackageType") == "APPL", "Info.plist: package type is APPL")
    report.check(info.get("NSHighResolutionCapable") is True, "Info.plist: uses the full Retina resolution")
    version = f"{info.get('CFBundleShortVersionString')} ({info.get('CFBundleVersion')})"
    if any_app:
        report.add("info", f"Info.plist: {info.get('CFBundleIdentifier')}, version {version}")
    else:
        for key, option in (("CFBundleIdentifier", "application/bundle_identifier"),
                            ("CFBundleShortVersionString", "application/short_version"),
                            ("CFBundleVersion", "application/version")):
            expected = preset_value(project, option)
            if expected:
                report.check([info.get(key)] == expected, f"Info.plist: {key} is {info.get(key)}",
                             f"export_presets.cfg says {some(expected)}")
            else:
                report.add("SKIPPED", f"Info.plist: {key} is {info.get(key)}, no export_presets.cfg to compare")


def minimum_macos(info: dict, arch: str) -> tuple[int, int]:
    value = info.get("LSMinimumSystemVersionByArchitecture", {}).get(arch) or info.get("LSMinimumSystemVersion", "0")
    numbers = [int(part) for part in str(value).split(".")] + [0]
    return numbers[0], numbers[1]


def verify(target: Path, arch: str | None, project: Path | None, any_app: bool, report: Report) -> None:
    if target.is_file():
        size = target.stat().st_size
        report.facts["zip_bytes"] = size
        if size > SIZE_NOTE:
            report.add("warn", f"zip is {size:,} bytes; GitHub refuses files over 100 MB in a git repository "
                               "(workflow artifacts and release assets may be bigger)")
        else:
            report.add("info", f"zip is {size:,} bytes")

    bundle = Bundle(target, report)
    executables = [name for name in bundle.modes if re.fullmatch(r"Contents/MacOS/[^/]+", name)]
    packs = [name for name in bundle.modes if re.fullmatch(r"Contents/Resources/[^/]+\.pck", name)]
    required = ["Contents/Info.plist", "Contents/_CodeSignature/CodeResources"]
    if not any_app:
        required.append("Contents/Resources/icon.icns")
    absent = [name for name in required if name not in bundle.modes]
    absent += [] if executables else ["Contents/MacOS/<executable>"]
    absent += [] if packs or any_app else ["Contents/Resources/<name>.pck"]
    if not report.check(not absent, "the app has all files it needs", f"missing {some(absent)}"):
        raise Broken("not a complete app")

    info_data, seal = bundle.read(required[0]), bundle.read(required[1])
    try:
        info = plistlib.loads(info_data)
    except Exception as error:  # plistlib raises many kinds
        raise Broken(f"cannot read Info.plist: {error}")
    check_info_plist(info, executables, project, any_app, report)
    executable = f"Contents/MacOS/{info.get('CFBundleExecutable')}"
    if executable not in bundle.modes:
        raise Broken(f"no {executable}")
    mode = stat.S_IMODE(bundle.modes[executable])
    report.check(mode & 0o111 == 0o111, f"executable may be run (mode {mode:o})", "execute permission is missing")
    if not any_app:
        report.check(bundle.read(required[2])[:4] == b"icns", "icon.icns is an icon file")
        wanted_pack = f"Contents/Resources/{info.get('CFBundleExecutable')}.pck"
        report.check(packs == [wanted_pack], "the pack is named like the executable", f"found {some(packs)}")

    program = bundle.read(executable)
    slices = mach_o_slices(program, report)
    archs = {part.arch for part in slices}
    report.facts.update(app=bundle.app_name, architectures=sorted(archs), executable_bytes=len(program))
    if arch:
        report.check(archs == EXPECTED_ARCHS[arch], f"architectures: {', '.join(sorted(archs))}",
                     f"expected {arch} ({', '.join(sorted(EXPECTED_ARCHS[arch]))})")
    else:
        report.check("arm64" in archs, f"architectures: {', '.join(sorted(archs))}", "arm64 is missing")

    report.facts["signatures"] = signatures = []
    for part in slices:
        report.check(part.is_executable and part.platform == 1, f"{part.arch}: is a 64-bit macOS program")
        plist_minimum = minimum_macos(info, part.arch)
        report.check(plist_minimum >= part.minimum_os,
                     f"{part.arch}: needs macOS {'.'.join(map(str, plist_minimum))} or later "
                     f"(program built for {'.'.join(map(str, part.minimum_os))})",
                     "Info.plist allows older systems than the program supports")
        foreign = [lib for lib in part.dylibs if not lib.startswith(("/usr/lib/", "/System/Library/"))]
        report.check(not foreign, f"{part.arch}: loads only libraries that are part of macOS "
                                  f"({len(part.dylibs)})", some(foreign))
        signatures.append(check_signature(part, info_data, seal, info.get("CFBundleIdentifier", ""), any_app, report))

    cache: dict[str, bytes] = {}
    if packs and not any_app:
        cache[packs[0]] = bundle.read(packs[0])
        report.facts["pack_bytes"] = len(cache[packs[0]])
    check_seal(bundle, seal, executable, cache, report)
    if packs and not any_app:
        filters = [f.strip() for value in preset_value(project, "exclude_filter") for f in value.split(",") if f.strip()]
        check_pack(cache[packs[0]], project, filters, report)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check an exported macOS app without a Mac.")
    parser.add_argument("target", type=Path, help="the exported .zip or an unpacked .app folder")
    parser.add_argument("--arch", choices=sorted(EXPECTED_ARCHS), help="architectures the app must have")
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="Godot project folder (default: the folder above tools/)")
    parser.add_argument("--json", type=Path, help="write the results to this file")
    parser.add_argument("--any-app", action="store_true", help="skip the checks that are about this game")
    args = parser.parse_args()
    if not args.target.exists():
        parser.error(f"{args.target} does not exist")
    arch = args.arch
    if arch is None and not args.any_app:
        arch = next((name for name in EXPECTED_ARCHS if name in args.target.stem.split("-")), None)
    project = args.project if (args.project / "project.godot").is_file() else None

    report = Report()
    try:
        verify(args.target, arch, project, args.any_app, report)
    except (Broken, struct.error, ValueError, KeyError, IndexError, plistlib.InvalidFileException) as error:
        report.check(False, "the file can be read to the end", f"{type(error).__name__}: {error}")
    passed = sum(line["status"] == "ok" for line in report.lines)
    if args.json:
        result = {"passed": report.failures == 0, "facts": report.facts, "checks": report.lines}
        args.json.write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
    if report.failures:
        print(f"VERIFY FAILED ({report.failures} of {passed + report.failures} checks failed)")
        return 1
    print(f"VERIFY OK ({passed} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
