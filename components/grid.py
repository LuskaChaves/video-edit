"""Grids and spatial structure.

grid              flat technical grid (major/minor), radial fade, draws in from the center
perspective_grid  3D floor plane receding to a horizon, scrolling toward the camera (reference floor)
dot_grid          dot lattice with a traveling brightness ripple
scan_line         horizontal scanner line with glow + trailing band
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from components.base import Component, register
from engine import easing
from engine.raster import F32, Sprite, VLayer, glow


def _radial_fade(w, h, cx, cy, r, power=1.6):
    y, x = np.mgrid[0:h, 0:w].astype(F32)
    d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
    return np.clip(1 - d, 0, 1) ** power


@register("grid", "tech_grid", "blueprint_grid")
class Grid(Component):
    """Flat technical grid with major/minor lines, radial fade and center-out reveal."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"step": 90, "major_every": 4, "color": "grid", "alpha": 0.55, "region": None, "drift": 8.0,
                "fade_radius": 0.75}

    def prepare(self):
        ctx, p = self.ctx, self.p
        x0, y0, x1, y1 = p["region"] or (0, 0, 1, 1)
        self.box = (int(x0 * ctx.W), int(y0 * ctx.H), int(x1 * ctx.W), int(y1 * ctx.H))
        w, h = self.box[2] - self.box[0], self.box[3] - self.box[1]
        step = self.s(p["step"])
        col = self.c(p["color"])
        vl = VLayer(0, 0, w + step, h + step)
        i = 0
        x = 0.0
        while x <= w + step:
            vl.line((x, 0), (x, h + step), col, 1.0 if i % p["major_every"] == 0 else 0.45, ctx.s(1.4))
            x += step
            i += 1
        j, y = 0, 0.0
        while y <= h + step:
            vl.line((0, y), (w + step, y), col, 1.0 if j % p["major_every"] == 0 else 0.45, ctx.s(1.4))
            y += step
            j += 1
        img = vl.float_img()
        self.step = step
        self.full = img
        self.fade = _radial_fade(w, h, w / 2, h * 0.45, max(w, h) * p["fade_radius"])[..., None]

    def draw(self, canvas, lt, env):
        p = self.p
        w, h = self.box[2] - self.box[0], self.box[3] - self.box[1]
        off = (lt * self.s(p["drift"])) % self.step
        o = int(off)
        img = self.full[o:o + h, 0:w] * self.fade
        reveal_r = easing.progress(lt, 0, 0.8, "smooth")
        if reveal_r < 1:
            img = img * np.clip(_radial_fade(w, h, w / 2, h * 0.45, max(w, h) * (0.05 + reveal_r), 0.3) * 3, 0, 1)[..., None]
        canvas.blit(img, self.box[0], self.box[1], opacity=p["alpha"] * env.alpha * self.opacity)


