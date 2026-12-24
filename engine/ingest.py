"""Ingestion of engineering/project documents: PDF (plantas, perfis), KML/KMZ (traçados), DXF (desenhos).

DWG is proprietary: convert to DXF (ODA File Converter, free) or export a PDF. The engine never
fabricates geometry: if a document can't be read, components fall back to labelled schematics.
"""
from __future__ import annotations

import io
import math
import re
import zipfile
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np


# --------------------------------------------------------------------------- PDF
def _pymupdf():
    try:
        import pymupdf
        return pymupdf
    except ImportError:  # older releases only expose `fitz`
        import fitz
        return fitz


@lru_cache(maxsize=16)
def _pdf_doc(path: str):
    return _pymupdf().open(path)


def pdf_info(path: str | Path) -> dict:
    doc = _pdf_doc(str(path))
    pages = []
    for i, pg in enumerate(doc):
        txt = pg.get_text("text") or ""
        pages.append({"page": i, "width": pg.rect.width, "height": pg.rect.height, "chars": len(txt),
                      "text_head": " ".join(txt.split())[:400]})
    return {"pages": len(doc), "page_info": pages}


def pdf_page_image(path: str | Path, page: int = 0, dpi: int = 160, max_side: int = 3200) -> np.ndarray:
    """Render a PDF page to an RGB uint8 array (dark themes look best with drawings inverted by the component)."""
    fitz = _pymupdf()
    doc = _pdf_doc(str(path))
    pg = doc[min(max(0, page), len(doc) - 1)]
    zoom = dpi / 72.0
    longest = max(pg.rect.width, pg.rect.height) * zoom
    if longest > max_side:
        zoom *= max_side / longest
    pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
    return arr[..., :3].copy()


def pdf_find_terms(path: str | Path, terms: list[str], page: int | None = None) -> list[dict]:
    """Locate spoken terms in a PDF (e.g. 'BUEIRO', 'km 142') -> normalized regions for screen_focus."""
    doc = _pdf_doc(str(path))
    hits = []
    pages = [page] if page is not None else range(len(doc))
    for i in pages:
        pg = doc[i]
        W, H = pg.rect.width, pg.rect.height
        for term in terms:
            for variant in {term, term.upper(), term.capitalize()}:
                for r in pg.search_for(variant):
                    hits.append({"term": term, "page": i, "region": [r.x0 / W, r.y0 / H, r.x1 / W, r.y1 / H]})
    uniq, seen = [], set()
    for h in hits:
        key = (h["term"].lower(), h["page"], tuple(round(v, 3) for v in h["region"]))
        if key not in seen:
            seen.add(key)
            uniq.append(h)
    return uniq


# --------------------------------------------------------------------------- KML / KMZ
def _kml_bytes(path: Path) -> bytes:
    if path.suffix.lower() == ".kmz":
        with zipfile.ZipFile(path) as z:
            name = next((n for n in z.namelist() if n.lower().endswith(".kml")), None)
            if not name:
                raise ValueError("KMZ without .kml")
            return z.read(name)
    return path.read_bytes()


def kml_features(path: str | Path) -> dict:
    """Return {'lines': [{'name', 'coords': [(lon, lat), ...]}], 'points': [{'name', 'coord'}]}."""
    root = ET.fromstring(_kml_bytes(Path(path)))
    ns = re.match(r"\{.*\}", root.tag)
    ns = ns.group(0) if ns else ""
    lines, points = [], []
    for pm in root.iter(f"{ns}Placemark"):
        name_el = pm.find(f"{ns}name")
        name = name_el.text.strip() if name_el is not None and name_el.text else ""
        for ls in pm.iter(f"{ns}LineString"):
            c = ls.find(f"{ns}coordinates")
            if c is not None and c.text:
                coords = [tuple(map(float, t.split(",")[:2])) for t in c.text.split() if "," in t]
                if len(coords) >= 2:
                    lines.append({"name": name, "coords": coords})
        for pt in pm.iter(f"{ns}Point"):
            c = pt.find(f"{ns}coordinates")
            if c is not None and c.text and "," in c.text:
                lon, lat = map(float, c.text.strip().split(",")[:2])
                points.append({"name": name, "coord": (lon, lat)})
    return {"lines": lines, "points": points}


def project_lonlat(coords: list[tuple[float, float]]) -> np.ndarray:
    """Local equirectangular projection to meters (good enough for a road segment)."""
    a = np.array(coords, dtype=np.float64)
    lat0 = math.radians(a[:, 1].mean())
    x = np.radians(a[:, 0]) * 6371000 * math.cos(lat0)
    y = np.radians(a[:, 1]) * 6371000
    return np.stack([x - x.min(), y.max() - y], axis=1)


def polyline_length_m(xy: np.ndarray) -> float:
    return float(np.sum(np.linalg.norm(np.diff(xy, axis=0), axis=1)))


# --------------------------------------------------------------------------- DXF
def dxf_polylines(path: str | Path, layers: list[str] | None = None, max_entities: int = 20000) -> dict:
    """Extract linework as polylines in drawing units + extents. Arcs/circles are tessellated."""
    import ezdxf
    doc = ezdxf.readfile(str(path))
    msp = doc.modelspace()
    polys, n = [], 0
    for e in msp:
        if n >= max_entities:
            break
        if layers and e.dxf.layer not in layers:
            continue
        t = e.dxftype()
        try:
            if t == "LINE":
                polys.append([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)])
            elif t == "LWPOLYLINE":
                pts = [(p[0], p[1]) for p in e.get_points("xy")]
                if e.closed and pts:
                    pts.append(pts[0])
                polys.append(pts)
            elif t == "POLYLINE":
                pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                polys.append(pts)
            elif t in ("ARC", "CIRCLE"):
                c, r = e.dxf.center, e.dxf.radius
                a0, a1 = (e.dxf.start_angle, e.dxf.end_angle) if t == "ARC" else (0, 360)
                if a1 < a0:
                    a1 += 360
                k = max(8, int((a1 - a0) / 6))
                polys.append([(c.x + r * math.cos(math.radians(a0 + (a1 - a0) * i / k)),
                               c.y + r * math.sin(math.radians(a0 + (a1 - a0) * i / k))) for i in range(k + 1)])
            else:
                continue
            n += 1
        except Exception:
            continue
    polys = [p for p in polys if len(p) >= 2]
    if not polys:
        return {"polylines": [], "extents": None, "layers": []}
    allp = np.array([q for p in polys for q in p])
    ext = [float(allp[:, 0].min()), float(allp[:, 1].min()), float(allp[:, 0].max()), float(allp[:, 1].max())]
    return {"polylines": polys, "extents": ext, "layers": sorted({e.dxf.layer for e in msp if hasattr(e.dxf, "layer")})}
