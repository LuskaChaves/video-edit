"""Raster toolkit — the pixel layer shared by every motion component.

Conventions
-----------
* Sprites are float32 HxWx4 **premultiplied** RGBA in [0, 1], with an anchor point.
  Premultiplied alpha makes blur / scale / rotate filtering correct.
* The frame canvas is float32 HxWx3 in [0, 1] (converted once per frame).
* Dynamic vector drawing (lines, arcs, paths animated per frame) uses `VLayer`,
  an 8-bit premultiplied RGBA buffer, because OpenCV only antialiases 8-bit images.
* Static shapes are rendered supersampled with Pillow and downsampled (AA).
"""
from __future__ import annotations

import math
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw

F32 = np.float32


# =========================================================================== sprites
class Sprite:
    __slots__ = ("img", "ax", "ay", "meta")

    def __init__(self, img: np.ndarray, ax: float | None = None, ay: float | None = None, meta: dict | None = None):
        self.img = img
        self.ax = img.shape[1] / 2 if ax is None else ax
        self.ay = img.shape[0] / 2 if ay is None else ay
        self.meta = meta or {}

    @property
    def w(self):
        return self.img.shape[1]

    @property
    def h(self):
        return self.img.shape[0]

    def copy(self):
        return Sprite(self.img.copy(), self.ax, self.ay, dict(self.meta))


def premult(rgb, mask: np.ndarray, opacity: float = 1.0) -> np.ndarray:
    a = mask.astype(F32) * opacity
    out = np.empty(mask.shape[:2] + (4,), F32)
    out[..., 0] = a * rgb[0]
    out[..., 1] = a * rgb[1]
    out[..., 2] = a * rgb[2]
    out[..., 3] = a
    return out


def premult_gradient(mask: np.ndarray, c_top, c_bottom, horizontal: bool = False) -> np.ndarray:
    h, w = mask.shape[:2]
    if horizontal:
        t = np.linspace(0, 1, w, dtype=F32)[None, :, None]
    else:
        t = np.linspace(0, 1, h, dtype=F32)[:, None, None]
    c0 = np.array(c_top, F32)[None, None, :]
    c1 = np.array(c_bottom, F32)[None, None, :]
    rgb = c0 + (c1 - c0) * t
    out = np.empty((h, w, 4), F32)
    out[..., 3] = mask
    out[..., :3] = rgb * mask[..., None]
    return out


def pad(img: np.ndarray, p: int) -> np.ndarray:
    if p <= 0:
        return img
    return cv2.copyMakeBorder(img, p, p, p, p, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))


