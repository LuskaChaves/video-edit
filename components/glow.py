"""Light & atmosphere.

glow_orb     breathing radial glow (behind heroes / cards), additive
light_rays   rotating god rays behind a point (logo/product reveal energy)
lens_flare   flare core + anamorphic streak at a point, intensity envelope
light_sweep  diagonal light band crossing a region (premium sheen), additive
spotlight    darkens everything except a soft focus area (circle or rect), optional blur-outside
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from components.base import Component, register
from components.text import flare_sprite
from engine import easing
from engine.raster import F32, Sprite, blur, premult


def radial_sprite(rgb, radius: float, power: float = 2.0, core: float = 0.0) -> Sprite:
    r = max(2, int(radius))
    y, x = np.mgrid[0:2 * r, 0:2 * r].astype(F32)
    d = np.sqrt((x - r) ** 2 + (y - r) ** 2) / r
    a = np.clip(1 - d, 0, 1) ** power
    img = premult(rgb, a)
    if core:
        img[..., :3] += (np.clip(1 - d * 4, 0, 1) ** 2 * core)[..., None]
    return Sprite(np.clip(img, 0, 1))


@register("glow_orb", "orb", "glow")
class GlowOrb(Component):
    """Soft breathing radial glow; additive light behind content."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"radius": 420, "color": "primary", "intensity": 0.35, "breathe": 0.08, "speed": 1.2}

    def prepare(self):
        self.spr = radial_sprite(self.c(self.p["color"]), self.s(self.p["radius"]), 2.2)

    def draw(self, canvas, lt, env):
        b = 1 + self.p["breathe"] * math.sin(lt * self.p["speed"] * 2 * math.pi / 3)
        canvas.sprite(self.spr, self.x, self.y, scale=b, opacity=self.p["intensity"] * env.alpha * self.opacity,
                      blend="add")


@register("light_rays", "god_rays", "rays")
class LightRays(Component):
    """Rotating radial light rays behind a point."""
    default_in = "scale"
    default_out = "fade"

    def defaults(self):
        return {"radius": 620, "rays": 18, "color": "primary", "intensity": 0.5, "speed": 6.0, "width": 0.35}

    def prepare(self):
        p = self.p
        R = int(self.s(p["radius"]))
        size = 2 * R
        y, x = np.mgrid[0:size, 0:size].astype(F32)
        dx, dy = x - R, y - R
        ang = np.arctan2(dy, dx)
        d = np.sqrt(dx * dx + dy * dy) / R
        rays = (0.5 + 0.5 * np.cos(ang * p["rays"])) ** (1 / max(0.05, p["width"]) * 2)
        jitter = 0.6 + 0.4 * (0.5 + 0.5 * np.cos(ang * p["rays"] * 0.5 + 1.3))
        a = rays * jitter * np.clip(1 - d, 0, 1) ** 1.8 * np.clip(d * 6, 0, 1)
        a = cv2.GaussianBlur(a, (0, 0), max(1.0, R * 0.01))
        self.spr = Sprite(premult(self.c(p["color"]), np.clip(a, 0, 1)))

    def draw(self, canvas, lt, env):
        m = self.motion(env)
        canvas.sprite(self.spr, self.x, self.y, scale=m["sc"], rot=lt * self.p["speed"],
                      opacity=self.p["intensity"] * m["op"], blend="add")


@register("lens_flare", "flare")
class LensFlare(Component):
    """Flare core + anamorphic streak with a quick bloom-in and slow decay."""
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"size": 46, "color": "primary", "peak": 0.25, "intensity": 1.0, "streak": 7.0}

    def prepare(self):
        self.spr = flare_sprite(self.ctx, self.c(self.p["color"]), self.s(self.p["size"]), self.p["streak"])

    def draw(self, canvas, lt, env):
        pk = self.p["peak"]
        k = easing.expo_out(lt / pk) if lt < pk else 1 - 0.5 * easing.cubic_out((lt - pk) / max(0.1, self.dur - pk))
        canvas.sprite(self.spr, self.x, self.y, scale=0.7 + 0.5 * k, opacity=k * self.p["intensity"] * (1 - env.pout),
                      blend="add")


