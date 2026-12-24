"""Kinetic typography components.

kinetic_headline  phrase whose words enter on their spoken timestamps (blur -> sharp), keywords in neon
hero_word         huge emphasis word: gradient fill, glow, depth extrusion, light streak, cinematic entrances
split_text        hero_word variant: letters stagger in
tracking_text     hero_word variant: letter-spacing collapses (cinematic title)
light_sweep_text  text revealed by a traveling flare + horizontal light streak
text_pop          short label popping in (optional chip background)
typewriter        monospaced typing with cursor and highlighted terms
label             small tracked HUD label (mono, uppercase)
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image, ImageDraw

from components.base import Component, clamp_box_to_safe, register
from engine import easing
from engine.raster import (F32, Sprite, VLayer, blur, card_image, fit_font, glow, layout_words, pad, premult,
                           premult_gradient, reveal, rounded_rect_mask, text_mask, text_sprite)


def _case(text: str, upper: bool) -> str:
    return text.upper() if upper else text


def _shadow(ctx, mult=1.0):
    sh = ctx.theme.get("shadows", {}).get("text")
    if not sh:
        return None
    from engine.theme import hex_to_rgb
    return {"offset": (ctx.s(sh["offset"][0]), ctx.s(sh["offset"][1])), "blur": ctx.s(sh["blur"]),
            "opacity": sh["opacity"] * mult, "color": hex_to_rgb(sh.get("color") or "#000000")}


def centered(spr):
    spr.ax += spr.advance / 2
    return spr


def flare_sprite(ctx, rgb, size: float, streak: float = 6.0) -> Sprite:
    """Bright core + soft halo + anamorphic horizontal streak (premultiplied)."""
    r = int(size)
    W, H = int(r * streak * 2), int(r * 2)
    y, x = np.mgrid[0:H, 0:W].astype(F32)
    cx, cy = W / 2, H / 2
    d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
    core = np.clip(1 - d * 2.2, 0, 1) ** 1.5
    halo = np.exp(-(d ** 2) * 3.0) * 0.55
    streak_m = np.exp(-((y - cy) / (r * 0.07)) ** 2) * np.clip(1 - np.abs(x - cx) / (W / 2), 0, 1) ** 1.8 * 0.9
    a = np.clip(core + halo + streak_m, 0, 1)
    img = premult(rgb, a)
    img[..., :3] += core[..., None] * 0.9 * a[..., None]   # white-hot center
    return Sprite(np.clip(img, 0, 1))


# =========================================================================== kinetic headline
@register("kinetic_headline", "headline", "kinetic_text")
class KineticHeadline(Component):
    """Phrase kinetic typography synced to word timestamps; keywords colored + glowing; upcoming words ghosted."""
    is_text = True
    default_in = "blur_sharp"
    default_out = "blur_out"
    default_anchor = "top"

    def defaults(self):
        cap = self.theme.get("captions", {})
        return {"words": [], "text": None, "size": None, "font": "heading", "max_width": 0.94, "align": "center",
                "highlight_color": "primary", "color": "text", "ghost": cap.get("ghost_upcoming", True),
                "ghost_alpha": 0.16, "upper": False, "mode": "reveal", "box": False, "box_color": "primary",
                "box_text_color": "background", "line_height": None, "lead": 0.04, "word_dur": 0.34, "glow": 1.0,
                "keyword_pop": 1.08, "max_lines": 3, "shadow": True, "stroke": 0.0, "stroke_color": "#000000",
                # caixa atrás da frase inteira (legenda "corporativa"): {"color": "#161E24", "alpha": 0.86,
                # "radius": 0.36, "pad_x": 0.55, "pad_y": 0.26} — raio e folgas em múltiplos do tamanho da letra
                "plate": None,
                # quebra de linha equilibrada (mesmo nº de linhas, sem palavra sozinha na última) — legendas
                "balance": False}

    def prepare(self):
        p, ctx = self.p, self.ctx
        words = p["words"]
        if not words and p.get("text"):
            toks = p["text"].split()
            span = max(0.3, self.dur - 0.45)
            words = [{"text": w, "start": self.start + 0.04 + span * i / len(toks), "end": self.start + 0.04 + span * (i + 1) / len(toks),
                      "highlight": False} for i, w in enumerate(toks)]
        self.words = words
        size = float(p["size"] or ctx.size("headline")) * self.scale
        lh_mult = float(p["line_height"] or self.theme["typography"].get("line_height", 1.06))
        max_w = p["max_width"] * ctx.safe_w
        for _ in range(8):
            font = ctx.font(p["font"], size)
            trk = ctx.tracking("headline") * size * ctx.px
            space = font.getlength(" ") * 0.92 + (1.6 * ctx.s(p["stroke"]) if p["stroke"] else 0)   # contorno come o espaço
            widths = [font.getlength(_case(w["text"], p["upper"])) + trk * max(0, len(w["text"]) - 1) for w in words]
            lh = size * ctx.px * lh_mult
            pos, bw, bh = layout_words(widths, space, max_w, lh, p["align"], balance=bool(p["balance"]))
            n_lines = 1 + max((q[2] for q in pos), default=0)
            if n_lines <= p["max_lines"]:
                break
            size *= 0.9
        self.font, self.size_px, self.lh = font, size * ctx.px, lh
        cx, cy = clamp_box_to_safe(ctx, self.x, self.y, bw + self.size_px * 0.3, bh + self.size_px * 0.4)
        top = cy - bh / 2
        hl_rgb = self.c(p["highlight_color"])
        base_rgb = self.c(p["color"])
        shadow = _shadow(ctx) if p["shadow"] else None
        stroke = (ctx.s(p["stroke"]), self.c(p["stroke_color"])) if p["stroke"] else None
        glow_on = ctx.glow_on() and p["glow"] > 0
        self.items = []
        for w, (x, y, li) in zip(words, pos):
            txt = _case(w["text"], p["upper"])
            hl = bool(w.get("highlight"))
            box_txt = None
            if p["box"] and hl:
                # inactive look = regular word; active look = dark text on the highlight box
                spr = centered(text_sprite(txt, font, base_rgb, trk, shadow=shadow, stroke=stroke))
                box_txt = centered(text_sprite(txt, font, self.c(p["box_text_color"]), trk))
            elif hl:
                spr = centered(text_sprite(txt, font, hl_rgb, trk, glow_color=hl_rgb,
                                           glow_strength=(self.theme["glow"].get("keyword", 1.0) * p["glow"]) if glow_on else 0,
                                           glow_layers=ctx.glow_layers(), shadow=shadow, stroke=stroke))
            else:
                spr = centered(text_sprite(txt, font, base_rgb, trk, shadow=shadow, stroke=stroke))
            ghost = None
            if p["ghost"]:
                g = centered(text_sprite(txt, font, base_rgb, trk))
                gp = int(ctx.s(14))
                ghost = Sprite(blur(pad(g.img, gp), ctx.s(5)), g.ax + gp, g.ay + gp)
            box = None
            if p["box"] and hl:
                bw_, bh_ = spr.advance + self.size_px * 0.36, self.size_px * 1.08
                box = Sprite(card_image(bw_, bh_, self.size_px * 0.18, self.c(p["box_color"]), 0.96))
            wx = cx + x + spr.advance / 2
            base = top + (li + 0.5) * lh + 0.36 * self.size_px
            self.items.append({"w": w, "spr": spr, "ghost": ghost, "box": box, "box_txt": box_txt, "x": wx, "y": base,
                               "hl": hl})
        # caixa atrás da frase inteira (do tamanho da linha mais larga), desenhada antes das palavras
        self.plate = None
        pl = p.get("plate")
        if pl and self.items:
            sz = self.size_px
            xs0 = min(it["x"] - it["spr"].advance / 2 for it in self.items)
            xs1 = max(it["x"] + it["spr"].advance / 2 for it in self.items)
            n_l = 1 + max((q[2] for q in pos), default=0)
            y0, y1 = top, top + n_l * lh
            px, py = float(pl.get("pad_x", 0.55)) * sz, float(pl.get("pad_y", 0.26)) * sz
            pw, ph = (xs1 - xs0) + 2 * px, (y1 - y0) + 2 * py
            img = card_image(pw, ph, float(pl.get("radius", 0.36)) * sz, self.c(pl.get("color", "#161E24")),
                             float(pl.get("alpha", 0.86)), top_highlight=0.0)
            self.plate = (Sprite(img), (xs0 + xs1) / 2, (y0 + y1) / 2)

    def draw(self, canvas, lt, env):
        p = self.p
        t = self.start + lt
        rise = self.ctx.s(self.theme["animation"].get("rise_px", 26)) * 0.7
        blur_in = self.ctx.s(self.theme["animation"].get("blur_in_px", 16))
        o = env.pout
        ex_op, ex_dy, ex_blur = 1 - o, -o * rise, o * blur_in * 0.8
        group_in = easing.cubic_out(lt / 0.15)
        if self.plate is not None:
            spr_p, px_, py_ = self.plate
            canvas.sprite(spr_p, px_, py_, opacity=min(1.0, group_in) * ex_op * self.opacity)
        for i, it in enumerate(self.items):
            w = it["w"]
            if p["mode"] == "karaoke":
                t_in = self.start + i * 0.025
            else:
                t_in = float(w["start"]) - p["lead"]
            raw = (t - t_in) / max(0.05, p["word_dur"])
            if raw <= 0:
                if it["ghost"] is not None:
                    canvas.sprite(it["ghost"], it["x"], it["y"], opacity=p["ghost_alpha"] * group_in * ex_op)
                continue
            e = easing.get(self.ease_in)(raw)
            op = min(1.0, raw * 1.6) * ex_op * self.opacity
            sc = 1 + 0.07 * (1 - e)
            if it["hl"] and p["keyword_pop"] > 1:
                sc *= 1 + (p["keyword_pop"] - 1) * easing.bump(min(1.0, raw * 0.8))
            dy = (1 - e) * rise + ex_dy
            bl = (1 - e) * blur_in + ex_blur
            if it["ghost"] is not None and e < 1:
                canvas.sprite(it["ghost"], it["x"], it["y"], opacity=p["ghost_alpha"] * (1 - e) * ex_op)
            word_spr = it["spr"]
            if it["box"] is not None:
                lead = 0.04
                nxt = (self.items[i + 1]["w"]["start"] - lead) if i + 1 < len(self.items) else w.get("end", w["start"] + 0.4) + 0.25
                active = p["mode"] != "karaoke" or (w["start"] - lead <= t < nxt)
                if active:
                    ta = (t - (w["start"] - lead)) / 0.12
                    bs = easing.back_out(min(1.0, max(0.0, ta)), 1.8) if p["mode"] == "karaoke" else easing.back_out(min(1.0, raw * 2.5), 1.8)
                    canvas.sprite(it["box"], it["x"], it["y"] - 0.36 * self.size_px, scale=max(0.01, bs) * sc,
                                  opacity=op)
                    if it["box_txt"] is not None:
                        word_spr = it["box_txt"]
            canvas.sprite(word_spr, it["x"], it["y"] + dy, scale=sc, opacity=op, blur_px=bl)


# =========================================================================== hero word
@register("hero_word", "hero", "big_text")
class HeroWord(Component):
    """Huge emphasis word: gradient, glow, depth extrusion, light streak; entrances scale_blur|slam|wipe|split|tracking|rise."""
    is_text = True
    default_in = "scale_blur"
    default_out = "blur_out"
    default_anchor = "middle"

    def defaults(self):
        return {"text": "", "sub": None, "sub_position": "below", "size": None, "font": "display", "upper": True,
                "gradient": True, "color_top": "text", "color_bottom": "primary", "color": "primary", "glow": None,
                "extrude": 0.05, "extrude_color": "primary_deep", "streak": True, "drift": 0.035, "max_width": 0.88,
                "tracking": None, "sub_color": "text", "sub_highlight": False}

    def prepare(self):
        p, ctx = self.p, self.ctx
        text = _case(str(p["text"]), p["upper"])
        size = float(p["size"] or ctx.size("hero")) * self.scale
        trk_em = p["tracking"] if p["tracking"] is not None else ctx.tracking("hero")
        font, size_s = fit_font(self.theme, p["font"], text, p["max_width"] * ctx.safe_w, size * ctx.px,
                                min_size=24 * ctx.px, tracking=trk_em)
        self.size_px = size_s
        trk = trk_em * size_s
        top_c = self.c(p["color_top"])
        bot_c = self.c(p["color_bottom"])
        glow_s = (p["glow"] if p["glow"] is not None else self.theme["glow"].get("hero", 0.9)) if ctx.glow_on() else 0
        glow_rgb = self.c("primary")
        self.letters = None
        mask, adv, asc, desc, pd = text_mask(text, font, trk)
        if self.in_type in ("split", "tracking"):
            self.letters = []
            x = 0.0
            for ch in text:
                lw = font.getlength(ch)
                if ch.strip():
                    m, a2, as2, de2, p2 = text_mask(ch, font, 0)
                    img = premult_gradient(m, top_c, bot_c) if p["gradient"] else premult(self.c(p["color"]), m)
                    if glow_s > 0:
                        img, pg = glow(img, ctx.glow_layers(0.7), glow_rgb, glow_s * 0.8)
                    else:
                        pg = 0
                    spr = Sprite(img, p2 + pg + lw / 2, p2 + pg + as2)
                    self.letters.append((spr, x + lw / 2 - adv / 2))
                x += lw + trk
            self.base_y_off = 0.36 * size_s
        else:
            face = premult_gradient(mask, top_c, bot_c) if p["gradient"] else premult(self.c(p["color"]), mask)
            depth = int(p["extrude"] * size_s) if p["extrude"] else 0
            if depth > 0:
                ext_rgb = self.c(p["extrude_color"])
                acc = np.zeros_like(mask)
                H_, W_ = mask.shape
                for k in range(1, depth + 1):
                    M = np.float32([[1, 0, k * 0.25], [0, 1, k]])
                    sh = cv2.warpAffine(mask, M, (W_, H_))
                    np.maximum(acc, sh * (1 - 0.5 * k / depth), out=acc)
                ext = premult_gradient(acc, tuple(c * 0.75 for c in ext_rgb), tuple(c * 0.25 for c in ext_rgb))
                face = face + ext * (1 - face[..., 3:4])
            img = face
            extra = 0
            sh = _shadow(ctx, 0.8)
            if sh:
                from engine.raster import drop_shadow
                img, ps = drop_shadow(img, sh["offset"], sh["blur"] * 1.5, sh["opacity"], sh.get("color", (0, 0, 0)))
                extra += ps
            if glow_s > 0:
                img, pg = glow(img, ctx.glow_layers(1.3), glow_rgb, glow_s)
                extra += pg
            ys, xs = np.nonzero(mask > 0.1)
            vcx = (xs.min() + xs.max()) / 2 if len(xs) else mask.shape[1] / 2
            vcy = (ys.min() + ys.max()) / 2 if len(ys) else mask.shape[0] / 2
            self.spr = Sprite(img, vcx + extra, vcy + extra)
            self.vis_w = (xs.max() - xs.min()) if len(xs) else adv
            self.vis_h = (ys.max() - ys.min()) if len(ys) else size_s
        self.adv = adv
        self.sub = None
        if p["sub"]:
            sf = ctx.font("heading", size_s / ctx.px * 0.3)
            col = self.c("primary") if p["sub_highlight"] else self.c(p["sub_color"])
            self.sub = centered(text_sprite(_case(str(p["sub"]), p["upper"]), sf, col, 0,
                                            glow_color=col if p["sub_highlight"] else None,
                                            glow_strength=0.8 if p["sub_highlight"] and ctx.glow_on() else 0,
                                            glow_layers=ctx.glow_layers(), shadow=_shadow(ctx)))
        h_est = getattr(self, "vis_h", size_s) + (size_s * 0.5 if self.sub else 0)
        grow = 1 + p["drift"] + p["extrude"]  # drift scale + extrusion reach beyond the advance width
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, min(adv * grow, ctx.safe_w), h_est * grow)
        self.flare = flare_sprite(ctx, self.c("primary"), ctx.s(26)) if p["streak"] else None

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        drift = 1 + p["drift"] * (lt / self.dur)
        x, y = self.x + m["dx"], self.y + m["dy"]
        if self.letters is not None:
            n = len(self.letters)
            stagger = self.theme["animation"]["stagger"].get("letter", 0.022) * 1.6
            for i, (spr, off) in enumerate(self.letters):
                if self.in_type == "split":
                    e = self.stagger_p(lt, i, stagger, dur=self.in_dur)
                    dy = (1 - e) * self.ctx.s(60)
                    bl = (1 - e) * self.ctx.s(14)
                    op = e * (1 - env.pout) * self.opacity
                    lx = x + off * drift
                else:
                    f = 1 + 0.55 * (1 - env.pin)
                    dy, bl, op = 0, (1 - env.pin) * self.ctx.s(10), env.pin * (1 - env.pout) * self.opacity
                    lx = x + off * f * drift
                canvas.sprite(spr, lx, y + self.base_y_off + dy - env.pout * self.ctx.s(20), opacity=op,
                              blur_px=bl + env.pout * self.ctx.s(10), scale=drift)
        else:
            img_spr = self.spr
            if m["reveal"] < 1:
                img_spr = Sprite(reveal(self.spr.img, m["reveal"], "right", 0.12), self.spr.ax, self.spr.ay)
            canvas.sprite(img_spr, x, y, scale=m["sc"] * drift, opacity=m["op"], blur_px=m["blur"])
        if self.flare is not None:
            tag, canvas.tag = canvas.tag, None  # decorative light streak: not text
            prog = easing.progress(lt, 0.0, max(0.35, self.in_dur * 1.6), "gentle")
            if prog < 1 or lt < self.in_dur * 2.5:
                fade = (1 - easing.progress(lt, self.in_dur * 1.4, 0.5, "cubic_out")) * (1 - env.pout)
                half = getattr(self, "vis_w", self.adv) * 0.62 * m["sc"]
                by = y + getattr(self, "vis_h", self.size_px) * 0.5 * m["sc"] + self.ctx.s(8)
                fx = x - half + 2 * half * prog
                vl = VLayer(x - half - 10, by - 6, x + half + 10, by + 6)
                vl.line((x - half, by), (fx, by), self.c("primary"), 0.85 * fade, self.ctx.s(2.2))
                canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.6), glow_strength=0.9 * fade)
                canvas.sprite(self.flare, fx, by, opacity=fade, blend="add", scale=0.8 + 0.4 * (1 - prog))
            canvas.tag = tag
        if self.sub is not None:
            e = easing.progress(lt, self.in_dur * 0.5, self.in_dur, self.ease_in)
            hh = getattr(self, "vis_h", self.size_px)
            sy = y + hh * 0.5 * drift + self.size_px * 0.42 if p["sub_position"] == "below" else y - hh * 0.6 - self.size_px * 0.1
            canvas.sprite(self.sub, x, sy + (1 - e) * self.ctx.s(20), opacity=e * (1 - env.pout) * self.opacity,
                          blur_px=(1 - e) * self.ctx.s(8))


@register("split_text", "letters")
class SplitText(HeroWord):
    """Letters stagger in (rise + blur) — hero_word without depth/gradient by default."""
    default_in = "split"

    def defaults(self):
        d = super().defaults()
        d.update({"size": self.ctx.size("h1") * 1.3, "gradient": False, "color": "text", "extrude": 0, "streak": False,
                  "font": "heading"})
        return d


@register("tracking_text", "cinematic_title")
class TrackingText(HeroWord):
    """Cinematic title whose letter-spacing collapses into place."""
    default_in = "tracking"

    def defaults(self):
        d = super().defaults()
        d.update({"size": self.ctx.size("h1"), "gradient": False, "color": "text", "extrude": 0, "streak": False,
                  "font": "heading", "tracking": 0.08})
        return d


# =========================================================================== light sweep text
@register("light_sweep_text", "sweep_text", "flare_reveal")
class LightSweepText(Component):
    """Text revealed left->right by a traveling flare with a neon light streak (opening move of the reference)."""
    is_text = True
    default_in = "none"
    default_out = "blur_out"

    def defaults(self):
        return {"text": "", "size": None, "font": "body", "color": "text", "sweep_dur": 0.9, "flare_color": "primary",
                "upper": False, "line": True}

    def prepare(self):
        p, ctx = self.p, self.ctx
        size = float(p["size"] or ctx.size("headline")) * self.scale
        font, sz = fit_font(self.theme, p["font"], p["text"], ctx.safe_w * 0.95, size * ctx.px)
        self.spr = centered(text_sprite(_case(p["text"], p["upper"]), font, self.c(p["color"]),
                                        glow_color=self.c(p["color"]), glow_strength=0.25 if ctx.glow_on() else 0,
                                        glow_layers=ctx.glow_layers(0.6)))
        self.size_px = sz
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.spr.advance, sz)
        self.flare = flare_sprite(ctx, self.c(p["flare_color"]), ctx.s(30))

    def draw(self, canvas, lt, env):
        p = self.p
        prog = easing.progress(lt, 0.0, p["sweep_dur"], "gentle")
        m = self.motion(env)
        half = self.spr.advance / 2
        base_y = self.y + 0.36 * self.size_px
        img = self.spr.img
        if prog < 1:
            # reveal measured over the text body (sprite includes padding)
            left = self.spr.ax - half
            frac = (left + prog * self.spr.advance) / img.shape[1]
            img = reveal(img, frac, "right", 0.06)
        canvas.sprite(Sprite(img, self.spr.ax, self.spr.ay), self.x, base_y + m["dy"], opacity=m["op"], blur_px=m["blur"])
        fx = self.x - half + prog * self.spr.advance
        fade = 1 - easing.progress(lt, p["sweep_dur"], 0.45, "cubic_out")
        if p["line"]:
            ly = base_y + self.size_px * 0.12
            L = self.ctx.W * 0.45
            vl = VLayer(fx - L - 4, ly - 6, fx + L * 0.6 + 4, ly + 6)
            col = self.c(p["flare_color"])
            n = 14
            for k in range(n):
                a0 = fx - L + L * k / n
                a1 = fx - L + L * (k + 1) / n
                vl.line((a0, ly), (a1, ly), col, (k / n) ** 1.5 * 0.9 * max(fade, 0.25) * m["op"], self.ctx.s(2))
            vl.line((fx, ly), (fx + L * 0.6, ly), col, 0.25 * fade * m["op"], self.ctx.s(1.4))
            canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.5), glow_strength=0.8)
        if fade > 0.01:
            canvas.sprite(self.flare, fx, base_y + self.size_px * 0.1, opacity=fade * m["op"], blend="add")


# =========================================================================== text pop
@register("text_pop", "pop_text", "chip_text")
class TextPop(Component):
    """Short label that pops in (back-out), optionally on a chip/box background."""
    is_text = True
    default_in = "pop"
    default_out = "scale_down"

    def defaults(self):
        return {"text": "", "size": 58, "font": "heading", "color": "text", "highlight": False, "bg": None,
                "bg_color": "surface", "border": "primary", "upper": False, "glow": 0.7, "rotate": 0.0}

    def prepare(self):
        p, ctx = self.p, self.ctx
        font, sz = fit_font(self.theme, p["font"], _case(p["text"], p["upper"]), ctx.safe_w * 0.9,
                            p["size"] * ctx.px * self.scale)
        col = self.c("primary") if p["highlight"] else self.c(p["color"])
        gs = p["glow"] if (p["highlight"] and ctx.glow_on()) else 0
        self.txt = centered(text_sprite(_case(p["text"], p["upper"]), font, col, glow_color=col, glow_strength=gs,
                                        glow_layers=ctx.glow_layers(), shadow=None if p["bg"] else _shadow(ctx)))
        self.size_px = sz
        self.bg = None
        if p["bg"]:
            w, h = self.txt.advance + sz * 0.9, sz * 1.45
            r = h / 2 if p["bg"] == "chip" else sz * 0.25
            img = card_image(w, h, r, self.c(p["bg_color"]), self.theme["colors"].get("surface_alpha", 0.75),
                             self.c(p["border"]), ctx.s(2.5))
            if ctx.glow_on():
                img, pg = glow(img, ctx.glow_layers(0.5), self.c(p["border"]), 0.35)
            self.bg = Sprite(img)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.txt.advance + sz, sz * 1.6)

    def draw(self, canvas, lt, env):
        m = self.motion(env)
        x, y = self.x + m["dx"], self.y + m["dy"]
        if self.bg is not None:
            canvas.sprite(self.bg, x, y, scale=m["sc"], opacity=m["op"], rot=self.p["rotate"])
        canvas.sprite(self.txt, x, y + 0.36 * self.size_px * m["sc"], scale=m["sc"], opacity=m["op"], blur_px=m["blur"],
                      rot=self.p["rotate"])


# =========================================================================== typewriter
@register("typewriter", "type_text", "typing")
class Typewriter(Component):
    """Monospaced typing with blinking cursor; listed terms are typed in the highlight color."""
    is_text = True
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"text": "", "size": 40, "font": "mono", "color": "text", "highlight": [], "highlight_color": "primary",
                "cps": 26, "delay": 0.15, "prefix": "", "max_chars": 26, "cursor": True, "align": "left", "glow": 0.6}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.font = ctx.font(p["font"], p["size"] * self.scale)
        self.size_px = p["size"] * ctx.px * self.scale
        text = p["prefix"] + p["text"]
        lines, cur = [], ""
        for word in text.split(" "):
            if cur and len(cur) + 1 + len(word) > p["max_chars"]:
                lines.append(cur)
                cur = word
            else:
                cur = f"{cur} {word}" if cur else word
        lines.append(cur)
        self.lines = lines
        self.total = sum(len(l) for l in lines)
        hl = set()
        low = text.lower()
        for term in p["highlight"]:
            i = low.find(term.lower())
            while i >= 0:
                hl.update(range(i, i + len(term)))
                i = low.find(term.lower(), i + 1)
        self.hl = hl
        self.cw = self.font.getlength("M")
        self.lh = self.size_px * 1.45
        self.block_w = max(len(l) for l in lines) * self.cw
        self.block_h = self.lh * len(lines)
        self.x, self.y = clamp_box_to_safe(ctx, self.x, self.y, self.block_w, self.block_h)
        self.cache: dict[int, Sprite] = {}
        self.cursor = Sprite(premult(self.c(p["highlight_color"]), np.ones((int(self.size_px * 1.1), max(2, int(self.cw * 0.55))), F32)))

    def _render(self, k: int) -> Sprite:
        if k in self.cache:
            return self.cache[k]
        p = self.p
        W, H = int(self.block_w + self.cw * 2), int(self.block_h + self.size_px)
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        base = tuple(int(c * 255) for c in self.c(p["color"]))
        hlc = tuple(int(c * 255) for c in self.c(p["highlight_color"]))
        idx, shown = 0, 0
        asc = self.font.getmetrics()[0]
        for li, line in enumerate(self.lines):
            for ci, ch in enumerate(line):
                if shown >= k:
                    break
                col = hlc if idx in self.hl else base
                d.text((ci * self.cw, li * self.lh + asc), ch, font=self.font, fill=col + (255,), anchor="ls")
                idx += 1
                shown += 1
            idx += 1  # the space consumed by wrapping
        arr = np.asarray(im, dtype=F32) / 255.0
        img = arr.copy()
        img[..., :3] *= arr[..., 3:4]
        if self.ctx.glow_on() and self.hl and p["glow"] > 0:
            img2, pg = glow(img, self.ctx.glow_layers(0.4), None, p["glow"] * 0.5)
            spr = Sprite(img2, pg, pg)
        else:
            spr = Sprite(img, 0, 0)
        if len(self.cache) > 64:
            self.cache.clear()
        self.cache[k] = spr
        return spr

    def draw(self, canvas, lt, env):
        p = self.p
        k = int(max(0, (lt - p["delay"])) * p["cps"])
        k = min(self.total, k)
        m = self.motion(env)
        x0 = self.x - self.block_w / 2 if p["align"] == "center" else self.x - self.block_w / 2
        y0 = self.y - self.block_h / 2
        spr = self._render(k)
        canvas.blit(spr.img, x0 - spr.ax, y0 - spr.ay + m["dy"], opacity=m["op"])
        if p["cursor"] and (k < self.total or int(lt * 2.2) % 2 == 0):
            rem, li = k, 0
            while li < len(self.lines) - 1 and rem > len(self.lines[li]):
                rem -= len(self.lines[li]) + 0
                li += 1
            cx = x0 + min(rem, len(self.lines[li])) * self.cw + self.cw * 0.15
            cy = y0 + li * self.lh + self.size_px * 0.2
            canvas.blit(self.cursor.img, cx, cy, opacity=0.9 * m["op"])


# =========================================================================== label
@register("label", "hud_label", "mono_label")
class Label(Component):
    """Small tracked monospace label (HUD typography), typed-on entrance."""
    is_text = True
    default_in = "fade"
    default_out = "fade"
    default_anchor = "top_left"

    def defaults(self):
        return {"text": "", "size": None, "font": "mono", "color": "muted", "upper": True, "dot": False,
                "dot_color": "primary", "align": "center", "type_on": True}

    def prepare(self):
        p, ctx = self.p, self.ctx
        size = float(p["size"] or ctx.size("label")) * self.scale
        font = ctx.font(p["font"], size)
        trk = ctx.tracking("label") * size * ctx.px
        self.text = _case(p["text"], p["upper"])
        self.spr_full = text_sprite(self.text, font, self.c(p["color"]), trk)
        self.font, self.trk, self.size_px = font, trk, size * ctx.px
        self.cache = {}
        if p["dot"]:
            r = self.size_px * 0.28
            self.dot = Sprite(premult(self.c(p["dot_color"]), rounded_rect_mask(2 * r, 2 * r, r)))
        else:
            self.dot = None

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        n = len(self.text)
        k = n if not p["type_on"] else min(n, int(lt / max(0.01, self.in_dur) * n * 1.2))
        if k <= 0:
            return
        if k not in self.cache:
            self.cache[k] = text_sprite(self.text[:k], self.font, self.c(p["color"]), self.trk)
        spr = self.cache[k]
        full = self.spr_full.advance
        x_left = self.x - full / 2 if p["align"] == "center" else (self.x if p["align"] == "left" else self.x - full)
        y = self.y + 0.36 * self.size_px
        if self.dot is not None:
            canvas.sprite(self.dot, x_left - self.size_px * 0.8, self.y, opacity=m["op"])
        canvas.blit(spr.img, x_left - spr.ax, y - spr.ay + m["dy"], opacity=m["op"])
