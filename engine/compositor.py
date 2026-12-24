"""Compositor: the frame loop.

    decode (FFmpeg pipe) -> reframe + virtual camera (affine, optional motion blur)
      -> color grade (footage only, LUT) -> transitions -> motion components by layer
      -> vignette + grain -> encode (FFmpeg pipe)

Rendering is split into frame ranges rendered by parallel worker processes; each worker
writes an H.264 chunk with identical settings and the chunks are concatenated losslessly.
Every frame is a pure function of (timeline, frame index), so chunk borders are invisible.
"""
from __future__ import annotations

import json
import logging
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np

from . import ffmpeg as ff
from .raster import Canvas, F32, grain_tiles, scene_background, vignette_mask

log = logging.getLogger("engine.compositor")


# =========================================================================== source streams
class Stream:
    def __init__(self, path, start, fps, size, crop=None):
        self.path, self.start, self.fps, self.size, self.crop = path, max(0.0, start), fps, size, crop
        self.r = ff.FrameReader(path, start=self.start, fps=fps, size=size, crop=crop)
        self.last_used = time.time()

    def pos_time(self):
        return self.start + max(0, self.r.index) / self.fps

    def get(self, t):
        self.last_used = time.time()
        idx = int(round((t - self.start) * self.fps))
        fr = self.r.last
        while self.r.index < idx and not self.r.eof:
            nf = self.r.read()
            if nf is None:
                break
            fr = nf
        if fr is None:
            fr = self.r.read()
        return fr

    def close(self):
        self.r.close()


