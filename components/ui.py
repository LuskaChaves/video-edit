"""Software / interface components — the "show the actual tools" layer.

app_icons      app/company logos as icon tiles (row, grid or orbit around a center) popping in, with labels
logo_reveal    big logo reveal: converging burst, glow, rotating light rays, name + tagline, tiles orbiting in depth
terminal       agent/terminal session: header, typed prompts, tool calls, tree output, tables with tags,
               formula chips, approval question, progress bar, auto-scroll, input box with caret
app_window     desktop app window with a screenshot/video/PDF: 3D swing-in, zoom to region, cursor + click,
               highlight boxes and CUTOUTS (a region of the UI lifts out as an enlarged floating card)
device         phone / tablet / laptop / monitor / browser mockup with image or video on screen, 3D tilt + float
file_chip      file pill (mp4, pdf, dwg...) flying into a dashed drop zone, which flashes and confirms
chat_poll      chat bubble with typed question + answer pills (poll) or a stack of comment bubbles
stamp          rubber stamp ("APROVADO") slammed onto the scene
thumb_strip    row of frames taken from a video (or images) with labels, scanned one by one
keyframe_track timeline tracks with diamond keyframes and a sweeping playhead (graph-editor look)
end_card       closing card: logo/avatar, @handle, tagline, pulsing follow button
"""
from __future__ import annotations

import math
import zlib

import cv2
import numpy as np

from components.base import Component, clamp_box_to_safe, register
from components.cards import glass, wrap_lines
from components.media import (MediaSource, cover, crop_region, lerp_region, logo_tile, paste, perspective, reflection,
                              rgb_to_sprite_img, window_chrome, zoom_region)
from engine import easing
from engine.raster import (F32, Sprite, VLayer, blur, card_image, drop_shadow, fit_font, glow, pad, premult,
                           rounded_rect_mask, rounded_rect_path, text_sprite)


def _items(v, key="name"):
    return [x if isinstance(x, dict) else {key: x} for x in (v or [])]


def _pop(lt, t0, dur=0.45):
    raw = easing.clamp01((lt - t0) / dur)
    return raw, max(0.0, easing.back_out(raw, 1.9)), min(1.0, raw * 3)


def _rng(key: str):
    return np.random.default_rng(zlib.crc32(key.encode()) % (2 ** 32))


def _pill(ctx, text, font, fg, fill, border=None, fill_alpha=0.22, padx=None, h=None, radius=None):
    ts = text_sprite(str(text), font, fg)
    hh = h or font.size * 1.7
    pw = ts.advance + (padx if padx is not None else font.size * 0.9) * 2
    img = card_image(pw, hh, radius if radius is not None else hh / 2, fill, fill_alpha,
                     border, ctx.s(1.6) if border else 0, 0.85, top_highlight=0.0)
    x = int((pw - ts.advance) / 2 - ts.ax)
    y = int(hh / 2 + ts.ascent * 0.36 - ts.ay)
    paste(img, ts.img, x, y)
    return Sprite(img)


# =========================================================================== app icons
@register("app_icons", "logos", "tool_icons", "logo_row", "app_icon", "logo_grid", "logo_orbit")
class AppIcons(Component):
    """App/company logos as icon tiles (row | grid | orbit) popping in with labels; one can be highlighted."""
    is_text = True
    default_in = "pop"
    default_out = "fade"

    def defaults(self):
        return {"items": [], "name": None, "size": 150, "gap": 42, "layout": "row", "labels": True, "style": "glass",
                "stagger": 0.11, "highlight": None, "highlight_t": 0.9, "cols": None, "title": None, "label_size": 26,
                "orbit_radius": 330, "center": None, "float": True, "connectors": True}

    def prepare(self):
        p, ctx = self.p, self.ctx
        items = _items(p["items"]) or ([{"name": p["name"]}] if p["name"] else [])
        if self.spec.get("component") == "logo_orbit":
            p["layout"] = "orbit"
        if self.spec.get("component") == "logo_grid":
            p["layout"] = "grid"
        self.items = items
        S = self.s(p["size"])
        self.tiles = [logo_tile(ctx, it["name"], S, it.get("style", p["style"]), path=it.get("path")) for it in items]
        lf = ctx.font("body", p["label_size"] * self.scale)
        self.labels = [text_sprite(str(it.get("label") or t.meta["name"]), lf, self.c("text")) if p["labels"] else None
                       for it, t in zip(items, self.tiles)]
        n = max(1, len(items))
        gap = self.s(p["gap"])
        cell_h = S + (lf.size * 1.8 if p["labels"] else 0)
        layout = p["layout"]
        self.pos = []
        if layout == "orbit":
            R = self.s(p["orbit_radius"])
            self.center = None
            if p["center"]:
                self.center = logo_tile(ctx, p["center"], S * 1.45, "brand")
            self.R = R
            w = h = 2 * R + S
        else:
            cols = p["cols"] or (n if layout == "row" else math.ceil(math.sqrt(n)))
            max_w = ctx.safe_w * 0.96
            while cols > 1 and cols * S + (cols - 1) * gap > max_w:
                cols -= 1
            rows = math.ceil(n / cols)
            w = cols * S + (cols - 1) * gap
            h = rows * cell_h + (rows - 1) * gap * 0.6
            for i in range(n):
                r, c = divmod(i, cols)
                in_row = min(cols, n - r * cols)
                row_w = in_row * S + (in_row - 1) * gap
                self.pos.append((-row_w / 2 + S / 2 + c * (S + gap), -h / 2 + S / 2 + r * (cell_h + gap * 0.6)))
        self.title = None
        if p["title"]:
            mono = ctx.font("mono", ctx.size("label") * self.scale)
            self.title = text_sprite(str(p["title"]).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size)
            h += mono.size * 2.6
        self.w, self.h, self.S = w, h, S
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, w, h)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env, kind_in="none")
        if m["op"] <= 0.003:
            return
        S = self.S
        if self.title is not None:
            e = easing.progress(lt, 0.0, 0.4)
            canvas.blit(self.title.img, self.x - self.title.advance / 2 - self.title.ax,
                        self.y - self.h / 2 + self.title.ascent - self.title.ay, opacity=m["op"] * e)
        hl = p["highlight"]
        hl_e = easing.progress(lt, p["highlight_t"], 0.4) if hl is not None else 0.0
        if p["layout"] == "orbit":
            self._draw_orbit(canvas, lt, m, hl, hl_e)
            return
        yoff = (self.title.ascent * 1.6 if self.title is not None else 0)
        for i, (tile, (ox, oy)) in enumerate(zip(self.tiles, self.pos)):
            raw, sc, op = _pop(lt, 0.05 + i * p["stagger"])
            if raw <= 0:
                continue
            bob = math.sin(2 * math.pi * (lt * 0.32 + i * 0.17)) * self.s(5) if p["float"] else 0.0
            k = 1.0
            o = op * m["op"]
            if hl is not None:
                k = 1 + 0.14 * hl_e if i == hl else 1 - 0.08 * hl_e
                o *= 1.0 if i == hl else 1 - 0.55 * hl_e
            x, y = self.x + ox, self.y + oy + yoff + bob + m["dy"]
            canvas.sprite(tile, x, y, scale=sc * k * m["sc"], opacity=o, blur_px=(1 - raw) * self.s(8))
            if hl is not None and i == hl and hl_e > 0:
                vl = VLayer(x - S, y - S, x + S, y + S)
                hs = S * k * 0.5 + self.s(10)
                vl.polyline(rounded_rect_path(x - hs, y - hs, x + hs, y + hs, S * 0.3), self.c("primary"), hl_e, self.s(3), True)
                canvas.layer(vl, m["op"], self.ctx.glow_layers(), 0.8 if self.ctx.glow_on() else 0)
            lab = self.labels[i]
            if lab is not None:
                le = easing.progress(lt, 0.2 + i * p["stagger"], 0.35)
                canvas.blit(lab.img, x - lab.advance / 2 - lab.ax, y + S * 0.5 * k + lab.ascent * 1.5 - lab.ay - bob,
                            opacity=o * le)

    def _draw_orbit(self, canvas, lt, m, hl, hl_e):
        p, S, n = self.p, self.S, max(1, len(self.tiles))
        cx, cy = self.x, self.y + m["dy"]
        if self.center is not None:
            raw, sc, op = _pop(lt, 0.0, 0.5)
            canvas.sprite(self.center, cx, cy, scale=sc * m["sc"], opacity=op * m["op"])
        vl = VLayer(cx - self.R - S, cy - self.R - S, cx + self.R + S, cy + self.R + S)
        spots = []
        for i, tile in enumerate(self.tiles):
            a = -math.pi / 2 + 2 * math.pi * i / n + lt * 0.22
            depth = math.sin(a)
            r = self.R * (1 + 0.04 * math.sin(lt * 1.3 + i))
            x, y = cx + r * math.cos(a), cy + r * math.sin(a) * 0.78
            spots.append((depth, i, tile, x, y))
            if p["connectors"]:
                e = easing.progress(lt, 0.25 + i * p["stagger"], 0.5)
                if e > 0:
                    vl.line((cx, cy), (cx + (x - cx) * e, cy + (y - cy) * e), self.c("primary"), 0.35 * m["op"], self.s(2))
        canvas.layer(vl, 1.0, self.ctx.glow_layers(0.5), 0.5 if self.ctx.glow_on() else 0)
        for depth, i, tile, x, y in sorted(spots):
            raw, sc, op = _pop(lt, 0.2 + i * p["stagger"])
            k = 0.82 + 0.18 * (depth + 1) / 2
            if hl is not None:
                k *= 1 + 0.15 * hl_e if i == hl else 1.0
            canvas.sprite(tile, x, y, scale=sc * k * m["sc"], opacity=op * m["op"] * (0.65 + 0.35 * (depth + 1) / 2))
            lab = self.labels[i]
            if lab is not None:
                canvas.blit(lab.img, x - lab.advance / 2 - lab.ax, y + S * 0.5 * k + lab.ascent * 1.4 - lab.ay,
                            opacity=op * m["op"] * easing.progress(lt, 0.4 + i * p["stagger"], 0.3))


