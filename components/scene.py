"""`custom` — declarative keyframe DSL so the director can author bespoke animations in the plan.

This is the extensibility valve: when no preset component expresses an idea ("fila de pedidos
chegando", "caminhões entrando na balança"), Claude describes elements + keyframes in JSON:

{"component": "custom", "start": 12.0, "end": 16.0, "props": {"elements": [
   {"id": "q1", "type": "card", "x": 1.2, "y": 0.45, "w": 0.22, "h": 0.07, "text": "#101",
    "keys": [{"t": 0.0, "x": 1.2, "opacity": 0}, {"t": 0.5, "x": 0.62, "opacity": 1, "ease": "smooth"}]},
   {"type": "line", "x": 0.1, "y": 0.52, "to": [0.9, 0.52], "stroke": "primary",
    "keys": [{"t": 0, "progress": 0}, {"t": 0.6, "progress": 1}]},
   {"type": "text", "x": 0.5, "y": 0.3, "text": "FILA", "size": 90, "role": "display", "color": "primary", "glow": 1}
]}}

Element types: card | rect | circle | ring | dot | line | arrow | text | chip | image
Animatable (via keys): x, y, scale, rotation, opacity, progress (lines/rings), w, h
Coordinates are frame fractions; sizes w/h are fractions of frame width/height; `size` is px@1080.
"""
from __future__ import annotations

import math

import numpy as np

from components.base import Component, register
from engine import easing
from engine.raster import Sprite, VLayer, card_image, glow, partial_path, text_sprite

ANIM = ("x", "y", "scale", "rotation", "opacity", "progress", "w", "h")


def _val(el: dict, prop: str, lt: float, default):
    keys = [k for k in el.get("keys", []) if prop in k]
    base = el.get(prop, default)
    if not keys:
        return base
    keys = sorted(keys, key=lambda k: k["t"])
    pts = [(k["t"], k[prop]) for k in keys]
    eases = [k.get("ease", "smooth") for k in keys[1:]]
    if lt <= pts[0][0]:
        return pts[0][1]
    return easing.keyframes(lt, pts, "smooth", eases)


