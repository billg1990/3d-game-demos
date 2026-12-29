"""Check an exported tree file against the kit's rules, reading only the file itself."""

import json
import sys
from pathlib import Path

import numpy as np

from .glb import read_accessor, read_glb

CATALOGUE = Path(__file__).resolve().parents[1] / "catalogue.json"


def validate(path, quiet=False):
    path = Path(path)
    doc, blob = read_glb(path)
    models = json.loads(CATALOGUE.read_text())["models"]
    mine = {k: m for k, m in models.items() if Path(m["file"]).name == path.name}
    expected = {n: (m, m["tri_budget"][i], i) for m in mine.values() for i, n in enumerate(m["lods"])}
    assert not doc.get("extensionsRequired") and not doc.get("extensionsUsed"), "extensions are not allowed"
    assert not doc.get("animations") and not doc.get("skins") and not doc.get("cameras")
    assert sorted(n["name"] for n in doc["nodes"]) == sorted(expected), "node names differ from the catalogue"
    assert doc["scenes"][0]["nodes"] == list(range(len(doc["nodes"]))), "nodes must be top level"

    images = doc["images"]
    digests = [bytes(blob[v["byteOffset"]:v["byteOffset"] + v["byteLength"]])
               for v in (doc["bufferViews"][i["bufferView"]] for i in images)]
    assert len(set(digests)) == len(digests), "an image is embedded twice"
    for image, data in zip(images, digests):
        kind = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg" if data[:2] == b"\xff\xd8" else "?"
        assert image["mimeType"] == kind and kind == ("image/png" if image["name"].startswith("foliage") else "image/jpeg")

    for m in doc["materials"]:
        assert m["pbrMetallicRoughness"]["metallicFactor"] == 0
        if m["name"].startswith(("leaves", "needles")):
            assert m["alphaMode"] == "MASK" and m["alphaCutoff"] == 0.5 and m["doubleSided"] is True
        else:
            assert m["name"].startswith("bark") and "alphaMode" not in m and not m.get("doubleSided")

    rows, problems = [], []
    for node in doc["nodes"]:
        assert not {"translation", "rotation", "scale", "matrix"} & set(node)
        model, budget, lod = expected[node["name"]]
        tris, low, high, reach, verts = {}, np.inf, -np.inf, 0.0, 0
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            a = prim["attributes"]
            assert set(a) == {"POSITION", "NORMAL", "TEXCOORD_0", "TEXCOORD_1", "COLOR_0"}
            pos, nrm, uv, wind, col = (read_accessor(doc, blob, a[k]).astype(float)
                                       for k in ("POSITION", "NORMAL", "TEXCOORD_0", "TEXCOORD_1", "COLOR_0"))
            idx = read_accessor(doc, blob, prim["indices"]).reshape(-1, 3)
            material = doc["materials"][prim["material"]]["name"]
            assert np.isfinite(pos).all() and np.isfinite(uv).all()
            assert np.allclose(np.linalg.norm(nrm, axis=1), 1, atol=1e-3), "normals are not unit length"
            assert idx.max() < len(pos)
            face = np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]])
            assert (np.linalg.norm(face, axis=1) > 1e-9).all(), "degenerate triangle"
            facing = (face * nrm[idx].mean(1)).sum(1) > 0
            if material.startswith("bark"):
                assert facing.mean() > 0.995, f"bark winding: {facing.mean():.3f}"
                assert wind[:, 1].max() == 0, "flutter on bark"
            else:
                assert ((uv >= 0) & (uv <= 1)).all(), "foliage uv leaves the atlas"
                assert facing.mean() > 0.80, f"foliage mostly faces inwards: {facing.mean():.2f}"
            assert col[:, :3].min() >= 0.54 and np.allclose(col[:, 3], 1)
            assert wind[pos[:, 1] < 0.05, 0].max(initial=0) < 0.02, "the foot of the trunk moves in the wind"
            tris[material] = len(idx)
            verts += len(pos)
            low, high = min(low, pos[:, 1].min()), max(high, pos[:, 1].max())
            reach = max(reach, np.linalg.norm(pos[:, [0, 2]], axis=1).max())
            if lod == 0 and not material.startswith("bark"):
                assert wind[:, 0].max() > 0.6 and wind[:, 1].max() > 0.9 and wind[:, 1].min() > 0.25
        total = sum(tris.values())
        nominal = model["nominal"]
        for ok, what in ((total <= budget, f"{total} > {budget} triangles"),
                         (-0.35 <= low <= -0.02, f"min y {low:.2f}"),
                         (abs(high / nominal["height_m"] - 1) < 0.2, f"height {high:.2f}"),
                         (abs(reach / nominal["crown_radius_m"] - 1) < 0.2, f"radius {reach:.2f}")):
            if not ok:
                problems.append(f"{node['name']}: {what}")
        rows.append({"node": node["name"], "materials": len(tris), "triangles": total, "by_material": tris,
                     "vertices": verts, "height": round(high, 2), "radius": round(reach, 2), "min_y": round(low, 2)})
    if not quiet:
        for r in rows:
            print("  {node:20s} {materials} material(s)  {triangles:5d} tris {by_material}  {vertices} verts  "
                  "h {height}  r {radius}  min y {min_y}".format(**r))
        print("  images " + ", ".join(f"{i['name']} {len(d) / 1024:.0f} KB" for i, d in zip(images, digests)))
    assert not problems, "; ".join(problems)
    return rows


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(arg)
        validate(arg)