# =========================================================================== logo reveal
@register("logo_reveal", "brand_reveal", "logo_hero", "intro_logo")
class LogoReveal(Component):
    """Converging burst -> logo scales in with glow and rotating rays -> name + tagline; optional orbiting tiles."""
    is_text = True
    default_in = "none"
    default_out = "blur_out"

    def defaults(self):
        return {"name": "claude", "path": None, "title": None, "subtitle": None, "size": 300, "style": "bare",
                "burst": True, "rays": True, "orbit": [], "title_size": 96, "logo_t": 0.45}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.logo = logo_tile(ctx, p["path"] or p["name"], self.s(p["size"]), p["style"], glow_s=0.9)
        from engine.logos import info
        title = p["title"] if p["title"] is not None else info(p["name"]).get("name", "")
        self.title = None
        if title:
            f, _ = fit_font(self.theme, "display", title, ctx.safe_w * 0.9, p["title_size"] * ctx.px * self.scale, 20)
            self.title = text_sprite(title, f, self.c("text"), tracking_px=-0.02 * f.size)
        self.sub = None
        if p["subtitle"]:
            mono = ctx.font("mono", ctx.size("label") * 1.15 * self.scale)
            self.sub = text_sprite(str(p["subtitle"]).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size)
        rng = _rng(self.id)
        n = 140
        self.burst = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.7, 1.6), rng.uniform(0.25, 0.7), rng.uniform(0.3, 1.0),
                       int(rng.integers(0, 3))) for _ in range(n)]
        R = self.s(p["size"]) * 1.9
        ray = np.zeros((int(2 * R), int(2 * R)), np.uint8)
        for k in range(14):
            a = 2 * math.pi * k / 14
            pts = np.array([[R, R], [R + R * math.cos(a - 0.05), R + R * math.sin(a - 0.05)],
                            [R + R * math.cos(a + 0.05), R + R * math.sin(a + 0.05)]], np.int32)
            cv2.fillPoly(ray, [pts], 255, cv2.LINE_AA)
        yy, xx = np.mgrid[0:ray.shape[0], 0:ray.shape[1]].astype(F32)
        fall = np.clip(1 - np.sqrt((xx - R) ** 2 + (yy - R) ** 2) / R, 0, 1) ** 1.6
        self.rays = Sprite(premult(self.c("primary"), cv2.GaussianBlur(ray.astype(F32) / 255, (0, 0), 3) * fall, 0.5))
        self.orbit = [logo_tile(ctx, nme, self.s(96), "glass", glow_s=0.2) for nme in (p["orbit"] or [])]

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        cx, cy = self.x, self.y - self.s(60)
        t0 = p["logo_t"]
        cols = [self.c("primary"), self.c("warning"), self.c("text")]
        if p["burst"] and lt < t0 + 0.5:
            R = self.ctx.safe_w * 0.75
            vl = VLayer(cx - R * 1.7, cy - R * 1.7, cx + R * 1.7, cy + R * 1.7)
            for a, r0, ln, al, ci in self.burst:
                q = easing.clamp01(lt / max(0.05, t0))
                r = R * r0 * (1 - easing.get("expo_in")(q))
                L = R * 0.12 * ln * (0.3 + q)
                fade = al * (1 - easing.clamp01((lt - t0) / 0.3))
                if fade > 0:
                    vl.line((cx + r * math.cos(a), cy + r * math.sin(a)), (cx + (r + L) * math.cos(a), cy + (r + L) * math.sin(a)),
                            cols[ci], fade, self.s(2.2))
            canvas.layer(vl, m["op"], blend="add")
        if lt >= t0:
            raw = easing.clamp01((lt - t0) / 0.6)
            e = easing.get("smooth")(raw)
            if p["rays"]:
                canvas.sprite(self.rays, cx, cy, rot=lt * 9, scale=0.8 + 0.25 * e, opacity=e * m["op"] * 0.8, blend="add")
            flash = max(0.0, 1 - (lt - t0) / 0.25)
            breathe = 1 + 0.015 * math.sin(lt * 2.2)
            canvas.sprite(self.logo, cx, cy, scale=(0.55 + 0.45 * e) * breathe * m["sc"], opacity=min(1, raw * 2.5) * m["op"],
                          blur_px=(1 - e) * self.s(16) + m["blur"])
            if flash > 0:
                canvas.fill((1, 1, 1), 0.18 * flash)
        for i, tile in enumerate(self.orbit):
            a = 2 * math.pi * i / len(self.orbit) + lt * 0.35
            depth = (math.sin(a) + 1) / 2
            R = self.s(p["size"]) * 1.25
            x, y = cx + R * 1.35 * math.cos(a), cy + R * 0.62 * math.sin(a)
            raw, sc, op = _pop(lt, t0 + 0.35 + i * 0.08)
            canvas.sprite(tile, x, y, scale=sc * (0.65 + 0.45 * depth), opacity=op * m["op"] * (0.45 + 0.55 * depth))
        y_t = cy + self.s(p["size"]) * 0.5 + self.s(70)
        if self.title is not None:
            e = easing.progress(lt, t0 + 0.35, 0.55)
            canvas.blit(self.title.img, cx - self.title.advance / 2 - self.title.ax,
                        y_t + self.title.ascent - self.title.ay + (1 - e) * self.s(24), opacity=e * m["op"])
            y_t += self.title.ascent * 1.25
        if self.sub is not None:
            e = easing.progress(lt, t0 + 0.6, 0.5)
            canvas.blit(self.sub.img, cx - self.sub.advance / 2 - self.sub.ax, y_t + self.sub.ascent * 1.4 - self.sub.ay,
                        opacity=e * m["op"])


