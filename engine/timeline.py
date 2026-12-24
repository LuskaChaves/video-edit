"""Compose: Edit Plan (intent, seconds) -> resolved render timeline (frames, resolved theme, z-order).

The timeline is what the compositor consumes. It is regenerated from the plan every time,
so editing edit_plan.json (or re-planning a variant) never leaves stale state behind.
"""
from __future__ import annotations

import json
from pathlib import Path

from .schema import EditPlan
from .theme import theme_for_plan

QUALITY = {   # max_fps: previews of a 60 fps edit render at 30 fps (half the time; timing is identical)
    "draft": {"scale": 0.5, "profile": "draft", "max_zoom_headroom": 1.0, "max_fps": 30},
    "preview": {"scale": 720 / 1080, "profile": "preview", "max_zoom_headroom": 1.1, "max_fps": 30},
    "high": {"scale": 1.0, "profile": "high", "max_zoom_headroom": 1.25, "max_fps": None},
    "final": {"scale": 1.0, "profile": "final", "max_zoom_headroom": 1.3, "max_fps": None},
}


def compose(plan: EditPlan, quality: str = "preview", audio_path: str | None = None) -> dict:
    theme = theme_for_plan(plan)
    q = QUALITY[quality]
    W = int(round(plan.format.width * q["scale"] / 2) * 2)
    H = int(round(plan.format.height * q["scale"] / 2) * 2)
    fps = min(plan.format.fps, q["max_fps"]) if q.get("max_fps") else plan.format.fps
    n_frames = int(round(plan.duration * fps))
    segs = []
    for s in plan.segments:
        d = s.model_dump(mode="json", by_alias=True)
        d["f0"], d["f1"] = int(round(s.start * fps)), int(round(s.end * fps))
        tr = d.get("transition_in") or {}
        if tr.get("type") not in (None, "cut", "match_cut") and tr.get("duration", 0) > 0:
            tr["t0"] = round(s.start - tr["duration"] / 2, 4)
            tr["t1"] = round(s.start + tr["duration"] / 2, 4)
        d["transition_in"] = tr
        if s.visual == "broll" and s.broll:
            d["broll"]["path"] = plan.sources[s.broll.source].path if s.broll.source in plan.sources else None
        segs.append(d)
    ovs = []
    for o in plan.overlays:
        d = o.model_dump(mode="json", by_alias=True, exclude_none=True)
        if d["component"] == "captions":  # plan.captions is the canonical caption data
            d["props"]["groups"] = plan.captions.groups
            d["props"]["mode"] = plan.captions.mode
            if plan.captions.size:
                d["props"]["size"] = plan.captions.size
            if not plan.captions.enabled:
                continue
        d["f0"], d["f1"] = int(round(o.start * fps)), int(round(o.end * fps))
        ovs.append(d)
    ovs.sort(key=lambda d: (d.get("layer", 20), d["start"]))
    return {
        "version": 1, "project": plan.project, "style": plan.style, "quality": quality,
        "theme": theme, "format": plan.format.model_dump(), "render": {"width": W, "height": H, "fps": fps,
                                                                       "profile": q["profile"],
                                                                       "zoom_headroom": q["max_zoom_headroom"]},
        "duration": plan.duration, "n_frames": n_frames,
        "sources": {k: v.model_dump(mode="json") for k, v in plan.sources.items()},
        "segments": segs, "overlays": ovs, "grade": plan.grade.model_dump(), "seed": plan.parameters.seed,
        "audio_path": audio_path,
    }


def save_timeline(tl: dict, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(tl, f, ensure_ascii=False, indent=1)


def load_timeline(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
