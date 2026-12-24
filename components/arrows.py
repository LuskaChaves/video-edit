"""Arrows, connectors and flows.

arrow        trim-path arrow (straight or curved) with a head that rides the tip; optional traveling pulse
connector    line between points with node dots (optionally elbow-routed)
neon_line    line drawing with a light pulse traveling along it continuously
flow         process diagram: nodes (glass cards) connected by lines with traveling pulses; active node by time
trend_arrow  big up/down arrow with label (e.g. "TEMPO ↑"), shaft grows, color by meaning
"""
from __future__ import annotations

import math

import numpy as np

from components.base import Component, clamp_box_to_safe, register
from components.glow import radial_sprite
from engine import easing
from engine.raster import Sprite, VLayer, card_image, fit_font, glow, partial_path, path_length, point_on_path, text_sprite


def bezier_points(p0, p1, bend: float = 0.0, n: int = 40):
    if abs(bend) < 1e-3:
        return [p0, p1]
    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy) or 1
    c = (mx - dy / L * bend * L, my + dx / L * bend * L)
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1]) for t in np.linspace(0, 1, n)]


def _bbox(pts, pad):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def draw_head(vl, tip, prev, size, rgb, a, width):
    ang = math.atan2(tip[1] - prev[1], tip[0] - prev[0])
    for s in (-1, 1):
        q = (tip[0] - size * math.cos(ang + s * 0.5), tip[1] - size * math.sin(ang + s * 0.5))
        vl.line(tip, q, rgb, a, width)


@register("arrow", "path_arrow")
class Arrow(Component):
    """Arrow drawn as a trim path with a riding head; straight, curved or polyline."""
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"points": None, "from": [0.3, 0.5], "to": [0.7, 0.5], "bend": 0.0, "color": "primary", "width": 5,
                "head": 26, "draw_dur": 0.55, "pulse": True, "dashed": False, "glow": 1.0}

    def prepare(self):
        W, H = self.ctx.W, self.ctx.H
        if self.p["points"]:
            pts = [(x * W, y * H) for x, y in self.p["points"]]
        else:
            p0 = (self.p["from"][0] * W, self.p["from"][1] * H)
            p1 = (self.p["to"][0] * W, self.p["to"][1] * H)
            pts = bezier_points(p0, p1, self.p["bend"])
        self.pts = pts
        self.box = _bbox(pts, self.s(self.p["head"]) * 2)
        self.pulse = radial_sprite(self.c(self.p["color"]), self.s(18), 1.6, core=0.8)

    def draw(self, canvas, lt, env):
        p = self.p
        prog = easing.progress(lt, 0, p["draw_dur"], "smooth")
        op = (1 - env.pout) * self.opacity
        if prog <= 0:
            return
        col = self.c(p["color"])
        w = self.s(p["width"])
        vl = VLayer(*self.box)
        sub = partial_path(self.pts, prog)
        if p["dashed"]:
            L = path_length(self.pts) * prog
            dl = self.s(18)
            k = 0
            while k * dl * 2 < L:
                seg = partial_path(self.pts, min(prog, (k * 2 + 1) * dl / path_length(self.pts)),
                                   k * 2 * dl / path_length(self.pts))
                vl.polyline(seg, col, 0.95 * op, w)
                k += 1
        else:
            vl.polyline(sub, col, 0.95 * op, w)
        if len(sub) >= 2 and p["head"]:
            draw_head(vl, sub[-1], point_on_path(self.pts, max(0.0, prog - 0.04)), self.s(p["head"]), col, op, w)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=p["glow"] if self.ctx.glow_on() else 0)
        if p["pulse"] and prog >= 1:
            f = ((lt - p["draw_dur"]) / 1.1) % 1.0
            q = point_on_path(self.pts, easing.sine_in_out(f))
            canvas.sprite(self.pulse, q[0], q[1], opacity=op * math.sin(math.pi * f), blend="add")


@register("connector", "link")
class Connector(Component):
    """Line between points with node dots; elbow routing optional."""
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"from": [0.3, 0.4], "to": [0.7, 0.6], "elbow": False, "color": "primary", "width": 3, "dots": True,
                "draw_dur": 0.45}

    def prepare(self):
        W, H = self.ctx.W, self.ctx.H
        a = (self.p["from"][0] * W, self.p["from"][1] * H)
        b = (self.p["to"][0] * W, self.p["to"][1] * H)
        self.pts = [a, (b[0], a[1]), b] if self.p["elbow"] else [a, b]
        self.box = _bbox(self.pts, self.s(16))

    def draw(self, canvas, lt, env):
        prog = easing.progress(lt, 0, self.p["draw_dur"], "smooth")
        op = (1 - env.pout) * self.opacity
        col = self.c(self.p["color"])
        vl = VLayer(*self.box)
        vl.polyline(partial_path(self.pts, prog), col, 0.9 * op, self.s(self.p["width"]))
        if self.p["dots"]:
            vl.circle(self.pts[0], self.s(7), col, op, fill=True)
            if prog >= 1:
                vl.circle(self.pts[-1], self.s(7), col, op, fill=True)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.8)


