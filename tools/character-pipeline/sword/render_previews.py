"""Pictures of the sword: alone, hilt close-up, in the fist during idle and at the hit of attack_1.

    python render_previews.py [warrior.glb]
"""

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from charlib import render  # noqa: E402

ASSETS = HERE.parents[2] / "demos/02-action-rpg/assets/character"
OUT = HERE.parent / "previews/sword"


def alone(sword):
    stage = render.Stage(sword, size=(300, 620), samples=48)
    for mesh in stage.meshes:  # stands on its pommel, slightly above the floor
        mesh.matrix_world.translation.z += 0.16
    render.bpy.context.view_layer.update()
    with tempfile.TemporaryDirectory() as tmp:
        shot = Path(tmp) / "s.png"
        pictures, labels = [], []
        for name, angle, target, height in (
                ("flat, +Z side", 0, (0, 0, .53), 1.06), ("three-quarter", 40, (0, 0, .53), 1.06),
                ("edge", 90, (0, 0, .53), 1.06), ("hilt", 25, (0, 0, .19), .34), ("hilt from above", -35, (0, 0, .21), .30),
                ("point", 20, (0, 0, .87), .30)):
            stage.aim(angle, target, height, 35 if "above" in name else 6)
            pictures.append(stage.shot(shot))
            labels.append(name)
        return render.tile(pictures, labels, OUT / "sword_alone.jpg",
                           title="sword.glb: 0.95 m, 1.7k triangles, one material, geometry and textures from code")


def in_hand(warrior, sword):
    stage = render.Stage(warrior, sword, (430, 520), 24)
    with tempfile.TemporaryDirectory() as tmp:
        shot = Path(tmp) / "s.png"
        pictures, labels = [], []
        for clip, second, view, close in (("idle", .5, -45, False), ("idle", .5, -60, True), ("idle", .5, -150, True),
                                          ("attack_1", .30, -45, False), ("attack_1", .3333, 60, False),
                                          ("attack_1", .3333, 20, True)):
            stage.play(clip)
            stage.set_frame(second * stage.scene.render.fps)
            grip = (stage.arm.matrix_world @ stage.arm.pose.bones["weapon_r"].matrix).translation
            stage.aim(view, grip if close else (0, 0, .95), .42 if close else 2.5, 12)
            pictures.append(stage.shot(shot))
            labels.append(f"{clip} {second:.2f} s{' grip' if close else ''}")
        return render.tile(pictures, labels, OUT / "sword_in_hand.jpg", columns=3)


if __name__ == "__main__":
    print(alone(ASSETS / "sword.glb"))
    print(in_hand(Path(sys.argv[1]) if len(sys.argv) > 1 else ASSETS / "warrior.glb", ASSETS / "sword.glb"))
