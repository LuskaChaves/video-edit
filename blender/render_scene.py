"""Runs INSIDE Blender (blender -b --factory-startup -P render_scene.py -- spec.json).

Builds a photoreal scene from a glTF/GLB model and renders a PNG sequence with Cycles on the GPU:
  look      fotoreal (PBR from the file + procedural concrete/glass/steel refinements) | clay (white maquette)
  env       studio (soft area lights, paper backdrop / transparent with shadow catcher) | sky (Nishita sky + sun)
  camera    orbit az0->az1, el0->el1, zoom0->zoom1 around `focus` nodes (fits the narrower FOV, like model_3d)
  highlight emission in the theme primary from highlight_at (nodes by name)
  section   animated boolean cutter "axis:from:to" (glTF axes, fractions of the bounding box); cut faces get a section colour
  labels    per-frame screen positions of named nodes -> labels.json (the engine draws the labels)
Everything is keyed per frame -> deterministic.
"""
import json
import math
import sys

import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view

spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
W, H, FPS, DUR = int(spec["W"]), int(spec["H"]), float(spec["fps"]), float(spec["duration"])
N = max(1, int(round(DUR * FPS)))
Q = spec.get("quality", "final")


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1.0]


def ease(u):
    u = min(1.0, max(0.0, u))
    return 4 * u * u * u if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2


def prog(t, a, d):
    return (1.0 if t >= a else 0.0) if d <= 0 else min(1.0, max(0.0, (t - a) / d))


# ------------------------------------------------------------------ scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=spec["model"])
meshes = [o for o in scene.objects if o.type == "MESH"]


def bbox(objs):
    pts = [o.matrix_world @ mathutils.Vector(c) for o in objs for c in o.bound_box]
    lo = mathutils.Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = mathutils.Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def named(names):
    keys = [n.strip() for n in names.split(",") if n.strip()]
    return [o for o in meshes if any(o.name == k or o.name.startswith(k + ".") or (o.parent and o.parent.name == k) for k in keys)]


LO, HI = bbox(meshes)
focus = named(spec.get("focus", "")) or meshes
FLO, FHI = bbox(focus)
center = (FLO + FHI) / 2
radius = (FHI - FLO).length / 2
R_ALL = (HI - LO).length / 2

# ------------------------------------------------------------------ materials
def principled(mat):
    if not mat.use_nodes:
        mat.use_nodes = True
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def setin(node, name, value):
    if node and name in node.inputs:
        node.inputs[name].default_value = value


CONCRETE = ("concret", "laje", "parede", "viga", "pilar", "slab", "wall", "beam")
GLASS = ("vidro", "glass", "guarda")
STEEL = ("aco", "aço", "steel", "metal", "ancor", "anchor", "barra", "rebar")


