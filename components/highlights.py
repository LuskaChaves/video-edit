"""Highlights — direct the eye to a region (rect in frame fractions [x0, y0, x1, y1]).

underline         neon underline drawn left -> right
box_highlight     rounded box traced as a trim path, optional tint fill + corner nodes
bracket_focus     corner brackets converge onto the region
strike            negation: red X or strike-through with a glitch jolt (used ONLY for "sem / não / em vez de")
marker            translucent marker bar sweeping behind the region
circle_highlight  hand-drawn ellipse around the region (overshooting trim path)
"""
from __future__ import annotations

import math

import numpy as np

from components.base import Component, register
from engine import easing
from engine.raster import VLayer, partial_path, rounded_rect_path


class _Region(Component):
    default_in = "none"
    default_out = "fade"

    def region_px(self):
        r = self.p.get("rect") or [0.3, 0.45, 0.7, 0.55]
        W, H = self.ctx.W, self.ctx.H
        return r[0] * W, r[1] * H, r[2] * W, r[3] * H


@register("underline", "underline_highlight")
class Underline(_Region):
    """Neon underline drawn left to right under a region."""

    def defaults(self):
        return {"rect": None, "color": "primary", "width": 6, "offset": 10, "draw_dur": 0.35}

    def draw(self, canvas, lt, env):
        x0, y0, x1, y1 = self.region_px()
        e = easing.progress(lt, 0, self.p["draw_dur"], "smooth")
        y = y1 + self.s(self.p["offset"])
        vl = VLayer(x0 - 10, y - 10, x1 + 10, y + 10)
        vl.line((x0, y), (x0 + (x1 - x0) * e, y), self.c(self.p["color"]), (1 - env.pout) * self.opacity,
                self.s(self.p["width"]))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=1.0)


@register("box_highlight", "box", "highlight_box")
class BoxHighlight(_Region):
    """Rounded rectangle traced as a trim path around a region; optional tint and corner nodes."""

    def defaults(self):
        return {"rect": None, "color": "primary", "width": 4, "radius": 18, "pad": 14, "fill": 0.08, "nodes": True,
                "draw_dur": 0.5, "dashed": False}

    def draw(self, canvas, lt, env):
        p = self.p
        x0, y0, x1, y1 = self.region_px()
        pd = self.s(p["pad"])
        x0, y0, x1, y1 = x0 - pd, y0 - pd, x1 + pd, y1 + pd
        e = easing.progress(lt, 0, p["draw_dur"], "smooth")
        op = (1 - env.pout) * self.opacity
        col = self.c(p["color"])
        if p["fill"] > 0:
            canvas.fill(col, p["fill"] * e * op, (x0, y0, x1, y1))
        path = rounded_rect_path(x0, y0, x1, y1, self.s(p["radius"]))
        vl = VLayer(x0 - 20, y0 - 20, x1 + 20, y1 + 20)
        if p["dashed"]:
            n = 28
            for k in range(n):
                if k % 2 == 0 and k / n < e:
                    vl.polyline(partial_path(path, min(e, (k + 1) / n), k / n), col, op, self.s(p["width"]))
        else:
            vl.polyline(partial_path(path, e), col, op, self.s(p["width"]))
        if p["nodes"] and e >= 1:
            for (cx, cy) in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
                vl.rect(cx - self.s(6), cy - self.s(6), cx + self.s(6), cy + self.s(6), col, op, fill=True)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.9)


@register("bracket_focus", "brackets", "focus_brackets")
class BracketFocus(_Region):
    """Corner brackets that converge onto a region (camera-focus feel)."""

    def defaults(self):
        return {"rect": None, "color": "text", "width": 4, "arm": 0.22, "converge": 0.45, "pulse": True}

    def draw(self, canvas, lt, env):
        p = self.p
        x0, y0, x1, y1 = self.region_px()
        e = easing.progress(lt, 0, p["converge"], "smooth")
        grow = (1 - e) * self.s(60) + (self.s(4) * math.sin(lt * 6) if p["pulse"] and e >= 1 else 0)
        x0, y0, x1, y1 = x0 - grow, y0 - grow, x1 + grow, y1 + grow
        arm = min(x1 - x0, y1 - y0) * p["arm"]
        op = e * (1 - env.pout) * self.opacity
        col = self.c(p["color"])
        w = self.s(p["width"])
        vl = VLayer(x0 - 10, y0 - 10, x1 + 10, y1 + 10)
        for cx, cy, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            vl.polyline([(cx + sx * arm, cy), (cx, cy), (cx, cy + sy * arm)], col, op, w)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.5)


