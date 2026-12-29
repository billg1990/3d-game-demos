"""Rebuild everything the character pipeline ships, offline and byte for byte: about a minute on a quiet machine.

    python build_all.py                          build, write into demos/02-action-rpg/assets/character/, update checksums.sha256
    python build_all.py --verify                 build in a temp folder and compare with checksums.sha256 and the files on disk
    python build_all.py --reattach               also put the current clip sets on the committed ranger and man-at-arms
    python build_all.py --with-mpfb DIR          also rebuild the man-at-arms mesh; DIR made by routes/b_mpfb/setup_mpfb.py (430 MB)
    python build_all.py --with-library-sources DIR   also rebuild ranger and KayKit knight; downloads 80 MB into DIR when empty

Built from scripts and repo files: sword.glb, the three clip sets, warrior.glb, alternates/warrior_agentmade.glb, characters.json.
The other three alternates start from third-party models that are not in the repo, so the finished files are committed and a normal
build only checks that nobody changed them.  Which character is what: characters.py.  Pictures: qa/final_previews.py.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import characters  # noqa: E402

REPO = HERE.parents[1]
ASSETS = REPO / "demos/02-action-rpg/assets/character"
SETS = HERE / "clip_sets"
CHECKSUMS = HERE / "checksums.sha256"
KNIGHT = HERE / "routes/a_codegen/build_knight_a.py"
AGENT_RIG = HERE / "rigs/agent_rig.json"
SET_NAMES = ("clips_default", "clips_library", "clips_codegen")
AGENTMADE = "alternates/warrior_agentmade.glb"
MANATARMS, RANGER, KAYKIT, KAYKIT_SWORD = (f"alternates/{n}.glb" for n in ("warrior_manatarms", "warrior_ranger", "warrior_kaykit", "sword_kaykit"))
COMMITTED = (MANATARMS, RANGER, KAYKIT, KAYKIT_SWORD)
ENV = {**os.environ, "OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2"}

# Runs a script and writes down every file that Python opens for it, so that "no third-party input" is checked and not claimed.
TRACER = """
import atexit, os, runpy, sys
seen = set()
def hook(event, args):
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        seen.add(os.path.realpath(os.fsdecode(args[0])))
log = sys.argv[1]
def save():
    with open(log, "a") as f:
        f.write("".join(p + "\\n" for p in sorted(seen)))
