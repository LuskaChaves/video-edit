"""Numbers & data visualization.

counter            animated number tween (prefix/suffix, pt-BR formatting), optional label
progress_bar       bar filling to a value with % readout and glowing head
circular_progress  ring filling with ticks and center readout (reference '10s' timer ring)
arc_gauge          large semicircle arc sweeping (reference 'TIMELINE TOCADA' arc)
bar_chart          bars growing in sequence with values and labels
timer              clock face with sweeping hand + elapsed readout ("isso demora horas")
"""
from __future__ import annotations

import math

import numpy as np

from components.base import Component, angle_point, clamp_box_to_safe, register
from engine import easing
from engine.raster import Sprite, VLayer, glow, text_sprite


def fmt_num(v: float, decimals: int) -> str:
    s = f"{v:,.{decimals}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


class _NumCache:
    def __init__(self, ctx, role, size_1080, rgb, glow_s=0.0, gradient=None):
        self.ctx, self.font, self.rgb, self.glow_s, self.gradient = ctx, ctx.font(role, size_1080), rgb, glow_s, gradient
        self.cache = {}

    def get(self, txt):
        if txt not in self.cache:
            if len(self.cache) > 200:
                self.cache.clear()
            self.cache[txt] = text_sprite(txt, self.font, self.rgb, gradient=self.gradient, glow_color=self.rgb,
                                          glow_strength=self.glow_s, glow_layers=self.ctx.glow_layers() if self.glow_s else None)
        return self.cache[txt]