def blur(img: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur; large sigmas use a downsample-blur-upsample pyramid (fast, visually identical)."""
    if sigma <= 0.35:
        return img
    h, w = img.shape[:2]
    if sigma > 5 and min(h, w) > 16:
        f = min(sigma / 2.5, min(h, w) / 8)
        f = max(1.0, f)
        sw, sh = max(2, int(w / f)), max(2, int(h / f))
        small = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), sigmaX=sigma / f, borderType=cv2.BORDER_CONSTANT)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    return cv2.GaussianBlur(img, (0, 0), sigmaX=sigma, borderType=cv2.BORDER_CONSTANT)


def directional_blur(img: np.ndarray, length: float, angle_deg: float = 0.0) -> np.ndarray:
    """Motion blur along an angle (works on uint8 or float; uses a downscaled kernel for speed)."""
    length = abs(length)
    if length < 1.5:
        return img
    h, w = img.shape[:2]
    f = 1
    if length > 24:
        f = int(min(4, length // 12))
    src = cv2.resize(img, (w // f, h // f), interpolation=cv2.INTER_AREA) if f > 1 else img
    L = max(3, int(length / f)) | 1
    k = np.zeros((L, L), F32)
    c = L // 2
    dx, dy = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    for i in range(L):
        t = i - c
        x, y = int(round(c + dx * t)), int(round(c + dy * t))
        if 0 <= x < L and 0 <= y < L:
            k[y, x] = 1.0
    k /= k.sum()
    out = cv2.filter2D(src, -1, k, borderType=cv2.BORDER_REFLECT)
    if f > 1:
        out = cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
    return out


def glow(img: np.ndarray, layers, color=None, strength: float = 1.0) -> tuple[np.ndarray, int]:
    """Return (img_with_glow_underneath, pad). `layers` = [(radius_px, intensity), ...]."""
    if not layers or strength <= 0:
        return img, 0
    p = int(max(r for r, _ in layers) * 2.2) + 2
    src = pad(img, p)
    h, w = src.shape[:2]
    # glow is low-frequency: compute it at half resolution (4x fewer pixels), alpha-only when tinted
    f = 2 if min(h, w) >= 48 else 1
    small = cv2.resize(src, (max(1, w // f), max(1, h // f)), interpolation=cv2.INTER_AREA) if f > 1 else src
    if color is not None:
        a_small = np.ascontiguousarray(small[..., 3])
        acc_a = np.zeros_like(a_small)
        for r, k in layers:
            acc_a += _blur1(a_small, r / f) * (k * strength)
        if f > 1:
            acc_a = cv2.resize(acc_a, (w, h), interpolation=cv2.INTER_LINEAR)
        a = np.clip(acc_a, 0, 1)
        acc = np.empty((h, w, 4), F32)
        acc[..., 0] = a * color[0]
        acc[..., 1] = a * color[1]
        acc[..., 2] = a * color[2]
        acc[..., 3] = a
    else:
        acc = np.zeros_like(small)
        for r, k in layers:
            acc += blur(small, r / f) * (k * strength)
        if f > 1:
            acc = cv2.resize(acc, (w, h), interpolation=cv2.INTER_LINEAR)
        np.clip(acc, 0, 1, out=acc)
    out = src + acc * (1.0 - src[..., 3:4])
    return out, p


def _blur1(a: np.ndarray, sigma: float) -> np.ndarray:
    """Single-channel gaussian with the same pyramid trick as `blur`."""
    if sigma <= 0.35:
        return a
    h, w = a.shape[:2]
    if sigma > 5 and min(h, w) > 16:
        f = max(1.0, min(sigma / 2.5, min(h, w) / 8))
        sw, sh = max(2, int(w / f)), max(2, int(h / f))
        sm = cv2.GaussianBlur(cv2.resize(a, (sw, sh), interpolation=cv2.INTER_AREA), (0, 0), sigmaX=sigma / f,
                              borderType=cv2.BORDER_CONSTANT)
        return cv2.resize(sm, (w, h), interpolation=cv2.INTER_LINEAR)
    return cv2.GaussianBlur(a, (0, 0), sigmaX=sigma, borderType=cv2.BORDER_CONSTANT)


def drop_shadow(img: np.ndarray, offset=(0, 6), sigma: float = 14, opacity: float = 0.5, color=(0, 0, 0)):
    p = int(sigma * 2.5 + max(abs(offset[0]), abs(offset[1]))) + 2
    src = pad(img, p)
    a = src[..., 3]
    M = np.float32([[1, 0, offset[0]], [0, 1, offset[1]]])
    sh = cv2.warpAffine(a, M, (a.shape[1], a.shape[0]))
    sh = blur(sh[..., None].repeat(4, axis=2), sigma)[..., 3] * opacity
    shadow = premult(color, sh)
    out = src + shadow * (1.0 - src[..., 3:4])
    return out, p


def with_effects(img, theme, glow_color=None, glow_strength=0.0, shadow: dict | None = None, glow_layers=None):
    """Apply shadow + glow; returns (img, pad)."""
    total = 0
    if shadow:
        img, p = drop_shadow(img, shadow.get("offset", (0, 6)), shadow.get("blur", 14), shadow.get("opacity", 0.5),
                             shadow.get("color", (0, 0, 0)))
        total += p
    if glow_strength > 0:
        layers = glow_layers or theme_glow_layers(theme, img.shape[1])
        img, p = glow(img, layers, glow_color, glow_strength)
        total += p
    return img, total


def theme_glow_layers(theme: dict, width_hint: int | None = None, scale: float | None = None):
    s = scale if scale is not None else theme.get("_px", 1.0)
    return [(float(r) * s, float(k)) for r, k in theme.get("glow", {}).get("layers", [[6, 0.8], [18, 0.5]])]


# =========================================================================== text
class TextSprite(Sprite):
    """Sprite with typographic metrics. Anchor = (left, baseline)."""
    __slots__ = ("advance", "ascent", "descent")

    def __init__(self, img, ax, ay, advance, ascent, descent, meta=None):
        super().__init__(img, ax, ay, meta)
        self.advance = advance
        self.ascent = ascent
        self.descent = descent


@lru_cache(maxsize=64)
def _cmap(path: str) -> frozenset:
    try:
        from fontTools.ttLib import TTFont
        return frozenset(TTFont(path, fontNumber=0, lazy=True).getBestCmap() or {})
    except Exception:
        return frozenset()


@lru_cache(maxsize=32)
def _fallback_font(size: int):
    """Font for symbols missing in the theme font (✓ ★ ✗ arrows, box drawing...)."""
    from PIL import ImageFont
    from . import fonts
    for cand in ("Inter-Bold", "seguisym", "segoeui", "DejaVuSans", "Arial Unicode MS", "arial"):
        r = fonts.find(cand)
        if r:
            try:
                return ImageFont.truetype(str(r[0]), size=size, layout_engine=ImageFont.Layout.BASIC)
            except OSError:
                continue
    return None


def _glyph_fonts(text: str, font) -> list | None:
    """Per-character font list when `font` lacks some glyphs (None when the font covers everything)."""
    path = getattr(font, "path", None)
    if not path or text.isascii():
        return None
    cm = _cmap(str(path))
    if not cm:
        return None
    miss = [c for c in text if not c.isspace() and ord(c) not in cm]
    if not miss:
        return None
    fb = _fallback_font(int(font.size))
    if fb is None:
        return None
    return [fb if (not c.isspace() and ord(c) not in cm) else font for c in text]


def text_mask(text: str, font, tracking_px: float = 0.0) -> tuple[np.ndarray, float, int, int, int]:
    """Render text to a float mask. Returns (mask, advance, ascent, descent, pad).

    Characters the font lacks are drawn with a fallback font (no tofu boxes for ✓ ★ ✗ etc.)."""
    ascent, descent = font.getmetrics()
    per = _glyph_fonts(text, font)
    if per is not None:
        adv = sum(f.getlength(c) for c, f in zip(text, per)) + tracking_px * max(0, len(text) - 1)
        p = int(math.ceil(font.size * 0.25)) + 2
        im = Image.new("L", (max(1, int(math.ceil(adv)) + 2 * p), ascent + descent + 2 * p), 0)
        d = ImageDraw.Draw(im)
        x = float(p)
        for c, f in zip(text, per):
            d.text((x, p + ascent), c, font=f, fill=255, anchor="ls")
            x += f.getlength(c) + tracking_px
        return np.asarray(im, dtype=F32) / 255.0, adv, ascent, descent, p
    if tracking_px == 0:
        adv = font.getlength(text)
    else:
        adv = sum(font.getlength(c) for c in text) + tracking_px * max(0, len(text) - 1)
    p = int(math.ceil(font.size * 0.25)) + 2
    W = int(math.ceil(adv)) + 2 * p
    H = ascent + descent + 2 * p
    im = Image.new("L", (max(1, W), max(1, H)), 0)
    d = ImageDraw.Draw(im)
    base = (p, p + ascent)
    if tracking_px == 0:
        d.text(base, text, font=font, fill=255, anchor="ls")
    else:
        x = float(p)
        for c in text:
            d.text((x, p + ascent), c, font=font, fill=255, anchor="ls")
            x += font.getlength(c) + tracking_px
    return np.asarray(im, dtype=F32) / 255.0, adv, ascent, descent, p


def text_sprite(text: str, font, color=(1, 1, 1), tracking_px: float = 0.0, gradient=None, opacity: float = 1.0,
                glow_color=None, glow_strength: float = 0.0, glow_layers=None, shadow: dict | None = None,
                stroke: tuple | None = None, theme: dict | None = None) -> TextSprite:
    mask, adv, asc, desc, p = text_mask(text, font, tracking_px)
    if gradient:
        img = premult_gradient(mask, gradient[0], gradient[1])
    else:
        img = premult(color, mask)
    if stroke:
        sw, sc = stroke
        k = max(1, int(round(sw)))
        dil = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))
        under = premult(sc, dil)
        img = img + under * (1 - img[..., 3:4])
    if opacity != 1.0:
        img = img * opacity
    extra = 0
    if shadow:
        img, ps = drop_shadow(img, shadow.get("offset", (0, 6)), shadow.get("blur", 14), shadow.get("opacity", 0.5),
                              shadow.get("color", (0, 0, 0)))
        extra += ps
    if glow_strength > 0 and glow_layers:
        img, pg = glow(img, glow_layers, glow_color, glow_strength)
        extra += pg
    pp = p + extra
    return TextSprite(img, pp, pp + asc, adv, asc, desc, {"text": text})


def fit_font(theme, role: str, text: str, max_width: float, size: float, min_size: float = 10, tracking: float = 0.0):
    from . import fonts
    s = size
    while s > min_size:
        f = fonts.get(theme, role, s)
        w = f.getlength(text) + tracking * s * max(0, len(text) - 1)
        if w <= max_width:
            return f, s
        s *= 0.93
    return fonts.get(theme, role, min_size), min_size


def _balanced_lines(widths, space, max_width, n_lines):
    """Same number of lines as the greedy pass, with the breaks that minimize the widest line (no orphan word on
    the last line). Brute force over the break points: phrases are short (<= ~16 words, <= 3 lines)."""
    from itertools import combinations
    n = len(widths)
    best, best_cost = None, None
    for cuts in combinations(range(1, n), n_lines - 1):
        edges = (0,) + cuts + (n,)
        lws = [sum(widths[a:b]) + space * (b - a - 1) for a, b in zip(edges[:-1], edges[1:])]
        if max(lws) > max_width + 1e-6:
            continue
        cost = (max(lws), -lws[-1])            # narrowest block; on a tie, the longer last line
        if best_cost is None or cost < best_cost:
            best, best_cost = edges, cost
    if best is None:
        return None
    return [list(range(a, b)) for a, b in zip(best[:-1], best[1:])]


def layout_words(widths: list[float], space: float, max_width: float, line_height: float, align: str = "center",
                 max_lines: int = 99, balance: bool = False) -> tuple[list[tuple[float, float, int]], float, float]:
    """Greedy line breaking (balance=True: same line count, balanced breaks).
    Returns ([(x, baseline_y, line_idx)], block_w, block_h); x relative to block center/left."""
    lines: list[list[int]] = [[]]
    cur = 0.0
    for i, w in enumerate(widths):
        need = w if not lines[-1] else cur + space + w
        if lines[-1] and need > max_width and len(lines) < max_lines:
            lines.append([i])
            cur = w
        else:
            lines[-1].append(i)
            cur = need
    if balance and 2 <= len(lines) <= 3 and len(widths) <= 16:
        lines = _balanced_lines(widths, space, max_width, len(lines)) or lines
    pos = [None] * len(widths)
    block_w = 0.0
    line_ws = []
    for ln in lines:
        lw = sum(widths[i] for i in ln) + space * max(0, len(ln) - 1)
        line_ws.append(lw)
        block_w = max(block_w, lw)
    for li, ln in enumerate(lines):
        lw = line_ws[li]
        x = -lw / 2 if align == "center" else (0.0 if align == "left" else -lw)
        y = li * line_height
        for i in ln:
            pos[i] = (x, y, li)
            x += widths[i] + space
    return pos, block_w, line_height * len(lines)


# =========================================================================== static shapes (supersampled)
def shape_mask(w: int, h: int, draw_fn, ss: int = 3) -> np.ndarray:
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    im = Image.new("L", (w * ss, h * ss), 0)
    draw_fn(ImageDraw.Draw(im), ss)
    return cv2.resize(np.asarray(im, dtype=F32) / 255.0, (w, h), interpolation=cv2.INTER_AREA)


def rounded_rect_mask(w, h, r, stroke: float | None = None, ss: int = 3) -> np.ndarray:
    r = max(0, min(r, min(w, h) / 2))

    def fn(d, s):
        box = (s * 0.5, s * 0.5, w * s - s * 0.5, h * s - s * 0.5)
        if stroke:
            d.rounded_rectangle(box, radius=r * s, outline=255, width=max(1, int(round(stroke * s))))
        else:
            d.rounded_rectangle(box, radius=r * s, fill=255)
    return shape_mask(w, h, fn, ss)


def ellipse_mask(w, h, stroke: float | None = None, ss: int = 3) -> np.ndarray:
    def fn(d, s):
        box = (s * 0.5, s * 0.5, w * s - s * 0.5, h * s - s * 0.5)
        if stroke:
            d.ellipse(box, outline=255, width=max(1, int(round(stroke * s))))
        else:
            d.ellipse(box, fill=255)
    return shape_mask(w, h, fn, ss)


def card_image(w, h, radius, fill_rgb, fill_alpha, border_rgb=None, border_w=2.0, border_alpha=1.0,
               top_highlight: float = 0.06) -> np.ndarray:
    """Glass card: translucent fill + subtle top sheen + crisp border (premultiplied)."""
    fill = rounded_rect_mask(w, h, radius)
    img = premult(fill_rgb, fill, fill_alpha)
    if top_highlight > 0:
        sheen = np.linspace(top_highlight, 0, fill.shape[0], dtype=F32)[:, None] * fill
        img[..., :3] += sheen[..., None]
        img[..., 3] = np.clip(img[..., 3] + sheen * 0.5, 0, 1)
    if border_rgb is not None and border_w > 0:
        ring = rounded_rect_mask(w, h, radius, stroke=border_w)
        b = premult(border_rgb, ring, border_alpha)
        img = b + img * (1 - b[..., 3:4])
    return np.clip(img, 0, 1)


# =========================================================================== dynamic vector layer
class VLayer:
    """8-bit premultiplied RGBA scratch layer for per-frame antialiased vector drawing.

    Coordinates are frame coordinates; the layer covers the ROI (x0, y0, x1, y1).
    Colors are given as RGB floats + alpha; they are premultiplied on the fly.
    """
    SHIFT = 4
    MUL = 1 << SHIFT

    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0 = int(math.floor(x0)), int(math.floor(y0))
        self.x1, self.y1 = int(math.ceil(x1)), int(math.ceil(y1))
        self.buf = np.zeros((max(1, self.y1 - self.y0), max(1, self.x1 - self.x0), 4), np.uint8)

    def _c(self, rgb, a=1.0):
        a = max(0.0, min(1.0, a))
        return (int(rgb[0] * a * 255), int(rgb[1] * a * 255), int(rgb[2] * a * 255), int(a * 255))

    def _p(self, p):
        return (int(round((p[0] - self.x0) * self.MUL)), int(round((p[1] - self.y0) * self.MUL)))

    def line(self, p0, p1, rgb, a=1.0, width=2.0):
        cv2.line(self.buf, self._p(p0), self._p(p1), self._c(rgb, a), max(1, int(round(width))), cv2.LINE_AA, self.SHIFT)

    def polyline(self, pts, rgb, a=1.0, width=2.0, closed=False):
        if len(pts) < 2:
            return
        arr = np.array([self._p(p) for p in pts], np.int32).reshape(-1, 1, 2)
        cv2.polylines(self.buf, [arr], closed, self._c(rgb, a), max(1, int(round(width))), cv2.LINE_AA, self.SHIFT)

    def fill_poly(self, pts, rgb, a=1.0):
        arr = np.array([self._p(p) for p in pts], np.int32).reshape(-1, 1, 2)
        cv2.fillPoly(self.buf, [arr], self._c(rgb, a), cv2.LINE_AA, self.SHIFT)

    def circle(self, c, r, rgb, a=1.0, width=2.0, fill=False):
        cv2.circle(self.buf, self._p(c), int(round(r * self.MUL)), self._c(rgb, a),
                   -1 if fill else max(1, int(round(width))), cv2.LINE_AA, self.SHIFT)

    def arc(self, c, r, start_deg, end_deg, rgb, a=1.0, width=2.0):
        if abs(end_deg - start_deg) < 0.2:
            return
        cv2.ellipse(self.buf, self._p(c), (int(round(r * self.MUL)), int(round(r * self.MUL))), 0, start_deg, end_deg,
                    self._c(rgb, a), max(1, int(round(width))), cv2.LINE_AA, self.SHIFT)

    def rect(self, x0, y0, x1, y1, rgb, a=1.0, width=2.0, fill=False):
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        if fill:
            self.fill_poly(pts, rgb, a)
        else:
            self.polyline(pts, rgb, a, width, closed=True)

    def float_img(self) -> np.ndarray:
        return self.buf.astype(F32) * (1.0 / 255.0)


# =========================================================================== paths
def rounded_rect_path(x0, y0, x1, y1, r, n_arc: int = 6) -> list[tuple[float, float]]:
    r = max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = []
    corners = [(x1 - r, y0 + r, -90, 0), (x1 - r, y1 - r, 0, 90), (x0 + r, y1 - r, 90, 180), (x0 + r, y0 + r, 180, 270)]
    pts.append((x0 + r, y0))
    for cx, cy, a0, a1 in corners:
        for i in range(n_arc + 1):
            a = math.radians(a0 + (a1 - a0) * i / n_arc)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append((x0 + r, y0))
    return pts


def path_length(pts) -> float:
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def partial_path(pts, progress: float, start: float = 0.0):
    """Sub-path between fractions [start, progress] of total length (trim-path animation)."""
    if progress <= start or len(pts) < 2:
        return []
    total = path_length(pts)
    a, b = start * total, min(1.0, progress) * total
    out, acc = [], 0.0
    for i in range(len(pts) - 1):
        p, q = pts[i], pts[i + 1]
        seg = math.dist(p, q)
        if seg == 0:
            continue
        s0, s1 = acc, acc + seg
        if s1 >= a and s0 <= b:
            t0 = max(0.0, (a - s0) / seg)
            t1 = min(1.0, (b - s0) / seg)
            pa = (p[0] + (q[0] - p[0]) * t0, p[1] + (q[1] - p[1]) * t0)
            pb = (p[0] + (q[0] - p[0]) * t1, p[1] + (q[1] - p[1]) * t1)
            if not out:
                out.append(pa)
            out.append(pb)
        acc = s1
        if acc > b:
            break
    return out


def point_on_path(pts, frac: float):
    sub = partial_path(pts, max(1e-4, min(1.0, frac)))
    return sub[-1] if sub else pts[0]


# =========================================================================== transforms & compositing
def transform(img: np.ndarray, ax: float, ay: float, scale: float = 1.0, rot_deg: float = 0.0, sx: float | None = None,
              sy: float | None = None) -> tuple[np.ndarray, float, float]:
    """Scale/rotate a premultiplied sprite about its anchor. Returns (img, new_ax, new_ay)."""
    sx = scale if sx is None else sx
    sy = scale if sy is None else sy
    if abs(sx - 1) < 1e-3 and abs(sy - 1) < 1e-3 and abs(rot_deg) < 1e-2:
        return img, ax, ay
    h, w = img.shape[:2]
    if abs(rot_deg) < 1e-2:
        nw, nh = max(1, int(round(w * sx))), max(1, int(round(h * sy)))
        interp = cv2.INTER_AREA if (sx < 1 and sy < 1) else cv2.INTER_LINEAR
        return cv2.resize(img, (nw, nh), interpolation=interp), ax * nw / w, ay * nh / h
    th = math.radians(rot_deg)
    c, s = math.cos(th), math.sin(th)
    M = np.array([[c * sx, -s * sy, 0], [s * sx, c * sy, 0]], np.float64)
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float64) - [ax, ay]
    tc = corners @ M[:, :2].T
    mn, mx = tc.min(0), tc.max(0)
    M[:, 2] = -mn - M[:, :2] @ np.array([ax, ay], np.float64)
    nw, nh = int(math.ceil(mx[0] - mn[0])) + 1, int(math.ceil(mx[1] - mn[1])) + 1
    out = cv2.warpAffine(img, M.astype(np.float32), (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                         borderValue=(0, 0, 0, 0))
    return out, -mn[0], -mn[1]


def reveal(img: np.ndarray, progress: float, direction: str = "right", feather: float = 0.08) -> np.ndarray:
    """Linear mask reveal (left->right by default). Multiplies premultiplied channels."""
    if progress >= 1:
        return img
    h, w = img.shape[:2]
    n = w if direction in ("right", "left") else h
    f = max(1.0, feather * n)
    edge = progress * (n + f) - f
    ramp = np.clip((edge + f - np.arange(n, dtype=F32)) / f, 0, 1)
    if direction == "left" or direction == "up":
        ramp = ramp[::-1]
    m = ramp[None, :, None] if direction in ("right", "left") else ramp[:, None, None]
    return img * m


class Canvas:
    """Float frame canvas with clipped premultiplied compositing."""

    def __init__(self, frame: np.ndarray):
        self.f = np.multiply(frame, F32(1.0 / 255.0), dtype=F32) if frame.dtype == np.uint8 else frame
        self.H, self.W = self.f.shape[:2]
        self.bboxes: list[tuple[str, tuple[int, int, int, int]]] = []
        self.tag: str | None = None
        self.ox, self.oy = 0.0, 0.0   # per-overlay offset (parallax)

    def blit(self, img: np.ndarray, x: float, y: float, opacity: float = 1.0, blend: str = "normal", record: bool = True):
        """Composite premultiplied `img` with its top-left at (x, y)."""
        if opacity <= 0.003:
            return None
        h, w = img.shape[:2]
        x0, y0 = int(round(x + self.ox)), int(round(y + self.oy))
        x1, y1 = x0 + w, y0 + h
        cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(self.W, x1), min(self.H, y1)
        if cx0 >= cx1 or cy0 >= cy1:
            return None
        src = img[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
        dst = self.f[cy0:cy1, cx0:cx1]
        if opacity < 1.0:
            src = src * opacity
        if blend == "add":
            dst += src[..., :3]
            np.minimum(dst, 1.0, out=dst)
        elif blend == "screen":
            dst[...] = 1.0 - (1.0 - dst) * (1.0 - src[..., :3])
        else:
            dst *= (1.0 - src[..., 3:4])
            dst += src[..., :3]
        if record and self.tag and blend == "normal":
            a = src[..., 3]
            ys, xs = np.nonzero(a > 0.35)  # ignore glow halos / soft shadows
            if len(xs):
                self.bboxes.append((self.tag, (cx0 + int(xs.min()), cy0 + int(ys.min()), cx0 + int(xs.max()),
                                               cy0 + int(ys.max()))))
        return (cx0, cy0, cx1, cy1)

    def sprite(self, spr: Sprite, x: float, y: float, scale: float = 1.0, rot: float = 0.0, opacity: float = 1.0,
               blur_px: float = 0.0, blend: str = "normal", sx: float | None = None, sy: float | None = None):
        """Draw a sprite so that its anchor lands at (x, y)."""
        if opacity <= 0.003 or scale <= 0.005:
            return None
        img, ax, ay = transform(spr.img, spr.ax, spr.ay, scale, rot, sx, sy)
        if blur_px > 0.35:
            p = int(blur_px * 2.5) + 1
            img = blur(pad(img, p), blur_px)
            ax += p
            ay += p
        return self.blit(img, x - ax, y - ay, opacity, blend)

    def layer(self, vl: "VLayer", opacity: float = 1.0, glow_layers=None, glow_strength: float = 0.0, blend="normal"):
        img = vl.float_img()
        if glow_strength > 0 and glow_layers:
            img, p = glow(img, glow_layers, None, glow_strength)
            return self.blit(img, vl.x0 - p, vl.y0 - p, opacity, blend)
        return self.blit(img, vl.x0, vl.y0, opacity, blend)

    def fill(self, rgb, alpha: float, rect=None):
        x0, y0, x1, y1 = rect or (0, 0, self.W, self.H)
        x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(self.W, int(x1)), min(self.H, int(y1))
        if x0 < x1 and y0 < y1 and alpha > 0:
            reg = self.f[y0:y1, x0:x1]
            reg *= (1 - alpha)
            reg += np.array(rgb, F32) * alpha

    def to_u8(self) -> np.ndarray:
        np.maximum(self.f, 0.0, out=self.f)
        return cv2.convertScaleAbs(self.f, alpha=255.0)  # saturating, rounded, single pass


# =========================================================================== backgrounds / film layers
@lru_cache(maxsize=8)
def vignette_mask(W: int, H: int, strength: float, roundness: float = 0.8) -> np.ndarray:
    y, x = np.mgrid[0:H, 0:W].astype(F32)
    nx, ny = (x - W / 2) / (W / 2), (y - H / 2) / (H / 2)
    r = np.sqrt((nx * roundness) ** 2 + (ny * (2 - roundness) * 0.62) ** 2)
    v = 1.0 - strength * np.clip((r - 0.45) / 0.9, 0, 1) ** 1.6
    return v[..., None].astype(F32)


@lru_cache(maxsize=4)
def grain_tiles(W: int, H: int, n: int = 6, seed: int = 7) -> tuple:
    rng = np.random.default_rng(seed)
    tiles = []
    for _ in range(n):
        g = rng.normal(0, 1, (H // 2, W // 2)).astype(F32)
        g = cv2.GaussianBlur(g, (0, 0), 0.6)
        g = cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR)
        tiles.append((g / (g.std() + 1e-6))[..., None].astype(F32))
    return tuple(tiles)


def radial_glow(W: int, H: int, cx: float, cy: float, radius: float, rgb, strength: float) -> np.ndarray:
    y, x = np.mgrid[0:H, 0:W].astype(F32)
    d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / max(1.0, radius)
    a = np.clip(1 - d, 0, 1) ** 2.2 * strength
    return premult(rgb, a)


def scene_background(W: int, H: int, theme: dict, kind: str = "dark_grid", seed: int = 0) -> np.ndarray:
    """Static base plate for motion scenes (uint8 RGB): dark gradient + radial fog + noise.

    Light themes (background luminance > 0.5) get a paper plate instead: flat
    background, a faint technical grid for `paper`/`blueprint`, no additive glow and only a whisper of vignette."""
    from .theme import color
    bg = np.array(color(theme, "background"), F32)
    if float(bg @ np.array([0.2126, 0.7152, 0.0722], F32)) > 0.5:
        base = bg * np.ones((H, W, 3), F32)
        cv = Canvas((np.clip(base, 0, 1) * 255).astype(np.uint8))
        if kind in ("paper", "blueprint", "grid"):
            g = color(theme, "grid")
            vl = VLayer(0, 0, W, H)
            step = min(W, H) / 20
            for i in range(int(W / step) + 2):
                vl.line((i * step, 0), (i * step, H), g, 0.35 if i % 4 else 0.6, 1)
            for j in range(int(H / step) + 2):
                vl.line((0, j * step), (W, j * step), g, 0.35 if j % 4 else 0.6, 1)
            cv.layer(vl)
        out = cv.f * (0.94 + 0.06 * vignette_mask(W, H, 0.55))
        return np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)
    dark = np.array(color(theme, "dark"), F32)
    fog = color(theme, "fog", "secondary")
    y = np.linspace(0, 1, H, dtype=F32)[:, None, None]
    base = (bg + (dark - bg) * (1 - np.abs(y - 0.45) * 1.6).clip(0, 1)) * np.ones((H, W, 3), F32)
    cv = Canvas((base * 255).astype(np.uint8))
    rng = np.random.default_rng(seed)
    cx = W * (0.5 + rng.uniform(-0.12, 0.12))
    cy = H * (0.42 + rng.uniform(-0.06, 0.06))
    cv.blit(radial_glow(W, H, cx, cy, W * 0.95, fog, 0.85), 0, 0, record=False)
    cv.blit(radial_glow(W, H, cx, cy, W * 0.45, color(theme, "primary"), 0.10), 0, 0, blend="add", record=False)
    if kind == "blueprint":
        g = color(theme, "grid")
        vl = VLayer(0, 0, W, H)
        step = W / 18
        for i in range(int(W / step) + 2):
            vl.line((i * step, 0), (i * step, H), g, 0.22 if i % 3 else 0.4, 1)
        for j in range(int(H / step) + 2):
            vl.line((0, j * step), (W, j * step), g, 0.22 if j % 3 else 0.4, 1)
        cv.layer(vl)
    out = cv.f * vignette_mask(W, H, 0.55)
    return np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)