# =========================================================================== terminal / agent session
@register("terminal", "agent_terminal", "cli", "claude_code", "console")
class Terminal(Component):
    """Agent/terminal session panel: typed prompts, tool calls, tree output, tag tables, chips, question, progress."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"title": "agente · ~/projeto", "header": None, "lines": [], "w": None, "h": None, "font_size": 25,
                "cps": 38, "input": True, "accent": "primary", "radius": 26, "chrome": "mac"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        land = ctx.landscape
        self.W_ = int(self.s(p["w"] or (1180 if land else 960)))
        self.H_ = int(self.s(p["h"] or (800 if land else 1080)))
        self.W_ = int(min(self.W_, ctx.safe_w))
        self.H_ = int(min(self.H_, ctx.safe_h))
        self.chrome, self.bar = window_chrome(ctx, self.W_, self.H_, p["title"], None, p["chrome"], radius=self.s(p["radius"]))
        self.f = ctx.font("mono", p["font_size"] * self.scale)
        self.fb = ctx.font("mono_bold", p["font_size"] * self.scale)
        self.fs = ctx.font("mono", p["font_size"] * 0.82 * self.scale)
        self.pad = self.s(30)
        self.cw = self.W_ - 2 * self.pad
        self.input_h = int(self.f.size * 2.4) if p["input"] else 0
        self.view_h = self.H_ - self.bar - self.pad * 1.4 - self.input_h - (self.pad * 0.6 if p["input"] else 0)
        self.header = None
        hdr = p["header"]
        if hdr:
            hdr = hdr if isinstance(hdr, dict) else {"app": str(hdr)}
            tile = logo_tile(ctx, hdr.get("app", "claude"), self.f.size * 2.0, "bare", glow_s=0.0)
            name = text_sprite(str(hdr.get("name") or hdr.get("app", "")), self.fb, self.c("text"))
            sub = text_sprite(str(hdr.get("subtitle", "")), self.fs, self.c("dim")) if hdr.get("subtitle") else None
            self.header = (tile, name, sub)
        acc = self.c(p["accent"])
        self.lines = []
        y = self.f.size * (3.6 if self.header else 0.6)
        for ln in _items(p["lines"], "text"):
            kind = ln.get("kind", "text")
            t = float(ln.get("t", 0.0))
            spr, h = self._line(kind, ln, acc)
            self.lines.append({"kind": kind, "t": t, "y": y, "h": h, "spr": spr, "ln": ln})
            y += h
        self.content_h = y
        self.typed = [ln for ln in self.lines if ln["kind"] == "prompt" and ln["ln"].get("typed", True)]
        self.caret = text_sprite("›", self.fb, acc)
        self.type_cache = {}
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.W_, self.H_)
        self.panel = Sprite(self.chrome)

    # ---- line renderers -> (premult image anchored top-left, height)
    def _line(self, kind, ln, acc):
        f, fb, ctx = self.f, self.fb, self.ctx
        lh = f.size * 1.55
        txt = str(ln.get("text", ""))
        dim, mut, white = self.c("dim"), self.c("muted"), self.c("text")
        if kind == "prompt":
            return self._prompt_sprite(txt, acc), f.size * 2.3
        if kind in ("tool", "step"):
            name, _, args = txt.partition("(")
            col = self.c(ln.get("color", self.p["accent"]))
            a = text_sprite(name, fb, white)
            b = text_sprite("(" + args if args else "", f, mut) if args else None
            w = int(f.size * 1.3 + a.advance + (b.advance if b else 0) + 4)
            img = np.zeros((int(lh), w, 4), F32)
            m = np.zeros((int(lh), int(f.size)), np.uint8)
            cv2.circle(m, (int(f.size * 0.42 * 4), int(lh / 2 * 4)), int(f.size * 0.24 * 4), 255, -1, cv2.LINE_AA, 2)
            paste(img, premult(col, m.astype(F32) / 255), 0, 0)
            base = int(lh / 2 + a.ascent * 0.36)
            paste(img, a.img, int(f.size * 1.2 - a.ax), int(base - a.ay))
            if b:
                paste(img, b.img, int(f.size * 1.2 + a.advance - b.ax), int(base - b.ay))
            return img, lh
        if kind in ("out", "tree"):
            s = text_sprite("└ " + txt, f, mut)
            img = np.zeros((int(lh), int(f.size * 1.2 + s.advance + 4), 4), F32)
            paste(img, s.img, int(f.size * 1.2 - s.ax), int(lh / 2 + s.ascent * 0.36 - s.ay))
            return img, lh
        if kind == "row":
            cols = ln.get("cols") or [txt]
            widths = ln.get("widths") or [0.34, 0.2]
            img = np.zeros((int(lh), int(self.cw), 4), F32)
            x = f.size * 1.4
            for j, ctext in enumerate(cols):
                s = text_sprite(str(ctext), f, white if j == 0 else self.c("warning") if j == 1 else mut)
                paste(img, s.img, int(x - s.ax), int(lh / 2 + s.ascent * 0.36 - s.ay))
                x += self.cw * (widths[j] if j < len(widths) else 0.2)
            tags = []
            for tg in _items(ln.get("tags"), "text"):
                pill = _pill(ctx, tg["text"], self.fs, self.c(tg.get("color", "info")), self.c(tg.get("color", "info")),
                             self.c(tg.get("color", "info")), 0.18, h=f.size * 1.25, radius=self.s(6))
                tags.append(pill)
            return {"base": img, "tags": tags, "tag_x": x}, lh
        if kind == "chips":
            parts = []
            for c in _items(ln.get("chips") or [], "text"):
                tx = c["text"]
                if tx in ("+", "=", "→", "->", "×"):
                    parts.append(text_sprite(f" {tx} ", f, dim))
                else:
                    col = self.c(c.get("color", "muted"))
                    parts.append(_pill(ctx, tx, self.fs, white if c.get("solid") else col, col, col,
                                       0.85 if c.get("solid") else 0.16, h=f.size * 1.45, radius=self.s(8)))
            w = int(sum((s.advance if hasattr(s, "advance") else s.w) for s in parts) + self.s(8) * len(parts))
            img = np.zeros((int(lh * 1.3), max(1, w), 4), F32)
            x = 0
            for s in parts:
                if hasattr(s, "advance"):
                    paste(img, s.img, int(x - s.ax), int(lh * 0.65 + s.ascent * 0.36 - s.ay))
                    x += s.advance
                else:
                    paste(img, s.img, int(x), int(lh * 0.65 - s.h / 2))
                    x += s.w + self.s(8)
            return img, lh * 1.3
        if kind == "ok":
            s = text_sprite("✓ " + txt, f, self.c("primary"))
            img = np.zeros((int(lh), int(s.advance + f.size), 4), F32)
            paste(img, s.img, int(f.size * 0.2 - s.ax), int(lh / 2 + s.ascent * 0.36 - s.ay))
            return img, lh
        if kind == "question":
            opts = ln.get("options") or ["Sim", "Não"]
            hq = f.size * (2.4 + 1.5 * len(opts))
            box = card_image(self.cw, hq, self.s(12), (0.1, 0.06, 0.05), 0.6, self.c("warning"), self.s(1.6), 0.8,
                             top_highlight=0.0)
            q = text_sprite(txt, fb, white)
            paste(box, q.img, int(f.size * 0.8 - q.ax), int(f.size * 1.5 - q.ay))
            rows = []
            for j, o in enumerate(opts):
                s = text_sprite(f"{j + 1}. {o}", f, mut)
                rows.append(s)
            return {"base": box, "opts": rows, "sel": ln.get("select"), "sel_t": float(ln.get("select_t", 1.0))}, hq + f.size * 0.5
        if kind == "progress":
            s = text_sprite(txt, f, white)
            return {"label": s, "dur": float(ln.get("dur", 2.0))}, lh * 1.8
        if kind == "thumbs":
            return self._thumbs(ln), f.size * 6.2
        s = text_sprite(txt, f, self.c(ln.get("color", "muted")))
        img = np.zeros((int(lh), int(s.advance + f.size), 4), F32)
        paste(img, s.img, int(-s.ax), int(lh / 2 + s.ascent * 0.36 - s.ay))
        return img, lh

    def _prompt_sprite(self, txt, acc):
        f = self.f
        s = text_sprite("› " + txt, f, (0.12, 0.1, 0.08))
        h = f.size * 1.6
        w = min(self.cw, s.advance + f.size * 1.4)
        img = card_image(w, h, self.s(7), (0.93, 0.86, 0.72), 0.95, None, 0, 0, top_highlight=0.0)
        paste(img, s.img[:, :int(s.ax + w - f.size * 0.7)], int(f.size * 0.7 - s.ax), int(h / 2 + s.ascent * 0.36 - s.ay))
        return img

    def _thumbs(self, ln):
        from engine.ffmpeg import read_frame_at
        path = ln.get("path") or (self.ctx.sources.get(ln.get("source", "main")) or {}).get("path")
        times = ln.get("times") or [1, 3, 5, 7, 9, 11]
        labels = ln.get("labels") or [""] * len(times)
        n = len(times)
        tw = (self.cw - self.f.size * 1.4 - (n - 1) * self.s(8)) / n
        th = self.f.size * 4.2
        out = []
        for t in times:
            fr = read_frame_at(path, float(t), size=(int(tw * 2), int(tw * 2 * 16 / 9))) if path else None
            if fr is None:
                fr = np.full((int(th), int(tw), 3), 40, np.uint8)
            im = rgb_to_sprite_img(cover(fr, (int(tw), int(th))), rounded_rect_mask(int(tw), int(th), self.s(6)))
            out.append(im)
        labs = [text_sprite(str(l_), self.ctx.font("mono", self.p["font_size"] * 0.6 * self.scale), self.c("dim")) for l_ in labels]
        return {"thumbs": out, "labels": labs, "tw": tw, "th": th}

    def _typed_prompt(self, txt, n):
        key = (txt, n)
        if key not in self.type_cache:
            if len(self.type_cache) > 64:
                self.type_cache.clear()
            self.type_cache[key] = text_sprite(txt[:n], self.f, self.c("text"))
        return self.type_cache[key]

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        W, H = self.W_, self.H_
        img = self.chrome.copy()
        x_c, y_c = int(self.pad), int(self.bar + self.pad * 0.7)
        view = np.zeros((int(self.view_h), int(self.cw), 4), F32)
        visible = [ln for ln in self.lines if lt >= ln["t"]]
        bottom = max([ln["y"] + ln["h"] for ln in visible] + [0])
        target = max(0.0, bottom - self.view_h + self.f.size * 0.5)
        # smooth auto-scroll: ease towards the target as lines arrive
        prev = [ln for ln in visible if lt - ln["t"] < 0.35]
        if prev:
            q = easing.get("smooth")(min(1.0, (lt - prev[-1]["t"]) / 0.35))
            before = max(0.0, max([l2["y"] + l2["h"] for l2 in visible if l2 is not prev[-1]] + [0]) - self.view_h + self.f.size * 0.5)
            scroll = before + (target - before) * q
        else:
            scroll = target
        if self.header:
            tile, name, sub = self.header
            hy = -scroll
            paste(view, tile.img, int(0), int(hy + self.f.size * 0.2))
            paste(view, name.img, int(tile.w + self.f.size * 0.5 - name.ax), int(hy + self.f.size * 1.2 - name.ay))
            if sub:
                paste(view, sub.img, int(tile.w + self.f.size * 0.5 - sub.ax), int(hy + self.f.size * 2.4 - sub.ay))
        for ln in visible:
            yy = ln["y"] - scroll
            if yy > self.view_h or yy + ln["h"] < 0:
                continue
            e = easing.progress(lt, ln["t"], 0.28)
            spr, kind = ln["spr"], ln["kind"]
            dy = (1 - e) * self.f.size * 0.6
            if isinstance(spr, np.ndarray):
                paste(view, spr * e, 0, int(yy + dy))
            elif kind == "row":
                paste(view, spr["base"] * e, 0, int(yy + dy))
                x = spr["tag_x"]
                for j, tg in enumerate(spr["tags"]):
                    te = easing.progress(lt, ln["t"] + 0.25 + 0.12 * j, 0.3)
                    if te > 0:
                        paste(view, tg.img * te, int(x), int(yy + (ln["h"] - tg.h) / 2))
                        x += tg.w + self.s(8)
            elif kind == "question":
                paste(view, spr["base"] * e, 0, int(yy + dy))
                for j, s in enumerate(spr["opts"]):
                    oy = yy + self.f.size * (2.6 + 1.5 * j)
                    sel = spr["sel"] is not None and j == spr["sel"] and lt >= ln["t"] + spr["sel_t"]
                    if sel:
                        hl = card_image(self.cw - self.f.size, self.f.size * 1.4, self.s(6), self.c("primary"), 0.18,
                                        self.c("primary"), self.s(1.4), 0.8, top_highlight=0)
                        paste(view, hl * e, int(self.f.size * 0.5), int(oy - self.f.size * 0.25))
                    paste(view, s.img * e, int(self.f.size * 0.9 - s.ax), int(oy + s.ascent - s.ay + self.f.size * 0.2))
            elif kind == "progress":
                s = spr["label"]
                paste(view, s.img * e, int(self.f.size * 1.2 - s.ax), int(yy + s.ascent - s.ay + self.f.size * 0.2))
                q = easing.progress(lt, ln["t"] + 0.2, spr["dur"], "gentle")
                bw = self.cw - self.f.size * 1.2
                track = card_image(bw, self.f.size * 0.4, self.f.size * 0.2, self.c("dim"), 0.35, None, 0, 0, top_highlight=0)
                paste(view, track * e, int(self.f.size * 1.2), int(yy + self.f.size * 1.45))
                if q > 0.01:
                    fill = card_image(max(4, bw * q), self.f.size * 0.4, self.f.size * 0.2, self.c(self.p["accent"]), 1.0, None,
                                      0, 0, top_highlight=0)
                    paste(view, fill * e, int(self.f.size * 1.2), int(yy + self.f.size * 1.45))
            elif kind == "thumbs":
                x = self.f.size * 1.4
                for j, (th_img, lab) in enumerate(zip(spr["thumbs"], spr["labels"])):
                    te = easing.progress(lt, ln["t"] + 0.08 * j, 0.3)
                    if te > 0:
                        paste(view, th_img * te, int(x), int(yy + (1 - te) * self.f.size * 0.8))
                        paste(view, lab.img * te, int(x + spr["tw"] / 2 - lab.advance / 2 - lab.ax),
                              int(yy + spr["th"] + lab.ascent * 1.5 - lab.ay))
                    x += spr["tw"] + self.s(8)
        paste(img, view, x_c, y_c)
        if p["input"]:
            iy = int(H - self.pad * 0.6 - self.input_h)
            box = card_image(self.cw, self.input_h, self.s(10), (0.05, 0.05, 0.05), 0.9, self.c("dim"), self.s(1.4), 0.9,
                             top_highlight=0)
            paste(img, box, x_c, iy)
            base = iy + self.input_h / 2 + self.f.size * 0.36
            paste(img, self.caret.img, int(x_c + self.f.size * 0.6 - self.caret.ax), int(base - self.caret.ay))
            typing = None
            for ln in self.typed:
                txt = str(ln["ln"].get("text", ""))
                d = len(txt) / max(1.0, p["cps"])
                if ln["t"] - d - 0.15 <= lt < ln["t"]:
                    typing = (txt, int(len(txt) * easing.clamp01((lt - (ln["t"] - d - 0.15)) / d)))
            tx = x_c + self.f.size * 1.6
            if typing and typing[1] > 0:
                s = self._typed_prompt(*typing)
                room = int(self.cw - self.f.size * 2.5)
                cut = max(0, int(s.advance - room))
                paste(img, s.img[:, cut:], int(tx - s.ax), int(base - s.ay))
                tx += min(s.advance, room)
            if (lt * 1.6) % 1 < 0.6:
                cm = np.ones((int(self.f.size * 1.1), max(2, int(self.s(3)))), F32)
                paste(img, premult(self.c(p["accent"]), cm), int(tx + self.s(3)), int(base - self.f.size * 0.85))
        canvas.sprite(Sprite(img), self.x + m["dx"], self.y + m["dy"], scale=m["sc"], opacity=m["op"], blur_px=m["blur"])


# =========================================================================== app window
@register("app_window", "window", "software", "program", "ui_window", "screen_window")
class AppWindow(Component):
    """Desktop app window with a screenshot/video/PDF: 3D swing-in, zoom-to-region, cursor/click, highlights, cutouts."""
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"path": None, "source": None, "src_in": 0.0, "page": 0, "title": "", "app": None, "chrome": "mac",
                "w": None, "aspect": None, "tilt": [5, -12], "tilt_in": True, "float": True, "zoom": [],
                "cutouts": [], "cursor": [], "highlight": [], "accent": "primary", "dim_on_cutout": 0.45,
                "reflection": False, "content_fit": "cover"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.media = MediaSource(ctx, p["path"], p["source"], p["src_in"], p["page"], self.dur)
        w = self.s(p["w"] or (1240 if ctx.landscape else 940))
        w = min(w, ctx.safe_w * 0.98)
        asp = p["aspect"] or self.media.aspect
        bar = self.s(44)
        ch = w / asp
        max_h = ctx.safe_h * (0.78 if ctx.landscape else 0.56)
        if ch + bar > max_h:
            ch = max_h - bar
        self.cw, self.ch = int(w), int(ch)
        self.Hw = int(ch + bar)
        self.chrome, self.bar = window_chrome(ctx, self.cw, self.Hw, p["title"], p["app"], p["chrome"], bar_h=bar)
        r = self.s(18)   # square top corners (under the title bar), rounded bottom corners
        self.content_mask = rounded_rect_mask(self.cw, self.ch + int(r * 2), r)[-self.ch:]
        self.zoom = sorted(_items(p["zoom"], "region"), key=lambda z: z.get("t", 0))
        self.cut = []
        for c in _items(p["cutouts"], "region"):
            self.cut.append(c)
        self.cursor = sorted(_items(p["cursor"], "to"), key=lambda c: c.get("t", 0))
        from components.screen import cursor_sprite
        self.cursor_spr = cursor_sprite(ctx, 46)
        self._cache_key, self._cache = None, None
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.cw, self.Hw)
        self.cut_cache = {}

    def _region(self, lt):
        reg = [0, 0, 1, 1]
        for i, z in enumerate(self.zoom):
            t0, d = float(z.get("t", 0)), float(z.get("dur", 0.7))
            if lt < t0:
                break
            reg = lerp_region(reg, z["region"], easing.get("swift")((lt - t0) / d))
        return reg

    def _content(self, lt):
        reg = self._region(lt)
        key = (tuple(round(v, 4) for v in reg), self.media.kind == "video" and int(lt * self.ctx.fps))
        if key != self._cache_key:
            fr = self.media.frame(lt)
            if reg == [0, 0, 1, 1] or reg == (0, 0, 1, 1):
                img = cover(fr, (self.cw, self.ch)) if self.p["content_fit"] == "cover" else zoom_region(fr, reg, (self.cw, self.ch))
            else:
                img = zoom_region(fr, reg, (self.cw, self.ch))
            self._cache_key, self._cache = key, (img, reg)
        return self._cache

    def _to_screen(self, nx, ny, reg, cx, cy):
        """Media-normalized point -> screen coords (flat approximation, ignores the small idle tilt)."""
        x0, y0, x1, y1 = reg
        u = (nx - x0) / max(1e-6, x1 - x0)
        v = (ny - y0) / max(1e-6, y1 - y0)
        return cx - self.cw / 2 + u * self.cw, cy - self.Hw / 2 + self.bar + v * self.ch

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        content, reg = self._content(lt)
        win = self.chrome.copy()
        paste(win, rgb_to_sprite_img(content, self.content_mask), 0, self.bar)
        # highlight boxes on the content
        if p["highlight"]:
            vl = VLayer(0, 0, self.cw, self.Hw)
            for h in _items(p["highlight"], "region"):
                e = easing.progress(lt, float(h.get("t", 0.5)), 0.4)
                if e <= 0:
                    continue
                a = self._to_screen(h["region"][0], h["region"][1], reg, self.cw / 2, self.Hw / 2)
                b = self._to_screen(h["region"][2], h["region"][3], reg, self.cw / 2, self.Hw / 2)
                pts = rounded_rect_path(a[0], a[1], b[0], b[1], self.s(8))
                from engine.raster import partial_path
                vl.polyline(partial_path(pts, e), self.c(h.get("color", p["accent"])), 1.0, self.s(3.5))
            hl = vl.float_img()
            if self.ctx.glow_on():
                hl, pg = glow(hl, self.ctx.glow_layers(0.5), self.c(p["accent"]), 0.6)
                paste(win, hl, -pg, -pg)
            else:
                paste(win, hl, 0, 0)
        # cursor
        if self.cursor:
            pos, click = None, 0.0
            prev = None
            for c in self.cursor:
                t0 = float(c.get("t", 0))
                if lt < t0 - 0.6:
                    break
                tgt = self._to_screen(c["to"][0], c["to"][1], reg, self.cw / 2, self.Hw / 2)
                if prev is None:
                    pos = tgt
                else:
                    q = easing.get("swift")(easing.clamp01((lt - (t0 - 0.6)) / 0.6))
                    pos = (prev[0] + (tgt[0] - prev[0]) * q, prev[1] + (tgt[1] - prev[1]) * q)
                if c.get("click") and t0 <= lt < t0 + 0.45:
                    click = (lt - t0) / 0.45
                prev = pos if lt >= t0 else prev or tgt
            if pos is not None:
                if click > 0:
                    vl = VLayer(pos[0] - 80, pos[1] - 80, pos[0] + 80, pos[1] + 80)
                    vl.circle(pos, self.s(14) + self.s(40) * click, self.c(p["accent"]), 1 - click, self.s(3))
                    paste(win, vl.float_img(), vl.x0, vl.y0)
                sc = 0.86 if 0 < click < 0.3 else 1.0
                cimg = cv2.resize(self.cursor_spr.img, None, fx=sc, fy=sc) if sc != 1.0 else self.cursor_spr.img
                paste(win, cimg, int(pos[0] - self.cursor_spr.ax * sc), int(pos[1] - self.cursor_spr.ay * sc))
        # 3D: swing in, then idle float
        tx, ty = p["tilt"] or [0, 0]
        e = easing.progress(lt, 0.0, 0.9, "smooth") if p["tilt_in"] else 1.0
        rx = tx + (1 - e) * 22
        ry = ty + (1 - e) * (-34)
        if p["float"]:
            rx += math.sin(lt * 0.7) * 1.4
            ry += math.cos(lt * 0.55) * 2.0
        cut_p = max([easing.progress(lt, float(c.get("t", 1.0)), 0.6, "swift") for c in self.cut] + [0.0])
        warped, wx, wy = perspective(win, rx, ry, 0.0, dist=3.2, shade=0.25, sheen=0.05)
        sc = (0.86 + 0.14 * e) * m["sc"]
        op = min(1.0, e * 2.0) * m["op"] * (1 - p["dim_on_cutout"] * cut_p)
        cx, cy = self.x + m["dx"], self.y + m["dy"] - (1 - e) * self.s(40)
        if p["reflection"]:
            ref = reflection(warped)
            canvas.blit(cv2.resize(ref, None, fx=sc, fy=sc), cx - wx * sc, cy - wy * sc + warped.shape[0] * sc, opacity=op)
        img = cv2.resize(warped, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if abs(sc - 1) > 1e-3 else warped
        canvas.blit(img, cx - wx * sc, cy - wy * sc, opacity=op, record=False)
        # cutouts: UI regions lift out of the window as enlarged floating cards
        for i, c in enumerate(self.cut):
            t0 = float(c.get("t", 1.0))
            q = easing.progress(lt, t0, float(c.get("dur", 0.65)), "swift")
            if q <= 0:
                continue
            key = i
            if key not in self.cut_cache:
                fr = self.media.frame(lt)
                crop = crop_region(fr, c["region"])
                ch_, cw_ = crop.shape[:2]
                spr = rgb_to_sprite_img(crop, rounded_rect_mask(cw_, ch_, max(4, min(cw_, ch_) * 0.06)))
                ring = premult(self.c(c.get("color", p["accent"])), rounded_rect_mask(cw_, ch_, max(4, min(cw_, ch_) * 0.06),
                                                                                    stroke=max(2.0, cw_ * 0.006)))
                spr = ring + spr * (1 - ring[..., 3:4])
                spr, ps = drop_shadow(spr, (0, int(self.s(18))), self.s(30), 0.6)
                self.cut_cache[key] = (spr, ps, cw_, ch_)
            spr, ps, cw_, ch_ = self.cut_cache[key]
            a = self._to_screen(c["region"][0], c["region"][1], reg, cx, cy)
            b = self._to_screen(c["region"][2], c["region"][3], reg, cx, cy)
            sx0, sy0 = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            on_screen_w = max(4.0, b[0] - a[0]) * sc
            to = c.get("to") or [cx / self.ctx.W, cy / self.ctx.H]
            tx_, ty_ = to[0] * self.ctx.W, to[1] * self.ctx.H
            target_w = min(self.ctx.safe_w * 0.92, on_screen_w * float(c.get("scale", 1.7)))
            k0, k1 = on_screen_w / cw_, target_w / cw_
            k = k0 + (k1 - k0) * q
            x = sx0 + (tx_ - sx0) * q
            y = sy0 + (ty_ - sy0) * q + math.sin(lt * 1.4 + i) * self.s(4) * q
            rot = (1 - q) * 0 + q * float(c.get("rot", -1.5))
            canvas.sprite(Sprite(spr, ps + cw_ / 2, ps + ch_ / 2), x, y, scale=k, rot=rot, opacity=m["op"] * min(1, q * 3))
            if c.get("label") and q > 0.6:
                mono = self.ctx.font("mono", self.ctx.size("label") * 1.1)
                lab = text_sprite(str(c["label"]).upper(), mono, self.c(c.get("color", p["accent"])),
                                  self.ctx.tracking("label") * mono.size)
                le = easing.progress(lt, t0 + 0.45, 0.3)
                canvas.blit(lab.img, x - lab.advance / 2 - lab.ax, y - ch_ * k / 2 - self.s(22) - lab.ay, opacity=le * m["op"])


# =========================================================================== device mockups
DEVICE_SPEC = {   # screen aspect (w/h), default width px@1080, bezel px, body radius px, screen radius px
    "phone": (9 / 19.5, 420, 16, 66, 50), "tablet": (3 / 4, 640, 24, 42, 22), "laptop": (16 / 10, 980, 16, 22, 6),
    "monitor": (16 / 9, 1000, 12, 16, 4), "browser": (16 / 10, 1000, 0, 18, 0),
}


@register("device", "mockup", "phone", "laptop", "monitor", "tablet", "browser")
class Device(Component):
    """Phone / tablet / laptop / monitor / browser mockup with an image or video on screen; 3D tilt-in and float."""
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"kind": None, "path": None, "source": None, "src_in": 0.0, "page": 0, "w": None, "tilt": [6, -16],
                "tilt_in": True, "float": True, "reflection": True, "url": "seu-projeto.com", "color": "dark",
                "content_x": 0.5, "content_y": 0.5}

    def prepare(self):
        p, ctx = self.p, self.ctx
        comp = self.spec.get("component")
        kind = p["kind"] or (comp if comp in DEVICE_SPEC else "laptop")
        self.kind = kind
        asp, w0, bez, rad, srad = DEVICE_SPEC[kind]
        self.media = MediaSource(ctx, p["path"], p["source"], p["src_in"], p["page"], self.dur)
        W = self.s(p["w"] or w0)
        if kind == "phone":
            W = min(W, ctx.safe_h * 0.62 * asp)
        bz = self.s(bez)
        top = self.s(40) if kind == "browser" else 0
        sw = W - 2 * bz
        sh = sw / asp
        max_h = ctx.safe_h * (0.74 if ctx.landscape else 0.6)
        if sh + 2 * bz + top > max_h:
            sh = max_h - 2 * bz - top
            sw = sh * asp
            W = sw + 2 * bz
        bodyH = sh + 2 * bz + top
        extra = 0
        if kind == "laptop":
            extra = self.s(34)
        elif kind == "monitor":
            extra = self.s(150)
        Wt = int(W * (1.16 if kind == "laptop" else 1.0)) + 2
        Ht = int(bodyH + extra) + 2
        img = np.zeros((Ht, Wt, 4), F32)
        ox = (Wt - W) / 2
        body_col = (0.09, 0.09, 0.1) if p["color"] == "dark" else (0.78, 0.79, 0.81)
        if kind == "browser":
            chrome, bar = window_chrome(ctx, int(W), int(bodyH), "", None, "mac", bar_h=top)
            paste(img, chrome, int(ox), 0)
            mono = ctx.font("mono", 18)
            url = text_sprite(str(p["url"]), mono, self.c("muted"))
            pill = card_image(W * 0.5, top * 0.62, top * 0.31, (0.2, 0.2, 0.22), 1.0, None, 0, 0, top_highlight=0)
            paste(img, pill, int(ox + W * 0.25), int(top * 0.19))
            paste(img, url.img, int(ox + W * 0.5 - url.advance / 2 - url.ax), int(top * 0.5 + url.ascent * 0.36 - url.ay))
        else:
            body = card_image(W, bodyH, self.s(rad), body_col, 1.0, (0.35, 0.35, 0.38), self.s(2), 0.9, top_highlight=0.05)
            paste(img, body, int(ox), 0)
        if kind == "laptop":
            deck = np.zeros((int(extra), Wt), np.uint8)
            pts = np.array([[0, extra * 0.15], [Wt, extra * 0.15], [Wt - Wt * 0.02, extra], [Wt * 0.02, extra]], np.float64)
            cv2.fillPoly(deck, [(pts * 4).astype(np.int32)], 255, cv2.LINE_AA, 2)
            dimg = premult((0.62, 0.63, 0.66) if p["color"] != "dark" else (0.2, 0.2, 0.22), deck.astype(F32) / 255)
            grad = np.linspace(1.15, 0.7, int(extra), dtype=F32)[:, None, None]
            dimg[..., :3] *= grad
            paste(img, dimg, 0, int(bodyH))
            notch = card_image(Wt * 0.16, extra * 0.28, extra * 0.14, (0.05, 0.05, 0.05), 0.9, None, 0, 0, top_highlight=0)
            paste(img, notch, int(Wt * 0.42), int(bodyH + extra * 0.15))
        elif kind == "monitor":
            neck = card_image(W * 0.1, extra * 0.75, self.s(6), body_col, 1.0, None, 0, 0, top_highlight=0.04)
            paste(img, neck, int(Wt / 2 - W * 0.05), int(bodyH - 2))
            foot = card_image(W * 0.34, extra * 0.16, extra * 0.08, body_col, 1.0, (0.35, 0.35, 0.38), self.s(1.5), 0.9,
                              top_highlight=0.06)
            paste(img, foot, int(Wt / 2 - W * 0.17), int(bodyH + extra * 0.78))
        self.frame = img
        self.scr = (int(ox + bz), int(bz + top), int(sw), int(sh))
        self.scr_mask = rounded_rect_mask(int(sw), int(sh), self.s(srad)) if srad else np.ones((int(sh), int(sw)), F32)
        if kind == "phone":   # dynamic island
            isl = card_image(sw * 0.3, self.s(30), self.s(15), (0, 0, 0), 1.0, None, 0, 0, top_highlight=0)
            self.island = (isl, int(ox + bz + sw * 0.35), int(bz + self.s(16)))
        else:
            self.island = None
        yy = np.linspace(0, 1, int(sh), dtype=F32)[:, None]
        xx = np.linspace(0, 1, int(sw), dtype=F32)[None, :]
        self.glare = np.clip(0.07 - (xx + yy - 0.55) * 0.12, 0, 0.07) * self.scr_mask
        self.Wt, self.Ht = Wt, Ht
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, Wt, Ht)
        self._key, self._img = None, None

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        key = self.media.kind == "video" and int(lt * self.ctx.fps)
        if key != self._key or self._img is None:
            x0, y0, sw, sh = self.scr
            img = self.frame.copy()
            scr = cover(self.media.frame(lt), (sw, sh), p["content_x"], p["content_y"])
            s = rgb_to_sprite_img(scr, self.scr_mask)
            s[..., :3] += self.glare[..., None]
            paste(img, s, x0, y0)
            if self.island:
                paste(img, *self.island)
            self._key, self._img = key, img
        tx, ty = p["tilt"] or [0, 0]
        e = easing.progress(lt, 0.0, 1.0, "smooth") if p["tilt_in"] else 1.0
        rx = tx + (1 - e) * 18
        ry = ty + (1 - e) * 40
        if p["float"]:
            rx += math.sin(lt * 0.8) * 1.5
            ry += math.cos(lt * 0.6) * 2.5
        warped, wx, wy = perspective(self._img, rx, ry, 0, dist=3.0, shade=0.3, sheen=0.06)
        sc = (0.84 + 0.16 * e) * m["sc"]
        cx, cy = self.x + m["dx"], self.y + m["dy"] + (1 - e) * self.s(60) + math.sin(lt * 1.1) * self.s(5) * (p["float"])
        op = min(1.0, e * 2) * m["op"]
        img = cv2.resize(warped, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if abs(sc - 1) > 1e-3 else warped
        if p["reflection"]:
            ref = reflection(img, 0.28, 0.18)
            canvas.blit(ref, cx - wx * sc, cy - wy * sc + img.shape[0] + self.s(6), opacity=op)
        canvas.blit(img, cx - wx * sc, cy - wy * sc, opacity=op)


# =========================================================================== file chip / drop
EXT_COLORS = {"mp4": "info", "mov": "info", "pdf": "negative", "dwg": "warning", "dxf": "warning", "kmz": "primary",
              "kml": "primary", "xlsx": "primary", "csv": "primary", "py": "warning", "png": "info", "jpg": "info"}


@register("file_chip", "file_drop", "upload", "file", "drag_drop")
class FileChip(Component):
    """A file pill (name + meta, colored extension badge) flies into a dashed drop zone that flashes and confirms."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"name": "video.mp4", "meta": None, "from": None, "to": None, "drop_box": True, "label": "SOLTE AQUI",
                "t_drop": 0.9, "box_w": 620, "box_h": 260}

    def prepare(self):
        p, ctx = self.p, self.ctx
        ext = str(p["name"]).rsplit(".", 1)[-1].lower() if "." in str(p["name"]) else "file"
        col = self.c(EXT_COLORS.get(ext, "primary"))
        f = ctx.font("mono", 30 * self.scale)
        fs = ctx.font("mono", 22 * self.scale)
        name = text_sprite(str(p["name"]), f, self.c("text"))
        meta = text_sprite(str(p["meta"]), fs, self.c("muted")) if p["meta"] else None
        badge_txt = text_sprite(ext.upper()[:4], ctx.font("mono_bold", 18 * self.scale), (0.05, 0.05, 0.05))
        bh = self.s(64)
        bw = self.s(30) + bh + name.advance + (meta.advance + self.s(24) if meta else 0) + self.s(30)
        card = card_image(bw, bh + self.s(20), self.s(18), (0.1, 0.1, 0.11), 0.96, self.c("dim"), self.s(1.6), 0.9)
        badge = card_image(bh, bh * 0.72, self.s(10), col, 1.0, None, 0, 0, top_highlight=0.1)
        paste(badge, badge_txt.img, int(bh / 2 - badge_txt.advance / 2 - badge_txt.ax),
              int(bh * 0.36 + badge_txt.ascent * 0.36 - badge_txt.ay))
        paste(card, badge, int(self.s(14)), int((bh + self.s(20)) / 2 - bh * 0.36))
        base = (bh + self.s(20)) / 2 + name.ascent * 0.36
        paste(card, name.img, int(self.s(30) + bh - name.ax), int(base - name.ay))
        if meta:
            paste(card, meta.img, int(self.s(30) + bh + name.advance + self.s(24) - meta.ax), int(base - meta.ay))
        card, ps = drop_shadow(card, (0, int(self.s(12))), self.s(22), 0.55)
        self.chip = Sprite(card)
        self.bw, self.bh = self.s(p["box_w"]), self.s(p["box_h"])
        self.to = p["to"] or [self.x / ctx.W, self.y / ctx.H]
        self.frm = p["from"] or [self.to[0] - 0.12, self.to[1] - 0.22]
        mono = ctx.font("mono", ctx.size("label") * self.scale)
        self.lab = text_sprite(str(p["label"]).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size) if p["label"] else None
        self.ok = text_sprite("✓", ctx.font("heading", 54 * self.scale), self.c("primary"))

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        W, H = self.ctx.W, self.ctx.H
        tx, ty = self.to[0] * W, self.to[1] * H
        if p["drop_box"]:
            e = easing.progress(lt, 0.0, 0.4)
            vl = VLayer(tx - self.bw, ty - self.bh, tx + self.bw, ty + self.bh)
            pts = rounded_rect_path(tx - self.bw / 2, ty - self.bh / 2, tx + self.bw / 2, ty + self.bh / 2, self.s(24))
            flash = max(0.0, 1 - abs(lt - p["t_drop"]) / 0.3)
            col = self.c("primary") if lt >= p["t_drop"] else self.c("dim")
            from engine.raster import path_length, partial_path
            L = path_length(pts)
            n = 34
            for k in range(n):
                seg = partial_path(pts, (k + 0.55) / n * e, k / n * e)
                if seg:
                    vl.polyline(seg, col, 0.9 * m["op"], self.s(2.6))
            canvas.layer(vl, 1.0, self.ctx.glow_layers(0.6), (0.4 + flash) if self.ctx.glow_on() else 0)
            if flash > 0:
                canvas.fill(self.c("primary"), 0.08 * flash * m["op"],
                            (tx - self.bw / 2, ty - self.bh / 2, tx + self.bw / 2, ty + self.bh / 2))
            if self.lab is not None and lt < p["t_drop"]:
                canvas.blit(self.lab.img, tx - self.lab.advance / 2 - self.lab.ax, ty + self.bh / 2 - self.s(26) - self.lab.ay,
                            opacity=e * m["op"] * 0.8)
        q = easing.progress(lt, 0.1, max(0.3, p["t_drop"] - 0.1), "swift")
        fx, fy = self.frm[0] * W, self.frm[1] * H
        x = fx + (tx - fx) * q
        y = fy + (ty - fy) * q - math.sin(q * math.pi) * self.s(80)
        settle = easing.progress(lt, p["t_drop"], 0.3, "back_out")
        sc = (1.08 - 0.08 * settle) if lt >= p["t_drop"] else 1.08
        canvas.sprite(self.chip, x, y, scale=sc * m["sc"], rot=(1 - q) * -6, opacity=min(1, lt * 5) * m["op"])
        if lt >= p["t_drop"] + 0.2:
            e2 = easing.progress(lt, p["t_drop"] + 0.2, 0.35, "back_out")
            canvas.sprite(self.ok, tx + self.chip.w / 2 * sc - self.s(10), y - self.chip.h / 2 * sc + self.s(14), scale=max(0, e2),
                          opacity=m["op"])


