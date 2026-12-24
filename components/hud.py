"""HUD / interface elements (the 'screen' language of the reference).

hud_frame     corner marks + scene id ("MOTION / 003") + live REC timecode + context/metric labels.
              Accepts `scenes`: [{start, end, scene, context, metric, chapter}] so a single global
              overlay re-labels itself per scene with a type-on change.
target        concentric rings, rotating dashed ring, ticks, focus brackets, coordinate readout
radar         sweeping radar with blips
data_readout  stacked 'KEY · value' monospace lines with ticking numbers
chapter_bar   "03 / 11 · GRAVO" chapter progress strip (explainer structure)
"""
from __future__ import annotations

import math

import numpy as np

from components.base import Component, angle_point, register
from engine import easing
from engine.raster import F32, Sprite, VLayer, glow, premult, text_sprite


class _TextCache:
    def __init__(self, ctx, role="mono", size=22, color="muted", tracking_token="label"):
        self.ctx = ctx
        self.font = ctx.font(role, size)
        self.size_px = size * ctx.px
        self.trk = ctx.tracking(tracking_token) * self.size_px
        self.rgb = ctx.color(color)
        self.cache = {}

    def get(self, text: str, rgb=None):
        key = (text, rgb)
        if key not in self.cache:
            if len(self.cache) > 256:
                self.cache.clear()
            self.cache[key] = text_sprite(text, self.font, rgb or self.rgb, self.trk)
        return self.cache[key]


def _typed(text: str, p: float) -> str:
    n = int(len(text) * easing.clamp01(p) + 0.999)
    return text[:n]


