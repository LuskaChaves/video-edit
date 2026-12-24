"""Procedural particles (deterministic per seed — renders are reproducible).

particle_field  drifting glowing dots with depth (size/alpha/speed by z), additive
diamond_field   many keyframe-diamonds popping in over time (reference "centenas de keyframes") + counter
warp_lines      radial speed lines (hyperspace) for impact / CTA energy
sparks          one-shot burst of sparks from a point (impact accent)
data_rain       falling monospace glyph columns, very subtle texture
"""
from __future__ import annotations

import math
import zlib

import numpy as np

from components.base import Component, register
from components.glow import radial_sprite
from engine import easing
from engine.raster import VLayer, text_sprite


@register("particle_field", "particles", "dust")
class ParticleField(Component):
    """Drifting glowing dots with parallax depth; subtle atmosphere for motion scenes."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"count": 70, "color": "primary", "speed": 18.0, "size": 3.0, "alpha": 0.6, "region": [0, 0, 1, 1],
                "direction": -90.0}

    def prepare(self):
        rng = np.random.default_rng(self.ctx.seed + zlib.crc32(self.id.encode()) % 997)
        n = self.p["count"]
        self.z = rng.uniform(0.2, 1.0, n)
        self.x0 = rng.uniform(0, 1, n)
        self.y0 = rng.uniform(0, 1, n)
        self.ph = rng.uniform(0, 2 * math.pi, n)
        self.sprites = [radial_sprite(self.c(self.p["color"]), self.s(self.p["size"]) * (2 + 4 * z), 1.8, core=0.6)
                        for z in (0.3, 0.6, 1.0)]

    def draw(self, canvas, lt, env):
        p = self.p
        x0, y0, x1, y1 = p["region"]
        W, H = self.ctx.W, self.ctx.H
        rw, rh = (x1 - x0) * W, (y1 - y0) * H
        d = math.radians(p["direction"])
        op = p["alpha"] * env.alpha * self.opacity
        for i in range(len(self.z)):
            z = self.z[i]
            sp = self.s(p["speed"]) * z * lt
            px = x0 * W + ((self.x0[i] * rw + math.cos(d) * sp + math.sin(lt * 0.7 + self.ph[i]) * self.s(10)) % rw)
            py = y0 * H + ((self.y0[i] * rh + math.sin(d) * sp) % rh)
            tw = 0.55 + 0.45 * math.sin(lt * 2.2 + self.ph[i])
            spr = self.sprites[0 if z < 0.45 else (1 if z < 0.75 else 2)]
            canvas.sprite(spr, px, py, opacity=op * z * tw, blend="add")


@register("diamond_field", "keyframe_field")
class DiamondField(Component):
    """Hundreds of keyframe diamonds popping in progressively, optional live counter."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"count": 220, "region": [0.08, 0.36, 0.92, 0.66], "color": "primary", "size": 11, "fill_dur": 1.8,
                "rows": 12, "counter": "keyframes na tela"}

    def prepare(self):
        rng = np.random.default_rng(self.ctx.seed + 3)
        p = self.p
        n = p["count"]
        x0, y0, x1, y1 = p["region"]
        W, H = self.ctx.W, self.ctx.H
        rows = p["rows"]
        self.pts = []
        for i in range(n):
            r = rng.integers(0, rows)
            self.pts.append((W * (x0 + (x1 - x0) * rng.uniform()), H * (y0 + (y1 - y0) * (r + 0.5) / rows),
                             rng.uniform(0, 1), rng.uniform(0.6, 1.0)))
        self.pts.sort(key=lambda q: q[2])
        self.box = (W * x0 - 20, H * y0 - 20, W * x1 + 20, H * y1 + 20)
        self.rows_y = [H * (y0 + (y1 - y0) * (r + 0.5) / rows) for r in range(rows)]
        self.mono = self.ctx.font("mono", 26 * self.scale)
        self.cache = {}

    def draw(self, canvas, lt, env):
        p = self.p
        op = (1 - env.pout) * self.opacity
        k = easing.progress(lt, 0, p["fill_dur"], "quad_in_out")
        vl = VLayer(*self.box)
        for y in self.rows_y:
            vl.line((self.box[0] + 20, y), (self.box[2] - 20, y), self.c("dim"), 0.25 * op, 1)
        shown = 0
        col = self.c(p["color"])
        for (x, y, t0, b) in self.pts:
            if t0 > k:
                break
            e = min(1.0, (k - t0) * 12)
            s = self.s(p["size"]) * easing.back_out(e)
            vl.fill_poly([(x, y - s), (x + s, y), (x, y + s), (x - s, y)], col if b > 0.75 else self.c("text"), op * b)
            shown += 1
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.6)
        if p["counter"]:
            txt = f"{p['counter']}: {shown}"
            if txt not in self.cache:
                self.cache[txt] = text_sprite(txt, self.mono, self.c("muted"))
            s = self.cache[txt]
            canvas.blit(s.img, (self.box[0] + self.box[2]) / 2 - s.advance / 2 - s.ax, self.box[3] + self.s(40) - s.ay,
                        opacity=op)


