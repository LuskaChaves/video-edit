"""Blender/Cycles bridge: photoreal (path-traced) 3D shots from glTF/GLB models, composited by our engine.

    plan overlay {"component": "blender3d", "props": {"model": "varanda.glb", "look": "fotoreal", "env": "studio", ...}}
        └─ stage_render -> prerender_overlays(): blender -b -P blender/render_scene.py -- spec.json  (Cycles, GPU/OptiX)
              PNG sequence -> ProRes 4444 with alpha (studio/paper, shadow catcher) or H.264 (sky) -> cached piece
              labels.json (per-frame screen positions of named nodes) -> drawn by components/blender_clip.py

Runtime outside the skill folder: %LOCALAPPDATA%/Programs/video-edit/blender/blender-<ver>-windows-x64/blender.exe
(installed by scripts/setup_blender.py — download only with the user's permission). Cache: %TEMP%/video-edit-blender/<key>/.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .paths import SKILL_ROOT

log = logging.getLogger("engine.blender")
SCRIPT = SKILL_ROOT / "blender" / "render_scene.py"
COMPONENT_NAMES = {"blender3d", "blender", "cycles", "photoreal", "fotorrealista"}
QUALITY = {"draft": "draft", "preview": "draft", "high": "high", "final": "high", "looks": "looks"}


def base() -> Path:
    if sys.platform.startswith("win"):
        # %LOCALAPPDATA%\Programs (not %LOCALAPPDATA%ideo-edit): on this machine %LOCALAPPDATA% is EFS-encrypted and Windows
        # cannot read the side-by-side manifests of an encrypted blender.exe ("blender.crt could not be located")
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Programs" / "video-edit" / "blender"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "video-edit" / "blender"


def exe() -> Path | None:
    env = os.environ.get("VIDEO_SKILL_BLENDER")
    if env and Path(env).exists():
        return Path(env)
    found = sorted(base().glob("blender-*/blender.exe" if sys.platform.startswith("win") else "blender-*/blender"))
    if found:
        return found[-1]
    w = shutil.which("blender")
    return Path(w) if w else None


def available() -> bool:
    return exe() is not None


def version() -> str | None:
    e = exe()
    return e.parent.name.replace("blender-", "").split("-")[0] if e else None


def cache_dir() -> Path:
    d = Path(os.environ.get("VIDEO_SKILL_BLENDER_CACHE") or (Path(tempfile.gettempdir()) / "video-edit-blender"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _file_hash(p: Path) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


DEFAULTS = {"look": "fotoreal", "env": "studio", "background": "paper", "az0": -35, "az1": 20, "el0": 22, "el1": 15,
            "zoom0": 1.0, "zoom1": 1.12, "focus": "", "highlight": "", "highlight_at": 1.0, "labels": "", "section": "",
            "section_at": 0.8, "section_dur": 1.6, "sun_elevation": 35, "sun_rotation": 210, "y": 0.47, "samples": None}


def render_shot(props: dict, W: int, H: int, fps: float, duration: float, theme: dict, quality: str = "high",
                say=print, force: bool = False) -> dict:
    """Render (or reuse) one Cycles shot. Returns {"file", "alpha", "labels"}."""
    e = exe()
    if not e:
        raise RuntimeError("Blender não instalado (python scripts/setup_blender.py — download com permissão do usuário)")
    model = Path(props["model"]).resolve()
    if not model.exists():
        raise FileNotFoundError(f"modelo 3D não encontrado: {model}")
    q = QUALITY.get(quality, "high")
    c = theme.get("colors", {})
    spec = {**DEFAULTS, **{k: v for k, v in props.items() if not k.startswith("_") and k in DEFAULTS}}
    spec.update({"W": int(W), "H": int(H), "fps": float(fps), "duration": float(duration), "quality": q,
                 "primary": c.get("primary", "#E87932"), "paper": c.get("background", "#F5EBDD")})
    key = hashlib.sha1(json.dumps({"s": spec, "m": _file_hash(model), "b": version(),
                                   "script": _file_hash(SCRIPT)}, sort_keys=True).encode()).hexdigest()[:16]
    work = cache_dir() / f"{model.stem}_{key}"
    alpha = spec["background"] != "sky"
    out = work / ("shot.mov" if alpha else "shot.mp4")
    labels_out = work / "labels.json"
    if out.exists() and out.stat().st_size > 0 and not force:
        return {"file": out, "alpha": alpha, "labels": json.loads(labels_out.read_text(encoding="utf-8")) if labels_out.exists() else []}
    frames = work / "frames"
    if frames.exists():
        shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir(parents=True, exist_ok=True)
    spec.update({"model": str(model), "frames": str(frames).replace("\\", "/"), "labels_out": str(labels_out)})
    (work / "spec.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    say(f"  blender: {model.name} ({W}x{H}@{fps:g}, {duration:.1f}s, {q}) -> {work.name}")
    cmd = [str(e), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(SCRIPT), "--", str(work / "spec.json")]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=max(600, int(duration * fps * 30)), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    (work / "blender.log").write_text((r.stdout or "") + "\n--- stderr ---\n" + (r.stderr or ""), encoding="utf-8")
    pngs = sorted(frames.glob("f_*.png"))
    if r.returncode != 0 or not pngs:
        raise RuntimeError(f"Blender falhou (código {r.returncode}). Log: {work / 'blender.log'}\n{(r.stdout or '')[-1200:]}{(r.stderr or '')[-800:]}")
    from . import ffmpeg as ff
    src = ["-framerate", f"{fps:g}", "-start_number", "1", "-i", str(frames / "f_%04d.png")]
    if alpha:
        ff.run(["-y", "-v", "error", *src, "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", str(out)])
    else:
        ff.run(["-y", "-v", "error", *src, "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(out)])
    shutil.rmtree(frames, ignore_errors=True)
    return {"file": out, "alpha": alpha, "labels": json.loads(labels_out.read_text(encoding="utf-8")) if labels_out.exists() else []}


def prerender_overlays(tl: dict, theme: dict, quality: str, say=print) -> int:
    """Render every Blender overlay of a timeline before the parallel compositor starts (attach _file/_labels)."""
    shots = [o for o in tl.get("overlays", []) if o.get("component") in COMPONENT_NAMES]
    if not shots:
        return 0
    if not available():
        say("  ⚠ Blender indisponível — cenas fotorrealistas puladas (python scripts/setup_blender.py)")
        for o in shots:
            o["props"]["_skip"] = True
        return 0
    W, H, fps = tl["render"]["width"], tl["render"]["height"], tl["render"]["fps"]
    for o in shots:
        p = o.setdefault("props", {})
        r = render_shot(p, W, H, fps, float(o["end"]) - float(o["start"]), theme, quality, say)
        p.update({"_file": str(r["file"]), "_size": [W, H], "_full": True, "_rate": 1.0, "_card": False,
                  "_labels": r["labels"], "_alpha": r["alpha"]})
    return len(shots)