@register("neon_line", "light_line")
class NeonLine(Component):
    """Neon line that draws on, then carries a traveling light pulse."""
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"from": [0.08, 0.5], "to": [0.92, 0.5], "color": "primary", "width": 3, "draw_dur": 0.6,
                "pulse_period": 1.2, "alpha": 0.8}

    def prepare(self):
        W, H = self.ctx.W, self.ctx.H
        self.pts = [(self.p["from"][0] * W, self.p["from"][1] * H), (self.p["to"][0] * W, self.p["to"][1] * H)]
        self.box = _bbox(self.pts, self.s(30))
        self.pulse = radial_sprite(self.c(self.p["color"]), self.s(26), 1.4, core=1.0)

    def draw(self, canvas, lt, env):
        p = self.p
        prog = easing.progress(lt, 0, p["draw_dur"], "smooth")
        op = (1 - env.pout) * self.opacity
        vl = VLayer(*self.box)
        vl.polyline(partial_path(self.pts, prog), self.c(p["color"]), p["alpha"] * op, self.s(p["width"]))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.9)
        f = (lt / p["pulse_period"]) % 1.0
        q = point_on_path(self.pts, f * prog)
        canvas.sprite(self.pulse, q[0], q[1], opacity=op, blend="add", sx=1.8, sy=0.6, scale=1.0)


