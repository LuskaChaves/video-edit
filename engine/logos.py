"""Logos & app icons: user files, Simple Icons SVGs (CC0) and monogram tiles as fallback.

Resolution order for a name like "Civil 3D" or "python":
  1. an explicit file path
  2. assets/logos/<key>.(svg|png|webp|jpg) — your own logos (client, company) or downloaded Simple Icons
  3. a monogram tile in the brand color ("C3D", "Py") — always available, never downloads

Simple Icons are fetched on demand with `scripts/fetch_logos.py` (CC0 icons; the brands remain
trademarks of their owners — use them to *refer* to the tool, never to imply endorsement).
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import numpy as np

from .paths import ASSETS

LOGOS_DIR = ASSETS / "logos"
SIMPLE_ICONS_CDN = "https://cdn.jsdelivr.net/npm/simple-icons@latest/icons/{slug}.svg"

# key -> display name, Simple Icons slug (None = no public icon), brand color, monogram
CATALOG: dict[str, dict] = {
    # engineering / CAD / GIS
    "autocad": {"name": "AutoCAD", "slug": "autocad", "color": "#E51050", "mono": "A"},
    "civil3d": {"name": "Civil 3D", "slug": None, "color": "#0696D7", "mono": "C3D"},
    "revit": {"name": "Revit", "slug": None, "color": "#186BFF", "mono": "R"},
    "navisworks": {"name": "Navisworks", "slug": None, "color": "#00A5B5", "mono": "N"},
    "infraworks": {"name": "InfraWorks", "slug": None, "color": "#F2A900", "mono": "IW"},
    "recap": {"name": "ReCap", "slug": None, "color": "#0696D7", "mono": "RC"},
    "dynamo": {"name": "Dynamo", "slug": None, "color": "#3A9F6E", "mono": "D"},
    "autodesk": {"name": "Autodesk", "slug": "autodesk", "color": "#FFFFFF", "mono": "A"},
    "bim": {"name": "BIM", "slug": None, "color": "#2F80ED", "mono": "BIM"},
    "qgis": {"name": "QGIS", "slug": "qgis", "color": "#589632", "mono": "Q"},
    "arcgis": {"name": "ArcGIS", "slug": "arcgis", "color": "#2C7AC3", "mono": "Arc"},
    "googleearth": {"name": "Google Earth", "slug": "googleearth", "color": "#4285F4", "mono": "GE"},
    "globalmapper": {"name": "Global Mapper", "slug": None, "color": "#1F7A3D", "mono": "GM"},
    "agisoft": {"name": "Agisoft", "slug": None, "color": "#3C8DBC", "mono": "Ag"},
    "metashape": {"name": "Metashape", "slug": None, "color": "#3C8DBC", "mono": "M"},
    "pix4d": {"name": "Pix4D", "slug": None, "color": "#0C2340", "mono": "P4D"},
    "sap2000": {"name": "SAP2000", "slug": None, "color": "#1C5FA8", "mono": "SAP"},
    "tqs": {"name": "TQS", "slug": None, "color": "#0B5394", "mono": "TQS"},
    "eberick": {"name": "Eberick", "slug": None, "color": "#E8541E", "mono": "Eb"},
    "sketchup": {"name": "SketchUp", "slug": "sketchup", "color": "#005F9E", "mono": "SU"},
    "blender": {"name": "Blender", "slug": "blender", "color": "#E87D0D", "mono": "B"},
    "matlab": {"name": "MATLAB", "slug": "mathworks", "color": "#0076A8", "mono": "M"},
    # data / code
    "python": {"name": "Python", "slug": "python", "color": "#3776AB", "mono": "Py"},
    "excel": {"name": "Excel", "slug": "microsoftexcel", "color": "#217346", "mono": "X"},
    "powerbi": {"name": "Power BI", "slug": "powerbi", "color": "#F2C811", "mono": "BI"},
    "googlesheets": {"name": "Google Sheets", "slug": "googlesheets", "color": "#34A853", "mono": "GS"},
    "jupyter": {"name": "Jupyter", "slug": "jupyter", "color": "#F37626", "mono": "Ju"},
    "pandas": {"name": "pandas", "slug": "pandas", "color": "#150458", "mono": "pd"},
    "numpy": {"name": "NumPy", "slug": "numpy", "color": "#4DABCF", "mono": "np"},
    "github": {"name": "GitHub", "slug": "github", "color": "#FFFFFF", "mono": "GH"},
    "vscode": {"name": "VS Code", "slug": "vscodium", "color": "#2F80ED", "mono": "VS"},
    "ffmpeg": {"name": "FFmpeg", "slug": "ffmpeg", "color": "#007808", "mono": "ff"},
    # AI / video
    "claude": {"name": "Claude", "slug": "claude", "color": "#D97757", "mono": "C"},
    "claudecode": {"name": "Claude Code", "slug": "claude", "color": "#D97757", "mono": "CC"},
    "anthropic": {"name": "Anthropic", "slug": "anthropic", "color": "#F0EEE6", "mono": "A"},
    "chatgpt": {"name": "ChatGPT", "slug": "openai", "color": "#FFFFFF", "mono": "GPT"},
    "openai": {"name": "OpenAI", "slug": "openai", "color": "#FFFFFF", "mono": "AI"},
    "gemini": {"name": "Gemini", "slug": "googlegemini", "color": "#8E75B2", "mono": "G"},
    "whisper": {"name": "Whisper", "slug": "openai", "color": "#FFFFFF", "mono": "W"},
    "aftereffects": {"name": "After Effects", "slug": "adobeaftereffects", "color": "#9999FF", "mono": "Ae"},
    "premiere": {"name": "Premiere", "slug": "adobepremierepro", "color": "#9999FF", "mono": "Pr"},
    "capcut": {"name": "CapCut", "slug": "capcut", "color": "#FFFFFF", "mono": "CC"},
    "remotion": {"name": "Remotion", "slug": "remotion", "color": "#0B84F3", "mono": "R"},
    "hyperframes": {"name": "HyperFrames", "slug": None, "color": "#E8DCC4", "mono": "HF"},
    "gsap": {"name": "GSAP", "slug": "greensock", "color": "#88CE02", "mono": "G"},
    "figma": {"name": "Figma", "slug": "figma", "color": "#F24E1E", "mono": "F"},
    "notion": {"name": "Notion", "slug": "notion", "color": "#FFFFFF", "mono": "N"},
    # social
    "instagram": {"name": "Instagram", "slug": "instagram", "color": "#FF0069", "mono": "IG"},
    "youtube": {"name": "YouTube", "slug": "youtube", "color": "#FF0000", "mono": "YT"},
    "tiktok": {"name": "TikTok", "slug": "tiktok", "color": "#FFFFFF", "mono": "TT"},
    "whatsapp": {"name": "WhatsApp", "slug": "whatsapp", "color": "#25D366", "mono": "WA"},
    "mcp": {"name": "MCP", "slug": "modelcontextprotocol", "color": "#000000", "mono": "MCP"},
}
ALIASES = {"modelcontextprotocol": "mcp", "civil": "civil3d", "civil3d": "civil3d", "c3d": "civil3d", "autocadcivil3d": "civil3d", "acad": "autocad",
           "googleearthpro": "googleearth", "earth": "googleearth", "msexcel": "excel", "microsoftexcel": "excel",
           "planilha": "excel", "gpt": "chatgpt", "openaiwhisper": "whisper", "ae": "aftereffects",
           "adobeaftereffects": "aftereffects", "premierepro": "premiere", "visualstudiocode": "vscode",
           "greensock": "gsap", "mathworks": "matlab", "power bi": "powerbi"}


def key_of(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "", s)
    return ALIASES.get(s, s)


def info(name: str) -> dict:
    """Catalog entry for a tool/brand (unknown names get initials + no slug)."""
    k = key_of(name)
    if k in CATALOG:
        return {"key": k, **CATALOG[k]}
    words = re.findall(r"[A-Za-z0-9]+", str(name))
    mono = (words[0][:2].capitalize() if len(words) == 1 else "".join(w[0] for w in words[:3]).upper()) if words else "?"
    return {"key": k, "name": str(name), "slug": None, "color": None, "mono": mono}


def tools_in(text: str) -> list[str]:
    """Known tools mentioned in a text, by whole words ("Civil 3D" yes, "excelente" is not Excel)."""
    s = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    toks = re.findall(r"[a-z0-9]+", s)
    grams = set(toks) | {a + b for a, b in zip(toks, toks[1:])} | {a + b + c for a, b, c in zip(toks, toks[1:], toks[2:])}
    found = []
    for k in sorted(CATALOG, key=len, reverse=True):
        if k in grams or ALIASES.get(k) in grams:
            if not any(k in f for f in found):
                found.append(k)
    return [CATALOG[k]["name"] for k in found]


def find_file(name: str) -> Path | None:
    p = Path(str(name))
    if p.suffix.lower() in (".svg", ".png", ".webp", ".jpg", ".jpeg") and p.exists():
        return p
    meta = info(name)
    keys = [meta["key"]] + ([meta["slug"]] if meta.get("slug") else [])
    for k in keys:
        for ext in (".svg", ".png", ".webp", ".jpg", ".jpeg"):
            f = LOGOS_DIR / f"{k}{ext}"
            if f.exists():
                return f
    return None


@lru_cache(maxsize=128)
def _svg_rgba(path: str, size: int) -> np.ndarray:
    """Rasterize an SVG with PyMuPDF (no cairo needed). Returns straight RGBA float32 (h, w, 4)."""
    from .ingest import _pymupdf
    pm = _pymupdf()
    data = Path(path).read_bytes()
    doc = pm.open(stream=data, filetype="svg")
    page = doc[0]
    z = size / max(1.0, max(page.rect.width, page.rect.height))
    pix = page.get_pixmap(matrix=pm.Matrix(z, z), alpha=True)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n).astype(np.float32) / 255.0
    doc.close()
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones(arr.shape[:2] + (1,), np.float32)], axis=2)
    return arr


@lru_cache(maxsize=128)
def _bitmap_rgba(path: str, size: int) -> np.ndarray:
    import cv2
    im = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise FileNotFoundError(path)
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGRA)
    elif im.shape[2] == 3:
        im = cv2.cvtColor(im, cv2.COLOR_BGR2BGRA)
    im = cv2.cvtColor(im, cv2.COLOR_BGRA2RGBA)
    h, w = im.shape[:2]
    s = size / max(h, w)
    im = cv2.resize(im, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    return im.astype(np.float32) / 255.0


def glyph_rgba(name: str, size: int) -> tuple[np.ndarray, bool] | None:
    """(straight RGBA float image fitting in size x size, is_monochrome) or None when no file exists."""
    f = find_file(name)
    if f is None:
        return None
    if f.suffix.lower() == ".svg":
        img = _svg_rgba(str(f), int(size))
        mono = True   # Simple Icons are single-color paths -> can be tinted
        rgb = img[..., :3][img[..., 3] > 0.5]
        if len(rgb) and rgb.std() > 0.08:
            mono = False  # multi-color SVG supplied by the user -> keep its colors
        return img, mono
    return _bitmap_rgba(str(f), int(size)), False


def luminance(hex_or_rgb) -> float:
    if isinstance(hex_or_rgb, str):
        h = hex_or_rgb.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    else:
        r, g, b = hex_or_rgb[:3]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
