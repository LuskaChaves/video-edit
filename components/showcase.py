"""Project / product presentation components (product-launch language, adapted to engineering).

title_card        kicker + masked title reveal + accent line + subtitle (+ logo, faint watermark word)
section_title     chapter opener: big number, accent bar, title sliding out of a mask
media_showcase    render/photo/video as a floating 3D card: swing-in, idle drift, ken burns, reflection, glow
callouts          image with numbered hotspots; leader lines draw out to labelled cards (feature callouts)
compare_slider    before/after images with an animated divider handle
option_cards      2-4 alternatives as cards (image, name, bullets, metric); flip in; the winner gets lit + badge
comparison_table  criteria x alternatives matrix: rows reveal, bars/dots fill, winner column glows, totals count
pros_cons         advantages / disadvantages columns with check / cross icons
gantt             schedule bars growing on a time axis (phases, milestones, today marker)
kpi_row           2-4 KPI cards counting up
bar_compare       horizontal bars (cost, time, volume) growing with counting values; best one highlighted
carousel          coverflow gallery cycling through images in 3D
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from components.base import Component, clamp_box_to_safe, register
from components.cards import glass, wrap_lines
from components.media import (MediaSource, cover, logo_tile, paste, perspective, reflection, rgb_to_sprite_img)
from components.ui import _items, _pill, _pop
from engine import easing
from engine.raster import (F32, Sprite, VLayer, card_image, drop_shadow, fit_font, glow, premult, radial_glow,
                           rounded_rect_mask, rounded_rect_path, text_sprite)


def _fmt_num(v: float, dec: int) -> str:
    s = f"{v:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _mask_reveal(canvas, spr, x, y, e, opacity=1.0):
    """Draw a text sprite rising out of an invisible mask at its own bottom edge (classic title reveal)."""
    if e <= 0:
        return
    img = spr.img
    h = img.shape[0]
    dy = int((1 - e) * h * 0.9)
    if h - dy <= 0:
        return
    canvas.blit(img[:h - dy], x - spr.ax, y - spr.ay + dy, opacity=opacity)


def _num_cache(ctx, font, color, glow_col=None):
    cache = {}

    def get(txt):
        if txt not in cache:
            if len(cache) > 160:
                cache.clear()
            cache[txt] = text_sprite(txt, font, color, glow_color=glow_col,
                                     glow_strength=0.5 if (glow_col and ctx.glow_on()) else 0, glow_layers=ctx.glow_layers())
        return cache[txt]
    return get


# =========================================================================== title card
@register("title_card", "title", "opener", "headline_card")
class TitleCard(Component):
    """Kicker label, title lines revealed from a mask, accent line, subtitle; optional logo and watermark word."""
    is_text = True
    default_in = "none"
    default_out = "blur_out"

    def defaults(self):
        return {"kicker": None, "title": "", "subtitle": None, "logo": None, "align": "center", "size": None,
                "line": True, "watermark": None, "accent": "primary", "max_lines": 3}

    def prepare(self):
        p, ctx = self.p, self.ctx
        size = p["size"] or (118 if ctx.landscape else 104)
        max_w = ctx.safe_w * (0.86 if ctx.landscape else 0.94)
        f = ctx.font("display", size * self.scale)
        raw_lines = []
        for chunk in str(p["title"]).split("\n"):
            raw_lines += wrap_lines(chunk, f, max_w, p["max_lines"])
        f2 = f
        widest = max([f.getlength(l_) for l_ in raw_lines] + [1])
        if widest > max_w:
            f2, _ = fit_font(self.theme, "display", max(raw_lines, key=len), max_w, f.size, 24)
        acc = self.c(p["accent"])
        self.lines = [text_sprite(l_, f2, self.c("text"), tracking_px=-0.03 * f2.size, gradient=(self.c("text"), tuple(0.82 * c + 0.18 * a for c, a in zip(self.c("text"), acc)))) for l_ in raw_lines]
        self.lh = f2.size * 1.05
        mono = ctx.font("mono", ctx.size("label") * 1.2 * self.scale)
        self.kicker = text_sprite(str(p["kicker"]).upper(), mono, acc, ctx.tracking("label") * mono.size) if p["kicker"] else None
        self.kick_font = mono
        fs = ctx.font("body", (40 if ctx.landscape else 38) * self.scale)
        self.sub = [text_sprite(l_, fs, self.c("muted")) for l_ in wrap_lines(str(p["subtitle"]), fs, max_w * 0.9, 2)] if p["subtitle"] else []
        self.sub_lh = fs.size * 1.3
        self.logo = logo_tile(ctx, p["logo"], self.s(120), "brand", glow_s=0.5) if p["logo"] else None
        self.wm = None
        if p["watermark"]:
            fw, _ = fit_font(self.theme, "display", str(p["watermark"]).upper(), ctx.W * 1.1, ctx.H * 0.42, 20)
            self.wm = text_sprite(str(p["watermark"]).upper(), fw, self.c("text"), tracking_px=-0.03 * fw.size, opacity=0.045)
        h = len(self.lines) * self.lh + (self.s(90) if self.kicker else 0) + len(self.sub) * self.sub_lh + self.s(60) + \
            (self.s(170) if self.logo else 0)
        self.h = h
        self.w = max([s.advance for s in self.lines] + [1])
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.w, h)
        self.cache = {}

    def _xa(self, adv):
        return self.x - adv / 2 if self.p["align"] == "center" else self.ctx.safe[0] + self.ctx.safe_w * 0.04

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env, kind_in="none")
        if m["op"] <= 0.003:
            return
        if self.wm is not None:
            e = easing.progress(lt, 0.0, 1.2)
            drift = lt * self.s(14)
            canvas.blit(self.wm.img, self.ctx.W / 2 - self.wm.advance / 2 - self.wm.ax - drift + self.s(40),
                        self.y + self.wm.ascent * 0.38 - self.wm.ay, opacity=e * m["op"])
        y = self.y - self.h / 2
        if self.logo is not None:
            raw, sc, op = _pop(lt, 0.0, 0.5)
            canvas.sprite(self.logo, self._xa(0) + (0 if p["align"] == "center" else self.logo.meta["size"] / 2), y + self.s(60),
                          scale=sc, opacity=op * m["op"])
            y += self.s(170)
        if self.kicker is not None:
            n = int(len(self.kicker.meta["text"]) * easing.clamp01((lt - 0.1) / 0.5))
            if n > 0:
                key = n
                if key not in self.cache:
                    self.cache[key] = text_sprite(self.kicker.meta["text"][:n], self.kick_font, self.c(p["accent"]),
                                                  self.ctx.tracking("label") * self.kick_font.size)
                k = self.cache[key]
                canvas.blit(k.img, self._xa(self.kicker.advance) - k.ax, y + self.kicker.ascent - k.ay, opacity=m["op"])
            y += self.s(90)
        for i, ln in enumerate(self.lines):
            e = easing.progress(lt, 0.28 + 0.12 * i, 0.75, "smooth")
            y += self.lh
            _mask_reveal(canvas, ln, self._xa(ln.advance), y - self.lh * 0.18 + m["dy"], e, m["op"])
        if p["line"]:
            e = easing.progress(lt, 0.55 + 0.1 * len(self.lines), 0.7, "swift")
            if e > 0:
                Lw = self.s(240) * e
                x0 = self.x - Lw / 2 if p["align"] == "center" else self._xa(0)
                vl = VLayer(x0 - 20, y - 20, x0 + Lw + 20, y + 60)
                vl.line((x0, y + self.s(26)), (x0 + Lw, y + self.s(26)), self.c(p["accent"]), m["op"], self.s(5))
                canvas.layer(vl, 1.0, self.ctx.glow_layers(0.6), 0.8 if self.ctx.glow_on() else 0)
        y += self.s(60)
        for i, s in enumerate(self.sub):
            e = easing.progress(lt, 0.8 + 0.1 * i + 0.1 * len(self.lines), 0.6)
            y += self.sub_lh
            canvas.blit(s.img, self._xa(s.advance) - s.ax, y - s.ay + (1 - e) * self.s(18), opacity=e * m["op"])


# =========================================================================== scene heading
@register("scene_heading", "heading", "slide_title")
class SceneHeading(Component):
    """Small slide header: mono kicker (typed) + heading revealed from a mask + short accent line."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"kicker": None, "text": None, "align": "left", "size": 62, "accent": "primary"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        mono = ctx.font("mono", ctx.size("label") * 1.1 * self.scale)
        self.kick = text_sprite(str(p["kicker"]).upper(), mono, self.c(p["accent"]), ctx.tracking("label") * mono.size) if p["kicker"] else None
        self.head = None
        if p["text"]:
            f, _ = fit_font(self.theme, "heading", str(p["text"]), ctx.safe_w * 0.92, p["size"] * ctx.px * self.scale, 18)
            self.head = text_sprite(str(p["text"]), f, self.c("text"), tracking_px=-0.02 * f.size)
        self.w = max(self.kick.advance if self.kick else 0, self.head.advance if self.head else 0)

    def _x(self, adv):
        return self.ctx.safe[0] + self.ctx.safe_w * 0.02 if self.p["align"] == "left" else self.x - adv / 2

    def draw(self, canvas, lt, env):
        m = self.motion(env, kind_in="none")
        if m["op"] <= 0.003:
            return
        y = self.y
        if self.kick is not None:
            e = easing.progress(lt, 0.0, 0.4)
            canvas.blit(self.kick.img, self._x(self.kick.advance) - self.kick.ax + (1 - e) * -self.s(16), y - self.s(40) - self.kick.ay,
                        opacity=e * m["op"])
        if self.head is not None:
            e = easing.progress(lt, 0.12, 0.6)
            _mask_reveal(canvas, self.head, self._x(self.head.advance), y + self.head.ascent * 0.5, e, m["op"])
            el = easing.progress(lt, 0.35, 0.6, "swift")
            if el > 0:
                x0 = self._x(self.head.advance)
                yl = y + self.head.ascent * 0.5 + self.s(26)
                vl = VLayer(x0 - 10, yl - 10, x0 + self.s(140) + 10, yl + 10)
                vl.line((x0, yl), (x0 + self.s(120) * el, yl), self.c(self.p["accent"]), m["op"], self.s(4))
                canvas.layer(vl, 1.0, self.ctx.glow_layers(0.5), 0.6 if self.ctx.glow_on() else 0)


