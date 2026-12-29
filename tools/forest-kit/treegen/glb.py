"""Minimal glTF 2.0 binary writer.

Written by hand instead of going through Blender's exporter because every rule of
the kit (alphaMode MASK, JPEG kept as is, one copy of each image, no V flip in the
wind channel, byte-identical rebuilds) is then a line of code, not a workaround.
Vertex colour and wind weights use the normalised integer forms that core glTF
allows for COLOR_0 / TEXCOORD_n, i.e. this is NOT KHR_mesh_quantization.
"""

import json
import os
import struct

import numpy as np

FLOAT, U8, U16 = 5126, 5121, 5123


def write_glb(path, nodes, materials, images):
    """nodes: [(name, {material_name: arrays})]; materials: ordered dict name -> spec;
    images: ordered dict name -> (mime, bytes)."""
    blob, views, accessors, meshes, gltf_nodes = bytearray(), [], [], [], []

    def view(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        entry = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
        if target:
            entry["target"] = target
        blob.extend(data)
        views.append(entry)
        return len(views) - 1

    def accessor(data, ctype, kind, normalized=False, bounds=False, target=34962):
        entry = {"bufferView": view(data.tobytes(), target), "componentType": ctype,
                 "count": len(data), "type": kind}
        if normalized:
            entry["normalized"] = True
        if bounds:
            entry["min"], entry["max"] = data.min(0).tolist(), data.max(0).tolist()
        accessors.append(entry)
        return len(accessors) - 1

    image_index = {name: i for i, name in enumerate(images)}
    material_index = {name: i for i, name in enumerate(materials)}
    for name, primitives in nodes:
        prims = []
        for material, a in primitives.items():
            color = np.c_[np.clip(a["col"], 0, 1), np.ones(len(a["col"]))]
            assert len(a["pos"]) < 65536
            prims.append({
                "attributes": {
                    "POSITION": accessor(a["pos"].astype("<f4"), FLOAT, "VEC3", bounds=True),
                    "NORMAL": accessor(a["nrm"].astype("<f4"), FLOAT, "VEC3"),
                    "TEXCOORD_0": accessor(a["uv"].astype("<f4"), FLOAT, "VEC2"),
                    "TEXCOORD_1": accessor(np.rint(np.clip(a["wind"], 0, 1) * 65535).astype("<u2"), U16, "VEC2", True),
                    "COLOR_0": accessor(np.rint(color * 255).astype("u1"), U8, "VEC4", True),
                },
                "indices": accessor(a["idx"].astype("<u2").ravel(), U16, "SCALAR", target=34963),
                "material": material_index[material],
                "mode": 4,
            })
        meshes.append({"name": name, "primitives": prims})
        gltf_nodes.append({"name": name, "mesh": len(meshes) - 1})

    gltf_images = [{"name": name, "mimeType": mime, "bufferView": view(data)}
                   for name, (mime, data) in images.items()]
    textures = [{"name": name, "source": i, "sampler": int(name.startswith("foliage"))} for name, i in image_index.items()]
    gltf_materials = []
    for name, spec in materials.items():
        entry = {"name": name,
                 "pbrMetallicRoughness": {"baseColorTexture": {"index": image_index[spec["albedo"]]},
                                          "metallicFactor": 0.0, "roughnessFactor": spec["roughness"]}}
        if "normal" in spec:
            entry["normalTexture"] = {"index": image_index[spec["normal"]]}
        if spec.get("mask"):
            entry.update(alphaMode="MASK", alphaCutoff=0.5, doubleSided=True)
        gltf_materials.append(entry)

    while len(blob) % 4:
        blob.append(0)
    doc = {"asset": {"version": "2.0", "generator": "3d-game-demos tools/forest-kit/treegen"},
           "scene": 0, "scenes": [{"name": "trees", "nodes": list(range(len(gltf_nodes)))}],
           "nodes": gltf_nodes, "meshes": meshes, "materials": gltf_materials,
           "textures": textures, "images": gltf_images,
           "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497},
                        {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
           "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(blob)
    part = f"{path}.part"                          # rename at the end: another agent's import never sees half a file
    with open(part, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, total))
        fh.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
        fh.write(struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
    os.replace(part, path)
    return total


COMPONENT = {5126: "<f4", 5121: "u1", 5123: "<u2", 5125: "<u4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_glb(path):
    """-> (json document, binary chunk)"""
    data = open(path, "rb").read()
    magic, version, total = struct.unpack_from("<III", data)
    assert magic == 0x46546C67 and version == 2 and total == len(data)
    size, _ = struct.unpack_from("<II", data, 12)
    return json.loads(data[20:20 + size]), data[20 + size + 8:]


def read_accessor(doc, blob, index):
    a = doc["accessors"][index]
    v = doc["bufferViews"][a["bufferView"]]
    assert "byteStride" not in v
    dtype, width = COMPONENT[a["componentType"]], WIDTH[a["type"]]
    start = v["byteOffset"] + a.get("byteOffset", 0)
    out = np.frombuffer(blob, dtype, a["count"] * width, start).reshape(a["count"], width)
    if a.get("normalized"):
        out = out.astype(float) / np.iinfo(np.dtype(dtype)).max
    return out