@register("strike", "strikethrough", "cross_out")
class Strike(_Region):
    """Negation mark: red X (style='x') or strike-through ('line'), with a glitch jolt on impact."""

    def defaults(self):
        return {"rect": None, "style": "x", "color": "negative", "width": 6, "draw_dur": 0.28}

    def draw(self, canvas, lt, env):
        p = self.p
        x0, y0, x1, y1 = self.region_px()
        op = (1 - env.pout) * self.opacity
        col = self.c(p["color"])
        w = self.s(p["width"])
        jolt = self.s(8) * math.exp(-lt * 14) * math.sin(lt * 90)
        vl = VLayer(x0 - 30, y0 - 30, x1 + 30, y1 + 30)
        if p["style"] == "line":
            e = easing.progress(lt, 0, p["draw_dur"], "expo_out")
            ym = (y0 + y1) / 2 + jolt
            vl.line((x0 - self.s(10), ym), (x0 + (x1 - x0 + self.s(20)) * e, ym), col, op, w)
        else:
            e1 = easing.progress(lt, 0, p["draw_dur"], "expo_out")
            e2 = easing.progress(lt, p["draw_dur"] * 0.6, p["draw_dur"], "expo_out")
            vl.line((x0, y0 + jolt), (x0 + (x1 - x0) * e1, y0 + (y1 - y0) * e1 + jolt), col, op, w)
            if e2 > 0:
                vl.line((x1, y0 - jolt), (x1 - (x1 - x0) * e2, y0 + (y1 - y0) * e2 - jolt), col, op, w)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.9)


@register("marker", "marker_highlight", "text_highlight")
class Marker(_Region):
    """Translucent marker bar sweeping behind the region (sits under text)."""

    def defaults(self):
        return {"rect": None, "color": "primary", "alpha": 0.28, "draw_dur": 0.32, "skew": 0.0}

    def draw(self, canvas, lt, env):
        x0, y0, x1, y1 = self.region_px()
        e = easing.progress(lt, 0, self.p["draw_dur"], "smooth")
        canvas.fill(self.c(self.p["color"]), self.p["alpha"] * (1 - env.pout) * self.opacity,
                    (x0, y0, x0 + (x1 - x0) * e, y1))


@register("circle_highlight", "ellipse_highlight")
class CircleHighlight(_Region):
    """Hand-drawn ellipse around the region (trim path overshooting its start)."""

    def defaults(self):
        return {"rect": None, "color": "primary", "width": 5, "draw_dur": 0.6, "tilt": -6.0}

    def prepare(self):
        x0, y0, x1, y1 = self.region_px()
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) * 0.62, (y1 - y0) * 0.75
        th = math.radians(self.p["tilt"])
        pts = []
        for k in range(73):
            a = math.radians(-120 + k * 400 / 72)
            r = 1 + 0.04 * math.sin(a * 3)
            px, py = rx * r * math.cos(a), ry * r * math.sin(a)
            pts.append((cx + px * math.cos(th) - py * math.sin(th), cy + px * math.sin(th) + py * math.cos(th)))
        self.pts = pts
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        self.box = (min(xs) - 20, min(ys) - 20, max(xs) + 20, max(ys) + 20)

    def draw(self, canvas, lt, env):
        e = easing.progress(lt, 0, self.p["draw_dur"], "smooth")
        vl = VLayer(*self.box)
        vl.polyline(partial_path(self.pts, e), self.c(self.p["color"]), (1 - env.pout) * self.opacity,
                    self.s(self.p["width"]))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.9)