# =========================================================================== section title
@register("section_title", "chapter", "section", "chapter_title")
class SectionTitle(Component):
    """Chapter opener: large number, accent bar growing, title + subtitle sliding out of a mask."""
    is_text = True
    default_in = "none"
    default_out = "blur_out"

    def defaults(self):
        return {"number": "01", "title": "", "subtitle": None, "accent": "primary", "size": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        acc = self.c(p["accent"])
        nf = ctx.font("display", (p["size"] or 220) * self.scale)
        self.num = text_sprite(str(p["number"]), nf, acc, tracking_px=-0.04 * nf.size, gradient=(acc, tuple(c * 0.35 for c in acc)),
                               glow_color=acc, glow_strength=0.5 if ctx.glow_on() else 0, glow_layers=ctx.glow_layers())
        tf, _ = fit_font(self.theme, "display", str(p["title"]), ctx.safe_w * (0.55 if ctx.landscape else 0.86), 92 * ctx.px * self.scale, 24)
        self.title = text_sprite(str(p["title"]), tf, self.c("text"), tracking_px=-0.025 * tf.size)
        fs = ctx.font("body", 38 * self.scale)
        self.sub = text_sprite(str(p["subtitle"]), fs, self.c("muted")) if p["subtitle"] else None
        if ctx.landscape:
            self.w = self.num.advance + self.s(70) + max(self.title.advance, self.sub.advance if self.sub else 0)
            self.h = nf.size
        else:
            self.w = max(self.num.advance, self.title.advance)
            self.h = nf.size + tf.size * 1.6 + (fs.size * 1.6 if self.sub else 0)
        self.x, self.y = clamp_box_to_safe(self.ctx, self.x, self.y, self.w, self.h)

    def draw(self, canvas, lt, env):
        m = self.motion(env, kind_in="none")
        if m["op"] <= 0.003:
            return
        e_num = easing.progress(lt, 0.0, 0.7)
        e_bar = easing.progress(lt, 0.2, 0.6, "swift")
        e_t = easing.progress(lt, 0.35, 0.7)
        e_s = easing.progress(lt, 0.6, 0.6)
        if self.ctx.landscape:
            x0 = self.x - self.w / 2
            canvas.sprite(self.num, x0, self.y + self.num.ascent * 0.36, scale=0.9 + 0.1 * e_num,
                          opacity=e_num * m["op"], blur_px=(1 - e_num) * self.s(14))
            bx = x0 + self.num.advance + self.s(34)
            vl = VLayer(bx - 10, self.y - self.h, bx + 10, self.y + self.h)
            hh = self.h * 0.42 * e_bar
            vl.line((bx, self.y - hh), (bx, self.y + hh), self.c(self.p["accent"]), m["op"], self.s(5))
            canvas.layer(vl, 1.0, self.ctx.glow_layers(0.5), 0.7 if self.ctx.glow_on() else 0)
            tx = bx + self.s(36)
            _mask_reveal(canvas, self.title, tx, self.y + (self.title.ascent * 0.2 if self.sub else self.title.ascent * 0.36), e_t, m["op"])
            if self.sub:
                canvas.blit(self.sub.img, tx - self.sub.ax + (1 - e_s) * -self.s(30),
                            self.y + self.title.ascent * 0.2 + self.sub.ascent * 1.5 - self.sub.ay, opacity=e_s * m["op"])
        else:
            y = self.y - self.h / 2 + self.num.ascent
            canvas.sprite(self.num, self.x - self.num.advance / 2, y - self.num.ascent * 0.64,
                          scale=0.9 + 0.1 * e_num, opacity=e_num * m["op"], blur_px=(1 - e_num) * self.s(14))
            y += self.s(40)
            vl = VLayer(self.x - self.w, y - 10, self.x + self.w, y + 10)
            ww = self.s(180) * e_bar
            vl.line((self.x - ww, y), (self.x + ww, y), self.c(self.p["accent"]), m["op"], self.s(5))
            canvas.layer(vl, 1.0, self.ctx.glow_layers(0.5), 0.7 if self.ctx.glow_on() else 0)
            y += self.title.ascent * 1.3
            _mask_reveal(canvas, self.title, self.x - self.title.advance / 2, y, e_t, m["op"])
            if self.sub:
                y += self.sub.ascent * 1.8
                canvas.blit(self.sub.img, self.x - self.sub.advance / 2 - self.sub.ax, y - self.sub.ay + (1 - e_s) * self.s(16),
                            opacity=e_s * m["op"])


# =========================================================================== media showcase
@register("media_showcase", "showcase", "hero_media", "product_shot", "render_card")
class MediaShowcase(Component):
    """Image/video as a floating 3D card: swing-in, idle drift, ken burns, glow behind and a floor reflection."""
    is_text = False
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"path": None, "source": None, "src_in": 0.0, "page": 0, "w": None, "aspect": None, "tilt": [4, -9],
                "enter": "swing", "float": True, "reflection": True, "radius": 26, "accent": "primary", "border": True,
                "ken_burns": 0.07, "label": None, "glow": 0.5, "focus": [0.5, 0.5]}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.media = MediaSource(ctx, p["path"], p["source"], p["src_in"], p["page"], self.dur)
        asp = p["aspect"] or self.media.aspect
        w = self.s(p["w"] or (1180 if ctx.landscape else 900))
        w = min(w, ctx.safe_w * 0.96)
        h = w / asp
        mh = ctx.safe_h * (0.72 if ctx.landscape else 0.5)
        if h > mh:
            h, w = mh, mh * asp
        self.cw, self.ch = int(w), int(h)
        self.mask = rounded_rect_mask(self.cw, self.ch, self.s(p["radius"]))
        self.ring = premult(self.c(p["accent"]), rounded_rect_mask(self.cw, self.ch, self.s(p["radius"]), stroke=self.s(2.4)), 0.9) \
            if p["border"] else None
        R = max(w, h) * 0.8
        self.halo = Sprite(radial_glow(int(2 * R), int(2 * R), R, R, R, self.c(p["accent"]), 0.55)) if p["glow"] else None
        self.label = None
        if p["label"]:
            mono = ctx.font("mono", ctx.size("label") * 1.1 * self.scale)
            self.label = _pill(ctx, str(p["label"]).upper(), mono, self.c(p["accent"]), self.c("surface"), self.c(p["accent"]), 0.85)
        self._key, self._card = None, None
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, w, h)

    def _content(self, lt):
        kb = self.p["ken_burns"] * easing.clamp01(lt / max(1.0, self.dur))
        key = (self.media.kind == "video" and int(lt * self.ctx.fps), round(kb, 3))
        if key != self._key:
            fr = self.media.frame(lt)
            big = cover(fr, (int(self.cw * (1 + kb)), int(self.ch * (1 + kb))), *self.p["focus"])
            y0, x0 = (big.shape[0] - self.ch) // 2, (big.shape[1] - self.cw) // 2
            img = rgb_to_sprite_img(big[y0:y0 + self.ch, x0:x0 + self.cw], self.mask)
            if self.ring is not None:
                img = self.ring + img * (1 - self.ring[..., 3:4])
            self._key, self._card = key, img
        return self._card

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        tx, ty = p["tilt"] or [0, 0]
        e = easing.progress(lt, 0.0, 1.0, "smooth")
        if p["enter"] == "flip":
            rx, ry = tx, ty + (1 - e) * 90
        elif p["enter"] == "rise":
            rx, ry = tx + (1 - e) * 30, ty
        else:
            rx, ry = tx + (1 - e) * 16, ty - (1 - e) * 42
        if p["float"]:
            rx += math.sin(lt * 0.7) * 1.3
            ry += math.cos(lt * 0.5) * 2.2
        card = self._content(lt)
        warped, wx, wy = perspective(card, rx, ry, 0, dist=3.0, shade=0.25, sheen=0.07)
        sc = (0.86 + 0.14 * e) * m["sc"]
        cx = self.x + m["dx"]
        cy = self.y + m["dy"] + (1 - e) * self.s(50) + (math.sin(lt * 1.0) * self.s(6) if p["float"] else 0)
        op = min(1.0, e * 2) * m["op"]
        if self.halo is not None:
            canvas.sprite(self.halo, cx, cy, opacity=op * p["glow"], blend="add")
        img = cv2.resize(warped, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if abs(sc - 1) > 1e-3 else warped
        if p["reflection"]:
            canvas.blit(reflection(img, 0.3, 0.2), cx - wx * sc, cy - wy * sc + img.shape[0] + self.s(8), opacity=op)
        canvas.blit(img, cx - wx * sc, cy - wy * sc, opacity=op)
        if self.label is not None:
            le = easing.progress(lt, 0.6, 0.4, "back_out")
            canvas.sprite(self.label, cx - self.cw * sc / 2 + self.label.w / 2 + self.s(20), cy - self.ch * sc / 2 - self.s(10),
                          scale=max(0, le), opacity=m["op"])


# =========================================================================== callouts
@register("callouts", "hotspots", "pins", "feature_callouts", "annotations")
class Callouts(Component):
    """Image with numbered hotspots; leader lines draw out to labelled cards on the sides (feature callouts)."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"path": None, "source": None, "page": 0, "items": [], "w": None, "aspect": None, "stagger": 0.45,
                "start": 0.5, "accent": "primary", "label_w": 330, "radius": 22, "box": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.media = None
        if p["path"] or p["source"]:
            self.media = MediaSource(ctx, p["path"], p["source"], 0.0, p["page"], self.dur)
            lw = self.s(p["label_w"])
            avail = ctx.safe_w - (2 * lw + self.s(80) if ctx.landscape else 0)
            w = min(self.s(p["w"] or (1000 if ctx.landscape else 900)), avail)
            asp = p["aspect"] or self.media.aspect
            h = w / asp
            mh = ctx.safe_h * (0.72 if ctx.landscape else 0.42)
            if h > mh:
                h, w = mh, mh * asp
            self.iw, self.ih = int(w), int(h)
            fr = self.media.frame(0.0)
            img = rgb_to_sprite_img(cover(fr, (self.iw, self.ih)), rounded_rect_mask(self.iw, self.ih, self.s(p["radius"])))
            ring = premult(self.c("dim"), rounded_rect_mask(self.iw, self.ih, self.s(p["radius"]), stroke=self.s(1.6)))
            self.img = Sprite(ring + img * (1 - ring[..., 3:4]))
            self.box = (self.x - w / 2, self.y - h / 2, self.x + w / 2, self.y + h / 2)
        else:
            b = p["box"] or [0, 0, 1, 1]
            self.img = None
            self.box = (b[0] * ctx.W, b[1] * ctx.H, b[2] * ctx.W, b[3] * ctx.H)
        x0, y0, x1, y1 = self.box
        mono = ctx.font("mono_bold", 26 * self.scale)
        ft = ctx.font("heading", 34 * self.scale)
        fs = ctx.font("body", 26 * self.scale)
        self.items = []
        items = _items(p["items"], "label")
        for i, it in enumerate(items):
            px, py = x0 + it.get("x", 0.5) * (x1 - x0), y0 + it.get("y", 0.5) * (y1 - y0)
            side = it.get("side") or ("left" if it.get("x", 0.5) < 0.5 else "right")
            num = text_sprite(str(i + 1), mono, (0.04, 0.04, 0.04))
            title = text_sprite(str(it.get("label", "")), ft, self.c("text"))
            lw = max(title.advance, self.s(120)) + self.s(48)
            subs = [text_sprite(l_, fs, self.c("muted")) for l_ in wrap_lines(str(it.get("sub", "")), fs, self.s(p["label_w"]) - self.s(40), 2)] \
                if it.get("sub") else []
            if subs:
                lw = max(lw, max(s.advance for s in subs) + self.s(48))
            lh = self.s(30) + ft.size * 1.1 + len(subs) * fs.size * 1.3 + self.s(22)
            card = glass(ctx, lw, lh, radius=self.s(16), border=p["accent"], glow_s=0.25)
            paste(card.img, title.img, int(card.ax - lw / 2 + self.s(24) - title.ax), int(card.ay - lh / 2 + self.s(24) + ft.size * 0.85 - title.ay))
            yy = card.ay - lh / 2 + self.s(24) + ft.size * 0.85
            for s in subs:
                yy += fs.size * 1.3
                paste(card.img, s.img, int(card.ax - lw / 2 + self.s(24) - s.ax), int(yy - s.ay))
            self.items.append({"pin": (px, py), "side": side, "num": num, "card": card, "lw": lw, "lh": lh,
                               "t": float(it.get("t", p["start"] + i * p["stagger"]))})
        gap = self.s(18)
        if self.img is not None and not ctx.landscape:
            # 9:16: the image spans the width -> label cards stack above (pins in the top half) and below it
            for above in (True, False):
                its = sorted([it for it in self.items if (it["pin"][1] < self.y) == above], key=lambda it: it["pin"][0])
                y_edge = y0 - self.s(40) if above else y1 + self.s(40)
                for k, it in enumerate(its):
                    cy = y_edge - it["lh"] / 2 if above else y_edge + it["lh"] / 2
                    cx = min(max(it["pin"][0], ctx.safe[0] + it["lw"] / 2), ctx.safe[2] - it["lw"] / 2)
                    it["c"] = (cx, min(max(cy, ctx.safe[1] + it["lh"] / 2), ctx.safe[3] - it["lh"] / 2))
                    y_edge += (-1 if above else 1) * (it["lh"] + gap)
        else:
            # beside the image (16:9) or around the pins (overlay mode), stacked per side without overlap
            for side in ("left", "right"):
                its = sorted([it for it in self.items if it["side"] == side], key=lambda it: it["pin"][1])
                prev_bottom = -1e9
                for it in its:
                    if self.img is not None:
                        cx = x0 - self.s(60) - it["lw"] / 2 if side == "left" else x1 + self.s(60) + it["lw"] / 2
                    else:
                        cx = it["pin"][0] + (-1 if side == "left" else 1) * (it["lw"] / 2 + self.s(70))
                    cx = min(max(cx, ctx.safe[0] + it["lw"] / 2), ctx.safe[2] - it["lw"] / 2)
                    cy = max(it["pin"][1], prev_bottom + gap + it["lh"] / 2)
                    cy = min(max(cy, ctx.safe[1] + it["lh"] / 2), ctx.safe[3] - it["lh"] / 2)
                    it["c"] = (cx, cy)
                    prev_bottom = cy + it["lh"] / 2

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        if self.img is not None:
            canvas.sprite(self.img, self.x + m["dx"], self.y + m["dy"], scale=m["sc"], opacity=m["op"])
        acc = self.c(p["accent"])
        vl = VLayer(0, 0, self.ctx.W, self.ctx.H)
        pins = []
        for it in self.items:
            e = easing.progress(lt, it["t"], 0.35, "back_out")
            if e <= 0:
                continue
            px, py = it["pin"][0] + m["dx"], it["pin"][1] + m["dy"]
            pulse = (lt - it["t"]) * 0.9 % 1.0
            vl.circle((px, py), self.s(20) + self.s(26) * pulse, acc, (1 - pulse) * 0.7, self.s(2.5))
            pins.append((px, py, e, it))
            el = easing.progress(lt, it["t"] + 0.2, 0.45, "swift")
            if el > 0:
                cx, cy = it["c"]
                if abs(cx - px) < it["lw"] / 2:     # card above/below the pin -> vertical leader
                    ey = cy + (it["lh"] / 2 if cy < py else -it["lh"] / 2)
                    pts = [(px, py), (px, ey)]
                else:
                    ex = cx + (it["lw"] / 2 if cx < px else -it["lw"] / 2)
                    pts = [(px, py), (px + (ex - px) * 0.35, cy), (ex, cy)]
                from engine.raster import partial_path
                vl.polyline(partial_path(pts, el), acc, 0.95 * m["op"], self.s(2.6))
        canvas.layer(vl, 1.0, self.ctx.glow_layers(0.5), 0.6 if self.ctx.glow_on() else 0)
        for px, py, e, it in pins:
            r = self.s(22) * max(0.0, e)
            dot = VLayer(px - 40, py - 40, px + 40, py + 40)
            dot.circle((px, py), r, acc, m["op"], fill=True)
            canvas.layer(dot, 1.0, self.ctx.glow_layers(0.5), 0.7 if self.ctx.glow_on() else 0)
            canvas.blit(it["num"].img, px - it["num"].advance / 2 - it["num"].ax, py + it["num"].ascent * 0.36 - it["num"].ay,
                        opacity=min(1.0, e) * m["op"])
            ec = easing.progress(lt, it["t"] + 0.5, 0.4)
            if ec > 0:
                cx, cy = it["c"]
                canvas.sprite(it["card"], cx + m["dx"] + (1 - ec) * self.s(20) * (1 if cx > px else -1), cy + m["dy"],
                              opacity=ec * m["op"])


# =========================================================================== compare slider
@register("compare_slider", "before_after_slider", "wipe_compare", "slider_compare")
class CompareSlider(Component):
    """Before/after images in one card with an animated divider handle sweeping across."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"before": None, "after": None, "labels": ["ANTES", "DEPOIS"], "w": None, "aspect": None,
                "keys": [[0.0, 0.92], [0.7, 0.12], [1.6, 0.78], [2.4, 0.5]], "radius": 24, "accent": "primary",
                "before_filter": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        a = MediaSource(ctx, p["before"]).frame(0)
        b = MediaSource(ctx, p["after"]).frame(0)
        asp = p["aspect"] or b.shape[1] / b.shape[0]
        w = min(self.s(p["w"] or (1300 if ctx.landscape else 920)), ctx.safe_w * 0.96)
        h = w / asp
        mh = ctx.safe_h * (0.74 if ctx.landscape else 0.5)
        if h > mh:
            h, w = mh, mh * asp
        self.cw, self.ch = int(w), int(h)
        A = cover(a, (self.cw, self.ch))
        if p["before_filter"] == "gray":
            A = cv2.cvtColor(cv2.cvtColor(A, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
        self.A = A.astype(F32) / 255
        self.B = cover(b, (self.cw, self.ch)).astype(F32) / 255
        self.mask = rounded_rect_mask(self.cw, self.ch, self.s(p["radius"]))
        mono = ctx.font("mono_bold", ctx.size("label") * 1.15 * self.scale)
        la, lb = (p["labels"] + ["", ""])[:2]
        self.la = _pill(ctx, la, mono, (1, 1, 1), self.c("negative"), None, 0.85) if la else None
        self.lb = _pill(ctx, lb, mono, (0.04, 0.04, 0.04), self.c(p["accent"]), None, 0.95) if lb else None
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.cw, self.ch)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        keys = [(float(k[0]), float(k[1])) for k in p["keys"]]
        pos = easing.keyframes(lt, keys, "swift")
        xd = int(self.cw * pos)
        rgb = self.B.copy()
        rgb[:, :xd] = self.A[:, :xd]
        img = np.empty((self.ch, self.cw, 4), F32)
        img[..., :3] = rgb * self.mask[..., None]
        img[..., 3] = self.mask
        x0, y0 = self.x - self.cw / 2 + m["dx"], self.y - self.ch / 2 + m["dy"]
        canvas.blit(img, x0, y0, opacity=m["op"], record=False)
        vl = VLayer(x0 - 40, y0 - 10, x0 + self.cw + 40, y0 + self.ch + 10)
        hx = x0 + xd
        vl.line((hx, y0), (hx, y0 + self.ch), (1, 1, 1), m["op"], self.s(4))
        cy = y0 + self.ch / 2
        vl.circle((hx, cy), self.s(30), (1, 1, 1), m["op"], fill=True)
        k = self.s(10)
        vl.fill_poly([(hx - k * 0.5, cy - k), (hx - k * 1.6, cy), (hx - k * 0.5, cy + k)], (0.1, 0.1, 0.1), m["op"])
        vl.fill_poly([(hx + k * 0.5, cy - k), (hx + k * 1.6, cy), (hx + k * 0.5, cy + k)], (0.1, 0.1, 0.1), m["op"])
        canvas.layer(vl, 1.0, self.ctx.glow_layers(0.4), 0.4 if self.ctx.glow_on() else 0)
        if self.la is not None:
            canvas.sprite(self.la, x0 + self.la.w / 2 + self.s(20), y0 + self.la.h / 2 + self.s(20), opacity=m["op"] * min(1, pos * 3))
        if self.lb is not None:
            canvas.sprite(self.lb, x0 + self.cw - self.lb.w / 2 - self.s(20), y0 + self.lb.h / 2 + self.s(20),
                          opacity=m["op"] * min(1, (1 - pos) * 3))


# =========================================================================== option cards (alternatives)
@register("option_cards", "alternatives", "options", "plans", "solutions")
class OptionCards(Component):
    """2-4 alternatives as cards (image, name, bullets, metric) flipping in; the recommended one lights up."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"items": [], "winner": None, "winner_t": None, "badge": "RECOMENDADA", "layout": "auto",
                "stagger": 0.18, "accent": "primary", "card_w": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        items = _items(p["items"])
        n = max(1, len(items))
        layout = p["layout"]
        if layout == "auto":
            layout = "row" if (ctx.landscape or n <= 2) else "stack"
        self.layout = layout
        gap = self.s(30)
        if layout == "row":
            cw = min(self.s(p["card_w"] or 520), (ctx.safe_w * 0.96 - (n - 1) * gap) / n)
            ch = min(ctx.safe_h * (0.78 if ctx.landscape else 0.56), cw * 1.45)
        else:
            cw = min(self.s(p["card_w"] or 920), ctx.safe_w * 0.94)
            ch = min(self.s(250), (ctx.safe_h * 0.7 - (n - 1) * gap) / n)
        self.cw, self.ch, self.gap, self.n = cw, ch, gap, n
        acc = self.c(p["accent"])
        self.cards = []
        for i, it in enumerate(items):
            col = self.c(it.get("color", "muted"))
            base = card_image(cw, ch, self.s(26), self.c("surface"), 0.9, self.c("dim"), self.s(1.6), 0.9)
            pad = self.s(26)
            if layout == "row":
                ih = ch * 0.38
                img_box = (pad, pad, cw - 2 * pad, ih)
                tx, ty, tw = pad, pad + ih + self.s(34), cw - 2 * pad
            else:
                iw = ch - 2 * pad
                img_box = (pad, pad, iw * 1.3, iw)
                tx, ty, tw = pad * 2 + iw * 1.3, pad + self.s(10), cw - iw * 1.3 - 3 * pad
            if it.get("image"):
                try:
                    fr = MediaSource(ctx, it["image"]).frame(0)
                    bx, by, bw, bh = (int(v) for v in img_box)
                    paste(base, rgb_to_sprite_img(cover(fr, (bw, bh)), rounded_rect_mask(bw, bh, self.s(16))), bx, by)
                except FileNotFoundError:
                    pass
            else:
                bx, by, bw, bh = (int(v) for v in img_box)
                ph = card_image(bw, bh, self.s(16), col, 0.16, col, self.s(1.4), 0.5, top_highlight=0)
                letter = text_sprite(str(it.get("letter") or chr(65 + i)), ctx.font("display", min(bh, bw) * 0.6 / ctx.px), col)
                paste(ph, letter.img, int(bw / 2 - letter.advance / 2 - letter.ax), int(bh / 2 + letter.ascent * 0.36 - letter.ay))
                paste(base, ph, bx, by)
            mono = ctx.font("mono", ctx.size("label") * self.scale)
            if it.get("tag"):
                tag = text_sprite(str(it["tag"]).upper(), mono, col if it.get("color") else acc, ctx.tracking("label") * mono.size)
                paste(base, tag.img, int(tx - tag.ax), int(ty - tag.ay))
                ty += mono.size * 1.9
            met0 = it.get("metric")
            if met0 and layout != "row":   # value sits on the right of a stacked card: keep the name clear of it
                mv = met0.get("value", "") if isinstance(met0, dict) else met0
                tw -= ctx.font("display", 50 * self.scale).getlength(str(mv)) + self.s(28)
            fn, _ = fit_font(self.theme, "heading", str(it.get("name", "")), tw, (46 if layout == "row" else 44) * ctx.px * self.scale, 16)
            name = text_sprite(str(it.get("name", "")), fn, self.c("text"))
            paste(base, name.img, int(tx - name.ax), int(ty + fn.size * 0.8 - name.ay))
            ty += fn.size * 1.35
            fb = ctx.font("body", (28 if layout == "row" else 26) * self.scale)
            for b in (it.get("bullets") or [])[: (5 if layout == "row" else 2)]:
                for j, line in enumerate(wrap_lines(str(b), fb, tw - self.s(28), 2)):
                    s = text_sprite(line, fb, self.c("muted"))
                    if j == 0:
                        dot = np.zeros((int(fb.size), int(fb.size)), np.uint8)
                        cv2.circle(dot, (int(fb.size * 0.3 * 4), int(fb.size * 0.5 * 4)), int(fb.size * 0.13 * 4), 255, -1, cv2.LINE_AA, 2)
                        paste(base, premult(acc, dot.astype(F32) / 255), int(tx), int(ty + fb.size * 0.3 - fb.size * 0.5))
                    paste(base, s.img, int(tx + self.s(28) - s.ax), int(ty + fb.size * 0.62 - s.ay))
                    ty += fb.size * 1.3
                ty += fb.size * 0.15
            met = it.get("metric")
            if met:
                met = met if isinstance(met, dict) else {"value": met}
                fv = ctx.font("display", (58 if layout == "row" else 50) * self.scale)
                v = text_sprite(str(met.get("value", "")), fv, self.c("text"))
                lab = text_sprite(str(met.get("label", "")).upper(), mono, self.c("muted"), ctx.tracking("label") * mono.size)
                if layout == "row":
                    my = ch - pad - self.s(8)
                    paste(base, lab.img, int(tx - lab.ax), int(my - lab.ay))
                    paste(base, v.img, int(tx - v.ax), int(my - mono.size * 1.6 - v.ay))
                else:
                    paste(base, v.img, int(cw - pad - v.advance - v.ax), int(ch / 2 + v.ascent * 0.36 - v.ay))
                    paste(base, lab.img, int(cw - pad - lab.advance - lab.ax), int(ch / 2 + v.ascent * 0.36 + mono.size * 1.6 - lab.ay))
            self.cards.append(base)
        ring = rounded_rect_mask(cw, ch, self.s(26), stroke=self.s(3.5))
        self.win_ring, self.win_pad = glow(premult(acc, ring), ctx.glow_layers(), acc, 0.9) if ctx.glow_on() else (premult(acc, ring), 0)
        mono_b = ctx.font("mono_bold", ctx.size("label") * 1.15 * self.scale)
        self.badge = _pill(ctx, "★ " + str(p["badge"]), mono_b, (0.04, 0.04, 0.04), acc, None, 1.0, h=self.s(54)) if p["badge"] else None
        if layout == "row":
            total = n * cw + (n - 1) * gap
            self.pos = [(self.x - total / 2 + cw / 2 + i * (cw + gap), self.y) for i in range(n)]
            self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, total, ch)
            self.pos = [(self.x - total / 2 + cw / 2 + i * (cw + gap), self.y) for i in range(n)]
        else:
            total = n * ch + (n - 1) * gap
            self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, cw, total)
            self.pos = [(self.x, self.y - total / 2 + ch / 2 + i * (ch + gap)) for i in range(n)]

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        win = p["winner"]
        wt = p["winner_t"] if p["winner_t"] is not None else 0.6 + self.n * p["stagger"] + 0.9
        we = easing.progress(lt, wt, 0.5) if win is not None else 0.0
        for i, (card, (x, y)) in enumerate(zip(self.cards, self.pos)):
            e = easing.progress(lt, 0.1 + i * p["stagger"], 0.8, "smooth")
            if e <= 0:
                continue
            is_w = win is not None and i == win
            k = (1 + 0.045 * we) if is_w else (1 - 0.03 * we)
            op = min(1.0, e * 2) * m["op"] * ((1 - 0.5 * we) if (win is not None and not is_w) else 1.0)
            if e < 0.999:
                ry = (1 - e) * (70 if self.layout == "row" else 0)
                rx = (1 - e) * (0 if self.layout == "row" else -60)
                img, cx, cy = perspective(card, rx, ry, 0, dist=2.6, shade=0.4)
                canvas.blit(img, x - cx * k, y - cy * k + (1 - e) * self.s(40) + m["dy"], opacity=op, record=e > 0.99)
            else:
                canvas.sprite(Sprite(card), x, y + m["dy"], scale=k * m["sc"], opacity=op)
            if is_w and we > 0:
                canvas.sprite(Sprite(self.win_ring), x, y + m["dy"], scale=k * m["sc"], opacity=we * m["op"])
                if self.badge is not None:
                    be = easing.progress(lt, wt + 0.15, 0.45, "back_out")
                    canvas.sprite(self.badge, x, y - self.ch * k / 2 + m["dy"], scale=max(0.0, be), opacity=m["op"])


# =========================================================================== comparison table
@register("comparison_table", "matrix", "criteria_table", "scorecard", "decision_matrix")
class ComparisonTable(Component):
    """Criteria x alternatives matrix: header drops, rows reveal, bars/dots fill, the winner column glows, totals count."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"options": [], "criteria": [], "scores": [], "max": 5, "display": "bars", "winner": None, "totals": True,
                "title": None, "row_stagger": 0.32, "w": None, "accent": "primary", "weights": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        opts, crit = [str(o) for o in p["options"]], [str(c) for c in p["criteria"]]
        self.nr, self.nc = len(crit), len(opts)
        W = min(self.s(p["w"] or (1500 if ctx.landscape else 980)), ctx.safe_w - self.s(48))
        self.crit_w = W * (0.34 if ctx.landscape else 0.36)
        self.col_w = (W - self.crit_w) / max(1, self.nc)
        rh = self.s(76 if ctx.landscape else 84)
        rh = min(rh, ctx.safe_h * 0.68 / max(1, self.nr + 2))
        self.rh, self.W_ = rh, W
        self.H_ = rh * (self.nr + 1 + (1 if p["totals"] else 0)) + (self.s(70) if p["title"] else 0)
        fh = ctx.font("heading", 30 * self.scale)
        fc = ctx.font("body", 28 * self.scale)
        self.hdr = [text_sprite(o, fit_font(self.theme, "heading", o, self.col_w * 0.9, fh.size, 12)[0], self.c("text")) for o in opts]
        self.crit = [text_sprite(c, fit_font(self.theme, "body", c, self.crit_w * 0.92, fc.size, 12)[0], self.c("muted")) for c in crit]
        self.title = None
        if p["title"]:
            mono = ctx.font("mono", ctx.size("label") * 1.15 * self.scale)
            self.title = text_sprite(str(p["title"]).upper(), mono, self.c(p["accent"]), ctx.tracking("label") * mono.size)
        sc = p["scores"] or [[0] * self.nc for _ in crit]
        self.scores = sc
        self.numeric = all(isinstance(v, (int, float)) for row in sc for v in row)
        wts = p["weights"] or [1] * self.nr
        if self.numeric:
            self.tot = [sum(float(sc[r][c]) * wts[r] for r in range(self.nr)) for c in range(self.nc)]
        else:
            self.tot = None
        if p["winner"] is None and self.tot:
            p["winner"] = int(np.argmax(self.tot))
        fv = ctx.font("mono_bold", 26 * self.scale)
        self.num = _num_cache(ctx, fv, self.c("text"))
        self.txt = {}
        if not self.numeric:
            for r in range(self.nr):
                for c in range(self.nc):
                    self.txt[(r, c)] = text_sprite(str(sc[r][c]), fit_font(self.theme, "body", str(sc[r][c]), self.col_w * 0.86, fc.size, 12)[0],
                                                   self.c("text"))
        self.tot_font = ctx.font("display", 40 * self.scale)
        self.tot_num = _num_cache(ctx, self.tot_font, self.c("text"))
        mono_t = ctx.font("mono", ctx.size("label") * 1.1 * self.scale)
        self.total_lab = text_sprite("TOTAL", mono_t, self.c("muted"), ctx.tracking("label") * mono_t.size)
        self.panel = glass(ctx, W + self.s(40), self.H_ + self.s(30), border="dim", glow_s=0)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, W + self.s(40), self.H_ + self.s(30))

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        acc = self.c(p["accent"])
        canvas.sprite(self.panel, self.x + m["dx"], self.y + m["dy"], opacity=m["op"] * 0.92)
        x0 = self.x - self.W_ / 2
        y = self.y - self.H_ / 2 + m["dy"]
        if self.title is not None:
            canvas.blit(self.title.img, x0 - self.title.ax, y + self.s(36) - self.title.ay, opacity=m["op"])
            y += self.s(70)
        t_rows = 0.35
        n_end = t_rows + self.nr * p["row_stagger"] + 0.6
        win = p["winner"]
        we = easing.progress(lt, n_end, 0.5) if win is not None else 0.0
        if win is not None and we > 0:
            cx0 = x0 + self.crit_w + win * self.col_w
            hl = card_image(self.col_w - self.s(8), self.H_ - (self.s(70) if self.title else 0) + self.s(6), self.s(16), acc, 0.1,
                            acc, self.s(2.5), 0.9, top_highlight=0)
            if self.ctx.glow_on():
                hl, pg = glow(hl, self.ctx.glow_layers(0.6), acc, 0.6)
            else:
                pg = 0
            canvas.blit(hl, cx0 + self.s(4) - pg, y - self.s(4) - pg, opacity=we * m["op"], record=False)
        for c, h in enumerate(self.hdr):
            e = easing.progress(lt, 0.05 + c * 0.08, 0.4)
            cx = x0 + self.crit_w + (c + 0.5) * self.col_w
            col_op = 1.0 if (win is None or we == 0 or c == win) else 1 - 0.35 * we
            canvas.blit(h.img, cx - h.advance / 2 - h.ax, y + self.rh * 0.62 - h.ay - (1 - e) * self.s(16), opacity=e * m["op"] * col_op)
        vl = VLayer(x0 - 10, y, x0 + self.W_ + 10, y + self.H_)
        hot = VLayer(x0 - 10, y, x0 + self.W_ + 10, y + self.H_)
        vl.line((x0, y + self.rh), (x0 + self.W_ * easing.progress(lt, 0.1, 0.6, "swift"), y + self.rh), self.c("dim"), 0.9, self.s(1.6))
        mx = float(p["max"])
        for r in range(self.nr):
            tr = t_rows + r * p["row_stagger"]
            e = easing.progress(lt, tr, 0.4)
            if e <= 0:
                continue
            ry = y + self.rh * (r + 1)
            cy = ry + self.rh / 2
            cr = self.crit[r]
            canvas.blit(cr.img, x0 + self.s(10) - cr.ax + (1 - e) * -self.s(20), cy + cr.ascent * 0.36 - cr.ay, opacity=e * m["op"])
            if r < self.nr - 1:
                vl.line((x0, ry + self.rh), (x0 + self.W_, ry + self.rh), self.c("dim"), 0.35 * e, self.s(1))
            for c in range(self.nc):
                cx = x0 + self.crit_w + (c + 0.5) * self.col_w
                q = easing.progress(lt, tr + 0.1 + 0.06 * c, 0.6, "smooth")
                col_op = 1.0 if (win is None or c == win) else 1 - 0.35 * we
                if not self.numeric:
                    s = self.txt[(r, c)]
                    canvas.blit(s.img, cx - s.advance / 2 - s.ax, cy + s.ascent * 0.36 - s.ay, opacity=q * m["op"] * col_op)
                    continue
                v = float(self.scores[r][c])
                best = v >= max(float(x) for x in self.scores[r]) - 1e-9
                col = acc if best else self.c("muted")
                tgt = hot if best else vl
                if p["display"] == "dots":
                    n = int(mx)
                    dr = self.s(9)
                    sp = dr * 2.8
                    sx = cx - (n - 1) * sp / 2
                    for k in range(n):
                        on = k < round(v * q)
                        tgt.circle((sx + k * sp, cy), dr, col if on else self.c("dim"), (1.0 if on else 0.6) * col_op, fill=on,
                                   width=self.s(2))
                else:
                    bw = self.col_w * 0.62
                    bx = cx - bw / 2 - self.s(22)
                    vl.line((bx, cy), (bx + bw, cy), self.c("dim"), 0.5 * col_op, self.s(10))
                    if q > 0:
                        tgt.line((bx, cy), (bx + bw * min(1.0, v / mx) * q, cy), col, col_op, self.s(10))
                    s = self.num(_fmt_num(v * q, 0 if float(v).is_integer() else 1))
                    canvas.blit(s.img, bx + bw + self.s(14) - s.ax, cy + s.ascent * 0.36 - s.ay, opacity=q * m["op"] * col_op)
        canvas.layer(vl, m["op"])
        canvas.layer(hot, m["op"], self.ctx.glow_layers(0.5), 0.7 if self.ctx.glow_on() else 0)
        if p["totals"] and self.tot:
            ty = y + self.rh * (self.nr + 1)
            e = easing.progress(lt, n_end - 0.2, 0.6)
            canvas.blit(self.total_lab.img, x0 + self.s(10) - self.total_lab.ax, ty + self.rh / 2 + self.total_lab.ascent * 0.36 - self.total_lab.ay,
                        opacity=e * m["op"])
            for c in range(self.nc):
                q = easing.progress(lt, n_end - 0.1, 0.9, "expo_out")
                s = self.tot_num(_fmt_num(self.tot[c] * q, 0 if float(self.tot[c]).is_integer() else 1))
                cx = x0 + self.crit_w + (c + 0.5) * self.col_w
                col_op = 1.0 if (win is None or c == win) else 0.55
                canvas.blit(s.img, cx - s.advance / 2 - s.ax, ty + self.rh * 0.58 + s.ascent * 0.36 - s.ay, opacity=e * m["op"] * col_op)


# =========================================================================== pros / cons
@register("pros_cons", "pros_and_cons", "advantages", "vantagens")
class ProsCons(Component):
    """Advantages / disadvantages columns; items pop in with check / cross icons."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"title": None, "pros": [], "cons": [], "labels": ["VANTAGENS", "PONTOS DE ATENÇÃO"], "stagger": 0.22, "w": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        side = ctx.landscape
        W = min(self.s(p["w"] or (1500 if side else 940)), ctx.safe_w)
        self.colw = (W - self.s(40)) / 2 if side else W
        fb = ctx.font("body", 32 * self.scale)
        mono = ctx.font("mono_bold", ctx.size("label") * 1.15 * self.scale)
        self.cols = []
        for k, (items, lab, col) in enumerate([(p["pros"], p["labels"][0], "primary"), (p["cons"], p["labels"][1], "negative")]):
            head = text_sprite(str(lab).upper(), mono, self.c(col), ctx.tracking("label") * mono.size)
            rows = []
            for it in items:
                lines = [text_sprite(l_, fb, self.c("text")) for l_ in wrap_lines(str(it), fb, self.colw - self.s(80), 2)]
                rows.append(lines)
            self.cols.append((head, rows, col))
        self.fb = fb
        self.row_h = lambda lines: fb.size * (0.6 + 1.25 * len(lines)) + self.s(14)
        hs = [mono.size * 2.2 + sum(self.row_h(r) for r in rows) for _, rows, _ in self.cols]
        self.H_ = max(hs) if side else sum(hs) + self.s(40)
        self.W_ = W
        self.side = side
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, W, self.H_)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        k_item = 0
        y_top = self.y - self.H_ / 2 + m["dy"]
        for k, (head, rows, col) in enumerate(self.cols):
            x0 = self.x - self.W_ / 2 + (k * (self.colw + self.s(40)) if self.side else 0)
            y = y_top
            e = easing.progress(lt, 0.1 + k * 0.2, 0.4)
            canvas.blit(head.img, x0 - head.ax, y + head.ascent - head.ay, opacity=e * m["op"])
            vl = VLayer(x0 - 10, y - 10, x0 + self.colw + 10, y + self.H_ + 10)
            y += head.ascent * 2.2
            vl.line((x0, y - head.ascent * 0.7), (x0 + self.colw * e, y - head.ascent * 0.7), self.c(col), 0.8, self.s(2))
            for lines in rows:
                t0 = 0.4 + k_item * p["stagger"]
                k_item += 1
                raw, sc, op = _pop(lt, t0, 0.4)
                h = self.row_h(lines)
                cy = y + self.fb.size * 0.75
                if raw > 0:
                    r = self.s(17) * max(0.0, sc)
                    cxi = x0 + self.s(20)
                    vl.circle((cxi, cy), r, self.c(col), 0.95 * m["op"], fill=True)
                    d = r * 0.5
                    if col == "primary":
                        vl.polyline([(cxi - d, cy), (cxi - d * 0.2, cy + d * 0.75), (cxi + d, cy - d * 0.7)], (0.03, 0.03, 0.03), m["op"], self.s(3.2))
                    else:
                        vl.line((cxi - d, cy - d), (cxi + d, cy + d), (1, 1, 1), m["op"], self.s(3.2))
                        vl.line((cxi - d, cy + d), (cxi + d, cy - d), (1, 1, 1), m["op"], self.s(3.2))
                    ty = cy + self.fb.size * 0.36
                    for s in lines:
                        canvas.blit(s.img, x0 + self.s(58) - s.ax + (1 - raw) * self.s(16), ty - s.ay, opacity=op * m["op"])
                        ty += self.fb.size * 1.25
                y += h
            canvas.layer(vl, 1.0, self.ctx.glow_layers(0.4), 0.4 if self.ctx.glow_on() else 0)
            if not self.side:
                y_top = y + self.s(40)


# =========================================================================== gantt
@register("gantt", "schedule", "cronograma", "timeline_bars", "roadmap")
class Gantt(Component):
    """Schedule: phases as bars growing on a time axis; milestones as diamonds; optional 'today' marker."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"phases": [], "unit": "mês", "total": None, "title": None, "today": None, "milestones": [], "w": None,
                "stagger": 0.22, "accent": "primary", "tick_every": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.ph = _items(p["phases"])
        n = max(1, len(self.ph))
        self.total = float(p["total"] or max([float(x.get("end", 1)) for x in self.ph] + [1]))
        W = min(self.s(p["w"] or (1560 if ctx.landscape else 960)), ctx.safe_w)
        fb = ctx.font("body", 28 * self.scale)
        self.labs = [text_sprite(str(x.get("name", "")), fb, self.c("text")) for x in self.ph]
        self.lab_w = min(W * 0.34, max([l_.advance for l_ in self.labs] + [0]) + self.s(30))
        self.rh = min(self.s(70), ctx.safe_h * 0.62 / (n + 1))
        self.W_, self.H_ = W, self.rh * (n + 1) + self.s(30)
        mono = ctx.font("mono", ctx.size("label") * self.scale)
        te = p["tick_every"] or max(1, int(round(self.total / 8)))
        self.ticks = [(k, text_sprite(f"{k:g}", mono, self.c("dim"))) for k in np.arange(0, self.total + 1e-6, te)]
        self.unit = text_sprite(str(p["unit"]).upper(), mono, self.c("dim"), ctx.tracking("label") * mono.size)
        fv = ctx.font("mono", 22 * self.scale)
        self.durs = [text_sprite(f"{float(x.get('end', 0)) - float(x.get('start', 0)):g} {p['unit']}", fv, self.c("muted")) for x in self.ph]
        self.title = text_sprite(str(p["title"]).upper(), ctx.font("mono", ctx.size("label") * 1.15 * self.scale), self.c(p["accent"]),
                                 ctx.tracking("label") * ctx.size("label")) if p["title"] else None
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, W, self.H_ + (self.s(60) if self.title else 0))

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        x0 = self.x - self.W_ / 2
        y = self.y - self.H_ / 2 + m["dy"]
        if self.title is not None:
            canvas.blit(self.title.img, x0 - self.title.ax, y - self.s(24) - self.title.ay, opacity=m["op"])
        ax0, ax1 = x0 + self.lab_w, x0 + self.W_ - self.s(10) - max([d.advance for d in self.durs] + [0]) - self.s(16)
        X = lambda v: ax0 + (ax1 - ax0) * float(v) / self.total  # noqa: E731
        vl = VLayer(x0 - 10, y - 30, x0 + self.W_ + 10, y + self.H_ + 30)
        hot = VLayer(x0 - 10, y - 30, x0 + self.W_ + 10, y + self.H_ + 30)
        e_ax = easing.progress(lt, 0.0, 0.6, "swift")
        vl.line((ax0, y + self.rh * 0.6), (ax0 + (ax1 - ax0) * e_ax, y + self.rh * 0.6), self.c("dim"), 0.9, self.s(1.6))
        for k, s in self.ticks:
            if X(k) <= ax0 + (ax1 - ax0) * e_ax + 1:
                canvas.blit(s.img, X(k) - s.advance / 2 - s.ax, y + self.rh * 0.35 - s.ay, opacity=m["op"])
                vl.line((X(k), y + self.rh * 0.6), (X(k), y + self.H_ - self.s(20)), self.c("dim"), 0.25, self.s(1))
        canvas.blit(self.unit.img, x0 - self.unit.ax, y + self.rh * 0.35 - self.unit.ay, opacity=m["op"] * e_ax)
        cols = ["primary", "info", "warning", "primary_deep", "muted"]
        for i, (ph, lab) in enumerate(zip(self.ph, self.labs)):
            cy = y + self.rh * (i + 1.5)
            t0 = 0.3 + i * p["stagger"]
            e = easing.progress(lt, t0, 0.35)
            canvas.blit(lab.img, x0 - lab.ax + (1 - e) * -self.s(20), cy + lab.ascent * 0.36 - lab.ay, opacity=e * m["op"])
            q = easing.progress(lt, t0 + 0.1, 0.7, "smooth")
            if q > 0:
                a, b = X(ph.get("start", 0)), X(ph.get("end", 1))
                col = self.c(ph.get("color", cols[i % len(cols)]))
                hot.line((a, cy), (a + (b - a) * q, cy), col, m["op"], self.rh * 0.42)
                d = self.durs[i]
                canvas.blit(d.img, a + (b - a) * q + self.s(14) - d.ax, cy + d.ascent * 0.36 - d.ay, opacity=q * m["op"])
        for j, ms in enumerate(_items(p["milestones"], "at")):
            e = easing.progress(lt, 0.6 + len(self.ph) * p["stagger"] + j * 0.15, 0.35, "back_out")
            if e > 0:
                mx_, my = X(ms.get("at", 0)), y + self.H_ - self.s(14)
                d = self.s(12) * max(0.0, e)
                hot.fill_poly([(mx_, my - d), (mx_ + d, my), (mx_, my + d), (mx_ - d, my)], self.c("warning"), m["op"])
        if p["today"] is not None:
            e = easing.progress(lt, 0.8 + len(self.ph) * p["stagger"], 0.5)
            tx = X(p["today"])
            vl.line((tx, y + self.rh * 0.5), (tx, y + self.rh * 0.5 + (self.H_ - self.rh * 0.5) * e), self.c("negative"), m["op"], self.s(2.5))
        canvas.layer(vl, m["op"])
        canvas.layer(hot, 1.0, self.ctx.glow_layers(0.4), 0.45 if self.ctx.glow_on() else 0)


