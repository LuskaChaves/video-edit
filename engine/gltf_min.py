"""Minimal glTF 2.0 binary (.glb) writer — boxes and cylinders with PBR materials, no dependencies beyond numpy.

Used to build test fixtures for the `model_3d` template and simple engineering models straight from code
(slab + wall + tendon...), which then open in Three.js, Blender, Revit viewers, etc.

    from engine.gltf_min import Scene
    sc = Scene()
    sc.box("laje", (0, 6.5), (0, 0.8), (-1.5, 1.5), "concreto", "#C9C2B8", roughness=0.9)
    sc.tube("cabo_1", [(x, y, 0.3) for x, y in pts], 0.05, "cabo", "#E87932", metallic=0.2, roughness=0.4)
    sc.save("modelo.glb")
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np


def _hex(c: str) -> list[float]:
    c = c.lstrip("#")
    srgb = np.array([int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    lin = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)   # glTF baseColorFactor is linear
    return [float(v) for v in lin] + [1.0]


class Scene:
    def __init__(self):
        self.meshes: list[dict] = []
        self.materials: dict[str, dict] = {}

    def material(self, name: str, color: str, metallic: float = 0.0, roughness: float = 0.8) -> int:
        if name not in self.materials:
            self.materials[name] = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": _hex(color),
                                    "metallicFactor": metallic, "roughnessFactor": roughness}, "_i": len(self.materials)}
        return self.materials[name]["_i"]

    def _add(self, name, pos, nrm, idx, mat):
        self.meshes.append({"name": name, "pos": np.asarray(pos, np.float32), "nrm": np.asarray(nrm, np.float32),
                            "idx": np.asarray(idx, np.uint32), "mat": mat})

    def box(self, name, xs, ys, zs, mat_name, color, metallic=0.0, roughness=0.85):
        m = self.material(mat_name, color, metallic, roughness)
        x0, x1 = xs
        y0, y1 = ys
        z0, z1 = zs
        faces = [((1, 0, 0), [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]),
                 ((-1, 0, 0), [(x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (x0, y0, z0)]),
                 ((0, 1, 0), [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)]),
                 ((0, -1, 0), [(x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1)]),
                 ((0, 0, 1), [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]),
                 ((0, 0, -1), [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)])]
        pos, nrm, idx = [], [], []
        for n, quad in faces:
            b = len(pos)
            pos += quad
            nrm += [n] * 4
            idx += [b, b + 1, b + 2, b, b + 2, b + 3]
        self._add(name, pos, nrm, idx, m)

    def tube(self, name, path, radius, mat_name, color, metallic=0.0, roughness=0.6, seg=12):
        """Swept circle along a polyline (bars, tendons, pipes)."""
        m = self.material(mat_name, color, metallic, roughness)
        P = np.asarray(path, np.float64)
        pos, nrm, idx = [], [], []
        up = np.array([0.0, 1.0, 0.0])
        for i, p in enumerate(P):
            t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
            t /= np.linalg.norm(t) + 1e-12
            a = up if abs(t @ up) < 0.95 else np.array([1.0, 0.0, 0.0])
            u = np.cross(t, a)
            u /= np.linalg.norm(u)
            v = np.cross(t, u)
            for k in range(seg):
                ang = 2 * np.pi * k / seg
                d = np.cos(ang) * u + np.sin(ang) * v
                pos.append(p + radius * d)
                nrm.append(d)
        for i in range(len(P) - 1):
            for k in range(seg):
                a0, a1 = i * seg + k, i * seg + (k + 1) % seg
                b0, b1 = a0 + seg, a1 + seg
                idx += [a0, b0, b1, a0, b1, a1]
        self._add(name, pos, nrm, idx, m)

    def save(self, path: str | Path) -> Path:
        blob = bytearray()
        views, accessors, meshes, nodes = [], [], [], []

        def put(arr: np.ndarray, target: int, kind: str, comp: int, minmax=False):
            while len(blob) % 4:
                blob.append(0)
            off = len(blob)
            blob.extend(arr.tobytes())
            views.append({"buffer": 0, "byteOffset": off, "byteLength": arr.nbytes, "target": target})
            acc = {"bufferView": len(views) - 1, "componentType": comp, "count": int(arr.shape[0]), "type": kind}
            if minmax:
                acc["min"] = [float(x) for x in arr.min(axis=0)]
                acc["max"] = [float(x) for x in arr.max(axis=0)]
            accessors.append(acc)
            return len(accessors) - 1

        for i, m in enumerate(self.meshes):
            ip = put(m["pos"], 34962, "VEC3", 5126, True)
            ino = put(m["nrm"], 34962, "VEC3", 5126)
            ii = put(m["idx"], 34963, "SCALAR", 5125)
            meshes.append({"name": m["name"], "primitives": [{"attributes": {"POSITION": ip, "NORMAL": ino}, "indices": ii,
                                                              "material": m["mat"]}]})
            nodes.append({"name": m["name"], "mesh": i})
        while len(blob) % 4:
            blob.append(0)
        mats = [{k: v for k, v in mt.items() if k != "_i"} for mt in sorted(self.materials.values(), key=lambda x: x["_i"])]
        gltf = {"asset": {"version": "2.0", "generator": "video-edit gltf_min"}, "scene": 0,
                "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "materials": mats,
                "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
        js = json.dumps(gltf, separators=(",", ":")).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        out = Path(path)
        with open(out, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
            f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
            f.write(struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
        return out
