"""Engineering visual language (ENGINEERING_TECH / ROAD_ENGINEERING profiles).

km_marker      highway shield + "KM 142+300" + direction arrow, pin drop
road_section   cross-section: ground, embankment, pavement layers, crossfall, sarjeta, talude, optional bueiro,
               animated water flow from crown -> sarjeta -> descida -> bueiro
flow_arrows    marching dashes + arrowheads along a polyline (water / traffic direction)
profile_chart  longitudinal profile: terreno vs greide, cut/fill shading, scanning reveal
layer_stack    pavement layers as stacked slabs with thickness labels
map_route      route from KML/KMZ or coordinate list, drawn with traveling head + km ticks + placemarks
dxf_plot       DXF linework drawn progressively as neon strokes (plantas / detalhes)
spec_table     technical spec rows in a glass card (key | value)
callout        point marker + elbow leader + label chip (SARJETA, TALUDE 1:1,5 ...)

Data rule: components only print numbers that come from props/documents. Without data they draw
labelled schematics (no fabricated values).
"""
from __future__ import annotations

import math

import numpy as np

from components.base import Component, clamp_box_to_safe, register
from components.cards import glass
from components.glow import radial_sprite
from engine import easing
from engine.raster import Sprite, VLayer, card_image, fit_font, partial_path, path_length, point_on_path, text_sprite


def _label(ctx, text, size=24, color="text", role="mono"):
    f = ctx.font(role, size)
    return text_sprite(str(text).upper() if role == "mono" else str(text), f, ctx.color(color),
                       ctx.tracking("label") * f.size if role == "mono" else 0)


def _blit_label(canvas, spr, x, y, op, align="left"):
    dx = 0 if align == "left" else (-spr.advance / 2 if align == "center" else -spr.advance)
    canvas.blit(spr.img, x + dx - spr.ax, y + spr.ascent * 0.36 - spr.ay, opacity=op)


# =========================================================================== km marker
@register("km_marker", "km", "highway_marker")
class KmMarker(Component):
    """Highway shield (e.g. BR-000) + KM readout + direction arrow, dropped in like a map pin."""
    is_text = True
    default_in = "drop"
    default_out = "fade"

    def defaults(self):
        return {"road": "BR-000", "km": "142+300", "direction": None, "label": None, "accent": "primary"}

    def prepare(self):
        ctx, p = self.ctx, self.p
        f = ctx.font("display", 64 * self.scale)
        self.road = text_sprite(str(p["road"]), f, self.c("background"))
        sw, sh = self.road.advance + self.s(70), self.s(110)
        self.shield = Sprite(card_image(sw, sh, self.s(18), self.c(p["accent"]), 1.0, self.c("text"), ctx.s(4)))
        fk = ctx.font("mono", 70 * self.scale)
        self.km = text_sprite(f"KM {p['km']}", fk, self.c("text"), glow_color=self.c(p["accent"]),
                              glow_strength=0.5 if ctx.glow_on() else 0, glow_layers=ctx.glow_layers(0.6))
        self.lab = _label(ctx, p["label"], 22 * self.scale, "muted") if p["label"] else None
        self.dir = _label(ctx, p["direction"], 24 * self.scale, p["accent"]) if p["direction"] else None
        self.sw, self.sh = sw, sh
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, max(sw, self.km.advance) + self.s(40), sh + self.s(260))
        self.pulse = radial_sprite(self.c(p["accent"]), self.s(60), 1.5)

    def draw(self, canvas, lt, env):
        m = self.motion(env)
        x, y = self.x + m["dx"], self.y + m["dy"] - self.s(80)
        bounce = easing.back_out(easing.clamp01(lt / 0.45), 2.0)
        canvas.sprite(self.shield, x, y, scale=max(0.01, bounce), opacity=m["op"])
        _blit_label(canvas, self.road, x, y, m["op"], "center")
        vl = VLayer(x - 4, y + self.sh / 2, x + 4, y + self.sh / 2 + self.s(90))
        e = easing.progress(lt, 0.25, 0.3, "smooth")
        vl.line((x, y + self.sh / 2), (x, y + self.sh / 2 + self.s(80) * e), self.c("text"), m["op"], self.s(4))
        canvas.layer(vl)
        if e > 0.9:
            ph = (lt * 1.2) % 1.0
            canvas.sprite(self.pulse, x, y + self.sh / 2 + self.s(84), scale=0.4 + ph, opacity=(1 - ph) * m["op"], blend="add")
        ek = easing.progress(lt, 0.35, 0.4, "smooth")
        _blit_label(canvas, self.km, x, y + self.sh / 2 + self.s(160) + (1 - ek) * self.s(20), ek * m["op"], "center")
        if self.dir is not None:
            _blit_label(canvas, self.dir, x, y + self.sh / 2 + self.s(230), ek * m["op"], "center")
        if self.lab is not None:
            _blit_label(canvas, self.lab, x, y - self.sh / 2 - self.s(40), ek * m["op"], "center")