# =========================================================================== KPI row
@register("kpi_row", "kpis", "metrics", "stats_row")
class KpiRow(Component):
    """2-4 KPI cards counting up (value, prefix/suffix, label)."""
    is_text = True
    default_in = "none"
    default_out = "fade"

    def defaults(self):
        return {"items": [], "stagger": 0.15, "count_dur": 1.2, "accent": "primary", "card": True, "cols": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        items = _items(p["items"], "value")
        n = max(1, len(items))
        cols = p["cols"] or (n if (ctx.landscape or n <= 2) else 2)
        rows = math.ceil(n / cols)
        gap = self.s(26)
        cw = min(self.s(440), (ctx.safe_w - (cols - 1) * gap) / cols)
        ch = self.s(230)
        self.cw, self.ch = cw, ch
        self.items = []
        fv = ctx.font("display", (96 if cw > self.s(360) else 80) * self.scale)
        mono = ctx.font("mono", ctx.size("label") * 1.05 * self.scale)
        for it in items:
            try:
                val = float(str(it.get("value", 0)).replace(",", "."))
                numeric = True
            except ValueError:
                val, numeric = 0.0, False
            dec = it.get("decimals")
            if dec is None:
                dec = 0 if (numeric and val.is_integer()) else 1
            col = self.c(it.get("color", p["accent"]))
            self.items.append({"it": it, "val": val, "numeric": numeric, "dec": dec,
                               "num": _num_cache(ctx, fv, self.c("text"), col),
                               "lab": [text_sprite(l_, mono, self.c("muted"), ctx.tracking("label") * mono.size)
                                       for l_ in wrap_lines(str(it.get("label", "")).upper(), mono, cw - self.s(50), 2)]})
        self.card = glass(ctx, cw, ch, border=p["accent"], glow_s=0.3) if p["card"] else None
        tw, th = cols * cw + (cols - 1) * gap, rows * ch + (rows - 1) * gap
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, tw, th)
        self.pos = []
        for i in range(n):
            r, c = divmod(i, cols)
            in_row = min(cols, n - r * cols)
            rw = in_row * cw + (in_row - 1) * gap
            self.pos.append((self.x - rw / 2 + cw / 2 + c * (cw + gap), self.y - th / 2 + ch / 2 + r * (ch + gap)))

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        for i, (d, (x, y)) in enumerate(zip(self.items, self.pos)):
            e = easing.progress(lt, 0.05 + i * p["stagger"], 0.5)
            if e <= 0:
                continue
            yy = y + (1 - e) * self.s(40) + m["dy"]
            if self.card is not None:
                canvas.sprite(self.card, x, yy, opacity=e * m["op"])
            it = d["it"]
            if d["numeric"]:
                k = easing.progress(lt, 0.15 + i * p["stagger"], p["count_dur"], "expo_out")
                txt = f"{it.get('prefix', '')}{_fmt_num(d['val'] * k, d['dec'])}{it.get('suffix', '')}"
            else:
                txt = f"{it.get('prefix', '')}{it.get('value', '')}{it.get('suffix', '')}"
            s = d["num"](txt)
            x0 = x - self.cw / 2 + self.s(28)
            canvas.blit(s.img, x0 - s.ax, yy - self.s(4) - s.ay, opacity=e * m["op"])
            ly = yy + self.s(48)
            for lab in d["lab"]:
                canvas.blit(lab.img, x0 - lab.ax, ly - lab.ay, opacity=e * m["op"])
                ly += lab.ascent * 1.6


