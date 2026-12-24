"""HyperFrames piece as a layer: frames of an HTML/GSAP composition (rendered once, with alpha) composited by the engine.

    {"component": "hyperframes", "start": 3.0, "end": 6.0, "layer": 34,
     "props": {"template": "title_reveal", "variables": {"title": "Drenagem do km 142"}},
     "reason": "abertura com tipografia de página web"}

    {"component": "hyperframes", "start": 9.0, "end": 14.0,
     "props": {"block": "exploded-stack", "variables": {"title": "Estrutura do pavimento", "layer_1": "Revestimento"}}}

props
  template | html   one of hyperframes/templates/*.html, or the path of a composition Claude wrote
  block             a catalog block (installed name or a fork folder) — see engine/hf_blocks.py
  variables         values for the composition's declared variables (files are copied in automatically)
  alpha             template/html: True (default) = transparent; block: auto (from the block) unless set
  box               optional [w, h] px@1080: render (template) / fit (block) inside that box, placed at `position`
  block only        fit contain|cover|width|height|<px@1080 factor> · scale · timing native|stretch|fit ·
                    crop [x0, y0, x1, y1] (fractions) · config {...} (merged into the block's CONFIG) ·
                    replace {old: new} · css · skin accent|full|off · card (rounded frame for opaque blocks)
The render itself happens in stage_render (engine/hyperframes.prerender_overlays), never inside workers.
"""
from __future__ import annotations

import subprocess

import numpy as np

from components.base import Component, register
from engine.raster import F32


class _RGBAReader:
    """Sequential RGBA decoder (ProRes 4444 keeps the alpha channel through FFmpeg's rgba output)."""

    def __init__(self, path: str, size: tuple[int, int], fps: float, crop=None):
        from engine import ffmpeg as ff
        self.w, self.h = size
        self.n = self.w * self.h * 4
        pre = (f"crop=iw*{crop[2] - crop[0]:.5f}:ih*{crop[3] - crop[1]:.5f}:iw*{crop[0]:.5f}:ih*{crop[1]:.5f},"
               if crop else "")
        cmd = [ff.ffmpeg_bin(), "-v", "error", "-i", path, "-vf", f"{pre}fps={fps:g},scale={self.w}:{self.h}:flags=bicubic",
               "-f", "rawvideo", "-pix_fmt", "rgba", "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=self.n * 2,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.index = -1
        self.last = None

    def read(self):
        buf = self.p.stdout.read(self.n)
        if not buf or len(buf) < self.n:
            return None
        self.index += 1
        self.last = np.frombuffer(buf, np.uint8).reshape(self.h, self.w, 4)
        return self.last

    def close(self):
        try:
            self.p.stdout.close()
            self.p.kill()
        except Exception:
            pass


@register("hyperframes", "html", "hf", "html_clip", "hyperframes_clip")
class HyperFramesClip(Component):
    """HTML/GSAP composition rendered by HyperFrames (transparent MOV) composited as a layer."""
    default_in = "none"
    default_out = "none"

    def defaults(self):
        return {"template": None, "html": None, "block": None, "variables": {}, "alpha": None, "box": None, "_file": None,
                "_size": None, "_skip": False}

    def prepare(self):
        p, ctx = self.p, self.ctx
        self.reader = None
        self.skip = bool(p.get("_skip"))
        if self.skip:
            return
        if not p.get("_file"):   # rendered on demand (gallery / direct use); pipelines prerender in stage_render
            from engine.hyperframes import prepare_overlay
            if p.get("alpha") is None and not p.get("block"):
                p["alpha"] = True
            prepare_overlay(p, self.dur, ctx.W, ctx.H, ctx.fps, ctx.theme, "draft")
        self.size = tuple(p.get("_size") or (ctx.W, ctx.H))
        self.full = bool(p["_full"]) if "_full" in p else not p.get("box")
        self.rate = float(p.get("_rate") or 1.0)
        self.card = self.ring = None
        if p.get("_card"):   # opaque block smaller than the frame: rounded corners + theme border
            from engine.raster import premult, rounded_rect_mask
            s = min(ctx.W, ctx.H) / 1080.0
            w, h = self.size
            r = 26 * s
            self.card = rounded_rect_mask(w, h, r)[..., None]
            c = ctx.theme.get("colors", {}).get("primary", "#5BFF4A").lstrip("#")
            rgb = tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
            self.ring = premult(rgb, rounded_rect_mask(w, h, r, stroke=max(1.5, 2.2 * s)), 0.7)
        # transparent pieces placed inside the frame (blocks, boxed templates) join the safe-zone check
        self.is_text = (not self.full) and self.card is None

    def _frame(self, lt):
        if self.reader is None:
            self.reader = _RGBAReader(self.p["_file"], self.size, self.ctx.fps, self.p.get("_crop"))
        idx = int(round(lt * self.rate * self.ctx.fps))
        fr = self.reader.last
        while self.reader.index < idx:
            nf = self.reader.read()
            if nf is None:
                break
            fr = nf
        return fr

    def __del__(self):
        if getattr(self, "reader", None) is not None:
            self.reader.close()

    def draw(self, canvas, lt, env):
        if self.skip:
            return
        fr = self._frame(lt)
        if fr is None:
            return
        img = fr.astype(F32) * F32(1.0 / 255.0)
        if self.card is not None:
            img[..., 3:4] *= self.card
        img[..., :3] *= img[..., 3:4]        # straight -> premultiplied alpha
        if self.ring is not None:
            img = self.ring + img * (1 - self.ring[..., 3:4])
        m = self.motion(env)
        if self.full:
            canvas.blit(img, 0, 0, opacity=m["op"], record=False)
        else:
            canvas.blit(img, self.x - self.size[0] / 2 + m["dx"], self.y - self.size[1] / 2 + m["dy"], opacity=m["op"],
                        record=self.is_text)
