#!/usr/bin/env bash
# Builds the Mac versions of the demos on Linux and puts everything the Mac needs into one folder.
#
#   tools/mac-builds/build.sh <01|02|03|all> [--source HEAD|worktree] [--out <folder>]
#
# --source HEAD (default) builds what is committed; "worktree" builds the files on disk and marks the
# result as a test build. --out defaults to builds/mac in this repository.
# Steps: run the builders into a staging folder, check their facts files, cut large files into parts, write
# catalog.txt, SHA256SUMS, install.sh, README.md and BUILD-INFO.json, run the installer test on the result,
# and only then exchange the files in the output folder. A failure at any step leaves that folder as it was.
# Last line on success: BUILDS OK <folder>.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
# shellcheck source=config.sh
source "$here/config.sh"
# The tests replace the real builders with small stand-ins through this variable.
builders="${MAC_BUILDERS_DIR:-$here}"

usage() { sed -n '2,5p' "$0" | sed 's/^# \{0,1\}//'; }
fail() { echo "BUILD FAILED: $*" >&2; exit 1; }

want=""
source_mode="HEAD"
out="$repo/$BUILDS_DIR"
while [[ $# -gt 0 ]]; do
  case "$1" in
    01 | 02 | 03 | all) want="$1" ;;
    --source) source_mode="${2:-}"; shift ;;
    --out) out="${2:-}"; shift ;;
    -h | --help) usage; exit 0 ;;
    *) usage; fail "unknown argument: $1" ;;
  esac
  shift || fail "a value is missing"
done
[[ -n "$want" ]] || { usage; exit 2; }
[[ "$source_mode" == HEAD || "$source_mode" == worktree ]] || fail "--source must be HEAD or worktree"
[[ -n "$out" ]] || fail "--out needs a folder"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
demos=("$want")
[[ "$want" == all ]] && demos=(01 02 03)

work="$(mktemp -d "${TMPDIR:-/tmp}/mac-builds.XXXXXX")"
keep=1
finish() { if [[ "$keep" == 0 ]]; then rm -rf "${work:?}"; else echo "Work folder kept: $work" >&2; fi; }
trap finish EXIT

# 1. The builders.
for demo in "${demos[@]}"; do
  if [[ "$demo" == 03 ]]; then command=("$builders/build_demo03.sh"); else command=("$builders/build_godot_demo.sh" "$demo"); fi
  [[ -x "${command[0]}" ]] || fail "builder not found or not executable: ${command[0]}"
  echo "=== demo $demo: ${command[*]} --source $source_mode"
  mkdir -p "$work/stage/$demo"
  started=$SECONDS
  "${command[@]}" --source "$source_mode" --out "$work/stage/$demo" 2>&1 | tee "$work/builder-$demo.log" ||
    fail "the builder of demo $demo failed; $out is unchanged"
  [[ "$(tail -n 1 "$work/builder-$demo.log")" == "BUILD OK "* ]] ||
    fail "the builder of demo $demo did not end with 'BUILD OK'; $out is unchanged"
  echo "=== demo $demo built in $((SECONDS - started)) s"
done

