"""Makes small stand-in artifacts that follow the builder contract (not real apps).

make.py <01|02|03> <source mode> <out folder>. Environment: STANDIN_TEXT changes the content, STANDIN_FAULT
breaks something on purpose, MAC_BUILDS_CACHE gets the stand-in for the official Electron zip.
"""
import hashlib
import json
import os
import random
import stat
import sys
import zipfile
from pathlib import Path

demo, mode, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
text, fault = os.environ.get("STANDIN_TEXT", "one"), os.environ.get("STANDIN_FAULT", "")
out.mkdir(parents=True, exist_ok=True)


def make_zip(path, entries):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, kind, data in entries:
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = {"link": stat.S_IFLNK | 0o755, "program": stat.S_IFREG | 0o755,
                                  "file": stat.S_IFREG | 0o644}[kind] << 16
            z.writestr(info, data)


def facts(path, app, **more):
    data = path.read_bytes()
    result = {"artifact": path.name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "app": app,
              "bundle_id": "test.standin", "version": "0.0.1", "demo": demo,
              "source": {"mode": mode, "commit": "0" * 40, "dirty": mode == "worktree"},
              "built_utc": "2026-01-01T00:00:00Z", "tools": {}, "checks": [],
              "not_verified": ["stand-in for a test, not an app"], **more}
    if fault == "facts":
        result["sha256"] = "0" * 64
    path.with_name(path.name + ".build.json").write_text(json.dumps(result, indent=1))


def app(name, size):
    noise = random.Random(name + text).randbytes(size)
    return [(f"{name}/Contents/Info.plist", "file", f"<plist>{name} {text}</plist>"),
            (f"{name}/Contents/MacOS/{name[:-4]}", "file" if fault == "program" else "program", f"program {text}"),
            (f"{name}/Contents/Resources/game.pck", "file", noise)]


if demo in ("01", "02"):
    name, zip_name, size = {"01": ("Solar System.app", "SolarSystem-macos-arm64.zip", 20_000),
                            "02": ("Forest Warrior.app", "ForestWarrior-macos-arm64.zip", 230_000)}[demo]
    entries = app(name, size)
    if fault == "path":
        entries.append(("../outside.txt", "file", "must never be unpacked"))
    make_zip(out / zip_name, entries)
    facts(out / zip_name, name)
    made = [out / zip_name]
else:
    framework = "Electron.app/Contents/Frameworks/Electron Framework.framework"
    cache = Path(os.environ["MAC_BUILDS_CACHE"])
    cache.mkdir(parents=True, exist_ok=True)
    base = cache / "electron-standin.zip"
    make_zip(base, [("LICENSE", "file", "licence"), ("version", "file", "0"),
                    ("Electron.app/Contents/Info.plist", "file", "<plist>Electron</plist>"),
                    ("Electron.app/Contents/MacOS/Electron", "program", "electron program"),
                    ("Electron.app/Contents/Resources/default_app.asar", "file", "default"),
                    (f"{framework}/Versions/A/Electron Framework", "program", "x" * 50_000),
                    (f"{framework}/Versions/Current", "link", "A"),
                    (f"{framework}/Electron Framework", "link", "Versions/Current/Electron Framework")])
    overlay = out / "ForestFPS-electron-overlay.zip"
    make_zip(overlay, [("Contents/Info.plist", "file", f"<plist>Forest FPS {text}</plist>"),
                       ("Contents/Resources/icon.icns", "file", "icon"),
                       ("Contents/Resources/app/main.js", "file", f"// {text}"),
                       ("Contents/Resources/app/dist/index.html", "file", "<html>")])
    data = base.read_bytes()
    facts(overlay, "Forest FPS.app", final_app="Forest FPS.app",
          base={"url": "https://example.invalid/electron-standin.zip", "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data), "unpacked_app": "Electron.app"})
    browser = out / "ForestFPS-Browser-macos-arm64.zip"
    make_zip(browser, app("Forest FPS (Browser).app", 5_000))
    facts(browser, "Forest FPS (Browser).app")
    made = [overlay, browser]
print("ok stand-in made")
print("no last line" if fault == "lastline" else "BUILD OK " + " ".join(map(str, made)))
sys.exit(1 if fault == "exit" else 0)