@register("counter", "number", "count_up")
class Counter(Component):
    """Animated number count-up with prefix/suffix and optional label (pt-BR number formatting)."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"value": 100, "from": 0, "prefix": "", "suffix": "", "decimals": None, "label": None, "size": 180,
                "color": "primary", "count_dur": 1.0, "ease": "expo_out"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        v = float(str(p["value"]).replace(",", "."))
        self.v0, self.v1 = float(p["from"]), v
        self.dec = p["decimals"] if p["decimals"] is not None else (0 if v.is_integer() else 1)
        col = self.c(p["color"])
        self.nc = _NumCache(ctx, "display", p["size"] * self.scale, self.c("text"), 0.7 if ctx.glow_on() else 0,
                            gradient=(self.c("text"), col))
        self.nc.rgb = col
        self.label = None
        if p["label"]:
            mono = ctx.font("mono", ctx.size("label") * 1.2 * self.scale)
            self.label = text_sprite(str(p["label"]).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size)
        w_est = self.nc.font.getlength(p["prefix"] + fmt_num(v, self.dec) + p["suffix"])
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, w_est, self.s(p["size"]) * 1.4)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        k = easing.progress(lt, 0.05, p["count_dur"], p["ease"])
        v = self.v0 + (self.v1 - self.v0) * k
        spr = self.nc.get(f"{p['prefix']}{fmt_num(v, self.dec)}{p['suffix']}")
        canvas.blit(spr.img, self.x - spr.advance / 2 - spr.ax, self.y + spr.ascent * 0.36 - spr.ay + m["dy"], opacity=m["op"])
        if self.label is not None:
            canvas.blit(self.label.img, self.x - self.label.advance / 2 - self.label.ax,
                        self.y + self.s(p["size"]) * 0.75 - self.label.ay + m["dy"], opacity=m["op"])


@register("progress_bar", "progress", "bar")
class ProgressBar(Component):
    """Bar filling to `value` (0-100) with % readout and a glowing head."""
    is_text = True
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"value": 100, "label": "", "w": 820, "h": 22, "color": "primary", "fill_dur": 1.2, "show_value": True}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.w, self.h = self.s(p["w"]), self.s(p["h"])
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, self.h * 5)
        mono = ctx.font("mono", ctx.size("label") * 1.2 * self.scale)
        self.lab = text_sprite(str(p["label"]).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size) if p["label"] else None
        self.nc = _NumCache(ctx, "mono", ctx.size("label") * 1.6 * self.scale, self.c(p["color"]))

    def draw(self, canvas, lt, env):
        p = self.p
        op = env.alpha * self.opacity
        k = easing.progress(lt, 0.1, p["fill_dur"], "smooth")
        x0, x1 = self.x - self.w / 2, self.x + self.w / 2
        y = self.y
        vl = VLayer(x0 - 20, y - self.h * 2, x1 + 20, y + self.h * 2)
        vl.line((x0, y), (x1, y), self.c("dim"), 0.6 * op, self.h)
        xe = x0 + (x1 - x0) * k * p["value"] / 100
        if xe > x0 + 1:
            vl.line((x0, y), (xe, y), self.c(p["color"]), op, self.h)
            vl.circle((xe, y), self.h * 0.9, self.c("text"), op, fill=True)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.9)
        if self.lab is not None:
            canvas.blit(self.lab.img, x0 - self.lab.ax, y - self.h * 2.2 - self.lab.ay, opacity=op)
        if p["show_value"]:
            s = self.nc.get(f"{int(round(k * p['value']))}%")
            canvas.blit(s.img, x1 - s.advance - s.ax, y - self.h * 2.0 - s.ay, opacity=op)


@register("circular_progress", "ring", "progress_ring")
class CircularProgress(Component):
    """Ring that fills with tick marks and a center readout (countdown/count/percent)."""
    is_text = True
    default_in = "scale"
    default_out = "fade"

    def defaults(self):
        return {"value": 100, "radius": 170, "width": 14, "color": "primary", "fill_dur": 1.4, "center": "percent",
                "suffix": "%", "label": None, "max": 100}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.R = self.s(p["radius"])
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.R * 2.4, self.R * 2.4)
        self.nc = _NumCache(ctx, "display", p["radius"] * 0.55 * self.scale, self.c("text"))
        self.label = None
        if p["label"]:
            mono = ctx.font("mono", ctx.size("label") * self.scale)
            self.label = text_sprite(str(p["label"]).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        R = self.R * m["sc"]
        k = easing.progress(lt, 0.1, p["fill_dur"], "smooth")
        frac = k * p["value"] / p["max"]
        vl = VLayer(self.x - R * 1.3, self.y - R * 1.3, self.x + R * 1.3, self.y + R * 1.3)
        w = self.s(p["width"])
        vl.circle((self.x, self.y), R, self.c("dim"), 0.5 * m["op"], w * 0.5)
        vl.arc((self.x, self.y), R, -90, -90 + 360 * frac, self.c(p["color"]), m["op"], w)
        for i in range(60):
            a = -90 + i * 6
            r0, r1 = R * 1.12, R * (1.18 if i % 5 == 0 else 1.15)
            on = i / 60 <= frac
            vl.line(angle_point((self.x, self.y), r0, a), angle_point((self.x, self.y), r1, a),
                    self.c(p["color"]) if on else self.c("dim"), m["op"] * (0.9 if on else 0.4), self.s(2))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.9)
        if p["center"] == "percent":
            txt = f"{int(round(frac * p['max']))}{p['suffix']}"
        elif p["center"] == "count":
            txt = f"{int(round(frac * p['max']))}{p['suffix']}"
        else:
            txt = str(p["center"])
        s = self.nc.get(txt)
        canvas.blit(s.img, self.x - s.advance / 2 - s.ax, self.y + s.ascent * 0.36 - s.ay, opacity=m["op"])
        if self.label is not None:
            canvas.blit(self.label.img, self.x - self.label.advance / 2 - self.label.ax, self.y + R * 1.5 - self.label.ay,
                        opacity=m["op"])


@register("arc_gauge", "arc", "gauge")
class ArcGauge(Component):
    """Large glowing semicircle arc sweeping open (frames a statement underneath)."""
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"radius": 0.42, "width": 8, "color": "primary", "sweep_dur": 1.1, "start": 180, "end": 360}

    def draw(self, canvas, lt, env):
        p = self.p
        R = p["radius"] * self.ctx.W
        k = easing.progress(lt, 0, p["sweep_dur"], "smooth")
        vl = VLayer(self.x - R - 30, self.y - R - 30, self.x + R + 30, self.y + 30)
        a0 = p["start"]
        mid = (p["start"] + p["end"]) / 2
        half = (p["end"] - p["start"]) / 2 * k
        vl.arc((self.x, self.y), R, mid - half, mid + half, self.c(p["color"]), (1 - env.pout) * self.opacity,
               self.s(p["width"]))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(1.2), glow_strength=1.1)


@register("bar_chart", "bars", "chart")
class BarChart(Component):
    """Bars growing in sequence with values and labels (highlight one bar)."""
    is_text = True
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"values": [30, 55, 80], "labels": ["A", "B", "C"], "highlight": None, "w": 820, "h": 520,
                "color": "primary", "stagger": 0.18, "suffix": ""}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.w, self.h = self.s(p["w"]), self.s(p["h"])
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, self.h + self.s(80))
        mono = ctx.font("mono", ctx.size("label") * 1.2 * self.scale)
        self.labs = [text_sprite(str(l).upper(), mono, self.c("muted")) for l in p["labels"]]
        self.nc = _NumCache(ctx, "heading", 40 * self.scale, self.c("text"))
        self.vmax = max(p["values"]) or 1

    def draw(self, canvas, lt, env):
        p = self.p
        op = env.alpha * self.opacity
        n = len(p["values"])
        x0, y1 = self.x - self.w / 2, self.y + self.h / 2
        bw = self.w / n * 0.62
        vl = VLayer(x0 - 10, y1 - self.h - 60, x0 + self.w + 10, y1 + 10)
        vl.line((x0, y1), (x0 + self.w, y1), self.c("dim"), op, self.s(2))
        tops = []
        for i, v in enumerate(p["values"]):
            k = easing.progress(lt, 0.1 + i * p["stagger"], 0.7, "smooth")
            bx = x0 + self.w / n * (i + 0.5)
            hh = self.h * 0.85 * v / self.vmax * k
            hl = p["highlight"] is None and i == n - 1 or p["highlight"] == i
            vl.rect(bx - bw / 2, y1 - hh, bx + bw / 2, y1, self.c(p["color"]) if hl else self.c("secondary"), op * (1 if hl else 0.85),
                    fill=True)
            tops.append((bx, y1 - hh, v * k, k))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.5)
        for i, (bx, ty, v, k) in enumerate(tops):
            if k > 0.05:
                s = self.nc.get(f"{fmt_num(v, 0)}{p['suffix']}")
                canvas.blit(s.img, bx - s.advance / 2 - s.ax, ty - self.s(18) - s.ay, opacity=op * k)
            if i < len(self.labs):
                l = self.labs[i]
                canvas.blit(l.img, bx - l.advance / 2 - l.ax, y1 + self.s(44) - l.ay, opacity=op)


@register("timer", "clock", "time_meter")
class Timer(Component):
    """Clock face with a fast sweeping hand and elapsed readout — visualizes 'demora / horas / tempo'."""
    is_text = True
    default_in = "scale"
    default_out = "fade"

    def defaults(self):
        return {"radius": 190, "label": "TEMPO", "from": 0, "to": 8, "unit": "h", "color": "warning", "spin": 4.0,
                "count_dur": 1.6}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.R = self.s(p["radius"])
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.R * 2.4, self.R * 3.0)
        self.nc = _NumCache(ctx, "display", 90 * self.scale, self.c(p["color"]), 0.6 if ctx.glow_on() else 0)
        mono = ctx.font("mono", ctx.size("label") * 1.2 * self.scale)
        self.lab = text_sprite(str(p["label"]).upper() + " ↑", mono, self.c("muted"), ctx.tracking("label") * mono.size)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        R = self.R * m["sc"]
        col = self.c(p["color"])
        k = easing.progress(lt, 0.1, p["count_dur"], "expo_out")
        vl = VLayer(self.x - R * 1.3, self.y - R * 1.3, self.x + R * 1.3, self.y + R * 1.3)
        vl.circle((self.x, self.y), R, col, 0.8 * m["op"], self.s(5))
        for i in range(12):
            a = i * 30
            vl.line(angle_point((self.x, self.y), R * 0.82, a), angle_point((self.x, self.y), R * 0.93, a),
                    self.c("text"), 0.7 * m["op"], self.s(3))
        ang = -90 + lt * 360 * p["spin"] * (1 - 0.6 * k)
        vl.line((self.x, self.y), angle_point((self.x, self.y), R * 0.78, ang), col, m["op"], self.s(6))
        vl.line((self.x, self.y), angle_point((self.x, self.y), R * 0.5, ang / 12 - 90), self.c("text"), m["op"], self.s(7))
        vl.arc((self.x, self.y), R * 1.1, -90, -90 + 300 * k, col, 0.6 * m["op"], self.s(3))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.9)
        v = p["from"] + (p["to"] - p["from"]) * k
        s = self.nc.get(f"{fmt_num(v, 0)}{p['unit']}")
        canvas.blit(s.img, self.x - s.advance / 2 - s.ax, self.y + R * 1.55 - s.ay, opacity=m["op"])
        canvas.blit(self.lab.img, self.x - self.lab.advance / 2 - self.lab.ax, self.y + R * 1.95 - self.lab.ay, opacity=m["op"])