# 2. and 3. Put the new folder together beside the old one.
version="$(git -C "$repo" rev-parse --short=10 HEAD)"
[[ -z "$(git -C "$repo" status --porcelain -- "${here#"$repo"/}")" ]] || version+="+tool-changes"
[[ "$source_mode" == HEAD ]] || version+="-test-build"
version+=" ($(date -u +'%Y-%m-%d %H:%M') UTC)"
export REPO_SLUG BUILDS_REF BUILDS_DIR INSTALL_DIR_NAME WHOLE_MAX_BYTES PART_BYTES BUILDS_BASE_URL
python3 -I - "$out" "$work/new" "$work/stage" "$here/install.sh" "$version" "${demos[@]}" <<'PY'
import hashlib, json, os, shutil, stat, sys, zipfile
from pathlib import Path

out, new, stage, template = (Path(p) for p in sys.argv[1:5])
version, demos = sys.argv[5], sys.argv[6:]
env = os.environ
WHOLE, PART = int(env["WHOLE_MAX_BYTES"]), int(env["PART_BYTES"])
URL, FOLDER = env["BUILDS_BASE_URL"], env["INSTALL_DIR_NAME"]
KEYS = ("01", "02", "03", "03-browser")


def stop(message):
    sys.exit(f"BUILD FAILED: {message}")


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def need(facts, name, *path):
    value = facts
    for step in path:
        if not isinstance(value, dict) or value.get(step) in (None, ""):
            stop(f"{name}: the field {'.'.join(path)} is missing or empty")
        value = value[step]
    return value


def inspect_zip(path, top):
    """Unpacked bytes and symlink count of a zip whose entries must all lie under top/."""
    size = links = programs = 0
    with zipfile.ZipFile(path) as z:
        broken = z.testzip()
        if broken:
            stop(f"{path.name}: damaged entry {broken}")
        for item in z.infolist():
            parts = item.filename.split("/")
            if parts[0] != top or ".." in parts:
                stop(f"{path.name}: unexpected path {item.filename!r} (everything must lie under {top}/)")
            mode = item.external_attr >> 16
            links += stat.S_ISLNK(mode)
            size += item.file_size
            if parts[1:3] == ["Contents", "MacOS"] and mode & 0o111 and stat.S_ISREG(mode):
                programs += 1
    if top != "Contents" and not programs:
        stop(f"{path.name}: no executable file in {top}/Contents/MacOS")
    return size, links


def base_entry(name, base):
    """The official Electron zip: the installer's checks need its unpacked size and number of links."""
    for field in ("url", "sha256", "bytes", "unpacked_app"):
        need(base, f"{name}, base", field)
    cache = Path(env.get("MAC_BUILDS_CACHE") or Path.home() / ".cache/3d-game-demos/mac-builds")
    found = [p for p in cache.rglob("*") if p.is_file() and p.stat().st_size == base["bytes"]]
    found = [p for p in found if sha256(p) == base["sha256"]]
    if not found:
        stop(f"{name}: the base zip {base['url']} is not in the cache {cache} (the builder should leave it there)")
    unpacked = links = 0
    with zipfile.ZipFile(found[0]) as z:
        for item in z.infolist():
            unpacked += item.file_size
            links += stat.S_ISLNK(item.external_attr >> 16)
        if not any(n.startswith(base["unpacked_app"] + "/Contents/") for n in z.namelist()):
            stop(f"{name}: the base zip holds no {base['unpacked_app']}")
    return {"file": base["url"].rsplit("/", 1)[1], "url": base["url"], "sha256": base["sha256"],
            "bytes": base["bytes"], "unpacked": unpacked, "links": links, "app": base["unpacked_app"]}


def add_artifact(facts_path):
    """Checks one facts file, copies its artifact (whole or in parts) and returns (key, entry)."""
    name = facts_path.name
    facts = json.loads(facts_path.read_text())
    artifact = facts_path.with_name(need(facts, name, "artifact"))
    if name != f"{artifact.name}.build.json":
        stop(f"{name}: does not belong to the artifact it names, {artifact.name}")
    if not artifact.is_file():
        stop(f"{name}: the artifact {artifact.name} is not there")
    digest, size = sha256(artifact), artifact.stat().st_size
    if (digest, size) != (need(facts, name, "sha256"), need(facts, name, "bytes")):
        stop(f"{name}: sha256 or bytes do not match the artifact")
    for path in (("demo",), ("source", "mode"), ("source", "commit"), ("built_utc",), ("version",)):
        need(facts, name, *path)
    base = facts.get("base")
    app = need(facts, name, "final_app" if base else "app")
    key = facts["demo"]
    if key == "03" and not base:
        key = "03-browser"
    if key not in KEYS:
        stop(f"{name}: unknown demo {key!r}")
    if not app.endswith(".app") or app.startswith(".") or set(app) & set("/|\n"):
        stop(f"{name}: unusable app name {app!r}")
    unpacked, links = inspect_zip(artifact, "Contents" if base else app)
    final = facts["source"]["mode"] == "HEAD" and facts["source"].get("dirty") is False
    entry = {"title": app[:-4] + ("" if final else " (TEST BUILD, not final)"), "app": app, "final": final,
             "artifact": artifact.name, "sha256": digest, "bytes": size, "unpacked": unpacked, "links": links,
             "files": [], "facts": facts}
    if base:
        entry["base"] = base_entry(name, base)
    if size <= WHOLE:
        shutil.copyfile(artifact, new / artifact.name)
        entry["files"].append({"name": artifact.name, "sha256": digest, "bytes": size})
        return key, entry
    joined = hashlib.sha256()
    with open(artifact, "rb") as f:
        while data := f.read(PART):
            part = new / f"{artifact.name}.part{len(entry['files']) + 1:02d}"
            part.write_bytes(data)
            entry["files"].append({"name": part.name, "sha256": sha256(part), "bytes": len(data)})
            joined.update(part.read_bytes())
    if joined.hexdigest() != digest:
        stop(f"{artifact.name}: the parts do not join to the original")
    return key, entry


new.mkdir()
catalog = {}
old_info = out / "BUILD-INFO.json"
if old_info.is_file():
    for key, entry in json.loads(old_info.read_text())["demos"].items():
        if key[:2] in demos:
            continue
        for item in entry["files"]:   # demos that are not rebuilt keep their files
            source = out / item["name"]
            if not source.is_file() or sha256(source) != item["sha256"]:
                stop(f"{source} is missing or changed since it was built; rebuild demo {key[:2]} too")
            shutil.copyfile(source, new / item["name"])
        catalog[key] = entry
for demo in demos:
    for path in sorted((stage / demo).glob("*.build.json")):
        key, entry = add_artifact(path)
        if key[:2] != demo or key in catalog:
            stop(f"{path.name}: demo {key} came from the builder of demo {demo}, or came twice")
        catalog[key] = entry
    if demo not in catalog:
        stop(f"the builder of demo {demo} left no usable <artifact>.build.json")
catalog = {key: catalog[key] for key in KEYS if key in catalog}
final = all(entry["final"] for entry in catalog.values())

lines = [f"# What install.sh can install. Version {version}. Written by tools/mac-builds/build.sh; do not edit.",
         "# demo|key|title|app folder|file|SHA-256|bytes|unpacked bytes|symbolic links",
         "# part|key|file|SHA-256|bytes            (in order; joined they give the file of the demo line)",
         "# base|key|file|address|SHA-256|bytes|unpacked bytes|symbolic links|app folder"]
for key, e in catalog.items():
    lines.append("|".join(map(str, ("demo", key, e["title"], e["app"], e["artifact"], e["sha256"], e["bytes"],
                                    e["unpacked"], e["links"]))))
    if e["files"][0]["name"] != e["artifact"]:
        lines += ["|".join(map(str, ("part", key, p["name"], p["sha256"], p["bytes"]))) for p in e["files"]]
    if "base" in e:
        b = e["base"]
        lines.append("|".join(map(str, ("base", key, b["file"], b["url"], b["sha256"], b["bytes"], b["unpacked"],
                                        b["links"], b["app"]))))
(new / "catalog.txt").write_text("\n".join(lines) + "\n")

script = template.read_text()
for name, value in (("BASE_URL", URL), ("CATALOG_SHA256", sha256(new / "catalog.txt")), ("VERSION", version),
                    ("INSTALL_DIR_NAME", FOLDER)):
    if f"@@{name}@@" not in script or "'" in value:
        stop(f"install.sh: no place for {name}, or a quote in its value")
    script = script.replace(f"@@{name}@@", value)
(new / "install.sh").write_text(script)
(new / "install.sh").chmod(0o755)

(new / "BUILD-INFO.json").write_text(json.dumps(
    {"version": version, "final": final, "base_url": URL, "demos": catalog}, indent=1, ensure_ascii=False) + "\n")


def mb(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.0f} kB"


doc = ["# Mac builds of the demos", ""]
if not final:
    doc += ["**TEST BUILD, not final: made from files that were not committed (see the table).**", ""]
doc += [f"Apps for a Mac with Apple Silicon, built on Linux by `tools/mac-builds/build.sh`, version {version}.",
        "Generated files: do not edit them here. **We had no Mac to start any of these apps on.**", "",
        "## Install", "", "Open the app Terminal, paste one line, press Return:", "", "```"]
doc += [f"curl -fsSL {URL}/install.sh | bash -s -- {key}" for key in (*catalog, "all")]
doc += ["```", "", "Or, from a copy of this repository on the Mac (`git clone`), in its folder:", "", "```",
        f"bash {env['BUILDS_DIR']}/install.sh {next(iter(catalog))}", "```", "",
        f"The apps go to the folder `{FOLDER}` in your home folder. To remove one, drag it to the Trash.", "",
        "## Files", "", "| Key | App | File | Size | Download in all | Source | Built (UTC) |", "|---|---|---|---|---|---|---|"]
for key, e in catalog.items():
    source = e["facts"]["source"]
    where = f"commit `{source['commit'][:10]}`" + ("" if e["final"] else f", {source['mode']}, **not final**")
    parts = f"`{e['artifact']}`" + (f" in {len(e['files'])} parts" if len(e["files"]) > 1 else "")
    total = e["bytes"] + (e["base"]["bytes"] if "base" in e else 0)
    doc.append(f"| {key} | {e['app']} | {parts} | {mb(e['bytes'])} | {mb(total)} | {where} | {e['facts']['built_utc']} |")
doc += ["", "- `install.sh`: the installer; `catalog.txt`: its list of files, sizes and checksums.",
        "- `SHA256SUMS`: check with `shasum -a 256 -c SHA256SUMS`. `BUILD-INFO.json`: everything the builders recorded."]
for key, e in catalog.items():
    if "base" in e:
        doc.append(f"- Demo {key} also downloads the official [{e['base']['file']}]({e['base']['url']}) "
                   f"({mb(e['base']['bytes'])}, SHA-256 `{e['base']['sha256']}`); the zip here holds only our files for it.")
    doc.append(f"- SHA-256 of `{e['artifact']}`: `{e['sha256']}`"
               + (f" (joined: `cat {e['artifact']}.part* > {e['artifact']}`)" if len(e["files"]) > 1 else ""))
doc += ["", "## Not checked on a Mac", ""]
for key, e in catalog.items():
    doc.append(f"{key} {e['app'][:-4]}:")
    doc += ["", *(f"- {line}" for line in e["facts"].get("not_verified") or ["(the builder listed nothing)"]), ""]
(new / "README.md").write_text("\n".join(doc).rstrip() + "\n")

listed = sorted(new.iterdir())
(new / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.name}\n" for p in listed))
too_big = [p.name for p in listed if p.stat().st_size > max(WHOLE, PART)]
if too_big:
    stop(f"files over the size limit: {too_big}")
PY

# 4. Test the new folder with the installer, then exchange the files.
"$here/tests/run_tests.sh" --builds "$work/new" || fail "the installer test failed; $out is unchanged"
if [[ -f "$out/SHA256SUMS" ]]; then   # remove only files that an earlier run wrote here
  while read -r _ name; do
    if [[ -n "$name" && "$name" != */* ]]; then rm -f -- "${out:?}/${name:?}"; fi
  done < "$out/SHA256SUMS"
fi
cp -p "$work/new/"* "$out/"
(cd "$out" && sha256sum --quiet -c SHA256SUMS) || fail "$out does not verify after copying"
for file in "$out"/*; do
  [[ -e "$work/new/${file##*/}" ]] || echo "Note: $file is not from this build; left alone."
done
echo
awk -F'|' '$1 == "demo" { printf "%-10s %-44s %12d bytes  %s\n", $2, $3, $7, $5 }' "$out/catalog.txt"
du -sh "$out" | awk '{ print "Total size: " $1 }'
keep=0
echo "BUILDS OK $out"
