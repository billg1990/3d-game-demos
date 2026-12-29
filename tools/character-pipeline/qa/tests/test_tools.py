#!/usr/bin/env python3
"""Proves that every check fires: runs the validator and the metrics on files with one known defect each.

    python3 tests/test_tools.py <AnimationLibrary_Godot_Standard.gltf> [work dir]

Takes about 15 seconds. The Godot check is not covered here (see README.md).
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

QA = Path(__file__).resolve().parents[1]
# file: (tool, area, check that must report it, expected status)
EXPECTED = {
    "missing_clip": ("validate", "animation", "required clips", "FAIL"),
    "five_influences": ("validate", "skinning", "at most 4 influences", "FAIL"),
    "bad_weights": ("validate", "skinning", "weights sum to 1", "FAIL"),
    "limb_translation": ("validate", "animation", "walk", "FAIL"),
    "scale_track": ("validate", "animation", "run", "FAIL"),
    "wrong_facing": ("validate", "skeleton", "faces +Z", "FAIL"),
    "feet_below_ground": ("validate", "geometry", "feet on y = 0", "FAIL"),
    "draco_flag": ("validate", "container", "no Draco", "FAIL"),
    "quantized": ("validate", "container", "no Draco", "FAIL"),
    "nan_key": ("validate", "animation", "idle", "FAIL"),
    "bone_renamed": ("validate", "skeleton", "all 53 canonical bones", "FAIL"),
    "root_motion": ("validate", "animation", "walk", "FAIL"),
    "bent_rest": ("validate", "skeleton", "canonical rest orientations", "FAIL"),
    "no_weapon_bone": ("validate", "skeleton", "weapon_r", "FAIL"),
    "loop_pop": ("metrics", "run", "loop wrap", "FAIL"),
    "frame_pop": ("metrics", "attack_1", "no single-frame pops", "FAIL"),
    "extra_loop_frame": ("metrics", "walk", "loop hitch", "WARN"),
}
TOOLS = {"validate": "validate_character.py", "metrics": "anim_metrics.py"}


def run(tool, file, work, *extra):
    """(exit code, {(area, check): status})"""
    out = work / "result.json"
    out.unlink(missing_ok=True)
    done = subprocess.run([sys.executable, str(QA / TOOLS[tool]), str(file), "--json", str(out), *extra],
                          capture_output=True, text=True)
    if done.stderr:
        print(done.stderr)
    rows = json.loads(out.read_text())["checks"] if out.exists() else []
    return done.returncode, rows


def main():
    work = Path(sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="character-qa-"))
    subprocess.run([sys.executable, str(QA / "tests/make_test_files.py"), sys.argv[1], str(work)],
                   check=True, stdout=subprocess.DEVNULL)
    failures = 0

    def expect(good, text):
        nonlocal failures
        failures += not good
        print("ok  " if good else "MISS", text)

    for tool in TOOLS:
        extra = ["--sword", str(work / "sword.glb")] if tool == "validate" else []
        code, rows = run(tool, work / "good.glb", work, *extra)
        expect(code == 0 and rows, f"good.glb passes {TOOLS[tool]}")
    for name, (tool, area, check, status) in EXPECTED.items():
        code, rows = run(tool, work / f"{name}.glb", work)
        hit = [r for r in rows if r["area"] == area and r["check"].startswith(check) and r["status"] == status]
        others = [r["check"] for r in rows if r["status"] == "FAIL" and r not in hit]
        expect(bool(hit) and (code == 1) == (status == "FAIL"),
               f"{name}: {hit[0]['detail'][:110] if hit else 'not reported'}" + (f"  (also: {', '.join(others)})" if others else ""))
    code, rows = run("validate", work / "good.glb", work, "--sword", str(work / "sword_sideways.glb"))
    expect(code == 1 and any(r["area"] == "sword" and r["status"] == "FAIL" for r in rows), "sword_sideways is reported")
    code, _ = run("validate", work / "truncated.glb", work)
    expect(code == 2, "truncated file gives exit code 2")
    print("PASS" if not failures else f"{failures} checks did not fire")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
