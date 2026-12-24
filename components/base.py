"""Component system core: registry, render context, entrance/exit envelopes, layout anchors.

A component is a class registered under a name. The edit plan instantiates it
through an overlay spec:

    {"id": "ov_012", "component": "hero_word", "start": 3.1, "end": 4.6,
     "position": {"anchor": "middle"}, "props": {"text": "HORAS"},
     "animation": {"in": "slam", "out": "blur_out"}, "reason": "..."}

Subclasses implement `prepare()` (cache sprites once) and `draw(canvas, lt, env)`
where `lt` is local time in seconds and `env` carries eased in/out progress.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from engine import easing, fonts
from engine.raster import theme_glow_layers
from engine.theme import color as theme_color
from engine.theme import safe_rect

REGISTRY: dict[str, type] = {}


def register(name: str, *aliases: str):
    def deco(cls):
        cls.name = name
        for n in (name, *aliases):
            REGISTRY[n] = cls
        return cls
    return deco


def create(spec: dict, ctx: "RenderContext"):
    name = spec.get("component")
    cls = REGISTRY.get(name)
    if cls is None:
        raise KeyError(f"Unknown component '{name}'. Available: {', '.join(sorted(REGISTRY))}")
    return cls(spec, ctx)


def catalog() -> dict[str, str]:
    seen = {}
    for n, cls in sorted(REGISTRY.items()):
        if cls.name == n:
            seen[n] = (cls.__doc__ or "").strip().splitlines()[0] if cls.__doc__ else ""
    return seen


class RenderContext:
    """Everything a component needs to know about the render target."""

    def __init__(self, theme: dict, W: int, H: int, fps: float, sources: dict | None = None, seed: int = 7,
                 quality: str = "high", project_dir: str | None = None, face: dict | None = None):
        self.theme = theme
        self.W, self.H, self.fps = W, H, fps
        self.px = min(W, H) / 1080.0          # tokens are px @ 1080 on the SHORT side (9:16 and 16:9 alike)
        self.landscape = W > H * 1.05
        self.aspect = W / max(1, H)
        theme["_px"] = self.px
        self.safe = safe_rect(theme, W, H)
        self.sources = sources or {}
        self.seed = seed
        self.quality = quality
        self.project_dir = project_dir
        self.face = face or {}
        self.cache: dict = {}
        self.camera = None   # set by compositor: callable t -> (zoom, cx, cy) for world-space overlays

    # ---- tokens
    def s(self, v: float) -> float:
        return float(v) * self.px

    def color(self, key, default="text"):
        return theme_color(self.theme, key, default)

    def font(self, role: str, size_1080: float):
        return fonts.get(self.theme, role, size_1080 * self.px)

    def size(self, token: str, fallback: float = 40) -> float:
        return float(self.theme["typography"]["sizes"].get(token, fallback))

    def tracking(self, token: str) -> float:
        return float(self.theme["typography"].get("tracking", {}).get(token, 0.0))

    def glow_layers(self, mult: float = 1.0):
        return [(r * mult, k) for r, k in theme_glow_layers(self.theme)]

    def glow_on(self) -> bool:
        return bool(self.theme.get("glow", {}).get("enabled", True))

    def dur(self, token: str) -> float:
        return float(self.theme["animation"]["durations"].get(token, 0.3))

    def ease(self, token: str) -> str:
        return self.theme["animation"]["easing"].get(token, token)

    # ---- layout
    @property
    def safe_w(self):
        return self.safe[2] - self.safe[0]

    @property
    def safe_h(self):
        return self.safe[3] - self.safe[1]

    @property
    def safe_cx(self):
        return (self.safe[0] + self.safe[2]) / 2

    def slot(self, name: str) -> tuple[float, float]:
        y0, y1 = self.theme["spacing"]["layout_slots"].get(name, [0.4, 0.6])
        return y0 * self.H, y1 * self.H

    def anchor_point(self, pos: dict | None, default: str = "middle") -> tuple[float, float]:
        pos = pos or {}
        x, y = pos.get("x"), pos.get("y")
        anchor = pos.get("anchor") or (None if (x is not None and y is not None) else default)
        ax, ay = self.safe_cx, self.H * 0.5
        if anchor:
            a = anchor.lower()
            if a in ("top", "upper", "top_center"):
                y0, y1 = self.slot("top"); ay = (y0 + y1) / 2
            elif a in ("middle", "center", "mid"):
                y0, y1 = self.slot("middle"); ay = (y0 + y1) / 2
            elif a in ("lower", "bottom", "lower_third", "bottom_center"):
                y0, y1 = self.slot("lower"); ay = (y0 + y1) / 2
            elif a == "screen_center":
                ay = self.H / 2
            if "left" in a:
                ax = self.safe[0] + self.safe_w * 0.25
            elif "right" in a:
                ax = self.safe[0] + self.safe_w * 0.75
            if a.startswith("top_") and a != "top_center":
                y0, y1 = self.slot("top"); ay = (y0 + y1) / 2
            if a.startswith("bottom_"):
                y0, y1 = self.slot("lower"); ay = (y0 + y1) / 2
        if x is not None:
            ax = float(x) * self.W
        if y is not None:
            ay = float(y) * self.H
        return ax, ay


@dataclass
class Env:
    lt: float        # local time
    dur: float       # total duration
    pin: float       # eased entrance progress 0..1
    pout: float      # eased exit progress 0..1
    raw_in: float    # linear entrance progress

    @property
    def alpha(self):
        return self.pin * (1 - self.pout)


class Component:
    """Base class. Override `defaults`, `prepare`, `draw`."""
    name = "base"
    is_text = False            # text components are checked against safe zones
    default_in = "fade"
    default_out = "fade"
    default_anchor = "middle"

    def __init__(self, spec: dict, ctx: RenderContext):
        self.spec = spec
        self.ctx = ctx
        self.theme = ctx.theme
        self.id = spec.get("id", self.name)
        self.start = float(spec["start"])
        self.end = float(spec["end"])
        self.dur = max(1e-3, self.end - self.start)
        self.p = {**self.defaults(), **(spec.get("props") or {})}
        anim = spec.get("animation") or {}
        self.in_type = anim.get("in", anim.get("in_", "auto"))
        if self.in_type in (None, "auto"):
            self.in_type = self.default_in
        self.out_type = anim.get("out", "auto")
        if self.out_type in (None, "auto"):
            self.out_type = self.default_out
        self.in_dur = float(anim.get("in_dur") or ctx.dur("base"))
        self.out_dur = float(anim.get("out_dur") or ctx.dur("fast"))
        self.in_dur = min(self.in_dur, self.dur * 0.5)
        self.out_dur = min(self.out_dur, self.dur * 0.4)
        self.ease_in = anim.get("ease") or ctx.ease("enter")
        self.ease_out = anim.get("ease_out") or ctx.ease("exit")
        self.scale = float(spec.get("scale", 1.0) or 1.0)
        self.opacity = float(spec.get("opacity", 1.0) if spec.get("opacity") is not None else 1.0)
        self.layer = int(spec.get("layer", 20))
        self.x, self.y = ctx.anchor_point(spec.get("position"), self.default_anchor)
        self.prepare()

    # ------------------------------------------------------------------ overridables
    def defaults(self) -> dict:
        return {}

    def prepare(self):
        pass

    def draw(self, canvas, lt: float, env: Env):
        raise NotImplementedError

    # ------------------------------------------------------------------ runtime
    def active(self, t: float) -> bool:
        return self.start - 1e-6 <= t < self.end

    def env(self, lt: float) -> Env:
        raw = lt / self.in_dur if self.in_dur > 0 else 1.0
        pin = easing.get(self.ease_in)(raw) if self.in_type != "none" else 1.0
        if self.out_type == "none":
            pout = 0.0
        else:
            pout = easing.get(self.ease_out)((lt - (self.dur - self.out_dur)) / self.out_dur) if self.out_dur > 0 else 0.0
        return Env(lt, self.dur, pin, pout, easing.clamp01(raw))

    def render(self, canvas, t: float):
        lt = t - self.start
        env = self.env(lt)
        # safe-zone bookkeeping only measures settled text (entrances/exits may overshoot on purpose)
        settled = env.raw_in >= 0.999 and env.pout <= 0.02
        canvas.tag = self.id if (self.is_text and settled) else None
        try:
            self.draw(canvas, lt, env)
        finally:
            canvas.tag = None

    # ------------------------------------------------------------------ helpers
    def c(self, key, default="text"):
        return self.ctx.color(key, default)

    def s(self, v):
        return self.ctx.s(v) * self.scale

    def motion(self, env: Env, kind_in: str | None = None, kind_out: str | None = None) -> dict:
        """Translate entrance/exit types into transform deltas."""
        k_in = kind_in or self.in_type
        k_out = kind_out or self.out_type
        rise = self.ctx.s(self.theme["animation"].get("rise_px", 26))
        blur_px = self.ctx.s(self.theme["animation"].get("blur_in_px", 16))
        q = 1 - env.pin
        m = {"op": 1.0, "dx": 0.0, "dy": 0.0, "sc": 1.0, "blur": 0.0, "reveal": 1.0, "rot": 0.0}
        if k_in in ("fade",):
            m["op"] = env.pin
        elif k_in in ("rise", "slide_up"):
            m["op"], m["dy"] = env.pin, q * rise
        elif k_in in ("drop", "slide_down"):
            m["op"], m["dy"] = env.pin, -q * rise
        elif k_in == "slide_left":
            m["op"], m["dx"] = env.pin, q * rise * 3
        elif k_in == "slide_right":
            m["op"], m["dx"] = env.pin, -q * rise * 3
        elif k_in in ("scale", "scale_fade"):
            m["op"], m["sc"] = env.pin, 0.86 + 0.14 * env.pin
        elif k_in == "pop":
            m["op"], m["sc"] = min(1.0, env.raw_in * 3), max(0.0, easing.back_out(env.raw_in, 2.2))
        elif k_in in ("blur_sharp", "blur"):
            m["op"], m["blur"], m["sc"] = env.pin, q * blur_px, 1 + 0.06 * q
        elif k_in in ("zoom_in", "scale_blur"):
            m["op"], m["sc"], m["blur"] = env.pin, 1.35 - 0.35 * env.pin, q * blur_px * 0.8
        elif k_in == "slam":
            m["op"], m["sc"], m["blur"] = min(1.0, env.raw_in * 4), 1 + 0.9 * (1 - easing.expo_out(env.raw_in)), q * blur_px * 0.5
        elif k_in in ("wipe", "masked_reveal", "reveal"):
            m["reveal"] = env.pin
        elif k_in == "none":
            pass
        else:
            m["op"] = env.pin
        o = env.pout
        if o > 0:
            if k_out in ("fade", "auto"):
                m["op"] *= 1 - o
            elif k_out in ("rise", "rise_out", "fade_up"):
                m["op"] *= 1 - o
                m["dy"] -= o * rise
            elif k_out in ("fall", "drop"):
                m["op"] *= 1 - o
                m["dy"] += o * rise
            elif k_out in ("blur_out",):
                m["op"] *= 1 - o
                m["blur"] += o * blur_px
                m["sc"] *= 1 + 0.08 * o
            elif k_out in ("scale_down", "shrink"):
                m["op"] *= 1 - o
                m["sc"] *= 1 - 0.18 * o
            elif k_out in ("zoom_out", "scale_up"):
                m["op"] *= 1 - o
                m["sc"] *= 1 + 0.3 * o
            elif k_out in ("wipe",):
                m["reveal"] = min(m["reveal"], 1 - o)
            elif k_out == "none":
                pass
            else:
                m["op"] *= 1 - o
        m["op"] *= self.opacity
        return m

    def stagger_p(self, lt: float, index: int, stagger: float, dur: float | None = None, delay: float = 0.0,
                  ease: str | None = None) -> float:
        d = dur or self.in_dur
        return easing.progress(lt, delay + index * stagger, d, ease or self.ease_in)


def clamp_box_to_safe(ctx: RenderContext, cx: float, cy: float, w: float, h: float) -> tuple[float, float]:
    """Shift a centered box so it lies inside the platform safe zone (auto-fix for text layout)."""
    x0, y0, x1, y1 = ctx.safe
    if w <= (x1 - x0):
        cx = min(max(cx, x0 + w / 2), x1 - w / 2)
    else:
        cx = (x0 + x1) / 2
    if h <= (y1 - y0):
        cy = min(max(cy, y0 + h / 2), y1 - h / 2)
    return cx, cy


def angle_point(c, r, deg):
    return (c[0] + r * math.cos(math.radians(deg)), c[1] + r * math.sin(math.radians(deg)))