# =========================================================================== chat / poll
@register("chat_poll", "chat_bubble", "poll", "question_bubble", "comment_bubble", "comments")
class ChatPoll(Component):
    """Chat bubble with typed question + answer pills (one gets picked), or a stack of comment bubbles."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"question": "você sabia dessa?", "options": [], "select": None, "select_t": 1.8, "light": True,
                "comments": [], "w": 760, "cps": 30, "stagger": 0.16}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.Wb = self.s(p["w"])
        fg = (0.1, 0.09, 0.08) if p["light"] else self.c("text")
        fill = (0.96, 0.94, 0.9) if p["light"] else self.c("surface")
        self.f = ctx.font("heading", 38 * self.scale)
        self.fg, self.fill = fg, fill
        self.bubble_h = self.s(96)
        self.bubble = card_image(self.Wb, self.bubble_h, self.bubble_h / 2, fill, 0.98, None, 0, 0, top_highlight=0)
        self.bubble, self.bp = drop_shadow(self.bubble, (0, int(self.s(10))), self.s(24), 0.5)
        s_ = int(self.s(34))   # small speech-bubble glyph
        vl = VLayer(0, 0, s_ + 4, s_ + 4)
        vl.polyline(rounded_rect_path(2, 2, s_ + 2, s_ * 0.78, s_ * 0.22), fg, 1.0, max(1.5, self.s(2.6)), True)
        vl.polyline([(s_ * 0.3, s_ * 0.78), (s_ * 0.24, s_ + 1), (s_ * 0.5, s_ * 0.78)], fg, 1.0, max(1.5, self.s(2.6)))
        self.icon = Sprite(vl.float_img(), 0, (s_ + 4) / 2)
        self.opts = []
        fo = ctx.font("heading", 30 * self.scale)
        for i, o in enumerate(p["options"]):
            colors = ["negative", "warning", "info", "primary"]
            col = self.c(colors[i % 4])
            self.opts.append(_pill(ctx, o, fo, (1, 1, 1), col, col, 0.85, h=self.s(64), radius=self.s(32)))
        self.comments = []
        for c in _items(p["comments"], "text"):
            user = text_sprite(str(c.get("user", "@usuario")), ctx.font("mono_bold", 22 * self.scale), self.c("primary"))
            body_f = ctx.font("body", 30 * self.scale)
            lines = wrap_lines(str(c.get("text", "")), body_f, self.Wb - self.s(60), 2)
            spr = [text_sprite(l_, body_f, self.c("text")) for l_ in lines]
            h = self.s(40) + user.ascent + len(spr) * body_f.size * 1.25 + self.s(16)
            card = card_image(self.Wb, h, self.s(24), self.c("surface"), 0.92, self.c("dim"), self.s(1.4), 0.9)
            paste(card, user.img, int(self.s(28) - user.ax), int(self.s(24) + user.ascent - user.ay))
            y = self.s(24) + user.ascent + body_f.size * 1.2
            for s in spr:
                paste(card, s.img, int(self.s(28) - s.ax), int(y - s.ay))
                y += body_f.size * 1.25
            self.comments.append(Sprite(card))
        self.cache = {}
        total_h = self.bubble_h + (self.s(90) * math.ceil(len(self.opts) / 2) if self.opts else 0) + \
            sum(c.h + self.s(16) for c in self.comments)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.Wb, total_h)
        self.total_h = total_h

    def _q(self, n):
        txt = str(self.p["question"])[:n]
        if txt not in self.cache:
            self.cache[txt] = text_sprite(txt, self.f, self.fg)
        return self.cache[txt]

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        top = self.y - self.total_h / 2
        y = top
        if p["question"]:
            raw, sc, op = _pop(lt, 0.0, 0.45)
            bx = self.x
            canvas.sprite(Sprite(self.bubble), bx, y + self.bubble_h / 2, scale=sc * m["sc"], opacity=op * m["op"])
            n = int(len(str(p["question"])) * easing.clamp01((lt - 0.25) * p["cps"] / max(1, len(str(p["question"])))))
            if n > 0 and raw >= 1:
                q = self._q(n)
                canvas.blit(q.img, bx - self.Wb / 2 + self.s(84) - q.ax, y + self.bubble_h / 2 + q.ascent * 0.36 - q.ay, opacity=m["op"])
                canvas.blit(self.icon.img, bx - self.Wb / 2 + self.s(30), y + self.bubble_h / 2 - self.icon.ay, opacity=m["op"] * 0.8)
            y += self.bubble_h + self.s(26)
        t_opts = 0.3 + len(str(p["question"])) / max(1, p["cps"])
        for i, o in enumerate(self.opts):
            r, c = divmod(i, 2)
            raw, sc, op = _pop(lt, t_opts + i * p["stagger"], 0.4)
            ox = self.x - self.Wb * 0.25 + c * self.Wb * 0.5 + (self.s(30) if r % 2 else 0)
            oy = y + r * self.s(86) + o.h / 2
            sel = p["select"] is not None and i == p["select"] and lt >= p["select_t"]
            k = 1 + 0.1 * easing.progress(lt, p["select_t"], 0.3, "back_out") if sel else 1.0
            dim = 0.45 if (p["select"] is not None and lt >= p["select_t"] and not sel) else 1.0
            canvas.sprite(o, ox, oy, scale=sc * k * m["sc"], opacity=op * m["op"] * dim)
        if self.opts:
            y += self.s(86) * math.ceil(len(self.opts) / 2)
        for i, c in enumerate(self.comments):
            raw, sc, op = _pop(lt, 0.2 + i * p["stagger"] * 2.2, 0.45)
            canvas.sprite(c, self.x, y + c.h / 2 + (1 - raw) * self.s(30), scale=(0.94 + 0.06 * min(1, sc)) * m["sc"],
                          opacity=op * m["op"])
            y += c.h + self.s(16)


# =========================================================================== stamp
@register("stamp", "seal", "rubber_stamp")
class Stamp(Component):
    """Rubber stamp slammed onto the scene ("APROVADO", "ANONIMIZADO") with ink texture and a small shake."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"text": "APROVADO", "color": "primary", "angle": -11, "size": 64}

    def prepare(self):
        p, ctx = self.p, self.ctx
        f = ctx.font("mono_bold", p["size"] * self.scale)
        t = text_sprite(str(p["text"]).upper(), f, (1, 1, 1), tracking_px=0.12 * f.size)
        w, h = t.advance + f.size * 1.4, f.size * 1.9
        mask = rounded_rect_mask(w, h, f.size * 0.25, stroke=f.size * 0.09)
        ins = int(f.size * 0.2)
        inner = rounded_rect_mask(mask.shape[1] - 2 * ins, mask.shape[0] - 2 * ins, f.size * 0.16, stroke=f.size * 0.035)
        sub = mask[ins:ins + inner.shape[0], ins:ins + inner.shape[1]]
        sub[...] = np.maximum(sub, inner[:sub.shape[0], :sub.shape[1]])
        txt_layer = np.zeros(mask.shape + (4,), F32)
        paste(txt_layer, t.img, int(f.size * 0.7 - t.ax), int(h / 2 + t.ascent * 0.36 - t.ay))
        a = np.maximum(mask, txt_layer[..., 3])
        rng = _rng(self.id)
        noise = cv2.GaussianBlur(rng.random(a.shape).astype(F32), (0, 0), 1.2)
        a = a * np.clip((noise - 0.18) * 2.4, 0.25, 1.0)
        self.spr = Sprite(premult(self.c(p["color"]), a, 0.92))

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        raw = easing.clamp01(lt / 0.22)
        sc = 2.3 - 1.3 * easing.get("expo_out")(raw) if raw < 1 else 1.0
        shake = math.sin(lt * 70) * self.s(3) * max(0.0, 1 - (lt - 0.22) / 0.25) if lt > 0.22 else 0
        canvas.sprite(self.spr, self.x + shake + m["dx"], self.y + m["dy"], scale=sc * m["sc"], rot=p["angle"],
                      opacity=min(1, raw * 2) * m["op"], blur_px=(1 - raw) * self.s(6))