atexit.register(save)
sys.argv = sys.argv[2:]
sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0]))
sys.addaudithook(hook)
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def run(*args, trace=None, env=ENV):
    before = ["-c", TRACER, trace] if trace else []
    done = subprocess.run([sys.executable, *map(str, [*before, *args])], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if done.returncode:
        raise SystemExit(f"{done.stdout}\nFAILED: {' '.join(map(str, args))}")
    return done.stdout


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assemble(mesh, clips, out, file, trace=None):
    credit = characters.CHARACTERS[file]["credit"]
    run(HERE / "assemble_character.py", "--mesh", mesh, "--clips", clips, *(["--credit", credit] if credit else []), "--out", out, trace=trace)


def check_agentmade_inputs(log, work):
    """The files read while building the agent-made character, apart from Python itself and what this build made before."""
    outside = {os.path.realpath(p) for p in (sys.prefix, sys.base_prefix, "/usr", "/lib", "/etc", "/proc", "/sys", "/dev")}
    inputs, code = set(), set()
    for line in log.read_text().splitlines():
        path = Path(line)
        if any(path.is_relative_to(p) for p in outside | {os.path.realpath(work)}) or path.is_dir() or not path.exists():
            continue
        (code if path.suffix in (".py", ".pyc") else inputs).add(path)
    if inputs != {AGENT_RIG}:
        raise SystemExit("the agent-made character must be built from our code and rigs/agent_rig.json only, but the build also read:\n  "
                         + "\n  ".join(sorted(map(str, inputs - {AGENT_RIG}))))
    print(f"inputs of {AGENTMADE}: rigs/agent_rig.json and {len({p.stem.split('.')[0] for p in code})} of our own Python files, nothing else")


def build(out, sets, work, options):
    """Everything that ships into `out` (like assets/character/) and `sets` (like clip_sets/)."""
    (out / "alternates").mkdir(parents=True)
    sets.mkdir()
    trace = work / "opened.txt"
    blender = {**ENV, "BLENDER_USER_RESOURCES": str(work / "blender")}  # nothing from the user's own Blender settings

    def step(text):
        print(f"[{time.time() - began:5.0f} s] {text}", flush=True)
    began = time.time()
    step("sword, clip sets")
    run(HERE / "sword/build_sword.py", out / "sword.glb", trace=trace)
    run(SETS / "build_clip_sets.py", "--out", sets)
    step("knight on the library skeleton, crimson, 2048 px")
    run(KNIGHT, "--out", work / "mesh", env=blender)
    assemble(work / "mesh/knight_a.glb", sets / "clips_default.glb", out / "warrior.glb", "warrior.glb")
    step("knight on our own skeleton, azure, 1024 px, coded clips")
    run(SETS / "build_clip_sets.py", "--only", "clips_codegen", "--rig", AGENT_RIG, "--out", work / "agent", trace=trace)
    run(KNIGHT, "--out", work / "mesh", "--rig", AGENT_RIG, "--palette", "azure", "--size", 1024, "--name", "knight_agent", trace=trace,
        env=blender)
    assemble(work / "mesh/knight_agent.glb", work / "agent/clips_codegen.glb", out / AGENTMADE, AGENTMADE, trace=trace)
    check_agentmade_inputs(trace, work)

    for file in COMMITTED:
        shutil.copyfile(ASSETS / file, out / file)
    if options.with_mpfb:
        step("man-at-arms mesh with MPFB")
        run(HERE / "routes/b_mpfb/build_warrior_b.py", "--mpfb", options.with_mpfb, "--ual", HERE / "data/ual_subset.glb", "--out", work / "b")
        shutil.copyfile(work / "b/warrior_b.glb", out / MANATARMS)
    if options.with_library_sources:
        step("ranger and KayKit knight from their sources")
        subprocess.run([HERE / "routes/c_library/build_all.sh", options.with_library_sources], check=True, env={**ENV, "PY": sys.executable})
        for file, name in ((RANGER, "warrior_quaternius"), (KAYKIT, "warrior_kaykit"), (KAYKIT_SWORD, "sword_kaykit")):
            shutil.copyfile(options.with_library_sources / f"out/{name}.glb", out / file)
    for file, wanted in ((MANATARMS, options.reattach or options.with_mpfb), (RANGER, options.reattach or options.with_library_sources)):
        if wanted:
            step(f"clips on {file}")
            assemble(out / file, sets / f"{characters.CHARACTERS[file]['clips']}.glb", out / file, file)

    step("characters.json")
    sheets = {n: json.loads((sets / f"{n}.json").read_text()) for n in SET_NAMES}
    # the agent-made character carries the coded set that was built for its own skeleton
    sheets["clips_codegen"] = json.loads((work / "agent/clips_codegen.json").read_text())
    characters.write(out, sheets, out / "characters.json")
    step("done")


def shipped(out, sets):
    """[(built file, its place in the repo)]"""
    files = ["warrior.glb", "sword.glb", AGENTMADE, *COMMITTED, "characters.json"]
    return [(out / f, ASSETS / f) for f in files] + [(sets / f"{n}{e}", SETS / f"{n}{e}") for n in SET_NAMES for e in (".glb", ".json")]


def install(new, old):
    old.parent.mkdir(parents=True, exist_ok=True)
    part = old.with_name(f".{old.name}.part")  # rename into place, so that a running game never reads half a file
    shutil.copyfile(new, part)
    os.replace(part, old)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--reattach", action="store_true")
    p.add_argument("--with-mpfb", type=Path, metavar="DIR")
    p.add_argument("--with-library-sources", type=Path, metavar="DIR")
    p.add_argument("--keep", type=Path, metavar="DIR", help="build here and keep the result, meshes without clips included; needs a new folder")
    options = p.parse_args()
    known = dict(reversed(line.split(maxsplit=1)) for line in CHECKSUMS.read_text().splitlines()) if CHECKSUMS.exists() else {}
    for file in COMMITTED:
        path = ASSETS / file
        if not path.exists() or known.get(str(path.relative_to(REPO)), sha(path)) != sha(path):
            raise SystemExit(f"{path} is missing or not the file in checksums.sha256; restore it from git")
    with tempfile.TemporaryDirectory(prefix="characters-") as tmp:
        work = options.keep.resolve() if options.keep else Path(tmp)
        out, sets = work / "character", work / "sets"
        build(out, sets, work, options)
        rows, bad, total = [], 0, 0
        for new, old in shipped(out, sets):
            name, digest = str(old.relative_to(REPO)), sha(new)
            rows.append(f"{digest}  {name}\n")
            total += new.stat().st_size if old.is_relative_to(ASSETS) else 0
            if options.verify:
                same = known.get(name) == digest and old.exists() and sha(old) == digest
                state = "identical" if same else "DIFFERENT"
                bad += not same
            else:
                state = "unchanged" if old.exists() and sha(old) == digest else "written"
                if state == "written":
                    install(new, old)
            print(f"{digest[:12]}  {new.stat().st_size / 1e6:6.3f} MB  {state:<9}  {name}")
        if not options.verify:
            CHECKSUMS.write_text("".join(rows))
    print(f"assets/character/ holds {total / 1e6:.2f} MB of models and facts" + (f"; {bad} files DIFFER" if bad else ""))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