@register("custom", "keyframes", "scene_dsl")
class Custom(Component):
    """Declarative elements + keyframes authored in the edit plan (bespoke animations)."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"elements": []}

    def prepare(self):
        ctx = self.ctx
        self.sprites = {}
        for i, el in enumerate(self.p["elements"]):
            el.setdefault("id", f"el{i}")
            t = el.get("type", "card")
            if t in ("card", "rect", "chip"):
                w = el.get("w", 0.3) * ctx.W
                h = el.get("h", 0.08) * ctx.H
                r = h / 2 if t == "chip" else ctx.s(el.get("radius", 22))
                fill = ctx.color(el.get("fill", "surface"))
                img = card_image(w, h, r, fill, el.get("fill_alpha", 0.85), ctx.color(el.get("stroke", "primary")),
                                 ctx.s(el.get("width", 2.5)))
                if el.get("glow", 0.4) and ctx.glow_on():
                    img, _ = glow(img, ctx.glow_layers(0.5), ctx.color(el.get("stroke", "primary")), el.get("glow", 0.4))
                spr = Sprite(img)
                txt = None
                if el.get("text"):
                    f = ctx.font(el.get("role", "heading"), el.get("size", 40))
                    txt = text_sprite(str(el["text"]), f, ctx.color(el.get("color", "text")))
                self.sprites[el["id"]] = (spr, txt)
            elif t == "text":
                f = ctx.font(el.get("role", "heading"), el.get("size", 60))
                col = ctx.color(el.get("color", "text"))
                g = el.get("glow", 0)
                spr = text_sprite(str(el.get("text", "")), f, col, glow_color=col if g else None,
                                  glow_strength=g if ctx.glow_on() else 0, glow_layers=ctx.glow_layers())
                spr.ax += spr.advance / 2
                self.sprites[el["id"]] = (spr, None)
            elif t == "image" and el.get("path"):
                # PNG com transparência (cartões, etiquetas prontas) mantém o alfa; o resto entra opaco.
                import cv2
                raw = cv2.imdecode(np.fromfile(el["path"], np.uint8), cv2.IMREAD_UNCHANGED)
                if raw is None:
                    raise FileNotFoundError(el["path"])
                if raw.ndim == 2:
                    raw = cv2.cvtColor(raw, cv2.COLOR_GRAY2BGR)
                w = int(el.get("w", 0.5) * ctx.W)
                h = int(el["h"] * ctx.H) if el.get("h") else int(w * raw.shape[0] / raw.shape[1])
                raw = cv2.resize(raw, (w, h), interpolation=cv2.INTER_AREA)
                img = np.ones((h, w, 4), np.float32)
                if raw.shape[2] == 4:
                    a = raw[..., 3:4].astype(np.float32) / 255.0
                    img[..., :3] = cv2.cvtColor(raw[..., :3], cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0 * a
                    img[..., 3:4] = a
                else:
                    img[..., :3] = cv2.cvtColor(raw, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
                self.sprites[el["id"]] = (Sprite(img), None)

    def draw(self, canvas, lt, env):
        ctx = self.ctx
        fade = 1 - env.pout
        for el in self.p["elements"]:
            t = el.get("type", "card")
            x = _val(el, "x", lt, 0.5) * ctx.W
            y = _val(el, "y", lt, 0.5) * ctx.H
            sc = _val(el, "scale", lt, 1.0)
            rot = _val(el, "rotation", lt, 0.0)
            op = _val(el, "opacity", lt, 1.0) * fade * self.opacity
            if op <= 0.003:
                continue
            col = ctx.color(el.get("stroke", el.get("color", "primary")))
            if t in ("card", "rect", "chip", "image"):
                spr, txt = self.sprites.get(el["id"], (None, None))
                if spr is None:
                    continue
                canvas.sprite(spr, x, y, scale=sc, rot=rot, opacity=op)
                if txt is not None:
                    canvas.blit(txt.img, x - txt.advance / 2 - txt.ax, y + txt.ascent * 0.36 - txt.ay, opacity=op)
            elif t == "text":
                spr, _ = self.sprites[el["id"]]
                canvas.sprite(spr, x, y + spr.ascent * 0.36, scale=sc, rot=rot, opacity=op)
            elif t in ("circle", "ring", "dot"):
                r = ctx.s(el.get("r", 40)) * sc
                prog = _val(el, "progress", lt, 1.0)
                vl = VLayer(x - r - 10, y - r - 10, x + r + 10, y + r + 10)
                if t == "dot":
                    vl.circle((x, y), r, col, op, fill=True)
                elif t == "circle" and el.get("fill"):
                    vl.circle((x, y), r, ctx.color(el["fill"]), op * el.get("fill_alpha", 0.6), fill=True)
                    vl.arc((x, y), r, -90, -90 + 360 * prog, col, op, ctx.s(el.get("width", 3)))
                else:
                    vl.arc((x, y), r, -90, -90 + 360 * prog, col, op, ctx.s(el.get("width", 3)))
                canvas.layer(vl, glow_layers=ctx.glow_layers(0.5), glow_strength=el.get("glow", 0.6))
            elif t in ("line", "arrow"):
                to = el.get("to", [el.get("x", 0.5) + 0.2, el.get("y", 0.5)])
                p1 = (to[0] * ctx.W, to[1] * ctx.H)
                prog = _val(el, "progress", lt, 1.0)
                pts = [(x, y), p1]
                sub = partial_path(pts, prog)
                pad = ctx.s(40)
                vl = VLayer(min(x, p1[0]) - pad, min(y, p1[1]) - pad, max(x, p1[0]) + pad, max(y, p1[1]) + pad)
                w = ctx.s(el.get("width", 4))
                if len(sub) >= 2:
                    vl.polyline(sub, col, op, w)
                    if t == "arrow":
                        tip, prev = sub[-1], sub[0]
                        ang = math.atan2(tip[1] - prev[1], tip[0] - prev[0])
                        s = ctx.s(24)
                        for sg in (-1, 1):
                            vl.line(tip, (tip[0] - s * math.cos(ang + sg * 0.5), tip[1] - s * math.sin(ang + sg * 0.5)), col, op, w)
                canvas.layer(vl, glow_layers=ctx.glow_layers(0.5), glow_strength=el.get("glow", 0.7))