# =========================================================================== horizontal bars
@register("bar_compare", "hbars", "cost_bars", "horizontal_bars", "ranking")
class BarCompare(Component):
    """Horizontal bars growing with counting values (cost, time, volume); the highlighted/best one is lit."""
    is_text = True
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"items": [], "prefix": "", "suffix": "", "decimals": None, "highlight": "min", "max": None, "title": None,
                "stagger": 0.2, "w": None, "accent": "primary", "best_label": "MENOR"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.items = _items(p["items"], "label")
        vals = [float(it.get("value", 0)) for it in self.items] or [1]
        self.vals = vals
        self.mx = float(p["max"] or max(vals) * 1.08)
        hl = p["highlight"]
        self.hl = (int(np.argmin(vals)) if hl == "min" else int(np.argmax(vals)) if hl == "max" else hl)
        W = min(self.s(p["w"] or (1400 if ctx.landscape else 920)), ctx.safe_w)
        n = max(1, len(self.items))
        self.rh = min(self.s(118), ctx.safe_h * 0.6 / n)
        self.W_, self.H_ = W, self.rh * n + (self.s(60) if p["title"] else 0)
        fb = ctx.font("heading", 30 * self.scale)
        self.labs = [text_sprite(str(it.get("label", "")), fb, self.c("text")) for it in self.items]
        fv = ctx.font("display", 40 * self.scale)
        self.num = _num_cache(ctx, fv, self.c("text"))
        dec = p["decimals"]
        self.dec = dec if dec is not None else (0 if all(float(v).is_integer() for v in vals) else 1)
        self.title = text_sprite(str(p["title"]).upper(), ctx.font("mono", ctx.size("label") * 1.15 * self.scale), self.c(p["accent"]),
                                 ctx.tracking("label") * ctx.size("label")) if p["title"] else None
        mono_b = ctx.font("mono_bold", ctx.size("label") * self.scale)
        self.best = _pill(ctx, p["best_label"], mono_b, (0.04, 0.04, 0.04), self.c(p["accent"]), None, 1.0, h=self.s(40)) \
            if p["best_label"] and self.hl is not None else None
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, W, self.H_)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        if m["op"] <= 0.003:
            return
        x0 = self.x - self.W_ / 2
        y = self.y - self.H_ / 2 + m["dy"]
        if self.title is not None:
            canvas.blit(self.title.img, x0 - self.title.ax, y + self.s(30) - self.title.ay, opacity=m["op"])
            y += self.s(60)
        vl = VLayer(x0 - 10, y - 10, x0 + self.W_ + 10, y + self.H_ + 10)
        hot = VLayer(x0 - 10, y - 10, x0 + self.W_ + 10, y + self.H_ + 10)
        bar_w = self.W_ * 0.7
        x0 = x0 + self.rh * 0.11
        for i, (it, lab) in enumerate(zip(self.items, self.labs)):
            t0 = 0.15 + i * p["stagger"]
            e = easing.progress(lt, t0, 0.35)
            if e <= 0:
                continue
            ly = y + i * self.rh + self.rh * 0.36
            canvas.blit(lab.img, x0 - lab.ax, ly - lab.ay, opacity=e * m["op"])
            by = y + i * self.rh + self.rh * 0.68
            q = easing.progress(lt, t0 + 0.12, 0.9, "smooth")
            is_h = i == self.hl
            col = self.c(it.get("color", p["accent"] if is_h else "muted"))
            vl.line((x0, by), (x0 + bar_w, by), self.c("dim"), 0.3, self.rh * 0.22)
            if q > 0:
                L = bar_w * min(1.0, self.vals[i] / self.mx) * q
                (hot if is_h else vl).line((x0, by), (x0 + max(2, L), by), col, m["op"] * (1 if is_h else 0.8), self.rh * 0.22)
                s = self.num(f"{p['prefix']}{_fmt_num(self.vals[i] * q, self.dec)}{p['suffix']}")
                canvas.blit(s.img, x0 + L + self.s(22) - s.ax, by + s.ascent * 0.36 - s.ay, opacity=q * m["op"])
                if is_h and self.best is not None and q > 0.98:
                    be = easing.progress(lt, t0 + 1.0, 0.35, "back_out")
                    canvas.sprite(self.best, x0 + L + self.s(22) + s.advance + self.s(24) + self.best.w / 2, by,
                                  scale=max(0.0, be), opacity=m["op"])
        canvas.layer(vl, m["op"])
        canvas.layer(hot, 1.0, self.ctx.glow_layers(0.5), 0.7 if self.ctx.glow_on() else 0)


