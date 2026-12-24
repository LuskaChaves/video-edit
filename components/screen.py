"""Screen / UI animation — screenshots, screen recordings, PDF pages, drawings.

screen_focus  shows an image (or video) as a panel and runs an action script:
                {"t": 0.4, "action": "zoom",      "region": [x0,y0,x1,y1]}   # normalized to the image
                {"t": 1.1, "action": "highlight", "region": [...], "style": "box"|"marker"|"brackets"}
                {"t": 1.3, "action": "spotlight", "region": [...]}            # dim + blur the rest
                {"t": 1.6, "action": "cursor",    "to": [x, y]}
                {"t": 2.0, "action": "click"}
                {"t": 2.2, "action": "type",      "text": "...", "at": [x, y]}
                {"t": 2.8, "action": "scroll",    "dy": 0.3}
                {"t": 3.2, "action": "reset"}
              The camera inside the panel eases between zoom states (never linear).
cursor        standalone pointer moving along waypoints with click ripples
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from components.base import Component, register
from engine import easing
from engine.raster import F32, Sprite, VLayer, glow, rounded_rect_mask, text_sprite


def cursor_sprite(ctx, size=44) -> Sprite:
    s = ctx.s(size)
    pts = np.array([[0, 0], [0, 0.78], [0.22, 0.6], [0.36, 0.92], [0.5, 0.86], [0.36, 0.55], [0.62, 0.55]]) * s
    pad = int(s * 0.3)
    W, H = int(s * 0.8) + 2 * pad, int(s) + 2 * pad
    vl = VLayer(0, 0, W, H)
    poly = [(x + pad, y + pad) for x, y in pts]
    vl.fill_poly(poly, (0.05, 0.05, 0.05), 1.0)
    vl.polyline(poly, (1, 1, 1), 1.0, max(1.5, s * 0.06), closed=True)
    img = vl.float_img()
    return Sprite(img, pad, pad)


def load_image_rgb(path: str) -> np.ndarray:
    im = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise FileNotFoundError(path)
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB)


@register("screen_focus", "screen", "screenshot", "ui_focus")
class ScreenFocus(Component):
    """Screenshot/recording/PDF page panel with scripted zoom, highlight, spotlight, cursor, click, typing, scroll."""
    default_in = "rise"
    default_out = "fade"

    def defaults(self):
        return {"source": None, "path": None, "actions": [], "w": 0.9, "h": 0.5, "radius": 24, "accent": "primary",
                "frame": True, "bg_dim": 0.0, "fill": "fit", "invert": False, "page": 0}

    def prepare(self):
        p, ctx = self.p, self.ctx
        path = p["path"] or (ctx.sources.get(p["source"], {}).get("path") if p["source"] else None)
        if not path:
            raise ValueError(f"{self.id}: screen_focus needs 'path' or 'source'")
        from engine.ffmpeg import kind_of
        if kind_of(path) == "pdf":
            from engine.ingest import pdf_page_image
            img = pdf_page_image(path, int(p.get("page", 0)))
        else:
            img = load_image_rgb(path)
        if p.get("invert"):
            # paper drawing -> blueprint: dark background, lines tinted with the theme accent
            g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
            ink = np.clip(1.0 - g, 0, 1) ** 0.8
            acc = np.array(self.c(p["accent"]), np.float32)
            bgc = np.array(self.c("surface"), np.float32)
            img = np.clip((bgc[None, None] * (1 - ink[..., None]) + (0.35 + 0.65 * acc[None, None]) * ink[..., None]) * 255,
                          0, 255).astype(np.uint8)
        self.img = img
        self.ih, self.iw = img.shape[:2]
        pw, ph = int(p["w"] * ctx.W), int(p["h"] * ctx.H)
        aspect = self.iw / self.ih
        if p["fill"] == "fit":
            if pw / ph > aspect:
                pw = int(ph * aspect)
            else:
                ph = int(pw / aspect)
        self.pw, self.ph = max(16, pw), max(16, ph)
        self.mask = rounded_rect_mask(self.pw, self.ph, self.s(p["radius"]))[..., None]
        from components.cards import glass
        self.frame = glass(ctx, self.pw + 4, self.ph + 4, radius=self.s(p["radius"]), border=p["accent"], fill_alpha=0.0,
                           glow_s=0.5) if p["frame"] else None
        self.cursor = cursor_sprite(ctx)
        acts = sorted(p["actions"], key=lambda a: a.get("t", 0))
        self.acts = acts
        # zoom keyframes: (t, (cx, cy, z)) in image-normalized coords
        keys = [(0.0, (0.5, 0.5, 1.0))]
        for a in acts:
            if a["action"] == "zoom":
                x0, y0, x1, y1 = a["region"]
                z = min(1.0 / max(1e-3, x1 - x0), 1.0 / max(1e-3, y1 - y0))  # fit region, keep margin
                z = max(1.0, min(z * 0.88, 6.0))
                keys.append((a["t"], ((x0 + x1) / 2, (y0 + y1) / 2, z)))
            elif a["action"] == "reset":
                keys.append((a["t"], (0.5, 0.5, 1.0)))
        self.zkeys = keys
        self.scroll_keys = [(0.0, 0.0)]
        acc = 0.0
        for a in acts:
            if a["action"] == "scroll":
                acc += float(a.get("dy", 0.2))
                self.scroll_keys.append((a["t"], acc))
        self.cursor_keys = [(a["t"], a["to"]) for a in acts if a["action"] == "cursor"]
        self.clicks = [a["t"] for a in acts if a["action"] == "click"]
        self.mono = ctx.font("mono", 30 * self.scale)
        self.type_cache = {}

    def _cam(self, lt):
        ks = self.zkeys
        state = ks[0][1]
        for i in range(1, len(ks)):
            t0 = ks[i][0]
            dur = 0.7
            if lt >= t0:
                e = easing.get("swift")((lt - t0) / dur)
                prev = state
                state = tuple(prev[j] + (ks[i][1][j] - prev[j]) * e for j in range(3))
        return state

    def _scroll(self, lt):
        v = 0.0
        prev = 0.0
        for t0, val in self.scroll_keys[1:]:
            if lt >= t0:
                v = prev + (val - prev) * easing.get("swift")((lt - t0) / 0.6)
                prev = val
        return v

    def img_to_panel(self, nx, ny, cam, scroll, x0, y0):
        cx, cy, z = cam
        u = (nx - cx) * z + 0.5
        v = (ny - scroll - cy) * z + 0.5
        return x0 + u * self.pw, y0 + v * self.ph

    def draw(self, canvas, lt, env):
        p = self.p
        m = self.motion(env)
        cx, cy, z = self._cam(lt)
        scroll = self._scroll(lt)
        # crop the image according to the camera
        vw, vh = 1.0 / z, 1.0 / z
        sx0 = (cx - vw / 2) * self.iw
        sy0 = (cy + scroll - vh / 2) * self.ih
        M = np.float32([[self.pw / (vw * self.iw), 0, -sx0 * self.pw / (vw * self.iw)],
                        [0, self.ph / (vh * self.ih), -sy0 * self.ph / (vh * self.ih)]])
        panel = cv2.warpAffine(self.img, M, (self.pw, self.ph), flags=cv2.INTER_LINEAR if z > 1.05 else cv2.INTER_AREA,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=(8, 10, 9))
        img = np.empty((self.ph, self.pw, 4), F32)
        img[..., :3] = panel.astype(F32) * (1 / 255.0)
        x0, y0 = self.x - self.pw / 2 + m["dx"], self.y - self.ph / 2 + m["dy"]
        # spotlight / highlight
        overlay = VLayer(0, 0, self.pw, self.ph)
        spot = None
        acc = self.c(p["accent"])
        for a in self.acts:
            if lt < a["t"]:
                continue
            e = easing.progress(lt, a["t"], 0.4, "smooth")
            if a["action"] in ("highlight", "spotlight"):
                rx0, ry0, rx1, ry1 = a["region"]
                ax0, ay0 = self.img_to_panel(rx0, ry0, (cx, cy, z), scroll, 0, 0)
                ax1, ay1 = self.img_to_panel(rx1, ry1, (cx, cy, z), scroll, 0, 0)
                if a["action"] == "spotlight":
                    spot = (ax0, ay0, ax1, ay1, e)
                style = a.get("style", "box")
                if a["action"] == "highlight" or a.get("box", True):
                    if style == "marker":
                        overlay.rect(ax0, ay0, ax0 + (ax1 - ax0) * e, ay1, acc, 0.3, fill=True)
                    else:
                        pd = self.s(8)
                        from engine.raster import partial_path, rounded_rect_path
                        path = rounded_rect_path(ax0 - pd, ay0 - pd, ax1 + pd, ay1 + pd, self.s(12))
                        overlay.polyline(partial_path(path, e), acc, 1.0, self.s(4))
        if spot is not None:
            ax0, ay0, ax1, ay1, e = spot
            yy, xx = np.mgrid[0:self.ph, 0:self.pw].astype(F32)
            dx = np.maximum(np.maximum(ax0 - xx, xx - ax1), 0)
            dy = np.maximum(np.maximum(ay0 - yy, yy - ay1), 0)
            out = np.clip(np.sqrt(dx * dx + dy * dy) / self.s(40), 0, 1)[..., None]
            bl = cv2.GaussianBlur(img[..., :3], (0, 0), self.s(6))
            img[..., :3] = img[..., :3] * (1 - out * e) + bl * 0.45 * out * e
        img[..., :3] *= self.mask
        img[..., 3:4] = self.mask
        canvas.sprite(Sprite(img), x0 + self.pw / 2, y0 + self.ph / 2, scale=m["sc"], opacity=m["op"])
        if self.frame is not None:
            canvas.sprite(self.frame, x0 + self.pw / 2, y0 + self.ph / 2, scale=m["sc"], opacity=m["op"])
        ov = overlay.float_img()
        if ov[..., 3].max() > 0:
            ov, pg = glow(ov, self.ctx.glow_layers(0.5), None, 0.8)
            canvas.blit(ov, x0 - pg, y0 - pg, opacity=m["op"])
        # typing
        for a in self.acts:
            if a["action"] == "type" and lt >= a["t"]:
                k = int((lt - a["t"]) * a.get("cps", 18))
                txt = a["text"][:k]
                if txt:
                    if txt not in self.type_cache:
                        self.type_cache[txt] = text_sprite(txt, self.mono, self.c("text"))
                    s = self.type_cache[txt]
                    px, py = self.img_to_panel(a["at"][0], a["at"][1], (cx, cy, z), scroll, x0, y0)
                    canvas.blit(s.img, px - s.ax, py - s.ay, opacity=m["op"])
        # cursor
        if self.cursor_keys:
            pos = None
            prev = None
            for t0, to in self.cursor_keys:
                if lt >= t0 - 0.6:
                    if prev is None:
                        prev = to
                    e = easing.get("swift")((lt - (t0 - 0.6)) / 0.6)
                    pos = (prev[0] + (to[0] - prev[0]) * e, prev[1] + (to[1] - prev[1]) * e)
                    prev = to if lt >= t0 else prev
            if pos is not None:
                px, py = self.img_to_panel(pos[0], pos[1], (cx, cy, z), scroll, x0, y0)
                press = 1.0
                for tc in self.clicks:
                    if 0 <= lt - tc < 0.5:
                        f = (lt - tc) / 0.5
                        press = 0.85 + 0.15 * f
                        vl = VLayer(px - 80, py - 80, px + 80, py + 80)
                        vl.circle((px, py), self.s(14 + 56 * easing.expo_out(f)), acc, (1 - f), self.s(4))
                        canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.8)
                canvas.sprite(self.cursor, px, py, scale=press, opacity=m["op"])


@register("cursor", "pointer")
class Cursor(Component):
    """Standalone pointer gliding through waypoints (frame fractions) with click ripples."""
    default_in = "fade"
    default_out = "fade"

    def defaults(self):
        return {"points": [[0.3, 0.6], [0.6, 0.45]], "times": None, "clicks": [], "accent": "primary"}

    def prepare(self):
        self.spr = cursor_sprite(self.ctx)
        n = len(self.p["points"])
        self.times = self.p["times"] or [0.2 + i * 0.7 for i in range(n)]

    def draw(self, canvas, lt, env):
        W, H = self.ctx.W, self.ctx.H
        pts = [(x * W, y * H) for x, y in self.p["points"]]
        keys_x = [(t, q[0]) for t, q in zip(self.times, pts)]
        keys_y = [(t, q[1]) for t, q in zip(self.times, pts)]
        x = easing.keyframes(lt, keys_x, "swift")
        y = easing.keyframes(lt, keys_y, "swift")
        press = 1.0
        for tc in self.p["clicks"]:
            if 0 <= lt - tc < 0.5:
                f = (lt - tc) / 0.5
                press = 0.85 + 0.15 * f
                vl = VLayer(x - 90, y - 90, x + 90, y + 90)
                vl.circle((x, y), self.s(14 + 60 * easing.expo_out(f)), self.c(self.p["accent"]), 1 - f, self.s(4))
                canvas.layer(vl, glow_layers=self.ctx.glow_layers(0.4), glow_strength=0.8)
        canvas.sprite(self.spr, x, y, scale=press, opacity=env.alpha * self.opacity)
