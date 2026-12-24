"""Motion-based transitions between two RGB uint8 frames.

`apply(kind, fa, fb, p, ctx, **params)` — `p` is linear progress 0..1 across the transition window;
`fa` is the outgoing shot (continuing past its out point via handles), `fb` the incoming shot.

Functional mapping (see references/editing_rules.md):
  whip             next item / lateral move in the narrative (lists, "outro ponto")
  zoom_blur        going deeper: context -> explanation, hook -> body
  directional_blur subtle energy, cutaway to B-roll
  light_sweep      reveal / topic change, entering a motion scene
  mask_wipe        comparison (antes -> depois), proof
  iris             focus on a detail, CTA
  tape_wipe        chapter separator (diagonal kinetic tape with keywords)
  flash            impact accent (hook, hero word)
  blur_dissolve    calm/corporate continuity
  glitch           aggressive only, tech emphasis
  cut / match_cut  continuity (camera continuity handled by the planner)
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from engine import easing
from engine.raster import F32, directional_blur

KINDS = ["cut", "match_cut", "whip", "zoom_blur", "directional_blur", "light_sweep", "mask_wipe", "iris", "tape_wipe",
         "flash", "blur_dissolve", "glitch"]


def _shift(img, dx, dy):
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), borderMode=cv2.BORDER_REFLECT)


def _scale(img, s, cx=None, cy=None):
    h, w = img.shape[:2]
    cx = w / 2 if cx is None else cx
    cy = h / 2 if cy is None else cy
    M = np.float32([[s, 0, cx - s * cx], [0, s, cy - s * cy]])
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT)


def radial_blur(img, strength: float, n: int = 5):
    if strength < 0.004:
        return img
    h, w = img.shape[:2]
    f = 2
    small = cv2.resize(img, (w // f, h // f), interpolation=cv2.INTER_AREA).astype(F32)
    acc = np.zeros_like(small)
    for i in range(n):
        acc += _scale(small, 1 + strength * i / (n - 1))
    out = (acc / n)
    out = cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(out, 0, 255).astype(np.uint8)


def _mix(a, b, t):
    return cv2.addWeighted(a, 1 - t, b, t, 0)


def _mask_blend(a, b, m):
    m3 = m[..., None]
    return (a.astype(F32) * (1 - m3) + b.astype(F32) * m3).clip(0, 255).astype(np.uint8)


def _add_glow_line(img, mask_edge, rgb, strength=1.0):
    g = cv2.GaussianBlur(mask_edge, (0, 0), 6) * 2.2 + cv2.GaussianBlur(mask_edge, (0, 0), 22) * 1.2
    out = img.astype(F32) + (g[..., None] * np.array(rgb, F32) * 255 * strength)
    return out.clip(0, 255).astype(np.uint8)


def apply(kind: str, fa: np.ndarray, fb: np.ndarray, p: float, ctx=None, direction: str | None = None,
          ease: str = "swift", primary=(0.36, 1.0, 0.29), text: str | None = None) -> np.ndarray:
    p = easing.clamp01(p)
    H, W = fa.shape[:2]
    e = easing.get(ease)(p)
    if kind in ("cut", "match_cut") or kind is None:
        return fa if p < 0.5 else fb
    if kind == "whip":
        d = direction or "left"
        vx, vy = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}.get(d, (-1, 0))
        speed = math.sin(math.pi * e)
        blur_len = speed * W * 0.18
        ang = 0 if vx else 90
        if e < 0.5:
            k = e / 0.5
            img = _shift(fa, vx * W * 0.5 * easing.cubic_in(k), vy * H * 0.5 * easing.cubic_in(k))
        else:
            k = (e - 0.5) / 0.5
            img = _shift(fb, -vx * W * 0.5 * (1 - easing.cubic_out(k)), -vy * H * 0.5 * (1 - easing.cubic_out(k)))
        return directional_blur(img, blur_len, ang)
    if kind == "zoom_blur":
        if e < 0.5:
            k = easing.cubic_in(e / 0.5)
            img = _scale(fa, 1 + 0.45 * k)
            return radial_blur(img, 0.22 * k)
        k = easing.cubic_out((e - 0.5) / 0.5)
        img = _scale(fb, 1.35 - 0.35 * k)
        return radial_blur(img, 0.22 * (1 - k))
    if kind == "directional_blur":
        speed = math.sin(math.pi * p)
        img = _mix(fa, fb, easing.smoothstep(p))
        return directional_blur(img, speed * W * 0.12, 0)
    if kind == "blur_dissolve":
        img = _mix(fa, fb, e)
        s = math.sin(math.pi * p) * 14
        return cv2.GaussianBlur(img, (0, 0), s) if s > 0.5 else img
    if kind == "flash":
        img = fa if p < 0.5 else fb
        k = math.sin(math.pi * p) ** 2
        tint = np.array([0.85 + 0.15 * primary[0], 0.9 + 0.1 * primary[1], 0.85 + 0.15 * primary[2]], F32) * 255
        return (img.astype(F32) * (1 - k) + tint * k).clip(0, 255).astype(np.uint8)
    if kind in ("mask_wipe", "light_sweep"):
        ang = math.radians(18 if kind == "light_sweep" else 0)
        y, x = np.mgrid[0:H // 2, 0:W // 2].astype(F32) * 2
        proj = (x * math.cos(ang) + y * math.sin(ang)) / (W * math.cos(ang) + H * abs(math.sin(ang)))
        feather = 0.06 if kind == "mask_wipe" else 0.12
        edge = -feather + e * (1 + 2 * feather)
        m = np.clip((edge - proj) / feather, 0, 1)
        m = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)
        img = _mask_blend(fa, fb, m)
        band = np.exp(-((m - 0.5) / 0.18) ** 2) * (1 if 0.02 < e < 0.98 else 0)
        strength = 1.0 if kind == "light_sweep" else 0.6
        return _add_glow_line(img, band.astype(F32) * (0.6 if kind == "mask_wipe" else 1.0), primary, strength)
    if kind == "iris":
        cx, cy = W / 2, H * 0.45
        y, x = np.mgrid[0:H // 2, 0:W // 2].astype(F32) * 2
        r = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
        R = e * math.hypot(W, H) * 0.62
        m = np.clip((R - r) / (W * 0.02), 0, 1)
        m = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)
        img = _mask_blend(fa, fb, m)
        ring = np.exp(-((m - 0.5) / 0.2) ** 2) * (1 if 0.02 < e < 0.98 else 0)
        return _add_glow_line(img, ring.astype(F32), primary, 1.0)
    if kind == "glitch":
        img = (fa if p < 0.5 else fb).copy()
        k = math.sin(math.pi * p)
        rng = np.random.default_rng(int(p * 1000))
        off = int(k * W * 0.02)
        if off:
            img[..., 0] = np.roll(img[..., 0], off, axis=1)
            img[..., 2] = np.roll(img[..., 2], -off, axis=1)
        for _ in range(int(k * 8)):
            y0 = rng.integers(0, H - 20)
            hh = rng.integers(8, max(9, int(H * 0.05)))
            img[y0:y0 + hh] = np.roll(img[y0:y0 + hh], int(rng.integers(-W // 10, W // 10)), axis=1)
        return img
    if kind == "tape_wipe":
        return _tape(fa, fb, e, primary, text, ctx)
    return fa if p < 0.5 else fb


def _tape(fa, fb, e, primary, text, ctx):
    """Diagonal kinetic tape bands with repeated keywords sweep across and reveal the next shot."""
    H, W = fa.shape[:2]
    base = fa if e < 0.5 else fb
    from PIL import Image, ImageDraw
    from engine import fonts
    theme = ctx.theme if ctx is not None else None
    word = (text or "• • •").upper()
    L = int(math.hypot(W, H) * 1.5)
    band_h = int(H * 0.085)
    layer = Image.new("RGBA", (L, band_h * 5), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = fonts.get(theme, "display", band_h * 0.62) if theme else None
    col = tuple(int(c * 255) for c in primary)
    for i in range(4):
        y = i * band_h * 1.25
        d.rectangle((0, y, L, y + band_h), fill=col + (255,))
        x = -((i * 137) % 400)
        while x < L:
            d.text((x, y + band_h * 0.5), f"{word}  ✦  ", font=font, fill=(10, 10, 10, 255), anchor="lm")
            x += int(d.textlength(f"{word}  ✦  ", font=font)) if font else 300
    arr = np.asarray(layer, dtype=F32) / 255.0
    travel = (e - 0.5) * 2.2
    M = cv2.getRotationMatrix2D((arr.shape[1] / 2, arr.shape[0] / 2), 18, 1.0)
    M[0, 2] += W / 2 - arr.shape[1] / 2 + travel * W * 1.2
    M[1, 2] += H / 2 - arr.shape[0] / 2
    warped = cv2.warpAffine(arr, M, (W, H), borderValue=(0, 0, 0, 0))
    a = warped[..., 3:4]
    out = base.astype(F32) / 255.0 * (1 - a) + warped[..., :3] * a
    return (out * 255).clip(0, 255).astype(np.uint8)
