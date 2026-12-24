"""Cards & interface components (glass UI on dark).

hud_card      glass card: mono label, title/body, index number, glowing border
data_card     big value (count-up) + label + optional sparkline + delta chip
steps         "São três etapas" -> 01 / 02 / 03 rows appearing in sequence, active row lit
card_row      grid of small cards loading one by one + "CARREGADAS · n/N" counter
code_block    editor panel: tab, line numbers, syntax colors, typed lines, current-line band
prompt_box    chat/prompt input with glowing border, typed text, send button pulse
chip          pill tag (tool names, concepts)
media_card    image/video (B-roll, photo, screenshot) inside a glass card, optional tilt
before_after  ANTES (dim, negative accent) vs DEPOIS (lit, primary) with an arrow
checklist     items with checkboxes that tick in sequence
cta           call to action: "Comenta" + glowing KEYWORD chip + comment box typing it
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from components.base import Component, clamp_box_to_safe, register
from engine import easing
from engine.raster import (F32, Sprite, VLayer, card_image, fit_font, glow, partial_path, premult, reveal,
                           rounded_rect_mask, text_sprite)


def wrap_lines(text: str, font, max_w: float, max_lines: int = 3) -> list[str]:
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        t = f"{cur} {w}" if cur else w
        if cur and font.getlength(t) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,") + "…"
    return lines


def glass(ctx, w, h, radius=None, border="primary", border_alpha=0.9, fill_alpha=None, glow_s=None, border_w=2.4):
    th = ctx.theme
    img = card_image(w, h, radius if radius is not None else ctx.s(th["spacing"]["radius"]["card"]),
                     ctx.color("surface"), fill_alpha if fill_alpha is not None else th["colors"].get("surface_alpha", 0.74),
                     ctx.color(border) if border else None, ctx.s(border_w), border_alpha)
    pg = 0
    gs = th["glow"].get("ui", 0.7) * 0.5 if glow_s is None else glow_s
    if ctx.glow_on() and border and gs > 0:
        img, pg = glow(img, ctx.glow_layers(0.5), ctx.color(border), gs)
    return Sprite(img)


def runs_sprite(runs: list[tuple[str, tuple]], font, pad: int = 2) -> Sprite:
    """Render colored text runs on one line (monospace-friendly). Anchor (left, baseline)."""
    asc, desc = font.getmetrics()
    W = int(sum(font.getlength(t) for t, _ in runs)) + 2 * pad + 2
    H = asc + desc + 2 * pad
    im = Image.new("RGBA", (max(1, W), max(1, H)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = pad
    for t, c in runs:
        d.text((x, pad + asc), t, font=font, fill=tuple(int(v * 255) for v in c) + (255,), anchor="ls")
        x += font.getlength(t)
    arr = np.asarray(im, dtype=F32) / 255.0
    img = arr.copy()
    img[..., :3] *= arr[..., 3:4]
    return Sprite(img, pad, pad + asc)


# =========================================================================== hud card
@register("hud_card", "card", "info_card")
class HudCard(Component):
    """Glass card with mono label, title/body, index and glowing border."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"label": "", "title": "", "body": "", "index": None, "w": 760, "h": None, "accent": "primary",
                "title_size": 58, "body_size": 34, "align": "left", "tilt": 0.0}

    def prepare(self):
        p, ctx = self.p, self.ctx
        w = self.s(p["w"])
        pad = self.s(34)
        self.items = []
        y = pad
        mono = ctx.font("mono", ctx.size("label") * self.scale)
        if p["label"]:
            spr = text_sprite(str(p["label"]).upper(), mono, self.c(p["accent"]), ctx.tracking("label") * mono.size)
            self.items.append((spr, pad, y + mono.size))
            y += mono.size * 2.0
        if p["title"]:
            f = ctx.font("heading", p["title_size"] * self.scale)
            for line in wrap_lines(p["title"], f, w - 2 * pad, 2):
                spr = text_sprite(line, f, self.c("text"))
                y += f.size * 1.0
                self.items.append((spr, pad, y))
                y += f.size * 0.18
        if p["body"]:
            f = ctx.font("body", p["body_size"] * self.scale)
            y += f.size * 0.3
            for line in wrap_lines(p["body"], f, w - 2 * pad, 3):
                y += f.size * 1.05
                self.items.append((text_sprite(line, f, self.c("muted")), pad, y))
                y += f.size * 0.2
        h = self.s(p["h"]) if p["h"] else y + pad
        if p["index"] is not None:
            spr = text_sprite(f"{p['index']:02d}" if isinstance(p["index"], int) else str(p["index"]), mono, self.c("muted"))
            self.items.append((spr, w - pad - spr.advance, pad + mono.size))
        self.card = glass(ctx, w, h, border=p["accent"])
        self.w, self.h = w, h
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, w, h)

    def draw(self, canvas, lt, env):
        m = self.motion(env)
        x, y = self.x + m["dx"], self.y + m["dy"]
        canvas.sprite(self.card, x, y, scale=m["sc"], opacity=m["op"], rot=self.p["tilt"])
        x0, y0 = x - self.w / 2, y - self.h / 2
        for i, (spr, ox, oy) in enumerate(self.items):
            e = self.stagger_p(lt, i, 0.07, dur=0.35, delay=0.1)
            canvas.blit(spr.img, x0 + ox - spr.ax, y0 + oy - spr.ay + (1 - e) * self.s(14), opacity=m["op"] * e)


