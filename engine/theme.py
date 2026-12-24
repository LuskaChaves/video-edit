"""Design-system loading: theme.yaml + templates/<style>.yaml (+ `extends` chain) + overrides."""
from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path

import yaml

from .paths import TEMPLATES, THEME_FILE

STYLE_ALIASES = {
    "tech_motion": "tech_motion", "tech": "tech_motion", "techmotion": "tech_motion", "reference": "tech_motion",
    "engineering": "engineering", "engineering_tech": "engineering", "eng": "engineering",
    "road_engineering": "road_engineering", "road": "road_engineering", "rodovia": "road_engineering",
    "cinematic": "cinematic", "cinema": "cinematic",
    "corporate": "corporate", "institucional": "corporate", "institutional": "corporate",
    "high_retention": "high_retention", "retention": "high_retention", "retencao": "high_retention",
}


def normalize_style(name: str | None) -> str:
    key = (name or "tech_motion").strip().lower().replace("-", "_").replace(" ", "_")
    if key in STYLE_ALIASES:
        return STYLE_ALIASES[key]
    if (TEMPLATES / f"{key}.yaml").exists():
        return key
    raise ValueError(f"Unknown style '{name}'. Available: {sorted(set(STYLE_ALIASES.values()))}")


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


@lru_cache(maxsize=32)
def _load_yaml(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _template_chain(style: str, seen=None) -> dict:
    seen = seen or set()
    if style in seen:
        raise ValueError(f"Circular template inheritance at {style}")
    seen.add(style)
    path = TEMPLATES / f"{style}.yaml"
    if not path.exists():
        return {}
    data = copy.deepcopy(_load_yaml(str(path)))
    parent = data.pop("extends", None)
    if parent:
        return deep_merge(_template_chain(normalize_style(parent), seen), data)
    return data


FORMAT_ALIASES = {
    "vertical": "vertical", "9:16": "vertical", "9x16": "vertical", "reels": "vertical", "reel": "vertical",
    "shorts": "vertical", "tiktok": "vertical", "story": "vertical", "stories": "vertical",
    "landscape": "landscape", "16:9": "landscape", "16x9": "landscape", "horizontal": "landscape",
    "paisagem": "landscape", "youtube": "landscape", "widescreen": "landscape", "apresentacao": "landscape",
    "square": "square", "1:1": "square", "1x1": "square", "quadrado": "square",
    "portrait": "portrait", "4:5": "portrait", "4x5": "portrait", "feed": "portrait", "retrato": "portrait",
}


def normalize_format(name: str | None) -> str:
    key = (name or "vertical").strip().lower().replace(" ", "").replace("ç", "c").replace("ã", "a")
    if key in FORMAT_ALIASES:
        return FORMAT_ALIASES[key]
    raise ValueError(f"Unknown format '{name}'. Use vertical (9:16), landscape (16:9), square (1:1) or portrait (4:5)")


def load_theme(style: str | None = "tech_motion", overrides: dict | None = None, fmt: str | None = None) -> dict:
    """Base theme <- template chain <- formats[fmt] <- overrides. `fmt` defaults to the overrides/theme format name."""
    style = normalize_style(style)
    theme = copy.deepcopy(_load_yaml(str(THEME_FILE)))
    theme = deep_merge(theme, _template_chain(style))
    fmt = normalize_format(fmt or ((overrides or {}).get("format") or {}).get("name") or theme["format"].get("name"))
    spec = (theme.get("formats") or {}).get(fmt)
    if spec:
        theme = deep_merge(theme, spec)
    if overrides:
        theme = deep_merge(theme, overrides)
    theme["format"]["name"] = fmt
    theme["style_id"] = style
    return theme


def theme_for_plan(plan) -> dict:
    """The resolved theme of an EditPlan (style + its format + the plan's overrides)."""
    return load_theme(plan.style, plan.theme_overrides, getattr(plan.format, "name", None))


def available_styles() -> list[str]:
    return sorted(p.stem for p in Path(TEMPLATES).glob("*.yaml"))


# --------------------------------------------------------------------------- color helpers
def hex_to_rgb(h: str) -> tuple[float, float, float]:
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def color(theme: dict, key_or_hex: str | None, default: str = "text") -> tuple[float, float, float]:
    """Resolve 'primary' | '#hex' | 'primary_deep' to an RGB float tuple."""
    if key_or_hex is None:
        key_or_hex = default
    if isinstance(key_or_hex, (list, tuple)):
        return tuple(float(c) for c in key_or_hex[:3])
    if key_or_hex.startswith("#"):
        return hex_to_rgb(key_or_hex)
    val = theme.get("colors", {}).get(key_or_hex)
    if val is None:
        val = theme.get("colors", {}).get(default, "#FFFFFF")
    return hex_to_rgb(val)


def mix(c1, c2, t: float):
    return tuple(a + (b - a) * t for a, b in zip(c1, c2))


def scale_px(theme: dict, px: float, width: int, height: int | None = None) -> float:
    """Convert a px@1080 token into pixels: tokens are relative to the frame's SHORT side (1080 in 9:16 and 16:9)."""
    return float(px) * min(width, height or width) / 1080.0


def safe_rect(theme: dict, W: int, H: int) -> tuple[int, int, int, int]:
    sz = theme["spacing"]["safe_zone"]
    return (int(W * sz["left"]), int(H * sz["top"]), int(W * (1 - sz["right"])), int(H * (1 - sz["bottom"])))