@register("warp_lines", "speed_lines", "hyperspace")
class WarpLines(Component):
    """Radial speed lines streaming outward from a center (impact / CTA energy)."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"count": 90, "color": "primary", "speed": 1.6, "alpha": 0.55, "inner": 0.08, "region": None}

    def prepare(self):
        rng = np.random.default_rng(self.ctx.seed + 5)
        self.ang = rng.uniform(0, 2 * math.pi, self.p["count"])
        self.off = rng.uniform(0, 1, self.p["count"])
        self.len = rng.uniform(0.04, 0.16, self.p["count"])

    def draw(self, canvas, lt, env):
        p = self.p
        W, H = self.ctx.W, self.ctx.H
        Rmax = math.hypot(W, H) * 0.6
        r = p["region"] or [0, 0, 1, 1]   # clip to a panel (e.g. the motion side of a split layout)
        vl = VLayer(r[0] * W, r[1] * H, r[2] * W, r[3] * H)
        col = self.c(p["color"])
        op = p["alpha"] * env.alpha * self.opacity
        for a, o, L in zip(self.ang, self.off, self.len):
            f = (o + lt * p["speed"] * 0.5) % 1.0
            r0 = Rmax * (p["inner"] + f ** 2)
            r1 = r0 + Rmax * L * (0.4 + f)
            vl.line((self.x + math.cos(a) * r0, self.y + math.sin(a) * r0),
                    (self.x + math.cos(a) * r1, self.y + math.sin(a) * r1), col, op * min(1.0, f * 3), self.s(2))
        canvas.layer(vl)


@register("sparks", "burst")
class Sparks(Component):
    """One-shot spark burst from a point (decays in ~0.6 s)."""
    default_in = "none"
    default_out = "none"

    def defaults(self):
        return {"count": 26, "color": "primary", "spread": 360.0, "power": 420.0, "life": 0.7}

    def prepare(self):
        rng = np.random.default_rng(self.ctx.seed + 9)
        n = self.p["count"]
        self.a = np.radians(rng.uniform(-self.p["spread"] / 2, self.p["spread"] / 2, n) - 90)
        self.v = rng.uniform(0.4, 1.0, n) * self.s(self.p["power"])

    def draw(self, canvas, lt, env):
        life = self.p["life"]
        if lt > life:
            return
        f = lt / life
        R = self.s(self.p["power"]) * 1.2
        vl = VLayer(self.x - R, self.y - R, self.x + R, self.y + R)
        for a, v in zip(self.a, self.v):
            d0 = v * easing.expo_out(f)
            d1 = v * easing.expo_out(max(0.0, f - 0.12))
            vl.line((self.x + math.cos(a) * d1, self.y + math.sin(a) * d1), (self.x + math.cos(a) * d0, self.y + math.sin(a) * d0),
                    self.c(self.p["color"]), (1 - f) * self.opacity, self.s(3))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.9)


@register("data_rain", "matrix")
class DataRain(Component):
    """Very subtle falling monospace glyph columns (texture for 'dados / código' scenes)."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"columns": 16, "alpha": 0.18, "speed": 260.0, "chars": "01<>{}=+*#/", "size": 26}

    def prepare(self):
        rng = np.random.default_rng(self.ctx.seed + 21)
        f = self.ctx.font("mono", self.p["size"] * self.scale)
        self.glyphs = [text_sprite(c, f, self.c("primary")) for c in self.p["chars"]]
        n = self.p["columns"]
        self.cols = [(self.ctx.W * (i + 0.5) / n, rng.uniform(0, 1), rng.uniform(0.6, 1.3), rng.integers(0, 1000)) for i in range(n)]
        self.step = f.size * 1.3

    def draw(self, canvas, lt, env):
        H = self.ctx.H
        op = self.p["alpha"] * env.alpha * self.opacity
        for (x, o, sp, seed) in self.cols:
            head = (o * H + lt * self.s(self.p["speed"]) * sp) % (H * 1.3)
            for k in range(10):
                y = head - k * self.step
                if 0 <= y < H:
                    g = self.glyphs[(seed + k * 7 + int(lt * 8)) % len(self.glyphs)]
                    canvas.blit(g.img, x - g.ax, y - g.ay, opacity=op * (1 - k / 10))
