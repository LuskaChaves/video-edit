"""Photoreal 3D shot rendered by Blender/Cycles (engine/blender.py), composited as a layer + labels that follow the parts.

    {"component": "blender3d", "start": 12.0, "end": 18.0, "layer": 34,
     "props": {"model": "modelos/varanda.glb", "look": "fotoreal", "env": "studio", "focus": "laje_balanco",
               "highlight": "cabo_1,cabo_2", "highlight_at": 2.0, "labels": "cabo_1|Cordoalha|2.4",
               "section": "z:1:0.5", "section_at": 1.0, "az0": -35, "az1": 20, "el0": 22, "el1": 15},
     "reason": "o projeto real, fotorrealista, para o espectador reconhecer a varanda"}

props: look fotoreal | clay · env studio (papel + sombra, alfa) | sky (céu Nishita + sol, opaco) · background paper | sky ·
       az0/az1 el0/el1 zoom0/zoom1 · focus · highlight(+_at) · labels "nó|Texto|t;..." · section "eixo:de:até" (+_at/_dur) ·
       sun_elevation/sun_rotation (sky) · samples (padrão: 16 preview / 96 final) · y (centro vertical)
The render happens in stage_render (engine/blender.prerender_overlays), never inside the workers.
"""
from __future__ import annotations

import numpy as np

from components.base import register
from components.hyperframes_clip import HyperFramesClip
from engine.raster import F32, Sprite, VLayer, card_image, premult, rounded_rect_mask, text_sprite


@register("blender3d", "blender", "cycles", "photoreal", "fotorrealista")
class BlenderClip(HyperFramesClip):
    """Cycles shot (ProRes 4444 with alpha over the scene, or opaque sky) + tracked labels."""

    def defaults(self):
        return {"model": None, "_file": None, "_size": None, "_skip": False, "_labels": [], "labels": ""}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.reader = None
        self.skip = bool(p.get("_skip")) or not (p.get("_file") or p.get("model"))
        if self.skip:            # nothing to show (no model) -> transparent layer, never a crash mid-render
            return
        if not p.get("_file"):   # direct use (gallery/tests): render now at draft quality
            from engine.blender import render_shot
            r = render_shot(p, ctx.W, ctx.H, ctx.fps, self.dur, ctx.theme, "draft", say=lambda *_: None)
            p.update({"_file": str(r["file"]), "_labels": r["labels"]})
        self.size = (ctx.W, ctx.H)
        self.full, self.rate, self.card, self.ring, self.is_text = True, 1.0, None, None, False
        s = min(ctx.W, ctx.H) / 1080.0
        txt_rgb, bg_rgb, acc = ctx.color("text"), ctx.color("background"), ctx.color("primary")
        font = ctx.font("heading", 40)
        self.tags = []
        for L in p.get("_labels") or []:
            ts = text_sprite(str(L.get("text", "")).upper(), font, txt_rgb, ctx.s(-0.4))
            pw, ph = int(ts.img.shape[1] + 34 * s), int(ts.img.shape[0] + 14 * s)
            card = card_image(pw, ph, 10 * s, bg_rgb, 0.88, top_highlight=0.0)
            bar = premult(acc, np.ones((ph, max(2, int(6 * s))), F32))
            card[:, :bar.shape[1]] = bar + card[:, :bar.shape[1]] * (1 - bar[..., 3:4])
            x0, y0 = int(20 * s), (ph - ts.img.shape[0]) // 2
            reg = card[y0:y0 + ts.img.shape[0], x0:x0 + ts.img.shape[1]]
            reg[:] = ts.img[: reg.shape[0], : reg.shape[1]] + reg * (1 - ts.img[: reg.shape[0], : reg.shape[1], 3:4])
            self.tags.append({"spr": Sprite(np.clip(card, 0, 1), 0, 0), "xy": L.get("xy") or [], "t": float(L.get("t", 0.5)),
                              "w": pw, "h": ph})
        self.dot = Sprite(premult(acc, rounded_rect_mask(int(16 * s), int(16 * s), 8 * s)))
        self.line_rgb = txt_rgb

    def draw(self, canvas, lt, env):
        if self.skip:
            return
        super().draw(canvas, lt, env)
        if not self.tags:
            return
        W, H = self.ctx.W, self.ctx.H
        s = min(W, H) / 1080.0
        n = int(round(lt * self.ctx.fps))
        vl = VLayer(0, 0, W, H)
        drawn = []
        for i, T in enumerate(self.tags):
            if not T["xy"]:
                continue
            a = min(1.0, max(0.0, (lt - T["t"]) / 0.5))
            a = a * a * (3 - 2 * a)
            if a <= 0:
                continue
            x, y = T["xy"][min(n, len(T["xy"]) - 1)]
            px, py = x * W, y * H
            lx = px + (60 * s if i % 2 == 0 else -T["w"] - 40 * s)
            lx = min(max(lx, 0.06 * W), 0.87 * W - T["w"])
            ly = py - (170 + 150 * i) * s
            vl.line((px, py), (lx + 18 * s, ly + T["h"]), self.line_rgb, 0.9 * a, max(1.5, 2.4 * s))
            drawn.append((T, lx, ly + (1 - a) * 18 * s, a, px, py))
        canvas.layer(vl)
        for T, lx, ly, a, px, py in drawn:
            canvas.sprite(self.dot, px, py, opacity=a)
            canvas.sprite(T["spr"], lx, ly, opacity=a)
