"""OBJ + MTL folder -> one GLB with a mesh per material (flat normals, Kd colours). Standard library only."""

import json
import math
import os
import struct


def read_folder(folder):
    """Returns ({material: [triangles of 3 (x, y, z)]}, {material: [r, g, b]}) from every .obj/.mtl in folder."""
    colours = {}
    groups = {}
    files = sorted(f for f in os.listdir(folder) if not f.startswith("._"))
    for name in files:
        if name.lower().endswith(".mtl"):
            current = None
            for line in open(os.path.join(folder, name), encoding="utf-8", errors="replace"):
                parts = line.split()
                if parts and parts[0] == "newmtl":
                    current = " ".join(parts[1:])
                elif parts and parts[0] == "Kd" and current:
                    colours[current] = [float(v) for v in parts[1:4]]
    for name in files:
        if not name.lower().endswith(".obj"):
            continue
        verts = []
        material = os.path.splitext(name)[0]
        for line in open(os.path.join(folder, name), encoding="utf-8", errors="replace"):
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "v":
                verts.append(tuple(float(v) for v in parts[1:4]))
            elif parts[0] == "usemtl":
                material = " ".join(parts[1:])
            elif parts[0] == "f":
                idx = [int(p.split("/")[0]) for p in parts[1:]]
                idx = [i - 1 if i > 0 else len(verts) + i for i in idx]
                bucket = groups.setdefault(material, [])
                for i in range(1, len(idx) - 1):
                    bucket.append((verts[idx[0]], verts[idx[i]], verts[idx[i + 1]]))
    return groups, colours


def bounds(groups):
    low = [math.inf] * 3
    high = [-math.inf] * 3
    for tris in groups.values():
        for tri in tris:
            for p in tri:
                for k in range(3):
                    low[k] = min(low[k], p[k])
                    high[k] = max(high[k], p[k])
    return low, high


def write_glb(groups, colours, scale, out_path):
    binary = bytearray()
    views, accessors, meshes, nodes, materials = [], [], [], [], []

    def view(data, target):
        while len(binary) % 4:
            binary.append(0)
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data), "target": target})
        binary.extend(data)
        return len(views) - 1

    summary = {}
    for material, tris in sorted(groups.items()):
        positions = []
        normals = []
        for a, b, c in tris:
            pa = [v * scale for v in a]
            pb = [v * scale for v in b]
            pc = [v * scale for v in c]
            u = [pb[k] - pa[k] for k in range(3)]
            w = [pc[k] - pa[k] for k in range(3)]
            n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
            length = math.sqrt(sum(x * x for x in n)) or 1.0
            n = [x / length for x in n]
            for p in (pa, pb, pc):
                positions.append(p)
                normals.append(n)
        count = len(positions)
        low = [min(p[k] for p in positions) for k in range(3)]
        high = [max(p[k] for p in positions) for k in range(3)]
        materials.append({"name": material, "pbrMetallicRoughness": {"baseColorFactor": colours.get(material, [0.8, 0.8, 0.8]) + [1.0], "metallicFactor": 0.0, "roughnessFactor": 0.8}})
        pos_bytes = struct.pack(f"<{count * 3}f", *[v for p in positions for v in p])
        nrm_bytes = struct.pack(f"<{count * 3}f", *[v for n in normals for v in n])
        idx_bytes = struct.pack(f"<{count}I", *range(count))
        accessors.append({"bufferView": view(pos_bytes, 34962), "componentType": 5126, "count": count, "type": "VEC3", "min": low, "max": high})
        accessors.append({"bufferView": view(nrm_bytes, 34962), "componentType": 5126, "count": count, "type": "VEC3"})
        accessors.append({"bufferView": view(idx_bytes, 34963), "componentType": 5125, "count": count, "type": "SCALAR"})
        first = len(accessors) - 3
        meshes.append({"name": material, "primitives": [{"attributes": {"POSITION": first, "NORMAL": first + 1}, "indices": first + 2, "material": len(materials) - 1}]})
        nodes.append({"name": material, "mesh": len(meshes) - 1})
        summary[material] = len(tris)
    while len(binary) % 4:
        binary.append(0)
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "materials": materials, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(binary)}]}
    js = json.dumps(doc, separators=(",", ":")).encode()
    while len(js) % 4:
        js += b" "
    with open(out_path, "wb") as handle:
        handle.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(binary)))
        handle.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        handle.write(struct.pack("<II", len(binary), 0x004E4942) + bytes(binary))
    return summary
