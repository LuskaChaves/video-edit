"""Shared media helpers for UI/showcase components (not overlays themselves).

* MediaSource      image / video / PDF page as RGB frames (videos decode sequentially at render fps)
* cover / fit      crop-to-fill and letterbox resizes
* perspective()    3D card: rotate a premultiplied sprite in X/Y/Z and project it (homography)
* logo_tile()      app-icon tile for a tool/brand: Simple Icons SVG, user PNG/SVG or a monogram
* window_chrome()  desktop-app window frame (title bar, traffic lights / Windows buttons, app icon)
"""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

from engine import logos
from engine.raster import F32, Sprite, card_image, fit_font, glow, premult, rounded_rect_mask, text_sprite


# =========================================================================== media frames
def load_rgb(path: str, page: int = 0) -> np.ndarray:
    from engine.ffmpeg import kind_of
    if kind_of(path) == "pdf":
        from engine.ingest import pdf_page_image
        return pdf_page_image(path, page)
    im = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise FileNotFoundError(path)
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB)


def cover(img: np.ndarray, size: tuple[int, int], cx: float = 0.5, cy: float = 0.5) -> np.ndarray:
    tw, th = int(size[0]), int(size[1])
    ih, iw = img.shape[:2]
    s = max(tw / iw, th / ih)
    nw, nh = max(tw, int(round(iw * s))), max(th, int(round(ih * s)))
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    x0 = int(min(max(cx * nw - tw / 2, 0), nw - tw))
    y0 = int(min(max(cy * nh - th / 2, 0), nh - th))
    return r[y0:y0 + th, x0:x0 + tw]


def fit(img: np.ndarray, size: tuple[int, int], bg=(10, 10, 10)) -> np.ndarray:
    tw, th = int(size[0]), int(size[1])
    ih, iw = img.shape[:2]
    s = min(tw / iw, th / ih)
    nw, nh = max(1, int(round(iw * s))), max(1, int(round(ih * s)))
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    out = np.empty((th, tw, 3), np.uint8)
    out[:] = bg
    y0, x0 = (th - nh) // 2, (tw - nw) // 2
    out[y0:y0 + nh, x0:x0 + nw] = r
    return out


