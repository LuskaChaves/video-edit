"""Font role resolution with cross-platform fallbacks.

Spec syntax: "FileStem" or "FileStem:Variation Name" (variable fonts), e.g.
"bahnschrift:Bold SemiCondensed". Lookup order: assets/fonts -> OS font dirs.
"""
from __future__ import annotations

import logging
import os
import sys
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from .paths import FONTS_DIR

log = logging.getLogger("engine.fonts")
FONT_EXT = (".ttf", ".otf", ".ttc")
MISSING: set[str] = set()


def _font_dirs() -> list[Path]:
    dirs = [FONTS_DIR]
    if sys.platform.startswith("win"):
        dirs += [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"]
    elif sys.platform == "darwin":
        dirs += [Path.home() / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts"),
                 Path("/System/Library/Fonts/Supplemental")]
    else:
        dirs += [Path.home() / ".fonts", Path.home() / ".local/share/fonts", Path("/usr/share/fonts"),
                 Path("/usr/local/share/fonts")]
    return [d for d in dirs if d.exists()]


@lru_cache(maxsize=1)
def _index() -> dict[str, Path]:
    idx: dict[str, Path] = {}
    for d in _font_dirs():
        for p in d.rglob("*"):
            if p.suffix.lower() in FONT_EXT:
                idx.setdefault(p.stem.lower(), p)
                idx.setdefault(p.stem.lower().replace(" ", "").replace("-", "").replace("_", ""), p)
    return idx


def find(spec: str) -> tuple[Path, str | None] | None:
    name, _, variation = spec.partition(":")
    key = name.strip().lower()
    idx = _index()
    p = idx.get(key) or idx.get(key.replace(" ", "").replace("-", "").replace("_", ""))
    if p:
        return p, (variation.strip() or None)
    return None


def resolve(candidates: list[str] | str) -> tuple[Path, str | None]:
    if isinstance(candidates, str):
        candidates = [candidates]
    for c in candidates:
        r = find(c)
        if r:
            return r
    key = "|".join(candidates)
    if key not in MISSING:
        MISSING.add(key)
        log.warning("No font found for %s; using Pillow default", candidates)
    return Path(""), None


@lru_cache(maxsize=512)
def _load(path: str, variation: str | None, size: int):
    if not path:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()
    f = ImageFont.truetype(path, size=size, layout_engine=ImageFont.Layout.BASIC)
    if variation:
        try:
            f.set_variation_by_name(variation)
        except Exception:
            try:
                names = [n.decode() if isinstance(n, bytes) else n for n in f.get_variation_names()]
                match = next((n for n in names if variation.lower() in n.lower()), None)
                if match:
                    f.set_variation_by_name(match)
            except Exception:
                pass
    return f


def get(theme: dict, role: str, size_px: float):
    """Return a PIL font for a typography role ('display','heading','body','mono','condensed') or a raw spec."""
    fonts = theme.get("typography", {}).get("fonts", {})
    cands = fonts.get(role) or [role]
    path, var = resolve(cands)
    return _load(str(path), var, max(6, int(round(size_px))))


def report(theme: dict) -> dict:
    out = {}
    for role, cands in theme.get("typography", {}).get("fonts", {}).items():
        p, v = resolve(cands)
        out[role] = {"file": str(p) if str(p) else None, "variation": v, "fallback_used": not str(p) or (
            Path(p).stem.lower() != cands[0].split(":")[0].lower())}
    return out