# =========================================================================== data card
@register("data_card", "stat", "kpi")
class DataCard(Component):
    """Big number that counts up + label + optional sparkline and delta chip."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"value": 0, "prefix": "", "suffix": "", "decimals": None, "label": "", "spark": None, "delta": None,
                "w": 700, "h": 360, "accent": "primary", "count_dur": 1.1, "value_size": 150, "card": True}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.w, self.h = self.s(p["w"]), self.s(p["h"])
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, self.h)
        self.card = glass(ctx, self.w, self.h, border=p["accent"]) if p["card"] else None
        self.vfont = ctx.font("display", p["value_size"] * self.scale)
        mono = ctx.font("mono", ctx.size("label") * 1.1 * self.scale)
        self.lab = text_sprite(str(p["label"]).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size)
        try:
            self.val = float(str(p["value"]).replace(",", "."))
            self.numeric = True
        except ValueError:
            self.numeric = False
        dec = p["decimals"]
        if dec is None:
            dec = 0 if (self.numeric and float(self.val).is_integer()) else 1
        self.dec = dec
        self.cache = {}
        self.delta = None
        if p["delta"]:
            f = ctx.font("heading", 34 * self.scale)
            pos = not str(p["delta"]).strip().startswith("-")
            col = self.c("primary" if pos else "negative")
            t = text_sprite(str(p["delta"]), f, col)
            chip = card_image(t.advance + self.s(36), self.s(56), self.s(28), tuple(c * 0.2 for c in col), 0.9, col,
                              ctx.s(2))
            self.delta = (Sprite(chip), t)

    def _vspr(self, txt):
        if txt not in self.cache:
            if len(self.cache) > 128:
                self.cache.clear()
            col = self.c(self.p["accent"])
            self.cache[txt] = text_sprite(txt, self.vfont, self.c("text"), gradient=(self.c("text"), col),
                                          glow_color=col, glow_strength=0.6 if self.ctx.glow_on() else 0,
                                          glow_layers=self.ctx.glow_layers())
        return self.cache[txt]

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        x, y = self.x + m["dx"], self.y + m["dy"]
        x0, y0 = x - self.w / 2, y - self.h / 2
        if self.card is not None:
            canvas.sprite(self.card, x, y, scale=m["sc"], opacity=m["op"])
        pad = self.s(40)
        if self.numeric:
            k = easing.progress(lt, 0.15, p["count_dur"], "expo_out")
            v = self.val * k
            s = f"{v:,.{self.dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
            txt = f"{p['prefix']}{s}{p['suffix']}"
        else:
            txt = f"{p['prefix']}{p['value']}{p['suffix']}"
        spr = self._vspr(txt)
        canvas.blit(spr.img, x0 + pad - spr.ax, y0 + self.h * 0.56 - spr.ay, opacity=m["op"])
        e = easing.progress(lt, 0.25, 0.35, "smooth")
        canvas.blit(self.lab.img, x0 + pad - self.lab.ax, y0 + pad + self.lab.ascent - self.lab.ay, opacity=m["op"] * e)
        if p["spark"]:
            vals = np.array(p["spark"], F32)
            vals = (vals - vals.min()) / (np.ptp(vals) + 1e-6)
            sx0, sx1 = x0 + pad, x0 + self.w - pad
            sy0, sy1 = y0 + self.h * 0.7, y0 + self.h - pad * 0.7
            pts = [(sx0 + (sx1 - sx0) * i / (len(vals) - 1), sy1 - (sy1 - sy0) * v) for i, v in enumerate(vals)]
            ee = easing.progress(lt, 0.3, 1.0, "smooth")
            vl = VLayer(sx0 - 8, sy0 - 8, sx1 + 8, sy1 + 8)
            vl.polyline(partial_path(pts, ee), self.c(p["accent"]), m["op"], self.s(4))
            canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.8)
        if self.delta is not None:
            ee = easing.progress(lt, p["count_dur"] * 0.8, 0.3, "back_out")
            chip, t = self.delta
            cx, cy = x0 + self.w - pad - chip.w / 2, y0 + pad + chip.h / 2 - self.s(6)
            canvas.sprite(chip, cx, cy, scale=max(0.01, ee), opacity=m["op"])
            canvas.blit(t.img, cx - t.advance / 2 - t.ax, cy + t.ascent * 0.38 - t.ay, opacity=m["op"] * min(1, ee))


# =========================================================================== steps
@register("steps", "step_list", "enumeration")
class Steps(Component):
    """Numbered steps 01/02/03 appearing in sequence; the current step is lit, past steps dimmed."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"items": ["Etapa 1", "Etapa 2", "Etapa 3"], "times": None, "title": None, "w": 820, "row_h": 150,
                "gap": 26, "accent": "primary", "stagger": 0.45, "size": 52}

    def prepare(self):
        p, ctx = self.p, self.ctx
        n = len(p["items"])
        self.rw, self.rh, gap = self.s(p["w"]), self.s(p["row_h"]), self.s(p["gap"])
        title_h = self.s(90) if p["title"] else 0
        total = n * self.rh + (n - 1) * gap + title_h
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.rw, total)
        top = self.y - total / 2 + title_h
        self.rows = [top + i * (self.rh + gap) + self.rh / 2 for i in range(n)]
        self.title = None
        if p["title"]:
            f = ctx.font("heading", 50 * self.scale)
            self.title = text_sprite(p["title"], f, self.c("text"))
            self.title_y = self.y - total / 2 + f.size
        acc = self.c(p["accent"])
        self.card_on = glass(ctx, self.rw, self.rh, border=p["accent"], glow_s=0.5)
        self.card_off = glass(ctx, self.rw, self.rh, border="dim", glow_s=0, border_alpha=0.8)
        nf = ctx.font("display", 74 * self.scale)
        lf_size = p["size"] * self.scale
        self.nums, self.labels, self.icons = [], [], []
        from components.media import logo_tile
        from engine.logos import tools_in
        for i, it in enumerate(p["items"]):
            label = it["label"] if isinstance(it, dict) else str(it)
            icon = it.get("icon") if isinstance(it, dict) else None
            if icon is None and p.get("auto_icons", True):   # "modelo no Civil 3D" -> Civil 3D tile
                icon = (tools_in(label) or [None])[0]
            self.icons.append(logo_tile(ctx, icon, self.rh * 0.56, "glass", glow_s=0.25) if icon else None)
            self.nums.append((text_sprite(f"{i + 1:02d}", nf, acc, glow_color=acc, glow_strength=0.7 if ctx.glow_on() else 0,
                                          glow_layers=ctx.glow_layers()), text_sprite(f"{i + 1:02d}", nf, self.c("dim"))))
            f, _ = fit_font(self.theme, "heading", label, self.rw * (0.52 if icon else 0.66), lf_size * ctx.px)
            self.labels.append((text_sprite(label, f, self.c("text")), text_sprite(label, f, self.c("muted"))))
        self.times = p["times"] or [i * p["stagger"] for i in range(n)]

    def draw(self, canvas, lt, env):
        op_all = (1 - env.pout) * self.opacity
        if self.title is not None:
            e = easing.progress(lt, 0, 0.3, "smooth")
            canvas.blit(self.title.img, self.x - self.title.advance / 2 - self.title.ax, self.title_y - self.title.ay,
                        opacity=e * op_all)
        n = len(self.rows)
        active = max([i for i in range(n) if lt >= self.times[i]] or [-1])
        x0 = self.x - self.rw / 2
        for i, cy in enumerate(self.rows):
            e = easing.progress(lt, self.times[i], 0.42, "smooth")
            if e <= 0:
                continue
            on = i == active
            op = e * op_all * (1.0 if on else 0.62)
            dx = (1 - e) * self.s(-90)
            canvas.sprite(self.card_on if on else self.card_off, self.x + dx, cy, opacity=op, scale=1.02 if on else 1.0)
            num = self.nums[i][0 if on or i < active else 1]
            canvas.blit(num.img, x0 + self.s(36) + dx - num.ax, cy + num.ascent * 0.36 - num.ay, opacity=op)
            lab = self.labels[i][0 if on else 1]
            canvas.blit(lab.img, x0 + self.s(190) + dx - lab.ax, cy + lab.ascent * 0.36 - lab.ay, opacity=op)
            ic = self.icons[i]
            if ic is not None:
                ie = easing.progress(lt, self.times[i] + 0.2, 0.4, "back_out")
                canvas.sprite(ic, x0 + self.rw - self.rh * 0.5 + dx, cy, scale=max(0.0, ie) * (1.06 if on else 0.94),
                              opacity=op_all * (1.0 if on else 0.6))


