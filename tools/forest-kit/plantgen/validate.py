"""Check plants.glb against the kit's rules, reading only the exported file."""

import json
import sys
from pathlib import Path

import numpy as np

from .glb import read_accessor, read_glb

CATALOGUE = Path(__file__).resolve().parents[1] / "catalogue.json"
ATTRIBUTES = {"POSITION", "NORMAL", "TEXCOORD_0", "TEXCOORD_1", "COLOR_0"}
LIMIT_BYTES = 1_100_000


def mesh_arrays(doc, blob, node):
    prim, = doc["meshes"][node["mesh"]]["primitives"]             # one primitive = one InstancedMesh / one surface
    arrays = {k: read_accessor(doc, blob, i).astype(float) for k, i in prim["attributes"].items()}
    arrays["idx"] = read_accessor(doc, blob, prim["indices"]).reshape(-1, 3).astype(int)
    return arrays


def validate(path, quiet=False):
    path = Path(path)
    doc, blob = read_glb(path)
    models = json.loads(CATALOGUE.read_text())["models"]
    mine = {k: m for k, m in models.items() if Path(m["file"]).name == path.name}
    for key in ("extensionsRequired", "extensionsUsed", "animations", "skins", "cameras"):
        assert not doc.get(key), key
    assert sorted(n["name"] for n in doc["nodes"]) == sorted(m["lods"][0] for m in mine.values()), "node names"
    assert doc["scenes"][0]["nodes"] == list(range(len(doc["nodes"]))), "nodes must be top level"

    image, = doc["images"]
    v = doc["bufferViews"][image["bufferView"]]
    assert image["mimeType"] == "image/png" and blob[v["byteOffset"]:][:4] == b"\x89PNG"
    material, = doc["materials"]
    assert material["name"].startswith(("plant", "grass")) and material["pbrMetallicRoughness"]["metallicFactor"] == 0
    assert material["alphaMode"] == "MASK" and material["alphaCutoff"] == 0.5 and material["doubleSided"] is True

    rows, problems = [], []
    for node in doc["nodes"]:
        assert not {"translation", "rotation", "scale", "matrix"} & set(node)
        model = mine[node["name"]]
        a = mesh_arrays(doc, blob, node)
        assert set(a) == ATTRIBUTES | {"idx"}
        pos, nrm, uv, wind, col, idx = (a[k] for k in ("POSITION", "NORMAL", "TEXCOORD_0", "TEXCOORD_1", "COLOR_0", "idx"))
        assert all(np.isfinite(x).all() for x in (pos, nrm, uv))
        assert np.allclose(np.linalg.norm(nrm, axis=1), 1, atol=1e-3), "normals are not unit length"
        assert idx.max() < len(pos) and ((uv >= 0) & (uv <= 1)).all() and ((wind >= 0) & (wind <= 1)).all()
        face = np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]])
        assert (np.linalg.norm(face, axis=1) > 1e-9).all(), "degenerate triangle"
        assert col[:, :3].min() >= 0.549 and np.allclose(col[:, 3], 1)
        assert wind[pos[:, 1] <= 0, 0].max(initial=0) == 0, "the foot moves in the wind"
        assert wind[:, 0].max() > 0.85 and wind[:, 1].max() > 0.6, f"{node['name']}: weak wind weights"
        nominal, tris = model["nominal"], len(idx)
        high, low = pos[:, 1].max(), pos[:, 1].min()
        reach = np.linalg.norm(pos[:, [0, 2]], axis=1).max()
        for ok, what in ((tris <= model["tri_budget"][0], f"{tris} triangles"), (-0.35 <= low <= -0.02, f"min y {low:.2f}"),
                         (abs(high / nominal["height_m"] - 1) < 0.2, f"height {high:.2f}"),
                         (abs(reach / nominal["radius_m"] - 1) < 0.2, f"radius {reach:.2f}")):
            if not ok:
                problems.append(f"{node['name']}: {what}")
        rows.append({"node": node["name"], "triangles": tris, "budget": model["tri_budget"][0], "vertices": len(pos), "height": round(high, 3),
                     "radius": round(reach, 3), "min_y": round(low, 3), "size": [round(float(x), 2) for x in np.ptp(pos, axis=0)]})
    total = path.stat().st_size
    if total > LIMIT_BYTES:
        problems.append(f"{total} bytes")
    if not quiet:
        for r in rows:
            print("  {node:13s} 1 material  {triangles:4d}/{budget} tris  {vertices:4d} verts  h {height}  r {radius}  min y {min_y}  box {size}".format(**r))
        print(f"  {total} bytes: image {v['byteLength']}, geometry and header {total - v['byteLength']}")
    assert not problems, "; ".join(problems)
    return rows


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(arg)
        validate(arg)
