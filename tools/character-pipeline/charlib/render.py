"""Preview pictures of characters and clips (Blender Cycles on the CPU).

    render_turnaround(glb, out_png, action=None, frame=None)
    render_contact_sheet(glb, clip, out_png, n=8)
    render_movie(glb, clip, out_mp4)
Command line: python -m charlib.render --help   (from tools/character-pipeline)
"""

import argparse
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFont

SAMPLES, THREADS = 10, 2
VIEWS = {"front": 0, "threequarter": 40, "side": 90, "back": 180, "backquarter": 140,
         "right": -90, "right_threequarter": -45}


class Stage:
    """A loaded character (plus optional sword) on a tiled floor under one sun."""

    def __init__(self, glb, sword=None, size=(300, 400), samples=SAMPLES, clips=None):
        """`clips`: optional second .glb whose animations are played on the character."""
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = sc = bpy.context.scene
        self.arm = self._load(glb)
        self.meshes = [o for o in sc.objects if o.type == "MESH"]
        if clips:
            known = set(sc.objects)
            self._load(clips)
            for o in [o for o in sc.objects if o not in known]:
                bpy.data.objects.remove(o)
        self.sword = None
        if sword:
            known = set(sc.objects)
            bpy.ops.import_scene.gltf(filepath=str(sword))
            self.sword = [o for o in sc.objects if o not in known]
            self.sword_rest = {o: o.matrix_world.copy() for o in self.sword}
        self._lights(size, samples)

    def _load(self, glb):
        known = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb))
        new = [o for o in bpy.context.scene.objects if o not in known]
        for o in new:
            if o.name.startswith("Icosphere"):  # bone-shape helper the importer adds
                bpy.data.objects.remove(o)
        return next((o for o in bpy.context.scene.objects if o in new and o.type == "ARMATURE"), None)

    def _lights(self, size, samples):
        sc = self.scene
        sc.render.engine = "CYCLES"
        sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising = "CPU", samples, False
        sc.cycles.max_bounces, sc.cycles.seed = 3, 1
        sc.render.use_persistent_data = True
        sc.render.threads_mode, sc.render.threads = "FIXED", THREADS
        sc.render.resolution_x, sc.render.resolution_y = size
        sc.view_settings.view_transform = "Standard"
        world = sc.world = bpy.data.worlds.new("sky")
        if world.node_tree is None:
            world.use_nodes = True
        sky = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
        sky.inputs[0].default_value, sky.inputs[1].default_value = (0.70, 0.76, 0.85, 1), 0.75
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy, sun.data.angle = 2.8, 0.05
        sun.rotation_euler = (math.radians(38), 0, math.radians(35))
        sc.collection.objects.link(sun)
        # floor: 0.5 m checker, so foot contact, height and travel can be judged
        bpy.ops.mesh.primitive_plane_add(size=16, location=(0, 0, 0))
        self.floor = bpy.context.object
        mat = bpy.data.materials.new("floor")
        if mat.node_tree is None:
            mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        check, coord = nodes.new("ShaderNodeTexChecker"), nodes.new("ShaderNodeNewGeometry")
        check.inputs["Color1"].default_value = (0.30, 0.33, 0.30, 1)
        check.inputs["Color2"].default_value = (0.42, 0.45, 0.42, 1)
        check.inputs["Scale"].default_value = 2.0
        links.new(coord.outputs["Position"], check.inputs["Vector"])
        bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        links.new(check.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.9
        self.floor.data.materials.append(mat)
        self.cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        sc.collection.objects.link(self.cam)
        sc.camera = self.cam

    def play(self, clip):
        """Select an action; returns its (first, last) frame."""
        action = bpy.data.actions.get(clip)
        if action is None:
            raise KeyError(f"no clip {clip!r}; have {sorted(a.name for a in bpy.data.actions)}")
        ad = self.arm.animation_data_create()
        for track in list(ad.nla_tracks):
            ad.nla_tracks.remove(track)
        ad.action = action
        ad.action_slot = action.slots[0]
        first, last = action.frame_range
        return first, last

    def set_frame(self, frame):
        self.scene.frame_set(int(math.floor(frame)), subframe=frame % 1.0)
        bpy.context.view_layer.update()
        if self.sword and self.arm:
            bone = self.arm.pose.bones["weapon_r"]
            # joint space equals bone space; importing turned the sword from Y-up to Z-up
            at = self.arm.matrix_world @ bone.matrix @ Matrix.Rotation(-math.pi / 2, 4, "X")
            for o in self.sword:
                o.matrix_world = at @ self.sword_rest[o]
            bpy.context.view_layer.update()

    def bounds(self, include_sword=True):
        graph = bpy.context.evaluated_depsgraph_get()
        points = [o.evaluated_get(graph).matrix_world @ Vector(c)
                  for o in self.meshes + ((self.sword or []) if include_sword else []) if o.type == "MESH"
                  for c in o.evaluated_get(graph).bound_box]
        return (Vector([min(p[i] for p in points) for i in range(3)]),
                Vector([max(p[i] for p in points) for i in range(3)]))

    def aim(self, azimuth, target, height, tilt=8.0, lens=70.0):
        """Look at `target` from `azimuth` degrees (0 = front, 90 = character's left)."""
        self.cam.data.lens = lens
        res = self.scene.render  # camera angle spans the longer side of the picture
        dist = height / (2 * math.tan(self.cam.data.angle / 2)) * max(1.0, res.resolution_x / res.resolution_y)
        a, e = math.radians(azimuth), math.radians(tilt)
        off = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist
        self.cam.location = Vector(target) + off
        self.cam.rotation_euler = (-off).to_track_quat("-Z", "Y").to_euler()

    def look(self, eye, target, lens=50.0):
        self.cam.data.lens = lens
        self.cam.location = Vector(eye)
        self.cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()

    def shot(self, path):
        self.scene.render.filepath = str(path)
        self.scene.render.image_settings.file_format = "PNG"
        bpy.ops.render.render(write_still=True)
        return Image.open(path).convert("RGB")


def _font(size):
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def tile(pictures, labels, out_png, columns=None, title=None, colors=192):
    """Paste pictures into one captioned sheet; PNG is palette-reduced to stay small."""
    columns = columns or len(pictures)
    w, h = pictures[0].size
    rows = -(-len(pictures) // columns)
    top = 24 if title else 0
    sheet = Image.new("RGB", (columns * w, rows * h + top), "white")
    draw = ImageDraw.Draw(sheet)
    if title:
        draw.text((6, 4), title, fill="black", font=_font(15))
    for i, (pic, label) in enumerate(zip(pictures, labels)):
        x, y = (i % columns) * w, (i // columns) * h + top
        sheet.paste(pic, (x, y))
        draw.rectangle((x, y, x + 8 + 7.2 * len(label), y + 17), fill="white")
        draw.text((x + 4, y + 2), label, fill="black", font=_font(12))
        draw.line((x, y, x, y + h), fill="white")
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    if out_png.suffix == ".png":
        sheet.quantize(colors, dither=Image.Dither.NONE).save(out_png, optimize=True)
    else:
        sheet.save(out_png, quality=86)
    return out_png


def render_turnaround(glb, out_png, action=None, frame=None, sword=None, clips=None,
                      views=("front", "threequarter", "side", "back"), size=(380, 560), samples=16,
                      center=None, height=None, title=None, stage=None):
    stage = stage or Stage(glb, sword, size, samples, clips)
    if action:
        first, _ = stage.play(action)
        stage.set_frame(first if frame is None else frame)
    else:
        if stage.arm:
            stage.arm.data.pose_position = "REST"
        stage.set_frame(0)
    low, high = stage.bounds()
    middle = Vector(center) if center else (low + high) / 2
    span = height or 1.12 * max(high.z - low.z, max(high.x - low.x, high.y - low.y) * size[1] / size[0])
    with tempfile.TemporaryDirectory() as tmp:
        pics = []
        for v in views:
            stage.aim(VIEWS.get(v, v), middle, span)
            pics.append(stage.shot(Path(tmp) / f"{v}.png"))
        what = title or f"{Path(glb).name}  {action or 'rest pose'}{'' if frame is None else f' frame {frame}'}"
        return tile(pics, [str(v) for v in views], out_png, title=what)


def render_contact_sheet(glb, clip, out_png, n=8, sword=None, clips=None, views=("threequarter",), loop=None,
                         size=(230, 330), samples=SAMPLES, target=(0, 0, 0.98), height=2.5, stage=None, note=""):
    """n evenly spaced frames per view.  For loops (loop=True) the LAST frame is shown
    first, right beside frame 0: the two must look the same."""
    stage = stage or Stage(glb, sword, size, samples, clips)
    first, last = stage.play(clip)
    fps = stage.scene.render.fps
    frames = [first + (last - first) * i / (n - 1) for i in range(n)]
    labels = [f"{(f - first) / fps:.2f}s" for f in frames]
    if loop:
        frames = [last] + [first + (last - first) * i / (n - 1) for i in range(n - 1)]
        labels = [f"END {(last - first) / fps:.2f}s"] + [f"{(f - first) / fps:.2f}s" for f in frames[1:]]
    with tempfile.TemporaryDirectory() as tmp:
        pics, text = [], []
        for v in views:
            stage.aim(VIEWS.get(v, v), target, height)
            for f, label in zip(frames, labels):
                stage.set_frame(f)
                pics.append(stage.shot(Path(tmp) / "f.png"))
                text.append(label)
        title = f"{clip}   {(last - first) / fps:.3f} s   {'loop' if loop else 'one-shot'}   {', '.join(map(str, views))}   {note}"
        return tile(pics, text, out_png, columns=n, title=title)


def render_movie(glb, clip, out_file, sword=None, clips=None, view="threequarter", size=(320, 400), fps=24, repeat=2,
                 samples=8, target=(0, 0, 0.98), height=2.5, stage=None):
    """Small looping MP4 or GIF for people who want to watch the clip."""
    stage = stage or Stage(glb, sword, size, samples, clips)
    first, last = stage.play(clip)
    rate = stage.scene.render.fps
    count = max(2, int(round((last - first) / rate * fps)))
    stage.aim(VIEWS.get(view, view), target, height)
    tmp = Path(tempfile.mkdtemp())
    try:
        for i in range(count):
            stage.set_frame(first + i * rate / fps)
            stage.shot(tmp / f"{i:04d}.png")
        for r in range(1, repeat):
            for i in range(count):
                shutil.copy(tmp / f"{i:04d}.png", tmp / f"{r * count + i:04d}.png")
        return encode_movie(tmp, fps, out_file)
    finally:
        shutil.rmtree(tmp)


def encode_movie(folder, fps, out_file):
    out_file = Path(out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    if out_file.suffix == ".gif":
        codec = ["-vf", "split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=none"]
    else:
        codec = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "26", "-threads", "2", "-movflags", "+faststart"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", f"{folder}/%04d.png",
                    *codec, str(out_file)], check=True)
    return out_file


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("mode", choices=["turnaround", "sheet", "movie"])
    p.add_argument("glb", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--clip", help="clip name (turnaround: pose taken from this clip)")
    p.add_argument("--frame", type=float)
    p.add_argument("--sword", type=Path, help="sword .glb to put on weapon_r")
    p.add_argument("--clips", type=Path, help="play clips from this .glb instead")
    p.add_argument("--views", default="threequarter", help=f"comma list of {list(VIEWS)}")
    p.add_argument("-n", type=int, default=8)
    p.add_argument("--loop", action="store_true")
    a = p.parse_args()
    if a.mode == "turnaround":
        extra = {} if a.views == "threequarter" else {"views": a.views.split(",")}
        print(render_turnaround(a.glb, a.out, a.clip, a.frame, a.sword, a.clips, **extra))
    elif a.mode == "sheet":
        print(render_contact_sheet(a.glb, a.clip, a.out, a.n, a.sword, a.clips, a.views.split(","), a.loop))
    else:
        print(render_movie(a.glb, a.clip, a.out, a.sword, a.clips, a.views.split(",")[0]))


if __name__ == "__main__":
    main()