# =========================================================================== thumb strip
@register("thumb_strip", "frames", "filmstrip", "frame_strip")
class ThumbStrip(Component):
    """Row of frames from a video (or a list of images) with labels; a highlight scans across them."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"source": "main", "path": None, "times": None, "n": 6, "images": [], "labels": [], "w": None,
                "title": None, "scan": True, "stagger": 0.09, "aspect": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        from engine.ffmpeg import probe, read_frame_at
        imgs = []
        if p["images"]:
            from components.media import load_rgb
            imgs = [load_rgb(x) for x in p["images"]]
        else:
            path = p["path"] or (ctx.sources.get(p["source"]) or {}).get("path")
            info = probe(path)
            dur = info.get("duration") or 10
            times = p["times"] or [dur * (i + 0.5) / p["n"] for i in range(p["n"])]
            for t in times:
                fr = read_frame_at(path, float(t), size=(360, int(360 * info["height"] / max(1, info["width"]))))
                imgs.append(fr if fr is not None else np.full((200, 360, 3), 30, np.uint8))
        n = max(1, len(imgs))
        W = self.s(p["w"] or (1500 if ctx.landscape else 960))
        W = min(W, ctx.safe_w)
        gap = self.s(14)
        tw = (W - (n - 1) * gap) / n
        asp = p["aspect"] or (imgs[0].shape[1] / imgs[0].shape[0] if imgs else 0.75)
        th = tw / max(0.4, min(asp, 1.8))
        self.tw, self.th, self.gap, self.W_ = tw, th, gap, W
        self.thumbs = [Sprite(rgb_to_sprite_img(cover(im, (int(tw), int(th))), rounded_rect_mask(int(tw), int(th), self.s(10))))
                       for im in imgs]
        mono = ctx.font("mono", ctx.size("label") * 0.95 * self.scale)
        self.labels = [text_sprite(str(l_), mono, self.c("muted")) for l_ in (p["labels"] or [])]
        self.title = text_sprite(str(p["title"]), ctx.font("mono_bold", 28 * self.scale), self.c("text")) if p["title"] else None
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, W, th + self.s(80))

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        x0 = self.x - self.W_ / 2
        y = self.y + m["dy"]
        if self.title is not None:
            canvas.blit(self.title.img, x0 - self.title.ax, y - self.th / 2 - self.s(24) - self.title.ay,
                        opacity=m["op"] * easing.progress(lt, 0, 0.3))
        n = len(self.thumbs)
        scan_i = int((lt - 0.3 - n * p["stagger"]) / 0.35) if p["scan"] else -1
        for i, th in enumerate(self.thumbs):
            e = easing.progress(lt, 0.1 + i * p["stagger"], 0.4)
            if e <= 0:
                continue
            x = x0 + i * (self.tw + self.gap) + self.tw / 2
            canvas.sprite(th, x, y + (1 - e) * self.s(30), opacity=e * m["op"], scale=0.94 + 0.06 * e)
            if 0 <= scan_i and scan_i % (n + 2) == i:
                vl = VLayer(x - self.tw, y - self.th, x + self.tw, y + self.th)
                vl.polyline(rounded_rect_path(x - self.tw / 2 - 3, y - self.th / 2 - 3, x + self.tw / 2 + 3, y + self.th / 2 + 3,
                                              self.s(10)), self.c("primary"), 1.0, self.s(3), True)
                canvas.layer(vl, m["op"], self.ctx.glow_layers(0.5), 0.6 if self.ctx.glow_on() else 0)
            if i < len(self.labels):
                lab = self.labels[i]
                canvas.blit(lab.img, x - lab.advance / 2 - lab.ax, y + self.th / 2 + self.s(28) - lab.ay, opacity=e * m["op"])


# =========================================================================== keyframe tracks
@register("keyframe_track", "keyframes", "graph_editor", "timeline_tracks")
class KeyframeTrack(Component):
    """Timeline tracks with diamond keyframes popping in and a playhead that lights them as it passes."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"tracks": [{"label": "aparece", "keys": [0.2, 0.55]}, {"label": "move", "keys": [0.35, 0.7]},
                           {"label": "duração", "keys": [0.5, 0.9]}], "w": None, "row_h": 92, "play_t": 0.5, "play_dur": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.W_ = min(self.s(p["w"] or (1200 if ctx.landscape else 900)), ctx.safe_w)
        self.rows = _items(p["tracks"], "label")
        self.rh = self.s(p["row_h"])
        self.H_ = self.rh * len(self.rows) + self.s(40)
        mono = ctx.font("mono", ctx.size("label") * 1.1 * self.scale)
        self.labs = [text_sprite(str(r.get("label", "")), mono, self.c("muted")) for r in self.rows]
        self.lab_w = max([l_.advance for l_ in self.labs] + [0]) + self.s(30)
        self.panel = glass(ctx, self.W_ + self.s(40), self.H_, border="dim", glow_s=0)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.W_ + self.s(40), self.H_)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        canvas.sprite(self.panel, self.x + m["dx"], self.y + m["dy"], opacity=m["op"] * 0.9)
        x0 = self.x - self.W_ / 2 + self.lab_w
        x1 = self.x + self.W_ / 2 - self.s(10)
        y0 = self.y - self.H_ / 2 + self.s(20) + m["dy"]
        play = easing.progress(lt, p["play_t"], p["play_dur"] or max(0.8, self.dur - p["play_t"] - 0.4), "gentle")
        vl = VLayer(x0 - self.lab_w, y0 - 10, x1 + 10, y0 + self.H_)
        hot = VLayer(x0 - 20, y0 - 10, x1 + 20, y0 + self.H_)
        for r, (row, lab) in enumerate(zip(self.rows, self.labs)):
            cy = y0 + r * self.rh + self.rh / 2
            canvas.blit(lab.img, x0 - self.lab_w + self.s(8) - lab.ax, cy + lab.ascent * 0.36 - lab.ay, opacity=m["op"])
            vl.line((x0, cy), (x1, cy), self.c("dim"), 0.6, self.s(1.5))
            keys = sorted(row.get("keys", []))
            pts = [(x0 + (x1 - x0) * k, cy) for k in keys]
            for j, (kx, ky) in enumerate(pts):
                e = easing.progress(lt, 0.15 + 0.08 * (r * 3 + j), 0.35, "back_out")
                if e <= 0:
                    continue
                d = self.s(13) * max(0.0, e)
                lit = play >= keys[j]
                tgt = hot if lit else vl
                col = self.c(row.get("color", "primary")) if lit else self.c("muted")
                tgt.fill_poly([(kx, ky - d), (kx + d, ky), (kx, ky + d), (kx - d, ky)], col, 1.0)
            if len(pts) > 1 and play > keys[0]:
                end_x = x0 + (x1 - x0) * min(play, keys[-1])
                hot.line(pts[0], (end_x, cy), self.c(row.get("color", "primary")), 0.7, self.s(2.5))
        px = x0 + (x1 - x0) * play
        if play > 0:
            vl.line((px, y0 - self.s(6)), (px, y0 + self.H_ - self.s(34)), self.c("warning"), 1.0, self.s(2.5))
        canvas.layer(vl, m["op"])
        canvas.layer(hot, m["op"], self.ctx.glow_layers(0.6), 0.8 if self.ctx.glow_on() else 0)