@register("hud_frame", "hud")
class HudFrame(Component):
    """Corner marks + scene id + REC timecode + context/metric labels; re-labels per scene."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        hud = self.theme.get("hud", {})
        return {"scene": None, "context": "", "metric": "", "chapter": None, "scenes": [],
                "label": hud.get("scene_label", "MOTION"), "timecode": hud.get("show_timecode", True),
                "corners": hud.get("corner_marks", True), "opacity": hud.get("opacity", 0.72), "inset": 0.0,
                "color": "muted", "accent": "primary", "timecode_offset": 0.0}

    def prepare(self):
        ctx = self.ctx
        self.tc = _TextCache(ctx, "mono", ctx.size("label") * 0.95, self.p["color"])
        x0, y0, x1, y1 = ctx.safe
        ins = ctx.s(14)
        self.rect = (x0 - ins, y0 - ins * 2.5, x1 + ins, y1 + ins)
        self.mark = ctx.s(22)
        m = self.mark * 0.45
        vl = VLayer(-m - 3, -m - 3, m + 3, m + 3)
        vl.line((-m, 0), (m, 0), self.c(self.p["color"]), 0.8, ctx.s(2))
        vl.line((0, -m), (0, m), self.c(self.p["color"]), 0.8, ctx.s(2))
        self.cross = Sprite(vl.float_img())
        scenes = self.p["scenes"] or [{"start": self.start, "end": self.end, "scene": self.p["scene"] or 1,
                                       "context": self.p["context"], "metric": self.p["metric"],
                                       "chapter": self.p["chapter"]}]
        self.scenes = sorted(scenes, key=lambda s: s["start"])

    def _scene_at(self, t):
        cur = self.scenes[0]
        for s in self.scenes:
            if s["start"] <= t:
                cur = s
        return cur

    def draw(self, canvas, lt, env):
        p, ctx = self.p, self.ctx
        t = self.start + lt
        op = env.alpha * p["opacity"] * self.opacity
        if op <= 0.01:
            return
        x0, y0, x1, y1 = self.rect
        sc = self._scene_at(t)
        since = t - sc["start"]
        type_p = since / 0.35
        if p["corners"]:
            for (cx, cy) in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
                canvas.sprite(self.cross, cx, cy, opacity=op)
        pad = ctx.s(30)
        ty = y0 + pad
        by = y1 - pad * 0.6
        scene_id = sc.get("scene")
        if scene_id is not None:
            label = scene_id if isinstance(scene_id, str) else f"{p['label']} / {int(scene_id):03d}"
            spr = self.tc.get(_typed(label, type_p))
            canvas.blit(spr.img, x0 + pad - spr.ax, ty - spr.ay + self.tc.size_px * 0.4, opacity=op)
        if sc.get("chapter"):
            spr = self.tc.get(_typed(str(sc["chapter"]), type_p))
            canvas.blit(spr.img, x1 - pad - spr.advance - spr.ax, ty - spr.ay + self.tc.size_px * 0.4, opacity=op)
        elif p["timecode"]:
            tt = max(0.0, t + p["timecode_offset"])
            fr = int((tt % 1) * ctx.fps)
            txt = f"REC  {int(tt // 3600):02d}:{int(tt // 60 % 60):02d}:{int(tt % 60):02d}:{fr:02d}"
            spr = self.tc.get(txt)
            canvas.blit(spr.img, x1 - pad - spr.advance - spr.ax, ty - spr.ay + self.tc.size_px * 0.4, opacity=op)
            r = self.tc.size_px * 0.28
            if int(t * 1.6) % 2 == 0:
                vl = VLayer(x1 - pad - spr.advance - r * 5, ty - r * 2, x1 - pad - spr.advance, ty + r * 2)
                vl.circle((x1 - pad - spr.advance - r * 2.5, ty + self.tc.size_px * 0.05), r, self.c("negative"), 0.9, fill=True)
                canvas.layer(vl, opacity=op)
        if sc.get("context"):
            spr = self.tc.get(_typed(str(sc["context"]).upper(), type_p))
            canvas.blit(spr.img, x0 + pad - spr.ax, by - spr.ay, opacity=op)
        if sc.get("metric"):
            spr = self.tc.get(_typed(str(sc["metric"]).upper(), type_p))
            canvas.blit(spr.img, x1 - pad - spr.advance - spr.ax, by - spr.ay, opacity=op)


@register("target", "crosshair", "reticle")
class Target(Component):
    """Concentric rings + rotating dashed ring + ticks + focus brackets + coordinates (reference 'detalhe' scene)."""
    default_in = "scale"
    default_out = "fade"

    def defaults(self):
        return {"radius": 260, "label": "1 PX", "coords": True, "rings": 3, "color": "primary", "rotate": 18.0,
                "ticks": 24, "brackets": True, "core": True}

    def prepare(self):
        self.R = self.s(self.p["radius"])
        self.tc = _TextCache(self.ctx, "mono", 20 * self.scale, "text")
        r = self.R * 0.09
        core = np.zeros((int(r * 6), int(r * 6)), F32)
        yy, xx = np.mgrid[0:core.shape[0], 0:core.shape[1]]
        d = np.sqrt((xx - core.shape[1] / 2) ** 2 + (yy - core.shape[0] / 2) ** 2) / r
        a = np.clip(1.2 - d, 0, 1) ** 1.2 + np.exp(-d * d * 0.4) * 0.6
        img = premult(self.c(self.p["color"]), np.clip(a, 0, 1))
        img[..., :3] += np.clip(1 - d, 0, 1)[..., None] ** 2 * 0.7
        self.core = Sprite(np.clip(img, 0, 1))

    def draw(self, canvas, lt, env):
        p, ctx = self.p, self.ctx
        m = self.motion(env)
        cx, cy = self.x + m["dx"], self.y + m["dy"]
        R = self.R * m["sc"]
        col = self.c(p["color"])
        op = m["op"]
        vl = VLayer(cx - R * 1.35, cy - R * 1.35, cx + R * 1.35, cy + R * 1.35)
        w = ctx.s(2.2)
        for i in range(p["rings"]):
            e = self.stagger_p(lt, i, 0.08, dur=0.55)
            rr = R * (0.35 + 0.65 * (i + 1) / p["rings"]) * (0.6 + 0.4 * e)
            vl.arc((cx, cy), rr, -90, -90 + 360 * e, col, 0.55 * op * (1 - i * 0.15), w)
        rot = lt * p["rotate"]
        rd = R * 0.62
        for k in range(36):
            if k % 3 == 0:
                continue
            a0 = rot + k * 10
            vl.arc((cx, cy), rd, a0, a0 + 6, col, 0.75 * op, w * 1.2)
        tick_e = self.stagger_p(lt, 0, 0, dur=0.7, delay=0.15)
        for k in range(p["ticks"]):
            a = k * 360 / p["ticks"] - rot * 0.5
            p0 = angle_point((cx, cy), R * 1.08, a)
            p1 = angle_point((cx, cy), R * (1.08 + 0.06 * (2 if k % 6 == 0 else 1)), a)
            vl.line(p0, p1, self.c("text"), 0.5 * op * tick_e, w * 0.8)
        vl.line((cx - R * 1.3, cy), (cx - R * 0.15, cy), col, 0.35 * op, w * 0.7)
        vl.line((cx + R * 0.15, cy), (cx + R * 1.3, cy), col, 0.35 * op, w * 0.7)
        if p["brackets"]:
            b = R * 0.2
            e = easing.progress(lt, 0.2, 0.45, "smooth")
            bb = b * (1.8 - 0.8 * e)
            L = b * 0.45
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                px, py = cx + sx * bb, cy + sy * bb
                vl.line((px, py), (px - sx * L, py), self.c("text"), 0.9 * op * e, w * 1.3)
                vl.line((px, py), (px, py - sy * L), self.c("text"), 0.9 * op * e, w * 1.3)
        canvas.layer(vl, glow_layers=ctx.glow_layers(0.6), glow_strength=self.theme["glow"].get("ui", 0.7))
        if p["core"]:
            pulse = 1 + 0.12 * math.sin(lt * 5)
            canvas.sprite(self.core, cx, cy, scale=pulse * m["sc"], opacity=op, blend="add")
        if p["coords"] and lt > 0.3:
            e = easing.progress(lt, 0.3, 0.3, "smooth")
            spr = self.tc.get(f"X {int(cx):04d}  Y {int(cy):04d}")
            canvas.blit(spr.img, cx + R * 0.28 - spr.ax, cy + R * 0.32 - spr.ay, opacity=op * e)
            if p["label"]:
                spr = self.tc.get(str(p["label"]))
                canvas.blit(spr.img, cx - R * 0.3 - spr.advance - spr.ax, cy - R * 0.26 - spr.ay, opacity=op * e)


@register("radar", "radar_sweep")
class Radar(Component):
    """Radar sweep with fading wedge and blips."""
    default_in = "scale"

    def defaults(self):
        return {"radius": 240, "speed": 120.0, "blips": 5, "color": "primary"}

    def prepare(self):
        rng = np.random.default_rng(self.ctx.seed + 11)
        self.blips = [(rng.uniform(0, 360), rng.uniform(0.25, 0.92)) for _ in range(self.p["blips"])]
        self.R = self.s(self.p["radius"])

    def draw(self, canvas, lt, env):
        m = self.motion(env)
        cx, cy, R = self.x, self.y, self.R * m["sc"]
        col = self.c(self.p["color"])
        ang = (lt * self.p["speed"]) % 360
        vl = VLayer(cx - R - 4, cy - R - 4, cx + R + 4, cy + R + 4)
        for f in (0.33, 0.66, 1.0):
            vl.circle((cx, cy), R * f, col, 0.35 * m["op"], self.ctx.s(1.6))
        for k in range(18):
            a = ang - k * 2.2
            vl.line((cx, cy), angle_point((cx, cy), R, a), col, (1 - k / 18) ** 2 * 0.5 * m["op"], self.ctx.s(3))
        for (ba, br) in self.blips:
            d = (ang - ba) % 360
            if d < 200:
                vl.circle(angle_point((cx, cy), R * br, ba), self.ctx.s(6), col, (1 - d / 200) * m["op"], fill=True)
        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.8)


@register("data_readout", "readout")
class DataReadout(Component):
    """Stacked monospace 'KEY · value' lines; numeric values tick up to their target."""
    is_text = True
    default_in = "fade"

    def defaults(self):
        return {"lines": [["MODELO", "tech-motion"], ["FPS", 30], ["FRAMES", 1800]], "size": 24, "align": "left",
                "key_color": "muted", "value_color": "primary", "stagger": 0.12}

    def prepare(self):
        self.tk = _TextCache(self.ctx, "mono", self.p["size"] * self.scale, self.p["key_color"])
        self.tv = _TextCache(self.ctx, "mono", self.p["size"] * self.scale, self.p["value_color"])
        self.lh = self.tk.size_px * 1.6
        self.kw = max(self.tk.get(str(k).upper()).advance for k, _ in self.p["lines"]) + self.tk.size_px * 1.2

    def draw(self, canvas, lt, env):
        n = len(self.p["lines"])
        y0 = self.y - n * self.lh / 2
        x0 = self.x - (self.kw + self.tk.size_px * 8) / 2
        for i, (k, v) in enumerate(self.p["lines"]):
            e = self.stagger_p(lt, i, self.p["stagger"], dur=0.3)
            if e <= 0:
                continue
            op = e * (1 - env.pout) * self.opacity
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                prog = easing.progress(lt, i * self.p["stagger"], 0.9, "expo_out")
                val = f"{int(round(v * prog))}" if float(v).is_integer() else f"{v * prog:.1f}"
            else:
                val = _typed(str(v), e * 1.3)
            sk = self.tk.get(str(k).upper())
            sv = self.tv.get(val)
            y = y0 + i * self.lh
            canvas.blit(sk.img, x0 - sk.ax, y - sk.ay, opacity=op)
            canvas.blit(sv.img, x0 + self.kw - sv.ax, y - sv.ay, opacity=op)


@register("chapter_bar", "chapters")
class ChapterBar(Component):
    """Chapter progress strip: segmented bar + 'NN / TT · NAME' (explainer structure)."""
    is_text = True
    default_in = "fade"
    default_anchor = "top"

    def defaults(self):
        return {"chapters": [], "width": 0.86, "color": "primary"}

    def prepare(self):
        self.tc = _TextCache(self.ctx, "mono", self.ctx.size("label"), "text")
        self.y = self.ctx.safe[1] + self.ctx.s(24)

    def draw(self, canvas, lt, env):
        ch = self.p["chapters"]
        if not ch:
            return
        t = self.start + lt
        idx = max([i for i, c in enumerate(ch) if c["start"] <= t] or [0])
        n = len(ch)
        W = self.ctx.safe_w * self.p["width"]
        x0 = self.ctx.safe_cx - W / 2
        gap = self.ctx.s(6)
        seg = (W - gap * (n - 1)) / n
        vl = VLayer(x0 - 2, self.y - 6, x0 + W + 2, self.y + 6)
        for i in range(n):
            a = 0.9 if i < idx else (0.25 if i > idx else 0.9)
            xa = x0 + i * (seg + gap)
            fill = 1.0
            if i == idx:
                c = ch[i]
                fill = easing.clamp01((t - c["start"]) / max(0.1, c.get("end", c["start"] + 3) - c["start"]))
                vl.line((xa, self.y), (xa + seg, self.y), self.c("dim"), 0.5, self.ctx.s(4))
            vl.line((xa, self.y), (xa + seg * fill, self.y), self.c(self.p["color"]) if i <= idx else self.c("dim"), a,
                    self.ctx.s(4))
        op = env.alpha * self.opacity
        canvas.layer(vl, opacity=op)
        label = f"{idx + 1:02d} / {n:02d} · {str(ch[idx].get('name', '')).upper()}"
        spr = self.tc.get(_typed(label, (t - ch[idx]['start']) / 0.35))
        canvas.blit(spr.img, self.ctx.safe_cx - spr.advance / 2 - spr.ax, self.y + self.ctx.s(34) - spr.ay, opacity=op)


@register("waveform", "audio_wave", "voice_wave")
class Waveform(Component):
    """Audio-style waveform bars (voice / signal), with a playhead and optional live 'speaking' energy."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"bars": 56, "w": 0.86, "h": 0.09, "color": "primary", "playhead": True, "label": None, "speed": 1.0}

    def prepare(self):
        rng = np.random.default_rng(self.ctx.seed + 17)
        n = self.p["bars"]
        base = np.abs(np.sin(np.linspace(0, 9, n))) * 0.6 + rng.uniform(0.1, 0.45, n)
        self.base = np.clip(base / base.max(), 0.08, 1.0)
        self.ph = rng.uniform(0, 6.28, n)
        self.tc = _TextCache(self.ctx, "mono", 20 * self.scale, "muted") if self.p["label"] else None

    def draw(self, canvas, lt, env):
        p, ctx = self.p, self.ctx
        W, H = ctx.W * p["w"], ctx.H * p["h"]
        x0 = self.x - W / 2
        n = len(self.base)
        bw = W / n
        op = env.alpha * self.opacity
        vl = VLayer(x0 - 4, self.y - H, x0 + W + 4, self.y + H)
        col = self.c(p["color"])
        head = (lt * 0.25 * p["speed"]) % 1.0
        for i in range(n):
            e = easing.progress(lt, i * 0.008, 0.35, "smooth")
            amp = self.base[i] * (0.65 + 0.35 * math.sin(lt * 9 * p["speed"] + self.ph[i])) * e
            hh = max(self.s(2), H * 0.5 * amp)
            cx = x0 + (i + 0.5) * bw
            played = i / n <= head
            vl.line((cx, self.y - hh), (cx, self.y + hh), col if played else self.c("dim"), op, max(1.0, bw * 0.5))
        if p["playhead"]:
            px = x0 + W * head
            vl.line((px, self.y - H * 0.75), (px, self.y + H * 0.75), self.c("text"), op, self.s(2))
        canvas.layer(vl, glow_layers=ctx.glow_layers(0.4), glow_strength=0.6)
        if self.tc is not None:
            s = self.tc.get(str(p["label"]).upper())
            canvas.blit(s.img, x0 - s.ax, self.y - H * 0.9 - s.ay, opacity=op)