@register("light_sweep", "sheen")
class LightSweep(Component):
    """Diagonal light band crossing a region once (premium sheen over cards/titles)."""
    default_in = "none"
    default_out = "none"

    def defaults(self):
        return {"region": [0.0, 0.0, 1.0, 1.0], "angle": 20.0, "width": 0.16, "color": "text", "intensity": 0.35,
                "duration": 0.9}

    def prepare(self):
        ctx, p = self.ctx, self.p
        x0, y0, x1, y1 = p["region"]
        self.box = (int(x0 * ctx.W), int(y0 * ctx.H), int(x1 * ctx.W), int(y1 * ctx.H))
        w, h = self.box[2] - self.box[0], self.box[3] - self.box[1]
        bw = int(max(w, h) * p["width"])
        L = int(math.hypot(w, h)) + bw * 2
        band = np.exp(-((np.arange(bw * 2, dtype=F32) - bw) / (bw * 0.45)) ** 2)
        img = np.repeat(band[None, :], L, axis=0)
        self.band = Sprite(premult(self.c(p["color"]), img))
        self.w, self.h, self.L = w, h, L

    def draw(self, canvas, lt, env):
        prog = easing.progress(lt, 0, self.p["duration"], "gentle")
        if prog >= 1:
            return
        cx = self.box[0] - self.L * 0.3 + (self.w + self.L * 0.6) * prog
        cy = self.box[1] + self.h / 2
        canvas.sprite(self.band, cx, cy, rot=self.p["angle"], opacity=self.p["intensity"] * self.opacity, blend="add")


@register("spotlight", "focus")
class Spotlight(Component):
    """Darken (and optionally blur) everything outside a soft focus area that can move."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"shape": "circle", "rect": None, "radius": 0.22, "darkness": 0.72, "feather": 0.08, "blur": 0.0,
                "keys": None}

    def _target(self, lt):
        p, ctx = self.p, self.ctx
        if p["keys"]:
            ks = p["keys"]
            cx = easing.keyframes(lt, [(k["t"], k["x"]) for k in ks], "swift") * ctx.W
            cy = easing.keyframes(lt, [(k["t"], k["y"]) for k in ks], "swift") * ctx.H
            r = easing.keyframes(lt, [(k["t"], k.get("r", p["radius"])) for k in ks], "swift") * ctx.W
            return cx, cy, r
        return self.x, self.y, p["radius"] * ctx.W

    def draw(self, canvas, lt, env):
        p, ctx = self.p, self.ctx
        W, H = ctx.W, ctx.H
        f = 4
        sw, sh = W // f, H // f
        y, x = np.mgrid[0:sh, 0:sw].astype(F32)
        if p["shape"] == "rect" and p["rect"]:
            x0, y0, x1, y1 = (v / f for v in (p["rect"][0] * W, p["rect"][1] * H, p["rect"][2] * W, p["rect"][3] * H))
            dx = np.maximum(np.maximum(x0 - x, x - x1), 0)
            dy = np.maximum(np.maximum(y0 - y, y - y1), 0)
            d = np.sqrt(dx * dx + dy * dy) / (p["feather"] * sw)
        else:
            cx, cy, r = self._target(lt)
            d = (np.sqrt((x - cx / f) ** 2 + (y - cy / f) ** 2) - r / f) / (p["feather"] * sw)
        inside = 1 - np.clip(d, 0, 1)
        k = p["darkness"] * env.alpha * self.opacity
        mask = cv2.resize(1 - k * (1 - inside), (W, H), interpolation=cv2.INTER_LINEAR)[..., None]
        if p["blur"] > 0 and env.alpha > 0.05:
            small = cv2.resize(canvas.f, (sw, sh), interpolation=cv2.INTER_AREA)
            small = cv2.GaussianBlur(small, (0, 0), p["blur"] * ctx.px / f)
            bl = cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR)
            ins = cv2.resize(inside, (W, H))[..., None]
            a = env.alpha
            canvas.f[...] = canvas.f * (1 - a * (1 - ins)) + bl * (a * (1 - ins))
        canvas.f *= mask