# =========================================================================== end card
@register("end_card", "outro", "follow_card", "profile_card")
class EndCard(Component):
    """Closing card: logo/avatar, @handle, tagline and a pulsing follow button (with a click)."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"handle": "@seu.perfil", "subtitle": "ENGENHARIA · DADOS · IA", "button": "seguir", "logo": None,
                "avatar": None, "handle_size": 84, "click_t": 1.6}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.logo = None
        if p["avatar"]:
            from components.media import load_rgb
            S = int(self.s(190))
            im = cover(load_rgb(p["avatar"]), (S, S))
            m = np.zeros((S, S), np.uint8)
            cv2.circle(m, (S * 2, S * 2), S * 2 - 8, 255, -1, cv2.LINE_AA, 2)
            av = rgb_to_sprite_img(im, m.astype(F32) / 255)
            ring = np.zeros((S, S), np.uint8)
            cv2.circle(ring, (S * 2, S * 2), S * 2 - 8, 255, max(2, int(self.s(4))) , cv2.LINE_AA, 2)
            av = premult(self.c("primary"), ring.astype(F32) / 255) + av * (1 - ring[..., None].astype(F32) / 255)
            self.logo = Sprite(av)
        elif p["logo"]:
            self.logo = logo_tile(ctx, p["logo"], self.s(170), "bare", glow_s=0.8)
        f, _ = fit_font(self.theme, "display", p["handle"], ctx.safe_w * 0.9, p["handle_size"] * ctx.px * self.scale, 20)
        self.handle = text_sprite(str(p["handle"]), f, self.c("text"), tracking_px=-0.02 * f.size)
        mono = ctx.font("mono", ctx.size("label") * 1.1 * self.scale)
        self.sub = text_sprite(str(p["subtitle"]).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size) if p["subtitle"] else None
        self.btn = _pill(ctx, p["button"], ctx.font("heading", 36 * self.scale), (0.05, 0.05, 0.05), self.c("primary"),
                         None, 1.0, padx=self.s(48), h=self.s(76)) if p["button"] else None

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        y = self.y - self.s(140) + m["dy"]
        if self.logo is not None:
            raw, sc, op = _pop(lt, 0.0, 0.5)
            canvas.sprite(self.logo, self.x, y, scale=sc * m["sc"], opacity=op * m["op"])
            y += self.logo.h / 2 * 0.7 + self.s(70)
        e = easing.progress(lt, 0.25, 0.5)
        canvas.blit(self.handle.img, self.x - self.handle.advance / 2 - self.handle.ax, y + (1 - e) * self.s(20) - self.handle.ay,
                    opacity=e * m["op"])
        y += self.s(60)
        if self.sub is not None:
            e2 = easing.progress(lt, 0.5, 0.5)
            canvas.blit(self.sub.img, self.x - self.sub.advance / 2 - self.sub.ax, y + self.sub.ascent - self.sub.ay, opacity=e2 * m["op"])
            y += self.s(90)
        if self.btn is not None:
            raw, sc, op = _pop(lt, 0.75, 0.45)
            pulse = 1 + 0.04 * math.sin(max(0.0, lt - 1.2) * 5.0) if lt > 1.2 else 1.0
            click = p["click_t"] is not None and p["click_t"] <= lt < p["click_t"] + 0.25
            canvas.sprite(self.btn, self.x, y, scale=sc * pulse * (0.92 if click else 1.0) * m["sc"], opacity=op * m["op"])