# =========================================================================== road section
@register("road_section", "cross_section", "secao_transversal")
class RoadSection(Component):
    """Road cross-section with pavement layers, sarjeta, talude, optional bueiro and animated water flow."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"w": 0.9, "h": 0.3, "layers": [{"name": "revestimento"}, {"name": "base"}, {"name": "sub-base"}],
                "crossfall": "2%", "drainage": True, "bueiro": False, "labels": True, "talude": "1:1,5",
                "water": "info", "accent": "primary", "build": 1.2}

    def prepare(self):
        ctx, p = self.ctx, self.p
        W, H = ctx.W, ctx.H
        bw, bh = p["w"] * W, p["h"] * H
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, bw, bh)
        x0, y0 = self.x - bw / 2, self.y - bh / 2
        self.box = (x0, y0, x0 + bw, y0 + bh)
        g = y0 + bh * 0.92                      # ground level
        top = y0 + bh * 0.38                    # platform edge level
        crown = top - bh * 0.045                # exaggerated crossfall
        half = bw * 0.30                        # half platform width
        cx = self.x
        tal = bw * 0.17                         # talude horizontal run
        self.geo = dict(g=g, top=top, crown=crown, half=half, cx=cx, tal=tal)
        self.embank = [(cx - half - tal, g), (cx - half, top + bh * 0.02), (cx + half, top + bh * 0.02), (cx + half + tal, g)]
        nl = len(p["layers"])
        thick = bh * 0.07
        self.layer_polys = []
        for i in range(nl):
            d0, d1 = i * thick, (i + 1) * thick
            poly = [(cx - half, top + d0), (cx, crown + d0), (cx + half, top + d0),
                    (cx + half, top + d1), (cx, crown + d1), (cx - half, top + d1)]
            self.layer_polys.append(poly)
        self.surface = [(cx - half, top), (cx, crown), (cx + half, top)]
        sj = bw * 0.035
        self.sarjetas = [[(cx - half - sj * 1.6, top), (cx - half - sj * 0.6, top + sj * 0.9), (cx - half, top)],
                         [(cx + half, top), (cx + half + sj * 0.6, top + sj * 0.9), (cx + half + sj * 1.6, top)]]
        shades = [(0.17, 0.19, 0.18), (0.10, 0.22, 0.14), (0.07, 0.15, 0.10), (0.06, 0.11, 0.08), (0.05, 0.09, 0.07)]
        self.shades = [shades[min(i, len(shades) - 1)] for i in range(nl)]
        self.labels = []
        if p["labels"]:
            sz = 22 * self.scale
            names = [l.get("name", "") + (f" · {l['thickness']}" if l.get("thickness") else "") for l in p["layers"]]
            for i, n in enumerate(names):
                self.labels.append((_label(ctx, n, sz, "muted"), (cx + half * 0.55, top + thick * (i + 0.5))))
            self.lab_cf = [_label(ctx, p["crossfall"], sz * 1.1, p["accent"]), _label(ctx, p["crossfall"], sz * 1.1, p["accent"])]
            self.lab_sj = _label(ctx, "sarjeta", sz, "text")
            self.lab_tal = _label(ctx, f"talude {p['talude']}" if p["talude"] else "talude", sz, "text")
            self.lab_bu = _label(ctx, "bueiro", sz, "text")
        rng = np.random.default_rng(3)
        self.drops = rng.uniform(0, 1, 18)

    def draw(self, canvas, lt, env):
        p = self.p
        ctx = self.ctx
        op = (1 - env.pout) * self.opacity
        G = self.geo
        acc = self.c(p["accent"])
        b = p["build"]
        vl = VLayer(*self.box)
        e0 = easing.progress(lt, 0, b * 0.3, "smooth")
        x0, x1 = self.box[0], self.box[2]
        vl.line((x0, G["g"]), (x0 + (x1 - x0) * e0, G["g"]), self.c("muted"), 0.6 * op, ctx.s(2))
        e1 = easing.progress(lt, b * 0.15, b * 0.4, "smooth")
        if e1 > 0:
            emb = [(q[0], G["g"] + (q[1] - G["g"]) * e1) for q in self.embank]
            vl.fill_poly(emb, (0.06, 0.09, 0.07), 0.95 * op)
            vl.polyline(emb, self.c("dim"), op, ctx.s(2))
        n = len(self.layer_polys)
        for i in range(n - 1, -1, -1):
            e = easing.progress(lt, b * 0.45 + (n - 1 - i) * 0.12, 0.3, "smooth")
            if e <= 0:
                continue
            dy = (1 - e) * ctx.s(-40)
            poly = [(q[0], q[1] + dy) for q in self.layer_polys[i]]
            vl.fill_poly(poly, self.shades[i], op * e)
            vl.polyline(poly, acc if i == 0 else self.c("dim"), op * e * (0.9 if i == 0 else 0.5), ctx.s(1.6), closed=True)
        es = easing.progress(lt, b * 0.85, 0.35, "smooth")
        if es > 0:
            vl.polyline(partial_path(self.surface, es), acc, op, ctx.s(3.5))
            for sj in self.sarjetas:
                vl.polyline(sj, self.c(p["water"]), op * es, ctx.s(3))
        if p["bueiro"] and es > 0:
            r = (self.box[3] - self.box[1]) * 0.06
            vl.circle((G["cx"], G["g"] - r * 1.2), r, self.c(p["water"]), op * es, ctx.s(3))
        canvas.layer(vl, glow_layers=ctx.glow_layers(0.5), glow_strength=0.6)
        # water flow
        if p["drainage"] and lt > b:
            wl = VLayer(*self.box)
            wc = self.c(p["water"])
            tt = lt - b
            for k, ph in enumerate(self.drops):
                f = (ph + tt * 0.55) % 1.0
                side = -1 if k % 2 else 1
                path = [(G["cx"], G["crown"] - ctx.s(6)), (G["cx"] + side * G["half"], G["top"] - ctx.s(6)),
                        (G["cx"] + side * (G["half"] + ctx.s(20)), G["top"] + ctx.s(10)),
                        (G["cx"] + side * (G["half"] + G["tal"] * 0.9), G["g"] - ctx.s(10))]
                q = point_on_path(path, f)
                q2 = point_on_path(path, max(0.0, f - 0.05))
                wl.line(q2, q, wc, op * math.sin(math.pi * f), ctx.s(4))
            if p["bueiro"]:
                r = (self.box[3] - self.box[1]) * 0.06
                f = (tt * 0.8) % 1.0
                wl.line((G["cx"] - r * 3, G["g"] - r * 1.2), (G["cx"] - r * 3 + r * 6 * f, G["g"] - r * 1.2), wc, op, ctx.s(3))
            canvas.layer(wl, glow_layers=ctx.glow_layers(0.4), glow_strength=0.8)
        # labels
        if p["labels"]:
            el = easing.progress(lt, b * 0.9, 0.4, "smooth")
            for i, (spr, (lx, ly)) in enumerate(self.labels):
                e = easing.progress(lt, b * 0.6 + i * 0.12, 0.3, "smooth")
                _blit_label(canvas, spr, lx + ctx.s(20), ly, op * e)
            if el > 0:
                _blit_label(canvas, self.lab_cf[0], G["cx"] - G["half"] * 0.5, G["crown"] - ctx.s(40), op * el, "center")
                _blit_label(canvas, self.lab_cf[1], G["cx"] + G["half"] * 0.5, G["crown"] - ctx.s(40), op * el, "center")
                _blit_label(canvas, self.lab_sj, G["cx"] - G["half"], G["top"] - ctx.s(70), op * el, "center")
                _blit_label(canvas, self.lab_tal, G["cx"] + G["half"] + G["tal"] * 0.5, G["g"] - ctx.s(120), op * el, "center")
                if p["bueiro"]:
                    _blit_label(canvas, self.lab_bu, G["cx"], G["g"] + ctx.s(36), op * el, "center")


# =========================================================================== flow arrows
@register("flow_arrows", "flow_path", "direction_arrows")
class FlowArrows(Component):
    """Marching dashes with arrowheads along a polyline (water flow, traffic direction)."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"points": [[0.2, 0.5], [0.8, 0.5]], "color": "info", "width": 6, "speed": 0.5, "dash": 0.06,
                "heads": 3, "label": None}

    def prepare(self):
        W, H = self.ctx.W, self.ctx.H
        self.pts = [(x * W, y * H) for x, y in self.p["points"]]
        xs, ys = [q[0] for q in self.pts], [q[1] for q in self.pts]
        pad = self.s(40)
        self.box = (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
        self.lab = _label(self.ctx, self.p["label"], 24 * self.scale, self.p["color"]) if self.p["label"] else None

    def draw(self, canvas, lt, env):
        p = self.p
        op = env.alpha * self.opacity
        vl = VLayer(*self.box)
        col = self.c(p["color"])
        L = p["dash"]
        off = (lt * p["speed"]) % (2 * L)
        f = -2 * L + off
        while f < 1:
            a, b = max(0.0, f), min(1.0, f + L)
            if b > a:
                vl.polyline(partial_path(self.pts, b, a), col, op * 0.85, self.s(p["width"]))
            f += 2 * L
        for k in range(p["heads"]):
            fh = ((k + 0.5) / p["heads"] + lt * p["speed"] * 0.5) % 1.0
            tip = point_on_path(self.pts, fh)
            prev = point_on_path(self.pts, max(0.0, fh - 0.02))
            ang = math.atan2(tip[1] - prev[1], tip[0] - prev[0])
            s = self.s(22)
            for sgn in (-1, 1):
                vl.line(tip, (tip[0] - s * math.cos(ang + sgn * 0.55), tip[1] - s * math.sin(ang + sgn * 0.55)), col, op,
                        self.s(p["width"]))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.8)
        if self.lab is not None:
            mid = point_on_path(self.pts, 0.5)
            _blit_label(canvas, self.lab, mid[0], mid[1] - self.s(46), op, "center")