# =========================================================================== carousel
@register("carousel", "gallery", "coverflow", "slideshow_3d")
class Carousel(Component):
    """Coverflow gallery: the center image faces the camera, neighbours turn away in 3D; advances every `interval`."""
    is_text = True
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"items": [], "labels": [], "interval": 1.6, "w": None, "aspect": 4 / 3, "radius": 22, "accent": "primary"}

    def prepare(self):
        p, ctx = self.p, self.ctx
        w = min(self.s(p["w"] or (820 if ctx.landscape else 700)), ctx.safe_w * 0.7)
        h = w / p["aspect"]
        mh = ctx.safe_h * (0.62 if ctx.landscape else 0.42)
        if h > mh:
            h, w = mh, mh * p["aspect"]
        self.cw, self.ch = int(w), int(h)
        mask = rounded_rect_mask(self.cw, self.ch, self.s(p["radius"]))
        self.cards = []
        for path in p["items"]:
            try:
                fr = MediaSource(ctx, path).frame(0)
                self.cards.append(rgb_to_sprite_img(cover(fr, (self.cw, self.ch)), mask))
            except FileNotFoundError:
                continue
        mono = ctx.font("mono", ctx.size("label") * 1.15 * self.scale)
        self.labels = [text_sprite(str(l_).upper(), mono, self.c("text"), ctx.tracking("label") * mono.size) for l_ in p["labels"]]
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.cw * 1.8, self.ch)

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        n = len(self.cards)
        if n == 0 or m["op"] <= 0.003:
            return
        pos = 0.0
        k = int(lt // p["interval"])
        frac = (lt - k * p["interval"]) / p["interval"]
        pos = k + easing.get("swift")(easing.clamp01((frac - 0.62) / 0.38))
        pos = min(pos, n - 1)
        order = sorted(range(n), key=lambda i: -abs(i - pos))
        for i in order:
            d = i - pos
            if abs(d) > 2.2:
                continue
            ry = max(-55, min(55, -d * 48))
            img, cx, cy = perspective(self.cards[i], 0, ry, 0, dist=2.4, shade=0.45)
            sc = (1.0 - min(0.3, abs(d) * 0.18)) * m["sc"]
            x = self.x + math.copysign(min(abs(d), 2.2) ** 0.85, d) * self.cw * 0.62 + m["dx"]
            op = m["op"] * max(0.0, 1 - abs(d) * 0.38)
            im = cv2.resize(img, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if abs(sc - 1) > 1e-3 else img
            canvas.blit(im, x - cx * sc, self.y - cy * sc + m["dy"], opacity=op, record=False)
            canvas.blit(reflection(im, 0.25, 0.16), x - cx * sc, self.y - cy * sc + im.shape[0] + self.s(6) + m["dy"], opacity=op,
                        record=False)
        ci = int(round(pos))
        if ci < len(self.labels):
            lab = self.labels[ci]
            e = 1 - abs(pos - ci) * 2
            canvas.blit(lab.img, self.x - lab.advance / 2 - lab.ax, self.y + self.ch / 2 + self.s(70) - lab.ay, opacity=max(0, e) * m["op"])