def crop_region(img: np.ndarray, region) -> np.ndarray:
    """Normalized [x0, y0, x1, y1] crop."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = region
    a, b = int(max(0, x0) * w), int(max(0, y0) * h)
    c, d = int(min(1, x1) * w), int(min(1, y1) * h)
    return img[b:max(b + 2, d), a:max(a + 2, c)]


def zoom_region(img: np.ndarray, region, out_size: tuple[int, int]) -> np.ndarray:
    """Crop a normalized region keeping the output aspect (region is expanded to match) and resize."""
    h, w = img.shape[:2]
    tw, th = out_size
    x0, y0, x1, y1 = region
    cx, cy = (x0 + x1) / 2 * w, (y0 + y1) / 2 * h
    rw, rh = max(8.0, (x1 - x0) * w), max(8.0, (y1 - y0) * h)
    asp = tw / th
    if rw / rh < asp:
        rw = rh * asp
    else:
        rh = rw / asp
    rw, rh = min(rw, w), min(rh, h)
    s = tw / rw
    M = np.array([[s, 0, tw / 2 - s * cx], [0, s, th / 2 - s * cy]], np.float32)
    M[0, 2] = min(0.0, max(M[0, 2], tw - s * w))
    M[1, 2] = min(0.0, max(M[1, 2], th - s * h))
    return cv2.warpAffine(img, M, (int(tw), int(th)), flags=cv2.INTER_LINEAR if s > 1 else cv2.INTER_AREA,
                          borderMode=cv2.BORDER_REPLICATE)


def lerp_region(a, b, t: float):
    return [a[i] + (b[i] - a[i]) * t for i in range(4)]


class MediaSource:
    """An image, PDF page or video as RGB uint8 frames; videos are read sequentially (render order)."""

    def __init__(self, ctx, path: str | None = None, source: str | None = None, src_in: float = 0.0,
                 page: int = 0, duration: float = 10.0):
        if not path and source:
            path = (ctx.sources.get(source) or {}).get("path")
        if not path or not Path(path).exists():
            raise FileNotFoundError(f"media not found: {path or source}")
        from engine.ffmpeg import kind_of, probe
        self.path, self.ctx, self.src_in, self.dur = str(path), ctx, float(src_in or 0.0), duration
        self.kind = kind_of(self.path)
        self.reader = None
        self.last = None
        if self.kind == "video":
            info = probe(self.path)
            self.w, self.h = info["width"], info["height"]
            self.still = None
        else:
            self.still = load_rgb(self.path, page)
            self.h, self.w = self.still.shape[:2]

    @property
    def aspect(self) -> float:
        return self.w / max(1, self.h)

    def frame(self, lt: float, max_side: int = 1280) -> np.ndarray:
        if self.still is not None:
            return self.still
        from engine.ffmpeg import FrameReader
        if self.reader is None:
            s = min(1.0, max_side / max(self.w, self.h))
            size = (max(2, int(self.w * s) // 2 * 2), max(2, int(self.h * s) // 2 * 2))
            self.reader = FrameReader(self.path, start=self.src_in, duration=self.dur + 1.0, fps=self.ctx.fps, size=size)
        idx = int(max(0.0, lt) * self.ctx.fps)
        fr = self.reader.last
        while self.reader.index < idx and not self.reader.eof:
            nf = self.reader.read()
            if nf is None:
                break
            fr = nf
        if fr is None:
            fr = self.last if self.last is not None else np.zeros((self.h, self.w, 3), np.uint8)
        self.last = fr
        return fr


def rgb_to_sprite_img(rgb: np.ndarray, mask: np.ndarray | None = None, opacity: float = 1.0) -> np.ndarray:
    """uint8 RGB -> premultiplied float RGBA (mask in 0..1)."""
    out = np.empty(rgb.shape[:2] + (4,), F32)
    a = (mask.astype(F32) if mask is not None else np.ones(rgb.shape[:2], F32)) * opacity
    np.multiply(rgb, F32(1 / 255.0), out=out[..., :3], casting="unsafe")
    out[..., :3] *= a[..., None]
    out[..., 3] = a
    return out


# =========================================================================== 3D
def perspective(img: np.ndarray, rx: float = 0.0, ry: float = 0.0, rz: float = 0.0, dist: float = 2.6,
                shade: float = 0.35, sheen: float = 0.0) -> tuple[np.ndarray, float, float]:
    """Rotate a premultiplied RGBA image as a flat card in 3D (degrees) and project it.

    Returns (warped, cx, cy) where (cx, cy) is where the card center landed in `warped`.
    `dist` is the camera distance in card-sizes (smaller = stronger perspective).
    """
    if abs(rx) < 0.05 and abs(ry) < 0.05 and abs(rz) < 0.05:
        return img, img.shape[1] / 2, img.shape[0] / 2
    h, w = img.shape[:2]
    a, b, c = (math.radians(v) for v in (rx, ry, rz))
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    R = Rz @ Ry @ Rx
    pts = np.array([[-w / 2, -h / 2, 0], [w / 2, -h / 2, 0], [w / 2, h / 2, 0], [-w / 2, h / 2, 0]], np.float64)
    P = pts @ R.T
    f = dist * max(w, h)
    zs = np.maximum(f + P[:, 2], f * 0.15)
    dst = P[:, :2] * (f / zs)[:, None]
    pad = 2
    mn = dst.min(0)
    dst = dst - mn + pad
    W2, H2 = int(math.ceil(dst[:, 0].max())) + pad, int(math.ceil(dst[:, 1].max())) + pad
    src = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
    M = cv2.getPerspectiveTransform(src, dst.astype(np.float32))
    out = cv2.warpPerspective(img, M, (max(1, W2), max(1, H2)), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                              borderValue=(0, 0, 0, 0))
    facing = abs(float(R[2, 2]))
    if shade > 0 and facing < 0.999:
        out[..., :3] *= F32(1.0 - shade * (1.0 - facing))
    if sheen > 0:   # light band that slides across the card as it turns
        xs = np.linspace(0, 1, out.shape[1], dtype=F32)[None, :]
        pos = 0.5 + math.sin(b) * 0.9
        band = np.exp(-((xs - pos) / 0.18) ** 2) * F32(sheen)
        out[..., :3] += band[..., None] * out[..., 3:4]
    return out, float(-mn[0] + pad), float(-mn[1] + pad)


def reflection(img: np.ndarray, height_frac: float = 0.35, opacity: float = 0.22) -> np.ndarray:
    """Floor reflection under a card (flipped, fading)."""
    h = img.shape[0]
    k = max(2, int(h * height_frac))
    ref = img[::-1][:k].copy()
    fade = np.linspace(opacity, 0.0, k, dtype=F32)[:, None, None]
    return ref * fade


# =========================================================================== logo tiles
def _rgb(hex_: str | None, fallback):
    if not hex_:
        return fallback
    h = hex_.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def logo_tile(ctx, name: str, size: float, style: str = "glass", radius_frac: float = 0.24,
              glow_s: float = 0.35, path: str | None = None) -> Sprite:
    """App-icon tile. style: glass (dark glass, glyph in brand color) | brand (brand fill, light glyph) | bare."""
    meta = logos.info(name)
    brand = _rgb(meta.get("color"), ctx.color("primary"))
    S = int(round(size))
    r = S * radius_frac
    lum = logos.luminance(brand)
    if style == "brand":
        top = tuple(min(1.0, c * 1.18 + 0.06) for c in brand)
        bot = tuple(c * 0.78 for c in brand)
        mask = rounded_rect_mask(S, S, r)
        from engine.raster import premult_gradient
        tile = premult_gradient(mask, top, bot)
        ring = premult((1, 1, 1), rounded_rect_mask(S, S, r, stroke=max(1.0, S * 0.012)), 0.25)
        tile = ring + tile * (1 - ring[..., 3:4])
        glyph_col = (0.08, 0.08, 0.08) if lum > 0.72 else (1.0, 1.0, 1.0)
    elif style == "bare":
        tile = np.zeros((S, S, 4), F32)
        glyph_col = brand if lum > 0.1 else (1, 1, 1)
    else:
        tile = card_image(S, S, r, ctx.color("surface"), 0.92, brand if lum > 0.1 else ctx.color("muted"),
                          max(1.5, S * 0.014), 0.85)
        glyph_col = brand if lum > 0.12 else (1.0, 1.0, 1.0)
    g = logos.glyph_rgba(path or name, int(S * (0.56 if style != "bare" else 0.9)))
    if g is not None:
        gimg, mono = g
        a = gimg[..., 3]
        if mono:
            glyph = premult(glyph_col, a)
        else:
            glyph = np.empty_like(gimg)
            glyph[..., :3] = gimg[..., :3] * a[..., None]
            glyph[..., 3] = a
    else:
        mono_txt = str(meta.get("mono") or "?")
        f, _ = fit_font(ctx.theme, "display", mono_txt, S * 0.7, S * (0.46 if len(mono_txt) <= 2 else 0.34), S * 0.15)
        ts = text_sprite(mono_txt, f, glyph_col, tracking_px=-0.02 * f.size)
        x0, y0 = int(ts.ax), int(ts.ay - ts.ascent)
        glyph = ts.img[max(0, y0 - 2):int(ts.ay + ts.descent * 0.2) + 2, max(0, x0 - 2):int(ts.ax + ts.advance) + 2]
    gh, gw = glyph.shape[:2]
    oy, ox = (S - gh) // 2, (S - gw) // 2
    if gh <= S and gw <= S:
        reg = tile[oy:oy + gh, ox:ox + gw]
        tile[oy:oy + gh, ox:ox + gw] = glyph + reg * (1 - glyph[..., 3:4])
    pad = 0
    if glow_s > 0 and ctx.glow_on():
        tile, pad = glow(tile, ctx.glow_layers(0.45), brand if lum > 0.1 else ctx.color("primary"), glow_s)
    return Sprite(tile, pad + S / 2, pad + S / 2, {"brand": brand, "name": meta["name"], "size": S})


# =========================================================================== window chrome
def window_chrome(ctx, w: int, h: int, title: str = "", app: str | None = None, style: str = "mac",
                  bar_h: float | None = None, radius: float | None = None, accent: str = "primary") -> tuple[np.ndarray, int]:
    """Desktop window frame (premultiplied) with an empty content hole. Returns (img, content_top_px)."""
    bar = int(bar_h or ctx.s(44))
    r = radius if radius is not None else ctx.s(18)
    img = card_image(w, h, r, (0.07, 0.07, 0.075), 0.97, ctx.color("dim"), ctx.s(1.6), 0.9, top_highlight=0.0)
    bar_mask = rounded_rect_mask(w, bar * 2, r)[:bar]
    barimg = premult((0.12, 0.12, 0.13), bar_mask, 1.0)
    img[:bar] = barimg + img[:bar] * (1 - barimg[..., 3:4])
    img[bar:bar + max(1, int(ctx.s(1.2)))] = premult((0.25, 0.25, 0.27), np.ones((max(1, int(ctx.s(1.2))), w), F32))
    dot_r = bar * 0.17
    if style == "mac":
        for i, col in enumerate([(1.0, 0.37, 0.34), (1.0, 0.74, 0.18), (0.16, 0.79, 0.25)]):
            cx = bar * 0.55 + i * dot_r * 3.1
            m = np.zeros((bar, w), np.uint8)   # cv2 only antialiases 8-bit images
            cv2.circle(m, (int(cx * 4), int(bar / 2 * 4)), int(dot_r * 4), 255, -1, cv2.LINE_AA, 2)
            paste(img, premult(col, m.astype(F32) / 255.0), 0, 0)
    x_text = bar * 0.55 + dot_r * 9.5 if style == "mac" else bar * 0.4
    if app:
        icon = logo_tile(ctx, app, bar * 0.62, style="brand", glow_s=0.0)
        ih, iw = icon.img.shape[:2]
        paste(img, icon.img, int(x_text), int(bar / 2 - ih / 2))
        x_text += iw + bar * 0.25
    if title:
        f = ctx.font("mono", bar * 0.36 / ctx.px)
        ts = text_sprite(str(title), f, ctx.color("muted"))
        room = int(w - x_text - bar * (3.6 if style == "win" else 0.6))
        if room > 0:
            paste(img, ts.img[:, :int(ts.ax) + room], int(x_text - ts.ax), int(bar / 2 + ts.ascent * 0.38 - ts.ay))
    if style == "win":
        f = ctx.font("body", bar * 0.4 / ctx.px)
        for i, ch in enumerate(["×", "□", "—"]):
            ts = text_sprite(ch, f, ctx.color("muted"))
            paste(img, ts.img, int(w - bar * (0.9 + i * 1.1) - ts.ax - ts.advance / 2), int(bar / 2 + ts.ascent * 0.38 - ts.ay))
    return img, bar


def paste(dst: np.ndarray, src: np.ndarray, x: int, y: int):
    """Premultiplied over-composite of src into dst at (x, y), clipped."""
    h, w = src.shape[:2]
    H, W = dst.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    d = dst[y0:y1, x0:x1]
    d *= (1 - s[..., 3:4])
    d += s