def refine(mat, owner):
    nm = (mat.name + " " + owner).lower()
    b = principled(mat)
    if not b:
        return
    nt = mat.node_tree
    if spec.get("look") == "clay":
        setin(b, "Base Color", srgb("#EDE5D9")); setin(b, "Metallic", 0.0); setin(b, "Roughness", 0.9)
        if any(k in nm for k in GLASS):
            setin(b, "Transmission Weight", 1.0); setin(b, "Roughness", 0.05)
        return
    if any(k in nm for k in GLASS):
        setin(b, "Transmission Weight", 1.0); setin(b, "Roughness", 0.03); setin(b, "IOR", 1.45)
        setin(b, "Base Color", srgb("#EEF3F5"))
    elif any(k in nm for k in STEEL):
        setin(b, "Metallic", 1.0); setin(b, "Roughness", 0.33)
    elif any(k in nm for k in CONCRETE) or b.inputs["Metallic"].default_value < 0.1:
        # concrete: subtle colour variation + pores (bump) + rough, scale tied to object coordinates (metres)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 9.0
        noise.inputs["Detail"].default_value = 8.0
        fine = nt.nodes.new("ShaderNodeTexNoise")
        fine.inputs["Scale"].default_value = 140.0
        fine.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(tc.outputs["Object"], fine.inputs["Vector"])
        base = list(b.inputs["Base Color"].default_value)
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["A"].default_value = [c * 0.9 for c in base[:3]] + [1]
        mix.inputs["B"].default_value = [min(1, c * 1.06) for c in base[:3]] + [1]
        nt.links.new(noise.outputs["Fac"], mix.inputs["Factor"])
        nt.links.new(mix.outputs["Result"], b.inputs["Base Color"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.12
        bump.inputs["Distance"].default_value = 0.002
        nt.links.new(fine.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
        setin(b, "Roughness", 0.9)


seen = set()
for o in meshes:
    for slot in o.material_slots:
        if slot.material and slot.material.name not in seen:
            seen.add(slot.material.name)
            refine(slot.material, o.name)

PRIMARY = srgb(spec.get("primary", "#E87932"))
HL = named(spec.get("highlight", ""))
for o in HL:   # own material copy so only these objects glow
    for slot in o.material_slots:
        if slot.material:
            slot.material = slot.material.copy()
            b = principled(slot.material)
            setin(b, "Emission Color", PRIMARY)
            setin(b, "Base Color", PRIMARY)

# ------------------------------------------------------------------ section cutter (glTF axis -> Blender axis)
cutter = None
if spec.get("section"):
    ax, f0, f1 = (spec["section"].split(":") + ["1", "0.5"])[:3]
    k, sign = {"x": (0, 1), "y": (2, 1), "z": (1, -1)}[ax]          # glTF y-up/z-front -> Blender z-up/-y-front
    f0, f1 = float(f0), float(f1)
    if sign < 0:
        f0, f1 = 1 - f0, 1 - f1
    size = (HI - LO).length * 3
    bpy.ops.mesh.primitive_cube_add(size=1)
    cutter = bpy.context.active_object
    cutter.name = "_cutter"
    cutter.scale = (size, size, size)
    cutter.hide_render = True
    cutter.display_type = "BOUNDS"
    secmat = bpy.data.materials.new("_corte")
    sb = principled(secmat)
    setin(sb, "Base Color", srgb(spec.get("section_color", "#D9B48C"))); setin(sb, "Roughness", 0.85)
    cutter.data.materials.append(secmat)
    lo_k, hi_k = LO[k], HI[k]
    for o in meshes:
        m = o.modifiers.new("corte", "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.object = cutter
        m.solver = "EXACT"
        if hasattr(m, "material_mode"):
            m.material_mode = "TRANSFER"

# ------------------------------------------------------------------ world, lights, ground
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
bg = wn["Background"]
env = spec.get("env", "studio")
transparent = spec.get("background", "paper") != "sky"
scene.render.film_transparent = transparent
if env == "sky":
    sky = wn.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = False
    sky.sun_elevation = math.radians(float(spec.get("sun_elevation", 35)))
    sky.sun_rotation = math.radians(float(spec.get("sun_rotation", 210)))
    world.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.25
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 4.0
    sun.data.angle = math.radians(1.5)
    sun.rotation_euler = (math.radians(90 - float(spec.get("sun_elevation", 35))), 0, math.radians(float(spec.get("sun_rotation", 210))))
    scene.collection.objects.link(sun)
else:
    bg.inputs["Color"].default_value = srgb(spec.get("paper", "#F5EBDD"))
    bg.inputs["Strength"].default_value = 0.55
    for name, loc, power, size in (("key", (-1.2, -1.4, 1.6), 900, 1.2), ("fill", (1.6, -1.0, 0.8), 260, 2.0),
                                   ("rim", (0.6, 1.6, 1.4), 520, 1.0)):
        L = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        L.data.energy = power * (R_ALL ** 2) / 4
        L.data.size = size * R_ALL
        L.location = center + mathutils.Vector(loc) * R_ALL * 1.8
        L.rotation_euler = (center - L.location).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(L)
bpy.ops.mesh.primitive_plane_add(size=R_ALL * 40, location=(center.x, center.y, LO.z - 0.0005))
ground = bpy.context.active_object
ground.name = "_ground"
if transparent:
    ground.is_shadow_catcher = True
else:
    gm = bpy.data.materials.new("_ground")
    gb = principled(gm)
    setin(gb, "Base Color", srgb("#BDB6AA")); setin(gb, "Roughness", 0.95)
    ground.data.materials.append(gm)

# ------------------------------------------------------------------ camera (keyed per frame)
cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
FOV = math.radians(30)
cam_data.sensor_fit = "VERTICAL"
cam_data.angle_y = FOV
cam_data.clip_start = max(0.001, radius / 1000)
cam_data.clip_end = R_ALL * 200
hfov = 2 * math.atan(math.tan(FOV / 2) * W / H)
fit = min(FOV, hfov)
cam_data.shift_y = (0.5 - float(spec.get("y", 0.47))) * 1.0
target = bpy.data.objects.new("_target", None)
target.location = center
scene.collection.objects.link(target)
tr = cam.constraints.new("TRACK_TO")
tr.target = target
tr.track_axis = "TRACK_NEGATIVE_Z"
tr.up_axis = "UP_Y"
scene.render.fps = int(round(FPS))
scene.frame_start, scene.frame_end = 1, N
for f in range(N):
    t = f / FPS
    u = ease(t / max(1e-6, DUR))
    az = math.radians(spec["az0"] + (spec["az1"] - spec["az0"]) * u)
    el = math.radians(spec["el0"] + (spec["el1"] - spec["el0"]) * u)
    zoom = spec["zoom0"] + (spec["zoom1"] - spec["zoom0"]) * u
    d = radius / math.sin(fit / 2) * 1.04 / zoom
    cam.location = center + mathutils.Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * d
    cam.keyframe_insert("location", frame=f + 1)
    if cutter is not None:
        s = ease(prog(t, float(spec.get("section_at", 0.8)), float(spec.get("section_dur", 1.6))))
        pos = LO[k] + (HI[k] - LO[k]) * (f0 + (f1 - f0) * s)
        loc = list(center)
        loc[k] = pos + (cutter.scale[k] / 2 if sign > 0 else -cutter.scale[k] / 2)
        cutter.location = loc
        cutter.keyframe_insert("location", frame=f + 1)
    for o in HL:
        h = ease(prog(t, float(spec.get("highlight_at", 1.0)), 0.6))
        for slot in o.material_slots:
            b = principled(slot.material) if slot.material else None
            if b and "Emission Strength" in b.inputs:
                b.inputs["Emission Strength"].default_value = 1.6 * h
                b.inputs["Emission Strength"].keyframe_insert("default_value", frame=f + 1)
for ob in [cam] + ([cutter] if cutter else []):
    if ob.animation_data and ob.animation_data.action:
        for fc in ob.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"

# ------------------------------------------------------------------ label tracks
labels = []
for spec_l in [s for s in spec.get("labels", "").split(";") if s.strip()]:
    parts = spec_l.split("|")
    objs = named(parts[0])
    if not objs:
        continue
    lo, hi = bbox(objs)
    labels.append({"node": parts[0].strip(), "text": parts[1] if len(parts) > 1 else parts[0], "t": float(parts[2]) if len(parts) > 2 else 0.5,
                   "p": (lo + hi) / 2, "xy": []})
if labels:
    for f in range(N):
        scene.frame_set(f + 1)
        for L in labels:
            v = world_to_camera_view(scene, cam, L["p"])
            L["xy"].append([round(v.x, 5), round(1 - v.y, 5)])
    json.dump([{k: v for k, v in L.items() if k != "p"} for L in labels], open(spec["labels_out"], "w", encoding="utf-8"))

# ------------------------------------------------------------------ render settings
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
dev_type = "NONE"
for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
    try:
        prefs.compute_device_type = kind
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            dev_type = kind
            break
    except Exception:
        continue
for d in prefs.devices:
    d.use = d.type == dev_type
scene.cycles.device = "GPU" if dev_type != "NONE" else "CPU"
scene.cycles.samples = int(spec.get("samples") or {"draft": 16, "looks": 48, "high": 96}.get(Q, 64))
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.02
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPTIX" if dev_type == "OPTIX" else "OPENIMAGEDENOISE"
scene.cycles.max_bounces = 6
scene.cycles.seed = 7
scene.render.use_persistent_data = True
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast" if spec.get("look") != "clay" else "None"
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.filepath = spec["frames"] + "/f_"
print(f"[video-edit] cycles device={dev_type} samples={scene.cycles.samples} frames={N} {W}x{H}", flush=True)
bpy.ops.render.render(animation=True)