@register("flow", "process", "pipeline")
class Flow(Component):
    """Process diagram: glass-card nodes appear in sequence, linked by lines with traveling pulses."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"nodes": [{"label": "pedido"}, {"label": "código"}, {"label": "render"}], "direction": "auto",
                "node_w": 300, "node_h": 120, "gap": 70, "stagger": 0.35, "active_times": None, "color": "primary",
                "size": 40}

    def prepare(self):
        p, ctx = self.p, self.ctx
        n = len(p["nodes"])
        direction = p["direction"]
        if direction == "auto":
            direction = "horizontal" if n <= 3 else "vertical"
        nw, nh, gap = self.s(p["node_w"]), self.s(p["node_h"]), self.s(p["gap"])
        if direction == "horizontal":
            avail = ctx.safe_w * 0.98
            nw = min(nw, (avail - gap * (n - 1)) / n)
            total = n * nw + (n - 1) * gap
            cx, cy = clamp_box_to_safe(ctx, self.x, self.y, total, nh)
            self.centers = [(cx - total / 2 + nw / 2 + i * (nw + gap), cy) for i in range(n)]
        else:
            nw = min(ctx.safe_w * 0.7, nw * 1.6)
            total = n * nh + (n - 1) * gap
            cx, cy = clamp_box_to_safe(ctx, self.x, self.y, nw, total)
            self.centers = [(cx, cy - total / 2 + nh / 2 + i * (nh + gap)) for i in range(n)]
        self.direction, self.nw, self.nh = direction, nw, nh
        col = self.c(p["color"])
        surf = self.c("surface")
        sa = self.theme["colors"].get("surface_alpha", 0.75)
        self.cards, self.cards_on, self.labels = [], [], []
        for node in p["nodes"]:
            base = card_image(nw, nh, self.s(22), surf, sa, self.c("dim"), ctx.s(2))
            on = card_image(nw, nh, self.s(22), tuple(c * 0.25 for c in col), 0.85, col, ctx.s(3))
            on, pg = glow(on, ctx.glow_layers(0.6), col, 0.6) if ctx.glow_on() else (on, 0)
            self.cards.append(Sprite(base))
            self.cards_on.append(Sprite(on))
            f, _ = fit_font(self.theme, "heading", node["label"], nw * 0.84, self.s(p["size"]))
            self.labels.append((text_sprite(node["label"], f, self.c("text")), text_sprite(node["label"], f, col)))
        pts = []
        for a, b in zip(self.centers, self.centers[1:]):
            if direction == "horizontal":
                pts.append(((a[0] + nw / 2, a[1]), (b[0] - nw / 2, b[1])))
            else:
                pts.append(((a[0], a[1] + nh / 2), (b[0], b[1] - nh / 2)))
        self.links = pts
        self.pulse = radial_sprite(col, self.s(20), 1.4, core=1.0)
        xs = [c[0] for c in self.centers]
        ys = [c[1] for c in self.centers]
        self.box = (min(xs) - nw, min(ys) - nh, max(xs) + nw, max(ys) + nh)

    def _active(self, lt):
        at = self.p["active_times"]
        n = len(self.centers)
        if at:  # local seconds (from overlay start) at which each node becomes active
            idx = -1
            for i, t in enumerate(at):
                if lt >= t:
                    idx = i
            return idx
        return min(n - 1, int(lt / max(0.1, self.p["stagger"] * 1.6)))

    def draw(self, canvas, lt, env):
        p = self.p
        op = (1 - env.pout) * self.opacity
        act = self._active(lt)
        vl = VLayer(*self.box)
        col = self.c(p["color"])
        for i, (a, b) in enumerate(self.links):
            e = easing.progress(lt, (i + 0.6) * p["stagger"], p["stagger"], "smooth")
            if e <= 0:
                continue
            vl.line(a, (a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e), col if i < act else self.c("dim"),
                    0.9 * op, self.ctx.s(3))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.6)
        for i, (cx, cy) in enumerate(self.centers):
            e = self.stagger_p(lt, i, p["stagger"], dur=0.4)
            if e <= 0:
                continue
            on = i == act
            spr = self.cards_on[i] if on else self.cards[i]
            sc = (0.88 + 0.12 * e) * (1.04 if on else 1.0)
            canvas.sprite(spr, cx, cy + (1 - e) * self.s(30), scale=sc, opacity=e * op)
            lab = self.labels[i][1 if on else 0]
            canvas.blit(lab.img, cx - lab.advance / 2 - lab.ax,
                        cy + self.s(p["size"]) * 0.36 - lab.ay + (1 - e) * self.s(30), opacity=e * op)
        for i, (a, b) in enumerate(self.links):
            if i < act:
                f = ((lt * 1.2) + i * 0.3) % 1.0
                q = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                canvas.sprite(self.pulse, q[0], q[1], opacity=op * math.sin(math.pi * f), blend="add")


@register("trend_arrow", "trend")
class TrendArrow(Component):
    """Big up/down arrow + label ('TEMPO ↑'); green for gain, red for problem/cost."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"direction": "up", "label": "TEMPO", "value": None, "color": None, "length": 360, "width": 16,
                "size": 64}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.col = self.c(p["color"] or ("primary" if p["direction"] == "up" else "negative"))
        L = self.s(p["length"])
        sgn = -1 if p["direction"] == "up" else 1
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, L, L)
        self.p0 = (self.x - L * 0.25, self.y - sgn * L * 0.45)
        self.p1 = (self.x - L * 0.25, self.y + sgn * L * 0.45)
        f, _ = fit_font(self.theme, "display", p["label"], ctx.safe_w * 0.45, self.s(p["size"]))
        self.lab = text_sprite(str(p["label"]).upper(), f, self.c("text"), shadow=None)
        self.val = None
        if p["value"]:
            fv, _ = fit_font(self.theme, "display", str(p["value"]), ctx.safe_w * 0.45, self.s(p["size"]) * 1.2)
            self.val = text_sprite(str(p["value"]), fv, self.col, glow_color=self.col, glow_strength=0.8,
                                   glow_layers=ctx.glow_layers())
        self.box = (self.x - L, self.y - L * 0.6, self.x + L * 0.2, self.y + L * 0.6)

    def draw(self, canvas, lt, env):
        p = self.p
        op = (1 - env.pout) * self.opacity
        e = easing.progress(lt, 0, 0.5, "smooth")
        tip = (self.p0[0], self.p0[1] + (self.p1[1] - self.p0[1]) * e)
        vl = VLayer(*self.box)
        w = self.s(p["width"])
        vl.line(self.p0, tip, self.col, op, w)
        if e > 0.1:
            draw_head(vl, (tip[0], tip[1] + (-w * 0.3 if p["direction"] == "up" else w * 0.3)), self.p0,
                      self.s(70), self.col, op, w)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(), glow_strength=1.0)
        ee = easing.progress(lt, 0.15, 0.4, "smooth")
        lx = self.x + self.s(10)
        canvas.blit(self.lab.img, lx - self.lab.ax, self.y - self.s(10) - self.lab.ay + (1 - ee) * self.s(24),
                    opacity=ee * op)
        if self.val is not None:
            canvas.blit(self.val.img, lx - self.val.ax, self.y + self.s(p["size"]) * 1.1 - self.val.ay, opacity=ee * op)