# =========================================================================== card row
GLYPHS = ("bars", "curve", "grid", "type", "dots", "check", "palette", "wave")


def draw_glyph(vl: VLayer, kind: str, x0, y0, x1, y1, rgb, a, w, prog=1.0):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if kind == "bars":
        n = 6
        for i in range(n):
            hgt = (y1 - y0) * (0.25 + 0.75 * ((i * 37) % 10) / 10) * prog
            bx = x0 + (x1 - x0) * (i + 0.2) / n
            vl.rect(bx, y1 - hgt, bx + (x1 - x0) / n * 0.6, y1, rgb, a, fill=True)
    elif kind == "curve":
        pts = [(x0 + (x1 - x0) * t, y1 - (y1 - y0) * easing.get("smooth")(t)) for t in np.linspace(0, 1, 30)]
        vl.polyline(partial_path(pts, prog), rgb, a, w)
    elif kind == "grid":
        for i in range(4):
            vl.line((x0 + (x1 - x0) * i / 3, y0), (x0 + (x1 - x0) * i / 3, y0 + (y1 - y0) * prog), rgb, a * 0.7, w * 0.6)
            vl.line((x0, y0 + (y1 - y0) * i / 3), (x0 + (x1 - x0) * prog, y0 + (y1 - y0) * i / 3), rgb, a * 0.7, w * 0.6)
    elif kind == "dots":
        for i in range(12):
            if i / 12 <= prog:
                vl.circle((x0 + (x1 - x0) * ((i % 4) + 0.5) / 4, y0 + (y1 - y0) * ((i // 4) + 0.5) / 3), w * 1.4, rgb, a,
                          fill=True)
    elif kind == "check":
        pts = [(x0 + (x1 - x0) * 0.15, cy), (x0 + (x1 - x0) * 0.42, y1 - (y1 - y0) * 0.15), (x1 - (x1 - x0) * 0.1, y0 + (y1 - y0) * 0.15)]
        vl.polyline(partial_path(pts, prog), rgb, a, w * 1.5)
    elif kind == "wave":
        pts = [(x0 + (x1 - x0) * t, cy + math.sin(t * 12) * (y1 - y0) * 0.3) for t in np.linspace(0, 1, 50)]
        vl.polyline(partial_path(pts, prog), rgb, a, w)
    elif kind == "palette":
        for i in range(4):
            if i / 4 <= prog:
                vl.rect(x0 + (x1 - x0) * i / 4, y0, x0 + (x1 - x0) * (i + 0.85) / 4, y1, tuple(c * (1 - i * 0.2) for c in rgb), a,
                        fill=True)
    else:  # type
        vl.rect(x0, y0 + (y1 - y0) * 0.2, x0 + (x1 - x0) * 0.8 * prog, y0 + (y1 - y0) * 0.35, rgb, a, fill=True)
        vl.rect(x0, y0 + (y1 - y0) * 0.5, x0 + (x1 - x0) * 0.6 * prog, y0 + (y1 - y0) * 0.62, rgb, a * 0.6, fill=True)


@register("card_row", "card_grid", "loading_cards")
class CardRow(Component):
    """Grid of small cards loading one by one, with a 'CARREGADAS · n/N' style counter."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"items": [{"title": "tipografia", "glyph": "type"}, {"title": "grade", "glyph": "grid"},
                          {"title": "ritmo", "glyph": "bars"}, {"title": "easing", "glyph": "curve"}],
                "cols": 2, "card_w": 380, "card_h": 300, "gap": 30, "stagger": 0.45, "counter": "CARREGADAS",
                "accent": "primary", "times": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        n = len(p["items"])
        cols = p["cols"]
        rows = math.ceil(n / cols)
        cw, ch, gap = self.s(p["card_w"]), self.s(p["card_h"]), self.s(p["gap"])
        cw = min(cw, (ctx.safe_w - gap * (cols - 1)) / cols)
        tw, th = cols * cw + (cols - 1) * gap, rows * ch + (rows - 1) * gap
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, tw, th + self.s(60))
        x0, y0 = self.x - tw / 2, self.y - th / 2
        self.cells = [(x0 + (i % cols) * (cw + gap) + cw / 2, y0 + (i // cols) * (ch + gap) + ch / 2) for i in range(n)]
        self.cw, self.ch = cw, ch
        self.empty = glass(ctx, cw, ch, border="dim", glow_s=0, fill_alpha=0.35)
        self.full = glass(ctx, cw, ch, border=p["accent"], glow_s=0.45)
        f = ctx.font("heading", 44 * self.scale)
        mono = ctx.font("mono", ctx.size("label") * self.scale)
        self.titles = [text_sprite(str(it.get("title", "")), f, self.c("text")) for it in p["items"]]
        self.idx = [text_sprite(f"{i + 1:02d}", mono, self.c("muted")) for i in range(n)]
        self.mono = mono
        self.counter_cache = {}
        self.bottom = y0 + th
        self.times = p["times"] or [0.2 + i * p["stagger"] for i in range(n)]

    def draw(self, canvas, lt, env):
        p = self.p
        op = (1 - env.pout) * self.opacity
        loaded = 0
        acc = self.c(p["accent"])
        for i, (cx, cy) in enumerate(self.cells):
            e0 = easing.progress(lt, i * 0.05, 0.3, "smooth")
            e = easing.progress(lt, self.times[i], 0.45, "smooth")
            if e0 <= 0:
                continue
            canvas.sprite(self.empty, cx, cy, opacity=op * e0 * (1 - e))
            if e > 0:
                loaded += 1
                canvas.sprite(self.full, cx, cy, opacity=op * e, scale=0.92 + 0.08 * easing.back_out(e))
                x0, y0 = cx - self.cw / 2, cy - self.ch / 2
                pad = self.s(26)
                vl = VLayer(x0, y0, x0 + self.cw, y0 + self.ch)
                draw_glyph(vl, p["items"][i].get("glyph", "type"), x0 + pad, y0 + pad * 2, x0 + self.cw - pad,
                           y0 + self.ch * 0.6, acc, op * e, self.s(4), e)
                canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.6)
                t = self.titles[i]
                canvas.blit(t.img, x0 + pad - t.ax, y0 + self.ch - pad - t.ay, opacity=op * e)
            ix = self.idx[i]
            canvas.blit(ix.img, cx + self.cw / 2 - self.s(22) - ix.advance - ix.ax, cy - self.ch / 2 + self.s(36) - ix.ay,
                        opacity=op * e0)
        if p["counter"]:
            txt = f"{p['counter']} · {loaded}/{len(self.cells)}"
            if txt not in self.counter_cache:
                self.counter_cache[txt] = text_sprite(txt, self.mono, self.c("muted"), self.ctx.tracking("label") * self.mono.size)
            s = self.counter_cache[txt]
            canvas.blit(s.img, self.x + self.cw - s.advance - s.ax, self.bottom + self.s(50) - s.ay, opacity=op)


# =========================================================================== code block
KW = {"def", "return", "import", "from", "const", "let", "var", "function", "if", "else", "elif", "for", "while", "in",
      "class", "async", "await", "True", "False", "None", "null", "true", "false", "lambda", "with", "as", "export",
      "new", "and", "or", "not", "try", "except"}
TOKEN_RE = re.compile(r"(#.*|//.*|\"[^\"]*\"|'[^']*'|\b\d+(?:\.\d+)?\b|\b\w+\b|\s+|.)")


@register("code_block", "code", "editor")
class CodeBlock(Component):
    """Editor panel: filename tab, line numbers, syntax colors, typed lines, current-line band."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"code": "def vazao(c, i, a):\n    return c * i * a / 360", "filename": "script.py", "w": 900,
                "size": 30, "cps": 40, "delay": 0.35, "max_lines": 12, "accent": "primary"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        lines = str(p["code"]).splitlines()[: p["max_lines"]]
        self.font = ctx.font("mono", p["size"] * self.scale)
        self.cw = self.font.getlength("M")
        self.lh = self.font.size * 1.55
        self.w = self.s(p["w"])
        self.h = self.lh * len(lines) + self.s(130)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, self.h)
        self.panel = glass(ctx, self.w, self.h, radius=self.s(20), border=p["accent"], glow_s=0.4)
        cols = {"kw": self.c("primary"), "str": (0.75, 0.95, 0.7), "num": self.c("warning"), "com": self.c("dim"),
                "txt": self.c("text")}
        self.lines = []
        for ln in lines:
            runs = []
            for tok in TOKEN_RE.findall(ln):
                if tok.startswith(("#", "//")):
                    c = cols["com"]
                elif tok[:1] in "\"'":
                    c = cols["str"]
                elif tok in KW:
                    c = cols["kw"]
                elif re.fullmatch(r"\d+(?:\.\d+)?", tok):
                    c = cols["num"]
                else:
                    c = cols["txt"]
                runs.append((tok, c))
            self.lines.append((runs_sprite(runs or [(" ", cols["txt"])], self.font), len(ln)))
        nf = ctx.font("mono", p["size"] * 0.8 * self.scale)
        self.nums = [text_sprite(str(i + 1), nf, self.c("dim")) for i in range(len(lines))]
        tabf = ctx.font("mono", 24 * self.scale)
        self.tab = text_sprite(p["filename"], tabf, self.c("text"))
        self.total = sum(n for _, n in self.lines)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        x, y = self.x + m["dx"], self.y + m["dy"]
        canvas.sprite(self.panel, x, y, scale=m["sc"], opacity=m["op"])
        x0, y0 = x - self.w / 2, y - self.h / 2
        pad = self.s(30)
        canvas.blit(self.tab.img, x0 + pad - self.tab.ax, y0 + self.s(52) - self.tab.ay, opacity=m["op"] * 0.9)
        vl = VLayer(x0, y0, x0 + self.w, y0 + self.h)
        vl.line((x0 + pad * 0.5, y0 + self.s(78)), (x0 + self.w - pad * 0.5, y0 + self.s(78)), self.c("dim"), 0.6 * m["op"], 1)
        k = int(max(0, lt - p["delay"]) * p["cps"])
        ty = y0 + self.s(118)
        gx = x0 + pad + self.cw * 2.6
        cur_line = 0
        for i, (spr, n) in enumerate(self.lines):
            if k <= 0:
                break
            show = min(n, k)
            cur_line = i
            img = spr.img
            if show < n:
                cut = int(spr.ax + show * self.cw)
                img = img[:, :max(1, cut)]
            canvas.blit(self.nums[i].img, x0 + pad - self.nums[i].ax, ty + i * self.lh - self.nums[i].ay, opacity=m["op"])
            canvas.blit(img, gx - spr.ax, ty + i * self.lh - spr.ay, opacity=m["op"])
            k -= n + 2
        band_y = ty + cur_line * self.lh - self.lh * 0.68
        canvas.fill(self.c(p["accent"]), 0.08 * m["op"], (x0 + 4, band_y, x0 + self.w - 4, band_y + self.lh))
        canvas.layer(vl)


# =========================================================================== prompt box
@register("prompt_box", "prompt", "chat_input")
class PromptBox(Component):
    """Prompt/chat input: glowing pill, typed text with highlighted terms, send-button pulse at the end."""
    is_text = True
    default_in = "scale"
    default_out = "fade"

    def defaults(self):
        return {"text": "descreva o que você quer", "highlight": [], "w": 900, "size": 36, "cps": 24, "delay": 0.3,
                "placeholder": "", "accent": "primary"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.font = ctx.font("mono", p["size"] * self.scale)
        self.cw = self.font.getlength("M")
        self.w = self.s(p["w"])
        max_chars = int((self.w - self.s(200)) / self.cw)
        words, lines, cur = str(p["text"]).split(), [], ""
        for wd in words:
            if cur and len(cur) + 1 + len(wd) > max_chars:
                lines.append(cur)
                cur = wd
            else:
                cur = f"{cur} {wd}" if cur else wd
        lines.append(cur)
        self.lh = self.font.size * 1.5
        self.h = max(self.s(120), self.lh * len(lines) + self.s(60))
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, self.h)
        r = min(self.h / 2, self.s(60))
        acc = self.c(p["accent"])
        self.pill = glass(ctx, self.w, self.h, radius=r, border=p["accent"], glow_s=0.8, border_w=3)
        hl = [h.lower() for h in p["highlight"]]
        self.lines = []
        for ln in lines:
            runs = []
            for wd in ln.split(" "):
                c = acc if wd.lower().strip(".,") in hl else self.c("text")
                runs.append((wd + " ", c))
            self.lines.append((runs_sprite(runs, self.font), len(ln) + 1))
        self.total = sum(n for _, n in self.lines)
        br = self.s(34)
        self.btn = Sprite(premult(acc, rounded_rect_mask(2 * br, 2 * br, br), 0.95))
        self.btn_r = br
        self.caret = Sprite(premult(acc, np.ones((int(self.font.size * 1.1), max(2, int(self.s(4)))), F32)))

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        x, y = self.x + m["dx"], self.y + m["dy"]
        canvas.sprite(self.pill, x, y, scale=m["sc"], opacity=m["op"])
        x0, y0 = x - self.w / 2, y - self.h / 2
        k = int(max(0, lt - p["delay"]) * p["cps"])
        ty = y0 + (self.h - self.lh * len(self.lines)) / 2 + self.font.size * 1.05
        tx = x0 + self.s(60)
        last = (tx, ty)
        for i, (spr, n) in enumerate(self.lines):
            if k <= 0:
                break
            show = min(n, k)
            img = spr.img if show >= n else spr.img[:, :max(1, int(spr.ax + show * self.cw))]
            canvas.blit(img, tx - spr.ax, ty + i * self.lh - spr.ay, opacity=m["op"])
            last = (tx + show * self.cw, ty + i * self.lh)
            k -= n
        done = int(max(0, lt - p["delay"]) * p["cps"]) >= self.total
        if not done or int(lt * 2.4) % 2 == 0:
            canvas.blit(self.caret.img, last[0] + self.s(2), last[1] - self.font.size * 0.85, opacity=m["op"])
        bx, by = x0 + self.w - self.s(70), y
        pulse = 1.0
        if done:
            tdone = lt - p["delay"] - self.total / p["cps"]
            pulse = 1 + 0.18 * math.exp(-tdone * 5) * math.sin(tdone * 18)
        canvas.sprite(self.btn, bx, by, scale=pulse * m["sc"], opacity=m["op"])
        vl = VLayer(bx - self.btn_r, by - self.btn_r, bx + self.btn_r, by + self.btn_r)
        a = self.btn_r * 0.45
        dark = self.c("background")
        vl.line((bx, by + a), (bx, by - a), dark, m["op"], self.s(5))
        vl.line((bx - a * 0.7, by - a * 0.25), (bx, by - a), dark, m["op"], self.s(5))
        vl.line((bx + a * 0.7, by - a * 0.25), (bx, by - a), dark, m["op"], self.s(5))
        canvas.layer(vl)


# =========================================================================== chip
@register("chip", "tag", "pill")
class Chip(Component):
    """Pill tag with optional status dot (tools, concepts, keywords)."""
    is_text = True
    default_in = "pop"
    default_out = "scale_down"

    def defaults(self):
        return {"text": "", "size": 38, "accent": "primary", "dot": True, "filled": False, "font": "heading"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        f = ctx.font(p["font"], p["size"] * self.scale)
        acc = self.c(p["accent"])
        self.t = text_sprite(str(p["text"]), f, self.c("background") if p["filled"] else self.c("text"))
        h = f.size * 1.75
        w = self.t.advance + f.size * (2.2 if p["dot"] else 1.4)
        fill = acc if p["filled"] else self.c("surface")
        img = card_image(w, h, h / 2, fill, 0.95 if p["filled"] else 0.8, acc, ctx.s(2.4))
        if ctx.glow_on():
            img, _ = glow(img, ctx.glow_layers(0.4), acc, 0.4)
        self.bg = Sprite(img)
        self.w, self.h, self.fs = w, h, f.size
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, w, h)

    def draw(self, canvas, lt, env):
        m = self.motion(env)
        x, y = self.x + m["dx"], self.y + m["dy"]
        canvas.sprite(self.bg, x, y, scale=m["sc"], opacity=m["op"])
        if m["sc"] > 0.6:
            tx = x - self.w / 2 + self.fs * (1.5 if self.p["dot"] else 0.7)
            canvas.blit(self.t.img, tx - self.t.ax, y + self.t.ascent * 0.36 - self.t.ay, opacity=m["op"])
            if self.p["dot"]:
                vl = VLayer(x - self.w / 2, y - self.h / 2, x + self.w / 2, y + self.h / 2)
                vl.circle((x - self.w / 2 + self.fs * 0.8, y), self.fs * 0.2, self.c(self.p["accent"]), m["op"], fill=True)
                canvas.layer(vl)


# =========================================================================== media card
@register("media_card", "media", "broll_card", "image_card")
class MediaCard(Component):
    """Image or video inside a glass card (B-roll as picture-in-frame, photos, screenshots), optional tilt/label."""
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"source": None, "path": None, "src_in": 0.0, "w": 860, "h": None, "radius": 26, "tilt": 0.0,
                "label": None, "accent": "primary", "ken_burns": 0.06, "fit": "cover"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        path = p["path"]
        if not path and p["source"] and p["source"] in ctx.sources:
            path = ctx.sources[p["source"]].get("path")
        self.path = path
        from engine.ffmpeg import kind_of, probe
        self.kind = kind_of(path) if path else None
        w = self.s(p["w"])
        if self.kind == "image":
            im = cv2.cvtColor(cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
            ih, iw = im.shape[:2]
        elif self.kind == "video":
            info = probe(path)
            iw, ih = info["width"], info["height"]
            im = None
        else:
            iw, ih, im = 16, 9, None
        h = self.s(p["h"]) if p["h"] else w * ih / max(1, iw)
        h = min(h, ctx.safe_h * 0.62)
        self.w, self.h = int(w), int(h)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, self.h)
        self.mask = rounded_rect_mask(self.w, self.h, self.s(p["radius"]))[..., None]
        self.frame = glass(ctx, self.w + 2, self.h + 2, radius=self.s(p["radius"]), border=p["accent"], fill_alpha=0.0,
                           glow_s=0.5)
        self.still = None
        self.reader = None
        self.decode_size = (int(self.w * (1 + p["ken_burns"])) // 2 * 2, int(self.h * (1 + p["ken_burns"])) // 2 * 2)
        if im is not None:
            self.still = self._cover(im, self.decode_size)
        self.label = None
        if p["label"]:
            mono = ctx.font("mono", ctx.size("label") * self.scale)
            self.label = text_sprite(str(p["label"]).upper(), mono, self.c("text"), ctx.tracking("label") * mono.size)

    @staticmethod
    def _cover(im, size):
        tw, th = size
        ih, iw = im.shape[:2]
        s = max(tw / iw, th / ih)
        r = cv2.resize(im, (max(tw, int(iw * s + 0.5)), max(th, int(ih * s + 0.5))), interpolation=cv2.INTER_AREA)
        y0, x0 = (r.shape[0] - th) // 2, (r.shape[1] - tw) // 2
        return r[y0:y0 + th, x0:x0 + tw]

    def _frame(self, lt):
        if self.still is not None:
            return self.still
        if self.kind == "video":
            from engine.ffmpeg import FrameReader
            if self.reader is None:
                self.reader = FrameReader(self.path, start=float(self.p["src_in"]), duration=self.dur + 0.5,
                                          fps=self.ctx.fps)
            idx = int(lt * self.ctx.fps)
            fr = self.reader.last
            while self.reader.index < idx and not self.reader.eof:
                nf = self.reader.read()
                if nf is None:
                    break
                fr = nf
            if fr is None:
                return None
            return self._cover(fr, self.decode_size)
        return None

    def draw(self, canvas, lt, env):
        m = self.motion(env)
        fr = self._frame(lt)
        x, y = self.x + m["dx"], self.y + m["dy"]
        if fr is not None:
            kb = 1 + self.p["ken_burns"] * (lt / self.dur)
            dw, dh = fr.shape[1], fr.shape[0]
            cw, ch = int(self.w * (1 + self.p["ken_burns"]) / kb), int(self.h * (1 + self.p["ken_burns"]) / kb)
            cw, ch = min(cw, dw), min(ch, dh)
            ox, oy = (dw - cw) // 2, (dh - ch) // 2
            crop = cv2.resize(fr[oy:oy + ch, ox:ox + cw], (self.w, self.h), interpolation=cv2.INTER_LINEAR)
            img = np.empty((self.h, self.w, 4), F32)
            img[..., :3] = crop.astype(F32) * (1 / 255.0) * self.mask
            img[..., 3:4] = self.mask
            canvas.sprite(Sprite(img), x, y, scale=m["sc"], opacity=m["op"], rot=self.p["tilt"])
        canvas.sprite(self.frame, x, y, scale=m["sc"], opacity=m["op"], rot=self.p["tilt"])
        if self.label is not None:
            canvas.blit(self.label.img, x - self.w / 2 + self.s(24) - self.label.ax,
                        y + self.h / 2 + self.s(44) - self.label.ay, opacity=m["op"])

    def __del__(self):
        if getattr(self, "reader", None) is not None:
            self.reader.close()


# =========================================================================== before / after
@register("before_after", "antes_depois", "comparison")
class BeforeAfter(Component):
    """ANTES (dim, negative accent) vs DEPOIS (lit, primary) stacked for 9:16, joined by an arrow."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"before": "Processo manual", "after": "Automatizado", "before_label": "ANTES", "after_label": "DEPOIS",
                "before_value": None, "after_value": None, "after_delay": 0.6, "w": 800, "h": 230}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.w, self.h = self.s(p["w"]), self.s(p["h"])
        gap = self.s(110)
        total = self.h * 2 + gap
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, total)
        self.cy = (self.y - total / 2 + self.h / 2, self.y + total / 2 - self.h / 2)
        self.cards = (glass(ctx, self.w, self.h, border="negative", glow_s=0.15, border_alpha=0.6),
                      glass(ctx, self.w, self.h, border="primary", glow_s=0.6))
        mono = ctx.font("mono", ctx.size("label") * 1.1 * self.scale)
        f = ctx.font("heading", 56 * self.scale)
        self.labels = (text_sprite(p["before_label"], mono, self.c("negative"), ctx.tracking("label") * mono.size),
                       text_sprite(p["after_label"], mono, self.c("primary"), ctx.tracking("label") * mono.size))
        fb, _ = fit_font(self.theme, "heading", str(p["before"]), self.w * 0.86, f.size)
        self.texts = (text_sprite(str(p["before"]), fb, self.c("muted")),
                      text_sprite(str(p["after"]), fit_font(self.theme, "heading", str(p["after"]), self.w * 0.86, f.size)[0],
                                  self.c("text")))

    def draw(self, canvas, lt, env):
        p = self.p
        op_all = (1 - env.pout) * self.opacity
        x0 = self.x - self.w / 2
        for i in range(2):
            d = 0 if i == 0 else p["after_delay"]
            e = easing.progress(lt, d, 0.45, "smooth")
            if e <= 0:
                continue
            op = e * op_all * (0.7 if i == 0 and lt > p["after_delay"] else 1.0)
            cy = self.cy[i] + (1 - e) * self.s(40)
            canvas.sprite(self.cards[i], self.x, cy, opacity=op, scale=0.95 + 0.05 * e)
            lab, txt = self.labels[i], self.texts[i]
            canvas.blit(lab.img, x0 + self.s(36) - lab.ax, cy - self.h / 2 + self.s(56) - lab.ay, opacity=op)
            canvas.blit(txt.img, x0 + self.s(36) - txt.ax, cy + self.s(40) - txt.ay, opacity=op)
        e = easing.progress(lt, p["after_delay"] * 0.6, 0.4, "smooth")
        if e > 0:
            ya, yb = self.cy[0] + self.h / 2 + self.s(14), self.cy[1] - self.h / 2 - self.s(14)
            vl = VLayer(self.x - 40, ya - 4, self.x + 40, yb + 4)
            tip = (self.x, ya + (yb - ya) * e)
            vl.line((self.x, ya), tip, self.c("primary"), op_all, self.s(5))
            vl.line(tip, (tip[0] - self.s(18), tip[1] - self.s(18)), self.c("primary"), op_all, self.s(5))
            vl.line(tip, (tip[0] + self.s(18), tip[1] - self.s(18)), self.c("primary"), op_all, self.s(5))
            canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.8)


# =========================================================================== checklist
@register("checklist", "checks")
class Checklist(Component):
    """Items whose checkboxes tick in sequence (check path drawn with glow)."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"items": ["Item 1", "Item 2", "Item 3"], "times": None, "stagger": 0.5, "size": 50, "w": 820}

    def prepare(self):
        p, ctx = self.p, self.ctx
        n = len(p["items"])
        self.lh = self.s(p["size"] * 2.1)
        self.w = self.s(p["w"])
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, n * self.lh)
        f = ctx.font("heading", p["size"] * self.scale)
        self.t = [text_sprite(str(it), fit_font(self.theme, "heading", str(it), self.w * 0.8, f.size)[0], self.c("text"))
                  for it in p["items"]]
        self.times = p["times"] or [0.15 + i * p["stagger"] for i in range(n)]
        self.box = self.s(p["size"] * 0.95)

    def draw(self, canvas, lt, env):
        op_all = (1 - env.pout) * self.opacity
        n = len(self.t)
        y0 = self.y - n * self.lh / 2 + self.lh / 2
        x0 = self.x - self.w / 2
        acc = self.c("primary")
        for i, spr in enumerate(self.t):
            e = easing.progress(lt, self.times[i] - 0.15, 0.35, "smooth")
            if e <= 0:
                continue
            cy = y0 + i * self.lh
            b = self.box
            vl = VLayer(x0 - 4, cy - b, x0 + b * 1.4, cy + b)
            vl.rect(x0, cy - b / 2, x0 + b, cy + b / 2, acc, e * op_all, self.s(3))
            ck = easing.progress(lt, self.times[i], 0.3, "smooth")
            if ck > 0:
                pts = [(x0 + b * 0.18, cy), (x0 + b * 0.42, cy + b * 0.28), (x0 + b * 0.9, cy - b * 0.36)]
                vl.polyline(partial_path(pts, ck), acc, op_all, self.s(6))
            canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.8)
            canvas.blit(spr.img, x0 + b * 1.6 - spr.ax, cy + spr.ascent * 0.36 - spr.ay + (1 - e) * self.s(16),
                        opacity=e * op_all * (1.0 if ck > 0 else 0.6))


# =========================================================================== CTA
@register("cta", "call_to_action")
class CTA(Component):
    """CTA: 'Comenta' + glowing KEYWORD + comment box typing it (variants: comment|follow|save|share)."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"kind": "comment", "keyword": "MOTION", "line1": None, "line2": None, "accent": "primary"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        kind = p["kind"]
        l1 = p["line1"] or {"comment": "Comenta", "follow": "Segue", "save": "Salva", "share": "Manda"}.get(kind, "Comenta")
        l2 = p["line2"] or {"comment": "que eu te mando", "follow": "pra mais conteúdos assim", "save": "pra usar depois",
                            "share": "pra quem precisa ver"}.get(kind, "")
        acc = self.c(p["accent"])
        f1 = ctx.font("display", 104 * self.scale)
        self.t1 = text_sprite(l1, f1, self.c("text"), shadow=None)
        default_kw = {"follow": "O PERFIL", "save": "ESTE VÍDEO", "share": "PRA ALGUÉM"}.get(kind)
        kw = str((p["keyword"] if kind == "comment" else None) or default_kw or p["keyword"] or "").upper()
        max_w = min(ctx.safe_w * 0.86, self.s(900))   # px-based so a scaled CTA fits a split panel
        fk, szk = fit_font(self.theme, "display", kw, max_w, self.s(150))
        self.tk = text_sprite(kw, fk, acc, gradient=(tuple(min(1, c * 1.15 + 0.1) for c in acc), acc), glow_color=acc,
                              glow_strength=1.1 if ctx.glow_on() else 0, glow_layers=ctx.glow_layers(1.3))
        f2 = ctx.font("heading", 50 * self.scale)
        self.t2 = text_sprite(l2, f2, self.c("muted")) if l2 else None
        self.kwtext = kw
        self.box_w, self.box_h = min(ctx.safe_w * 0.86, self.s(760)), self.s(110)
        self.box = glass(ctx, self.box_w, self.box_h, radius=self.box_h / 2, border=p["accent"], glow_s=0.6)
        self.mono = ctx.font("mono", 40 * self.scale)
        self.cache = {}
        total = f1.size + szk + (f2.size if l2 else 0) + self.box_h + self.s(160)
        block_w = max(self.t1.advance, self.tk.advance, self.t2.advance if self.t2 else 0, self.box_w)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, block_w, total)
        self.top = self.y - total / 2

    def draw(self, canvas, lt, env):
        op_all = (1 - env.pout) * self.opacity
        y = self.top + self.t1.ascent
        e1 = easing.progress(lt, 0, 0.35, "smooth")
        canvas.blit(self.t1.img, self.x - self.t1.advance / 2 - self.t1.ax, y - self.t1.ay + (1 - e1) * self.s(30),
                    opacity=e1 * op_all)
        y += self.tk.ascent * 1.05
        e2 = easing.progress(lt, 0.15, 0.45, "back_out")
        if e2 > 0:
            spr = Sprite(self.tk.img, self.tk.ax + self.tk.advance / 2, self.tk.ay)
            pulse = 1 + 0.03 * math.sin(max(0, lt - 0.6) * 5)
            canvas.sprite(spr, self.x, y, scale=max(0.01, e2) * pulse, opacity=min(1, e2) * op_all)
        y += self.s(40)
        if self.t2 is not None:
            e3 = easing.progress(lt, 0.35, 0.35, "smooth")
            y += self.t2.ascent
            canvas.blit(self.t2.img, self.x - self.t2.advance / 2 - self.t2.ax, y - self.t2.ay, opacity=e3 * op_all)
        y += self.s(110)
        e4 = easing.progress(lt, 0.6, 0.4, "smooth")
        if e4 > 0:
            canvas.sprite(self.box, self.x, y, opacity=e4 * op_all, scale=0.94 + 0.06 * e4)
            k = int(max(0, lt - 0.9) * 10)
            txt = self.kwtext[:k]
            if txt:
                if txt not in self.cache:
                    self.cache[txt] = text_sprite(txt, self.mono, self.c("text"))
                s = self.cache[txt]
                canvas.blit(s.img, self.x - self.box_w / 2 + self.s(50) - s.ax, y + s.ascent * 0.36 - s.ay, opacity=op_all)