class SourcePool:
    """Up to `per_source` sequential decoders per source; picks the one just behind the request."""

    def __init__(self, fps, per_source=3):
        self.fps, self.per = fps, per_source
        self.streams: dict[str, list[Stream]] = {}
        self.sizes: dict[str, tuple[int, int]] = {}
        self.stills: dict[str, np.ndarray] = {}

    def still(self, path, size=None):
        key = f"{path}|{size}"
        if key not in self.stills:
            kind = ff.kind_of(path)
            if kind == "pdf":
                from .ingest import pdf_page_image
                img = pdf_page_image(path, 0)
            else:
                img = cv2.cvtColor(cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
            if size:
                img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
            self.stills[key] = img
        return self.stills[key]

    def frame(self, path, t, size, crop=None):
        lst = self.streams.setdefault(path, [])
        best = None
        for s in lst:
            pt = s.pos_time()
            if s.size == size and s.crop == crop and pt - 0.5 / self.fps <= t <= pt + 2.5 and not s.r.eof:
                if best is None or s.pos_time() > best.pos_time():
                    best = s
        if best is None:
            if len(lst) >= self.per:
                old = min(lst, key=lambda s: s.last_used)
                old.close()
                lst.remove(old)
            # Opens the decoder 2 frames early ON the frame grid, minus 1 ms so ffmpeg keeps the grid frame. It used to
            # open at t - 0.05 s = 1.5 frames at 30 fps: Stream.get then hit exact x.5 ties, and Python's round()
            # alternated between two frames, repeating one and skipping the next (visible judder).
            g = (round(t * self.fps) - 2) / self.fps - 0.001
            best = Stream(path, max(0.0, g), self.fps, size, crop)
            lst.append(best)
        return best.get(t)

    def close(self):
        for lst in self.streams.values():
            for s in lst:
                s.close()
        self.streams.clear()


# =========================================================================== grade
def build_lut(g: dict) -> np.ndarray:
    x = np.linspace(0, 1, 256, dtype=np.float64)
    lut = np.zeros((256, 1, 3), np.uint8)
    exp = 2 ** float(g.get("exposure", 0.0))
    # a "curva de ombro" (compressão acima de 90%) só existe pra proteger do estouro quando a correção puxa o brilho pra
    # cima; numa correção neutra ela escurecia os brancos (255 -> 244) e mudava a cor de tela/UI
    gains = [float(v) for v in g.get("gain", [1, 1, 1])] + [float(v) for v in g.get("wb", [1, 1, 1])]
    shoulder = float(g.get("contrast", 1.0)) > 1.0 + 1e-6 or exp > 1.0 + 1e-6 or any(v > 1.0 + 1e-6 for v in gains)
    for c in range(3):
        y = x * g.get("wb", [1, 1, 1])[c] * exp
        lift, gain, gamma = g.get("lift", [0, 0, 0])[c], g.get("gain", [1, 1, 1])[c], g.get("gamma", [1, 1, 1])[c]
        y = lift + (gain - lift) * y
        y = np.clip(y, 0, 1) ** (1.0 / max(0.2, gamma))
        k = float(g.get("contrast", 1.0))
        y = np.clip(0.5 + (y - 0.5) * k, 0, 1)
        # soft shoulder to avoid harsh clipping after contrast (only when the grade can push values up)
        if shoulder:
            y = np.where(y > 0.9, 0.9 + (1 - np.exp(-(y - 0.9) * 8)) * 0.1, y)
        lut[:, 0, c] = np.clip(y * 255 + 0.5, 0, 255).astype(np.uint8)
    return lut


def sat_matrix(s: float) -> np.ndarray:
    w = np.array([0.2126, 0.7152, 0.0722], F32)
    return ((1 - s) * np.tile(w, (3, 1)) + s * np.eye(3, dtype=F32)).astype(F32)


# =========================================================================== compositor
class Compositor:
    def __init__(self, tl: dict):
        import components  # noqa: F401  (registers components)
        from components.base import RenderContext
        self.tl = tl
        r = tl["render"]
        self.W, self.H, self.fps = r["width"], r["height"], r["fps"]
        self.theme = tl["theme"]
        self.ctx = RenderContext(self.theme, self.W, self.H, self.fps, sources=tl["sources"], seed=tl.get("seed", 7),
                                 quality=tl.get("quality", "preview"))
        self.segs = tl["segments"]
        self.ovs = tl["overlays"]
        self.live: dict[str, object] = {}
        self.pool = SourcePool(self.fps)
        g = tl["grade"]
        self.lut = build_lut(g)
        self.sat = float(g.get("saturation", 1.0))
        self.satm = sat_matrix(self.sat)
        self.vig = vignette_mask(self.W, self.H, float(g.get("vignette", 0.3))) if g.get("vignette", 0) > 0 else None
        self.grain = float(g.get("grain", 0.0))
        self.grain_t = [t * F32(self.grain * 0.5) for t in grain_tiles(self.W, self.H)] if self.grain > 0 else None
        self.bg_cache: dict[str, np.ndarray] = {}
        self.headroom = r.get("zoom_headroom", 1.2)
        self.mblur = bool(self.theme.get("camera", {}).get("motion_blur", True)) and tl.get("quality") != "draft"
        self.bboxes: dict[str, list] = {}
        from components import transitions, zoom
        self.zoom, self.trans = zoom, transitions

    # ------------------------------------------------------------------ helpers
    def decode_plan(self, src: dict, out_size=None, reframe: dict | None = None, max_zoom_out: float = 1.0):
        """Decode size + optional crop (source px) so FFmpeg only delivers the region the camera can see."""
        Wo, Ho = out_size or (self.W, self.H)
        sw, sh = max(2, src.get("width") or self.W), max(2, src.get("height") or self.H)
        rf = reframe if reframe is not None else (src.get("reframe") or {})
        mode = rf.get("mode", "cover")
        crop = None
        cw, ch = sw, sh
        if mode == "cover":
            sc = max(Wo / sw, Ho / sh) * max_zoom_out
            vis_w, vis_h = Wo / sc * 1.3, Ho / sc * 1.3       # margin for pans / handheld / bumps
            if vis_w < sw * 0.85:
                cw = min(sw, int(vis_w) // 2 * 2 + 2)
            if vis_h < sh * 0.85:
                ch = min(sh, int(vis_h) // 2 * 2 + 2)
            if (cw, ch) != (sw, sh):
                x0 = int(min(max(rf.get("cx", 0.5) * sw - cw / 2, 0), sw - cw)) // 2 * 2
                y0 = int(min(max(rf.get("cy", 0.5) * sh - ch / 2, 0), sh - ch)) // 2 * 2
                crop = (cw, ch, x0, y0)
            s = min(1.0, max(Wo / cw, Ho / ch) * self.headroom)
        else:
            s = min(1.0, min(Wo / sw, Ho / sh) * self.headroom)
        return (max(2, int(cw * s) // 2 * 2), max(2, int(ch * s) // 2 * 2)), crop

    def decode_size(self, src: dict) -> tuple[int, int]:
        return self.decode_plan(src)[0]

    def grade(self, img: np.ndarray) -> np.ndarray:
        out = cv2.LUT(img, self.lut)
        if abs(self.sat - 1.0) > 0.01:
            out = cv2.transform(out, self.satm)
        return out

    def warp(self, frame: np.ndarray, reframe: dict, z: float, x: float, y: float, rot: float,
             out_size: tuple[int, int] | None = None) -> np.ndarray:
        W, H = out_size or (self.W, self.H)
        dh, dw = frame.shape[:2]
        mode = (reframe or {}).get("mode", "cover")
        if mode == "fit_blur":
            return self._fit_blur(frame, z, x, y, (W, H))
        sc = max(W / dw, H / dh) * max(0.2, z)
        cx = (reframe or {}).get("cx", 0.5) * dw
        cy = (reframe or {}).get("cy", 0.5) * dh
        hw, hh = W / (2 * sc), H / (2 * sc)
        cx = min(max(cx, hw), dw - hw) if dw > 2 * hw else dw / 2
        cy = min(max(cy, hh), dh - hh) if dh > 2 * hh else dh / 2
        cx -= x * W / sc
        cy -= y * H / sc
        th = math.radians(rot)
        c, s = math.cos(th) * sc, math.sin(th) * sc
        M = np.array([[c, -s, W / 2 - c * cx + s * cy], [s, c, H / 2 - s * cx - c * cy]], np.float32)
        return cv2.warpAffine(frame, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    def _fit_blur(self, frame, z, x, y, size):
        W, H = size
        dh, dw = frame.shape[:2]
        sc_b = max(W / dw, H / dh)
        small = cv2.resize(frame, (max(2, int(dw * sc_b / 6)), max(2, int(dh * sc_b / 6))), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), 6)
        bh_, bw_ = small.shape[:2]
        y0, x0 = max(0, (bh_ - H // 6) // 2), max(0, (bw_ - W // 6) // 2)
        bg = cv2.resize(small[y0:y0 + H // 6, x0:x0 + W // 6], (W, H), interpolation=cv2.INTER_LINEAR)
        bg = (bg * 0.45).astype(np.uint8)
        sc = min(W / dw, H / dh) * 0.98 * z
        M = np.array([[sc, 0, W / 2 - sc * dw / 2 + x * W], [0, sc, H * 0.47 - sc * dh / 2 + y * H]], np.float32)
        fg = cv2.warpAffine(frame, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        mask = cv2.warpAffine(np.full((dh, dw), 255, np.uint8), M, (W, H), flags=cv2.INTER_LINEAR)
        m = (mask.astype(F32) / 255)[..., None]
        return (fg * m + bg * (1 - m)).astype(np.uint8)

    def split_zoom(self, seg: dict, panel_h: int, panel_w: int | None = None) -> float:
        """Zoom so the detected face occupies ~48% of the split panel height (capped to limit upscaling)."""
        src = self.tl["sources"].get(seg.get("source", "main"), {})
        face = (src.get("reframe") or {}).get("face_h")
        sw, sh = max(1, src.get("width") or self.W), max(1, src.get("height") or self.H)
        if not face:
            return 1.0
        cover = max((panel_w or self.W) / sw, panel_h / sh)
        face_px = face * sh * cover
        return float(min(2.4, max(1.0, 0.48 * panel_h / max(1.0, face_px))))

    def scene_bg(self, kind: str) -> np.ndarray:
        if kind not in self.bg_cache:
            self.bg_cache[kind] = scene_background(self.W, self.H, self.theme, kind if kind != "dark_grid" else "plain")
        return self.bg_cache[kind]

    # ------------------------------------------------------------------ base frame per segment
    def source_frame(self, seg: dict, lt: float, out_size=None):
        size = out_size or (self.W, self.H)
        if seg["visual"] == "broll" and seg.get("broll") and seg["broll"].get("path"):
            path = seg["broll"]["path"]
            src = next((v for v in self.tl["sources"].values() if v["path"] == path), {"width": 0, "height": 0})
            src_t = seg["broll"].get("src_in", 0.0) + lt * seg["broll"].get("speed", 1.0)
            reframe = {"mode": "cover", "cx": 0.5, "cy": 0.5}
        else:
            src = self.tl["sources"][seg.get("source", "main")]
            path = src["path"]
            src_t = seg["src_in"] + lt
            reframe = src.get("reframe") or {}
        if ff.kind_of(path) in ("image", "pdf"):
            fr = self.pool.still(path)
        else:
            dsz, crop = self.decode_plan(src, size, reframe)
            fr = self.pool.frame(path, max(0.0, src_t), dsz, crop)
            if fr is None:
                return np.zeros((size[1], size[0], 3), np.uint8)
            if crop is not None:  # re-express the reframe center in cropped coordinates
                sw, sh = src.get("width") or self.W, src.get("height") or self.H
                reframe = dict(reframe or {})
                reframe["cx"] = (reframe.get("cx", 0.5) * sw - crop[2]) / crop[0]
                reframe["cy"] = (reframe.get("cy", 0.5) * sh - crop[3]) / crop[1]
        keys = seg.get("camera") or []

        def at(tt):
            z, x, y, r = self.zoom.evaluate(keys, tt)
            return self.warp(fr, reframe, z, x, y, r, size)
        img = at(lt)
        if self.mblur and keys and self.zoom.velocity(keys, lt) > 0.9:
            d = 0.4 / self.fps
            img = cv2.addWeighted(cv2.addWeighted(at(lt - d), 0.5, at(lt + d), 0.5, 0), 0.5, img, 0.5, 0)
        return self.grade(img)

    def base(self, seg: dict, t: float) -> np.ndarray:
        lt = t - seg["start"]
        v = seg["visual"]
        if v in ("source", "broll", "image"):
            return self.source_frame(seg, lt)
        sc = seg.get("scene") or {}
        bg = self.scene_bg(sc.get("background", "dark_grid"))
        keys = seg.get("camera") or []
        z, x, y, r = self.zoom.evaluate(keys, lt)
        if abs(z - 1) > 1e-3 or abs(x) > 1e-4 or abs(y) > 1e-4:
            img = self.warp(bg, {"mode": "cover", "cx": 0.5, "cy": 0.5}, z, x, y, r)
        else:
            img = bg.copy()
        mo = self.theme.get("motion", {})
        if v == "split":
            ratio = float(sc.get("split_ratio", mo.get("split_ratio", 0.56)))
            col = np.array(self.ctx.color("primary"), F32) * 255
            seg_cam = dict(seg)
            if sc.get("split_dir", mo.get("split_dir", "vertical")) == "horizontal":
                # 16:9: motion panel on the left, presenter on the right
                wb = int(self.W * (1 - ratio)) // 2 * 2
                seg_cam["camera"] = [{"t": 0.0, "zoom": self.split_zoom(seg_cam, self.H, wb), "x": 0.0, "y": 0.0, "rot": 0.0}]
                img[:, self.W - wb:] = self.source_frame(seg_cam, lt, out_size=(wb, self.H))
                edge = self.W - wb
                band = img[:, max(0, edge - 2):edge + 2].astype(F32)
                img[:, max(0, edge - 2):edge + 2] = np.clip(band * 0.3 + col * 0.7, 0, 255).astype(np.uint8)
            else:
                hb = int(self.H * (1 - ratio)) // 2 * 2
                seg_cam["camera"] = [{"t": 0.0, "zoom": self.split_zoom(seg_cam, hb), "x": 0.0, "y": 0.0, "rot": 0.0}]
                img[self.H - hb:] = self.source_frame(seg_cam, lt, out_size=(self.W, hb))
                edge = self.H - hb
                band = img[max(0, edge - 2):edge + 2].astype(F32)
                img[max(0, edge - 2):edge + 2] = np.clip(band * 0.3 + col * 0.7, 0, 255).astype(np.uint8)
        elif sc.get("pip"):
            pcfg = {"w": 0.34, "aspect": 1.25, "corner": "bottom_left", **(mo.get("pip") or {})}
            pw = int(self.W * float(pcfg["w"])) // 2 * 2
            ph = int(pw * float(pcfg["aspect"])) // 2 * 2
            seg_cam = dict(seg)
            seg_cam["camera"] = []
            pip = self.source_frame(seg_cam, lt, out_size=(pw, ph))
            m_x, m_y = self.W * 0.02, self.H * 0.02
            x0 = int(self.ctx.safe[2] - pw - m_x) if "right" in pcfg["corner"] else int(self.ctx.safe[0] + m_x)
            y0 = int(self.ctx.safe[1] + m_y) if "top" in pcfg["corner"] else int(self.ctx.safe[3] - ph - m_y)
            from .raster import rounded_rect_mask
            m = rounded_rect_mask(pw, ph, pw * 0.08)[..., None]
            reg = img[y0:y0 + ph, x0:x0 + pw].astype(F32)
            img[y0:y0 + ph, x0:x0 + pw] = (pip * m + reg * (1 - m)).astype(np.uint8)
        return img

    # ------------------------------------------------------------------ frame
    def seg_index(self, t: float) -> int:
        lo, hi = 0, len(self.segs) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.segs[mid]["start"] <= t + 1e-9:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def frame(self, n: int) -> np.ndarray:
        t = n / self.fps
        i = self.seg_index(t)
        seg = self.segs[i]
        img = None
        # transition into seg (t after its start) or into next seg (t before next start)
        for a_i, b_i in ((i - 1, i), (i, i + 1)):
            if a_i < 0 or b_i >= len(self.segs):
                continue
            tr = self.segs[b_i].get("transition_in") or {}
            if tr.get("t0") is not None and tr["t0"] <= t < tr["t1"]:
                p = (t - tr["t0"]) / max(1e-6, tr["t1"] - tr["t0"])
                fa = self.base(self.segs[a_i], t)
                fb = self.base(self.segs[b_i], t)
                img = self.trans.apply(tr["type"], fa, fb, p, self.ctx, direction=tr.get("direction"),
                                       ease=tr.get("ease", "swift"), primary=self.ctx.color("primary"),
                                       text=(self.segs[b_i].get("keywords") or [None])[0])
                break
        if img is None:
            img = self.base(seg, t)
        cv = Canvas(img)
        cam = self.zoom.evaluate(seg.get("camera") or [], t - seg["start"])
        for o in self.ovs:
            if o["f0"] <= n < o["f1"]:
                par = float((o.get("props") or {}).get("parallax", 0.0) or 0.0)
                # parallax: layers follow the virtual camera pan (and push) by a fraction of its motion
                cv.ox = cam[1] * self.W * par
                cv.oy = cam[2] * self.H * par
                comp = self.live.get(o["id"])
                if comp is None:
                    from components.base import create
                    comp = create(o, self.ctx)
                    self.live[o["id"]] = comp
                comp.render(cv, t)
                cv.ox = cv.oy = 0.0
            elif o["id"] in self.live and n >= o["f1"]:
                del self.live[o["id"]]
        for tag, bb in cv.bboxes:
            cur = self.bboxes.get(tag)
            self.bboxes[tag] = list(bb) if cur is None else [min(cur[0], bb[0]), min(cur[1], bb[1]), max(cur[2], bb[2]), max(cur[3], bb[3])]
        f = cv.f
        if self.vig is not None:
            np.multiply(f, self.vig, out=f)
        if self.grain_t is not None:
            np.add(f, self.grain_t[n % len(self.grain_t)], out=f)
        return cv.to_u8()

    def render_range(self, f0: int, f1: int, out_path: str, profile: str, audio: str | None = None,
                     progress=None) -> dict:
        t0 = time.time()
        with ff.FrameWriter(out_path, self.W, self.H, self.fps, profile, audio_path=audio) as w:
            for n in range(f0, f1):
                w.write(self.frame(n))
                if progress and (n - f0) % 30 == 0:
                    progress(n - f0, f1 - f0)
        self.pool.close()
        return {"frames": f1 - f0, "seconds": round(time.time() - t0, 2), "bboxes": self.bboxes}


# =========================================================================== parallel driver
def _worker(args):
    tl_path, f0, f1, out, profile, threads = args
    os.environ["VIDEO_SKILL_FF_THREADS"] = str(threads)
    cv2.setNumThreads(1)
    from .timeline import load_timeline
    logging.basicConfig(level=logging.WARNING)
    comp = Compositor(load_timeline(Path(tl_path)))
    return f0, out, comp.render_range(f0, f1, out, profile)


def render(tl: dict, tl_path: Path, out_path: Path, audio_path: Path | None, workers: int | None = None,
           tmp: Path | None = None, verbose: bool = True) -> dict:
    n = tl["n_frames"]
    profile = tl["render"]["profile"]
    tmp = tmp or out_path.parent / "_chunks"
    tmp.mkdir(parents=True, exist_ok=True)
    cpu = os.cpu_count() or 4
    workers = workers or max(1, min(8, cpu // 2, n // 45 or 1))
    t0 = time.time()
    bounds = [round(n * k / workers) for k in range(workers + 1)]
    ff_threads = max(1, cpu // (workers * 2))
    jobs = [(str(tl_path), bounds[k], bounds[k + 1], str(tmp / f"chunk_{k:02d}.mp4"), profile, ff_threads)
            for k in range(workers) if bounds[k + 1] > bounds[k]]
    results = {}
    if len(jobs) == 1:
        f0, out, res = _worker(jobs[0])
        results[f0] = (out, res)
    else:
        with ProcessPoolExecutor(max_workers=len(jobs)) as ex:
            futs = [ex.submit(_worker, j) for j in jobs]
            for fu in as_completed(futs):
                f0, out, res = fu.result()
                results[f0] = (out, res)
                if verbose:
                    print(f"  chunk @frame {f0}: {res['frames']} frames in {res['seconds']}s", flush=True)
    chunks = [results[k][0] for k in sorted(results)]
    video_only = tmp / "video_concat.mp4"
    ff.concat_videos(chunks, video_only, tmp)
    if audio_path and Path(audio_path).exists():
        prof = ff.resolve_profile(profile)
        ff.mux(video_only, audio_path, out_path, prof["abitrate"])
    else:
        Path(out_path).unlink(missing_ok=True)
        video_only.replace(out_path)
    bboxes = {}
    for _, (_, res) in results.items():
        for k, bb in res["bboxes"].items():
            cur = bboxes.get(k)
            bboxes[k] = bb if cur is None else [min(cur[0], bb[0]), min(cur[1], bb[1]), max(cur[2], bb[2]), max(cur[3], bb[3])]
    for c in chunks:
        Path(c).unlink(missing_ok=True)
    video_only.unlink(missing_ok=True)
    elapsed = time.time() - t0
    log_data = {"frames": n, "workers": len(jobs), "seconds": round(elapsed, 2), "fps": round(n / max(1e-6, elapsed), 2),
                "encoder": ff.resolve_profile(profile)["vcodec"],
                "render_size": [tl["render"]["width"], tl["render"]["height"]], "text_bboxes": bboxes,
                "output": str(out_path)}
    (out_path.parent / f"render_log_{tl['quality']}.json").write_text(json.dumps(log_data, indent=1), encoding="utf-8")
    return log_data