# =========================================================================== profile chart
@register("profile_chart", "perfil", "longitudinal_profile")
class ProfileChart(Component):
    """Longitudinal profile: terreno vs greide with cut/fill shading, revealed by a scan line."""
    is_text = True
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"stations": None, "terrain": None, "grade": None, "w": 0.9, "h": 0.28, "reveal": 1.6,
                "labels": True, "accent": "primary", "unit": "m"}

    def prepare(self):
        ctx, p = self.ctx, self.p
        W, H = ctx.W, ctx.H
        bw, bh = p["w"] * W, p["h"] * H
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, bw, bh + self.s(80))
        self.box = (self.x - bw / 2, self.y - bh / 2, self.x + bw / 2, self.y + bh / 2)
        if p["terrain"] and p["grade"]:
            ter, gra = np.array(p["terrain"], float), np.array(p["grade"], float)
            self.schematic = False
        else:
            t = np.linspace(0, 1, 60)
            ter = 0.5 + 0.22 * np.sin(t * 7.0) + 0.1 * np.sin(t * 17 + 1)
            gra = 0.45 + 0.15 * t
            self.schematic = True
        lo, hi = min(ter.min(), gra.min()), max(ter.max(), gra.max())
        rng = (hi - lo) or 1
        x0, y0, x1, y1 = self.box
        pad = bh * 0.12

        def mp(arr):
            xs = np.linspace(x0, x1, len(arr))
            ys = y1 - pad - (arr - lo) / rng * (bh - 2 * pad)
            return list(zip(xs, ys))
        self.ter, self.gra = mp(ter), mp(gra)
        sz = 22 * self.scale
        self.lab_t = _label(ctx, "terreno", sz, "muted")
        self.lab_g = _label(ctx, "greide", sz, p["accent"])
        self.st_labels = []
        if p["stations"]:
            n = len(p["stations"])
            for i, s in enumerate(p["stations"]):
                self.st_labels.append((_label(ctx, s, sz * 0.9, "dim"), x0 + (x1 - x0) * i / max(1, n - 1)))
        self.note = _label(ctx, "esquemático", sz * 0.8, "dim") if self.schematic else None

    def draw(self, canvas, lt, env):
        p = self.p
        op = env.alpha * self.opacity
        x0, y0, x1, y1 = self.box
        k = easing.progress(lt, 0.1, p["reveal"], "gentle")
        xs = x0 + (x1 - x0) * k
        vl = VLayer(x0 - 10, y0 - 10, x1 + 10, y1 + 10)
        vl.line((x0, y1), (x1, y1), self.c("dim"), 0.7 * op, self.ctx.s(1.5))
        for i in range(len(self.ter) - 1):
            if self.ter[i + 1][0] > xs:
                break
            a, b = self.ter[i], self.ter[i + 1]
            ga, gb = self.gra[i], self.gra[i + 1]
            fill = (0.36, 1.0, 0.29) if ga[1] < a[1] else (1.0, 0.71, 0.28)
            vl.fill_poly([a, b, gb, ga], fill, 0.16 * op)
        vl.polyline([q for q in self.ter if q[0] <= xs], self.c("muted"), op, self.ctx.s(2.5))
        vl.polyline([q for q in self.gra if q[0] <= xs], self.c(p["accent"]), op, self.ctx.s(3.5))
        if k < 1:
            vl.line((xs, y0), (xs, y1), self.c(p["accent"]), 0.6 * op, self.ctx.s(2))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.7)
        if p["labels"] and k > 0.3:
            e = easing.progress(lt, p["reveal"] * 0.4, 0.4, "smooth")
            _blit_label(canvas, self.lab_t, x0 + self.ctx.s(10), self.ter[len(self.ter) // 5][1] + self.ctx.s(40), op * e)
            _blit_label(canvas, self.lab_g, x0 + (x1 - x0) * 0.62, self.gra[int(len(self.gra) * 0.62)][1] - self.ctx.s(36), op * e)
        for spr, sx in self.st_labels:
            if sx <= xs:
                _blit_label(canvas, spr, sx, y1 + self.ctx.s(34), op, "center")
        if self.note is not None:
            _blit_label(canvas, self.note, x1, y0 - self.ctx.s(20), op * 0.8, "right")


# =========================================================================== layer stack
@register("layer_stack", "pavement_layers", "camadas")
class LayerStack(Component):
    """Pavement/soil layers as stacked slabs dropping in, with names and thicknesses."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"layers": [{"name": "Revestimento"}, {"name": "Base"}, {"name": "Sub-base"}, {"name": "Subleito"}],
                "w": 560, "slab_h": 70, "depth": 120, "stagger": 0.2, "accent": "primary"}

    def prepare(self):
        ctx, p = self.ctx, self.p
        n = len(p["layers"])
        self.sw, self.sh, self.dp = self.s(p["w"]), self.s(p["slab_h"]), self.s(p["depth"])
        total = n * self.sh + self.dp * 0.5
        self.x, self.y = clamp_box_to_safe(ctx, self.x - self.s(120), self.y, self.sw + self.s(420), total + self.s(60))
        f = ctx.font("heading", 38 * self.scale)
        self.names = [text_sprite(l["name"], f, self.c("text")) for l in p["layers"]]
        self.th = [_label(ctx, l.get("thickness", ""), 22 * self.scale, p["accent"]) if l.get("thickness") else None
                   for l in p["layers"]]
        self.top = self.y - total / 2 + self.dp * 0.5

    def draw(self, canvas, lt, env):
        p = self.p
        op = (1 - env.pout) * self.opacity
        n = len(self.names)
        x0 = self.x - self.sw / 2
        dx, dy = self.dp * 0.55, -self.dp * 0.32
        vl = VLayer(x0 - 20, self.top - self.dp, x0 + self.sw + self.dp + 20, self.top + n * self.sh + 20)
        acc = self.c(p["accent"])
        order = list(range(n - 1, -1, -1))
        for rank, i in enumerate(order):
            e = easing.progress(lt, rank * p["stagger"], 0.45, "back_out")
            if e <= 0:
                continue
            yb = self.top + i * self.sh - (1 - min(1, e)) * self.s(160)
            shade = 0.10 + 0.06 * (n - i) / n
            front = [(x0, yb), (x0 + self.sw, yb), (x0 + self.sw, yb + self.sh * 0.92), (x0, yb + self.sh * 0.92)]
            topf = [(x0, yb), (x0 + dx, yb + dy), (x0 + self.sw + dx, yb + dy), (x0 + self.sw, yb)]
            side = [(x0 + self.sw, yb), (x0 + self.sw + dx, yb + dy), (x0 + self.sw + dx, yb + dy + self.sh * 0.92),
                    (x0 + self.sw, yb + self.sh * 0.92)]
            a = op * min(1, e)
            vl.fill_poly(side, (shade * 0.6, shade * 1.1, shade * 0.8), a)
            vl.fill_poly(front, (shade * 0.8, shade * 1.5, shade * 1.0), a)
            vl.fill_poly(topf, (shade * 1.1, shade * 2.0, shade * 1.3), a)
            vl.polyline(front, acc if i == 0 else self.c("dim"), a * 0.8, self.s(1.5), closed=True)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.5)
        for rank, i in enumerate(order):
            e = easing.progress(lt, rank * p["stagger"] + 0.25, 0.3, "smooth")
            if e <= 0:
                continue
            ly = self.top + i * self.sh + self.sh * 0.46
            lx = x0 + self.sw + dx + self.s(30)
            _blit_label(canvas, self.names[i], lx + (1 - e) * self.s(20), ly, op * e)
            if self.th[i] is not None:
                _blit_label(canvas, self.th[i], lx + self.names[i].advance + self.s(20), ly, op * e)


# =========================================================================== map route
@register("map_route", "route", "traçado")
class MapRoute(Component):
    """Route drawn from a KML/KMZ (or coordinates) with traveling head, km ticks and placemark pins."""
    is_text = True
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"kml": None, "coords": None, "points": None, "w": 0.9, "h": 0.42, "draw_dur": 2.0, "km_ticks": True,
                "accent": "primary", "start_label": None, "end_label": None}

    def prepare(self):
        ctx, p = self.ctx, self.p
        from engine.ingest import kml_features, polyline_length_m, project_lonlat
        pts_ll, marks = None, []
        if p["kml"]:
            feats = kml_features(p["kml"])
            if feats["lines"]:
                pts_ll = max(feats["lines"], key=lambda l: len(l["coords"]))["coords"]
            marks = feats["points"]
        if pts_ll is None and p["coords"]:
            pts_ll = [tuple(c) for c in p["coords"]]
        self.has_data = pts_ll is not None
        if not self.has_data:
            t = np.linspace(0, 1, 50)
            xy = np.stack([t * 1000, 300 * np.sin(t * 4) + 200 * t], axis=1)
            self.length_km = None
        else:
            all_ll = list(pts_ll) + [m["coord"] for m in marks]
            proj = project_lonlat(all_ll)
            xy = proj[:len(pts_ll)]
            mxy = proj[len(pts_ll):]
            self.length_km = polyline_length_m(xy) / 1000
        bw, bh = p["w"] * ctx.W, p["h"] * ctx.H
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, bw, bh)
        x0, y0 = self.x - bw / 2, self.y - bh / 2
        self.box = (x0, y0, x0 + bw, y0 + bh)
        mn, mx = xy.min(0), xy.max(0)
        span = np.maximum(mx - mn, 1e-6)
        s = min(bw * 0.84 / span[0], bh * 0.80 / span[1])
        off = np.array([self.x, self.y]) - (mn + span / 2) * s

        def tr(a):
            return [tuple(q) for q in (a * s + off)]
        self.route = tr(xy)
        self.marks = []
        if self.has_data and marks:
            for m_, q in zip(marks, tr(mxy)):
                self.marks.append((q, _label(ctx, m_["name"], 20 * self.scale, "text") if m_["name"] else None))
        self.panel = glass(ctx, bw, bh, border="dim", glow_s=0, fill_alpha=0.55)
        self.head = radial_sprite(self.c(p["accent"]), self.s(30), 1.4, core=1.0)
        sz = 22 * self.scale
        self.lab_s = _label(ctx, p["start_label"], sz, "text") if p["start_label"] else None
        self.lab_e = _label(ctx, p["end_label"], sz, "text") if p["end_label"] else None
        self.km_lab = {}
        self.note = None if self.has_data else _label(ctx, "traçado esquemático", sz * 0.8, "dim")

    def draw(self, canvas, lt, env):
        p = self.p
        op = env.alpha * self.opacity
        canvas.sprite(self.panel, self.x, self.y, opacity=op)
        vl = VLayer(*self.box)
        x0, y0, x1, y1 = self.box
        step = (x1 - x0) / 9
        for i in range(1, 9):
            vl.line((x0 + i * step, y0 + 6), (x0 + i * step, y1 - 6), self.c("grid"), 0.5 * op, 1)
        for j in range(1, int((y1 - y0) / step) + 1):
            vl.line((x0 + 6, y0 + j * step), (x1 - 6, y0 + j * step), self.c("grid"), 0.5 * op, 1)
        k = easing.progress(lt, 0.2, p["draw_dur"], "gentle")
        vl.polyline(self.route, self.c("dim"), 0.5 * op, self.s(3))
        vl.polyline(partial_path(self.route, k), self.c(p["accent"]), op, self.s(6))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.8)
        head = point_on_path(self.route, max(1e-3, k))
        canvas.sprite(self.head, head[0], head[1], opacity=op, blend="add")
        if p["km_ticks"] and self.length_km:
            n = int(self.length_km)
            stepkm = max(1, n // 6) if n else 1
            for km in range(stepkm, n + 1, stepkm):
                f = km / self.length_km
                if f <= k:
                    q = point_on_path(self.route, f)
                    if km not in self.km_lab:
                        self.km_lab[km] = _label(self.ctx, f"km {km}", 18 * self.scale, "muted")
                    _blit_label(canvas, self.km_lab[km], q[0] + self.s(14), q[1] - self.s(14), op)
        for q, lab in self.marks:
            vl2 = VLayer(q[0] - 12, q[1] - 12, q[0] + 12, q[1] + 12)
            vl2.circle(q, self.s(6), self.c("text"), op, fill=True)
            canvas.layer(vl2)
            if lab is not None:
                _blit_label(canvas, lab, q[0] + self.s(12), q[1], op)
        if self.lab_s is not None:
            _blit_label(canvas, self.lab_s, self.route[0][0], self.route[0][1] + self.s(34), op, "center")
        if self.lab_e is not None and k >= 0.98:
            _blit_label(canvas, self.lab_e, self.route[-1][0], self.route[-1][1] - self.s(30), op, "center")
        if self.note is not None:
            _blit_label(canvas, self.note, x1 - self.s(16), y1 - self.s(24), op, "right")


# =========================================================================== DXF plot
@register("dxf_plot", "cad_plot", "drawing")
class DxfPlot(Component):
    """DXF linework drawn progressively as neon strokes, fitted into a panel."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"path": None, "layers": None, "w": 0.9, "h": 0.42, "draw_dur": 2.2, "accent": "primary", "width": 1.6,
                "max_polylines": 4000}

    def prepare(self):
        ctx, p = self.ctx, self.p
        from engine.ingest import dxf_polylines
        data = dxf_polylines(p["path"], p["layers"]) if p["path"] else {"polylines": [], "extents": None}
        polys = data["polylines"][: p["max_polylines"]]
        bw, bh = p["w"] * ctx.W, p["h"] * ctx.H
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, bw, bh)
        self.box = (self.x - bw / 2, self.y - bh / 2, self.x + bw / 2, self.y + bh / 2)
        self.polys = []
        if polys:
            ex = data["extents"]
            sx = bw * 0.9 / max(1e-9, ex[2] - ex[0])
            sy = bh * 0.9 / max(1e-9, ex[3] - ex[1])
            s = min(sx, sy)
            cx, cy = (ex[0] + ex[2]) / 2, (ex[1] + ex[3]) / 2
            for pl in polys:
                self.polys.append([(self.x + (q[0] - cx) * s, self.y - (q[1] - cy) * s) for q in pl])
            self.polys.sort(key=lambda pl: (pl[0][1], pl[0][0]))
        self.panel = glass(ctx, bw, bh, border="dim", glow_s=0, fill_alpha=0.55)

    def draw(self, canvas, lt, env):
        p = self.p
        op = env.alpha * self.opacity
        canvas.sprite(self.panel, self.x, self.y, opacity=op)
        if not self.polys:
            return
        k = easing.progress(lt, 0.1, p["draw_dur"], "gentle")
        n = int(len(self.polys) * k)
        vl = VLayer(*self.box)
        col = self.c(p["accent"])
        w = self.ctx.s(p["width"])
        for pl in self.polys[:n]:
            vl.polyline(pl, col, 0.85 * op, w)
        if n < len(self.polys):
            pl = self.polys[n]
            frac = len(self.polys) * k - n
            vl.polyline(partial_path(pl, frac), self.c("text"), op, w * 1.4)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.35), glow_strength=0.5)