@register("sine_wave", "wave", "signal")
class SineWave(Component):
    """Flowing sine/signal lines (frequency, flow, water level) — layered, phase-shifted, glowing."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"w": 0.9, "amp": 0.03, "cycles": 2.5, "lines": 3, "speed": 1.2, "color": "primary"}

    def draw(self, canvas, lt, env):
        p, ctx = self.p, self.ctx
        W, A = ctx.W * p["w"], ctx.H * p["amp"]
        x0 = self.x - W / 2
        vl = VLayer(x0 - 4, self.y - A * 2, x0 + W + 4, self.y + A * 2)
        reveal = easing.progress(lt, 0, 0.6, "smooth")
        for k in range(p["lines"]):
            pts = []
            for i in range(90):
                f = i / 89
                if f > reveal:
                    break
                ang = f * p["cycles"] * 2 * math.pi - lt * p["speed"] * 2 * math.pi + k * 0.7
                pts.append((x0 + W * f, self.y + A * (1 - 0.25 * k) * math.sin(ang)))
            vl.polyline(pts, self.c(p["color"]), env.alpha * self.opacity * (1 - 0.28 * k), self.s(3 - k * 0.6))
        canvas.layer(vl, glow_layers=ctx.glow_layers(0.5), glow_strength=0.7)