@register("perspective_grid", "floor_grid", "grid_floor")
class PerspectiveGrid(Component):
    """3D floor plane receding to a horizon; horizontal lines scroll toward the camera."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"horizon": 0.62, "lines": 22, "rows": 16, "speed": 0.35, "color": "primary", "alpha": 0.35,
                "spread": 2.6}

    def prepare(self):
        ctx, p = self.ctx, self.p
        W, H = ctx.W, ctx.H
        hy = p["horizon"] * H
        self.hy = hy
        col = self.c(p["color"])
        vl = VLayer(0, hy, W, H)
        vx = W / 2
        n = p["lines"]
        for i in range(n + 1):
            xb = vx + (i / n - 0.5) * W * p["spread"]
            vl.line((vx + (xb - vx) * 0.02, hy), (xb, H), col, 0.85, ctx.s(1.5))
        img = vl.float_img()
        fade = np.linspace(0, 1, img.shape[0], dtype=F32) ** 1.4
        self.static = img * fade[:, None, None]
        self.fade_rows = fade

    def draw(self, canvas, lt, env):
        p = self.p
        W, H = self.ctx.W, self.ctx.H
        op = p["alpha"] * env.alpha * self.opacity
        canvas.blit(self.static, 0, self.hy, opacity=op)
        vl = VLayer(0, self.hy, W, H)
        depth = H - self.hy
        col = self.c(p["color"])
        phase = (lt * p["speed"]) % 1.0
        for k in range(p["rows"]):
            z = (k + 1 - phase) / p["rows"]           # 0 (far) .. 1 (near)
            y = self.hy + depth * (z ** 2.2)
            a = 0.85 * min(1.0, z * 1.6)
            vl.line((0, y), (W, y), col, a, self.ctx.s(1.5))
        canvas.layer(vl, opacity=op)


@register("dot_grid", "dots")
class DotGrid(Component):
    """Dot lattice with a radial brightness ripple traveling outward."""
    default_in = "fade"

    def defaults(self):
        return {"step": 54, "radius": 2.2, "color": "primary", "alpha": 0.5, "region": [0.05, 0.3, 0.95, 0.7],
                "ripple_speed": 600.0}

    def prepare(self):
        ctx, p = self.ctx, self.p
        x0, y0, x1, y1 = p["region"]
        self.box = (x0 * ctx.W, y0 * ctx.H, x1 * ctx.W, y1 * ctx.H)
        step = self.s(p["step"])
        xs = np.arange(self.box[0], self.box[2], step)
        ys = np.arange(self.box[1], self.box[3], step)
        self.pts = [(x, y) for y in ys for x in xs]
        self.c0 = ((self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2)

    def draw(self, canvas, lt, env):
        p = self.p
        vl = VLayer(*self.box)
        col = self.c(p["color"])
        front = lt * self.s(p["ripple_speed"])
        for (x, y) in self.pts:
            d = math.hypot(x - self.c0[0], y - self.c0[1])
            ring = math.exp(-((d - front) / self.s(90)) ** 2)
            a = 0.25 + 0.75 * ring
            vl.circle((x, y), self.s(p["radius"]) * (1 + ring * 0.8), col, a, fill=True)
        canvas.layer(vl, opacity=p["alpha"] * env.alpha * self.opacity, glow_layers=self.ctx.glow_layers(0.4),
                     glow_strength=0.5)


@register("scan_line", "scanner", "scan")
class ScanLine(Component):
    """Horizontal scanner sweeping a region with glowing edge and fading trail."""
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"region": [0.0, 0.15, 1.0, 0.85], "duration": 1.4, "color": "primary", "loops": 1, "trail": 0.12,
                "direction": "down"}

    def prepare(self):
        ctx, p = self.ctx, self.p
        x0, y0, x1, y1 = p["region"]
        self.box = (x0 * ctx.W, y0 * ctx.H, x1 * ctx.W, y1 * ctx.H)
        th = int((self.box[3] - self.box[1]) * p["trail"])
        w = int(self.box[2] - self.box[0])
        ramp = np.linspace(0, 1, max(2, th), dtype=F32) ** 2.2
        rgb = self.c(p["color"])
        img = np.zeros((len(ramp), w, 4), F32)
        img[..., 3] = ramp[:, None] * 0.22
        for k in range(3):
            img[..., k] = img[..., 3] * rgb[k]
        self.trail = img

    def draw(self, canvas, lt, env):
        p = self.p
        prog = (lt / p["duration"])
        if prog > p["loops"]:
            return
        f = easing.sine_in_out(prog % 1.0)
        if p["direction"] == "up":
            f = 1 - f
        y = self.box[1] + (self.box[3] - self.box[1]) * f
        op = env.alpha * self.opacity
        trail = self.trail if p["direction"] == "down" else self.trail[::-1]
        ty = y - trail.shape[0] if p["direction"] == "down" else y
        canvas.blit(trail, self.box[0], ty, opacity=op, blend="add")
        vl = VLayer(self.box[0], y - 4, self.box[2], y + 4)
        vl.line((self.box[0], y), (self.box[2], y), self.c(p["color"]), 0.95, self.ctx.s(2.4))
        canvas.layer(vl, opacity=op, glow_layers=self.ctx.glow_layers(0.7), glow_strength=1.0)