# =========================================================================== spec table
@register("spec_table", "tech_table", "ficha_tecnica")
class SpecTable(Component):
    """Technical spec rows (key | value) inside a glass card, rows typed in sequence."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"title": None, "rows": [["Dispositivo", "Sarjeta"], ["Declividade", "2%"]], "w": 860, "stagger": 0.18,
                "highlight": None, "accent": "primary"}

    def prepare(self):
        ctx, p = self.ctx, self.p
        self.w = self.s(p["w"])
        self.rh = self.s(76)
        n = len(p["rows"])
        title_h = self.s(80) if p["title"] else 0
        self.h = n * self.rh + title_h + self.s(40)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, self.h)
        self.card = glass(ctx, self.w, self.h, border=p["accent"], glow_s=0.35)
        fk = ctx.font("mono", 26 * self.scale)
        fv = ctx.font("heading", 38 * self.scale)
        self.rows = [(text_sprite(str(k).upper(), fk, self.c("muted"), ctx.tracking("label") * fk.size),
                      text_sprite(str(v), fit_font(self.theme, "heading", str(v), self.w * 0.5, fv.size)[0],
                                  self.c(p["accent"]) if p["highlight"] == i else self.c("text")))
                     for i, (k, v) in enumerate(p["rows"])]
        self.title = text_sprite(p["title"], ctx.font("heading", 44 * self.scale), self.c("text")) if p["title"] else None
        self.title_h = title_h

    def draw(self, canvas, lt, env):
        m = self.motion(env)
        x, y = self.x + m["dx"], self.y + m["dy"]
        canvas.sprite(self.card, x, y, scale=m["sc"], opacity=m["op"])
        x0, y0 = x - self.w / 2, y - self.h / 2
        pad = self.s(36)
        if self.title is not None:
            canvas.blit(self.title.img, x0 + pad - self.title.ax, y0 + self.s(64) - self.title.ay, opacity=m["op"])
        vl = VLayer(x0, y0, x0 + self.w, y0 + self.h)
        for i, (k, v) in enumerate(self.rows):
            e = easing.progress(lt, 0.15 + i * self.p["stagger"], 0.3, "smooth")
            if e <= 0:
                continue
            ry = y0 + self.title_h + self.s(20) + (i + 0.5) * self.rh
            if i:
                vl.line((x0 + pad, ry - self.rh / 2), (x0 + self.w - pad, ry - self.rh / 2), self.c("dim"), 0.5 * m["op"], 1)
            _blit_label(canvas, k, x0 + pad + (1 - e) * self.s(16), ry, m["op"] * e)
            _blit_label(canvas, v, x0 + self.w - pad, ry, m["op"] * e, "right")
        canvas.layer(vl)


# =========================================================================== callout
@register("callout", "leader", "annotation")
class Callout(Component):
    """Pulsing point + elbow leader line + label chip (annotate photos, drawings, sections)."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"point": [0.5, 0.5], "label_at": None, "text": "SARJETA", "accent": "primary", "size": 34}

    def prepare(self):
        ctx, p = self.ctx, self.p
        W, H = ctx.W, ctx.H
        self.pt = (p["point"][0] * W, p["point"][1] * H)
        la = p["label_at"] or [p["point"][0] + (0.18 if p["point"][0] < 0.5 else -0.18), p["point"][1] - 0.08]
        self.la = clamp_box_to_safe(ctx, la[0] * W, la[1] * H, self.s(300), self.s(70))
        f = ctx.font("heading", p["size"] * self.scale)
        self.t = text_sprite(str(p["text"]), f, self.c("text"))
        w, h = self.t.advance + self.s(44), f.size * 1.7
        self.chip = Sprite(card_image(w, h, h / 2, self.c("surface"), 0.85, self.c(p["accent"]), ctx.s(2.4)))
        self.pulse = radial_sprite(self.c(p["accent"]), self.s(40), 1.5)
        self.chip_w = w

    def draw(self, canvas, lt, env):
        op = (1 - env.pout) * self.opacity
        acc = self.c(self.p["accent"])
        e0 = easing.progress(lt, 0, 0.25, "back_out")
        ph = (lt * 1.3) % 1.0
        canvas.sprite(self.pulse, self.pt[0], self.pt[1], scale=0.3 + ph, opacity=(1 - ph) * op, blend="add")
        elbow = (self.la[0], self.pt[1]) if abs(self.la[1] - self.pt[1]) < self.s(30) else (self.pt[0] + (self.la[0] - self.pt[0]) * 0.35, self.la[1])
        path = [self.pt, elbow, (self.la[0], self.la[1])]
        e1 = easing.progress(lt, 0.1, 0.35, "smooth")
        xs, ys = [q[0] for q in path], [q[1] for q in path]
        vl = VLayer(min(xs) - 20, min(ys) - 20, max(xs) + 20, max(ys) + 20)
        vl.circle(self.pt, self.s(8) * max(0.01, e0), acc, op, fill=True)
        vl.polyline(partial_path(path, e1), acc, op, self.s(3))
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.7)
        e2 = easing.progress(lt, 0.35, 0.3, "back_out")
        if e2 > 0:
            side = 1 if self.la[0] >= self.pt[0] else -1
            cx = self.la[0] + side * self.chip_w / 2
            canvas.sprite(self.chip, cx, self.la[1], scale=max(0.01, e2), opacity=op)
            if e2 > 0.6:
                _blit_label(canvas, self.t, cx, self.la[1], op, "center")
