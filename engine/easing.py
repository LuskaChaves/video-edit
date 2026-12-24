"""Easing library. Every animated value in the engine goes through one of these.

Linear interpolation is reserved for things that must move at constant speed
(scan lines, conveyor/ticker motion). Everything else eases.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache


def clamp01(x: float) -> float:
    return 0.0 if x <= 0 else 1.0 if x >= 1 else x


def lerp(a, b, t):
    return a + (b - a) * t


def linear(t): return clamp01(t)
def sine_in(t): t = clamp01(t); return 1 - math.cos(t * math.pi / 2)
def sine_out(t): t = clamp01(t); return math.sin(t * math.pi / 2)
def sine_in_out(t): t = clamp01(t); return -(math.cos(math.pi * t) - 1) / 2
def quad_in(t): t = clamp01(t); return t * t
def quad_out(t): t = clamp01(t); return 1 - (1 - t) ** 2
def quad_in_out(t): t = clamp01(t); return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2
def cubic_in(t): t = clamp01(t); return t ** 3
def cubic_out(t): t = clamp01(t); return 1 - (1 - t) ** 3
def cubic_in_out(t): t = clamp01(t); return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2
def quart_out(t): t = clamp01(t); return 1 - (1 - t) ** 4
def quint_out(t): t = clamp01(t); return 1 - (1 - t) ** 5
def quint_in_out(t): t = clamp01(t); return 16 * t ** 5 if t < 0.5 else 1 - (-2 * t + 2) ** 5 / 2
def expo_in(t): t = clamp01(t); return 0.0 if t == 0 else 2 ** (10 * t - 10)
def expo_out(t): t = clamp01(t); return 1.0 if t == 1 else 1 - 2 ** (-10 * t)


def expo_in_out(t):
    t = clamp01(t)
    if t in (0.0, 1.0):
        return t
    return 2 ** (20 * t - 10) / 2 if t < 0.5 else (2 - 2 ** (-20 * t + 10)) / 2


def circ_out(t): t = clamp01(t); return math.sqrt(1 - (t - 1) ** 2)


def back_out(t, s: float = 1.70158):
    t = clamp01(t)
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2


def back_in(t, s: float = 1.70158):
    t = clamp01(t)
    return (s + 1) * t ** 3 - s * t ** 2


def back_in_out(t, s: float = 1.70158 * 1.525):
    t = clamp01(t)
    if t < 0.5:
        return ((2 * t) ** 2 * ((s + 1) * 2 * t - s)) / 2
    return ((2 * t - 2) ** 2 * ((s + 1) * (t * 2 - 2) + s) + 2) / 2


def elastic_out(t):
    t = clamp01(t)
    if t in (0.0, 1.0):
        return t
    c4 = (2 * math.pi) / 3
    return 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * c4) + 1


def spring(t, damping: float = 0.5, freq: float = 1.8):
    """Under-damped spring settling exactly at 1.0 when t reaches 1 (overshoot set by damping)."""
    t = max(0.0, t)
    if t >= 1.0:
        return 1.0
    w = 2 * math.pi * freq
    z = min(0.99, max(0.05, damping))
    wd = w * math.sqrt(1 - z * z)
    v = 1 - math.exp(-z * w * t) * (math.cos(wd * t) + (z * w / wd) * math.sin(wd * t))
    settle = clamp01((t - 0.8) / 0.2)
    return v + (1 - v) * settle * settle * (3 - 2 * settle)


def smoothstep(t):
    t = clamp01(t)
    return t * t * (3 - 2 * t)


def bump(t):
    """0 -> 1 -> 0 smooth pulse (for emphasis bumps)."""
    t = clamp01(t)
    return math.sin(math.pi * t) ** 2 if t < 1 else 0.0


def cubic_bezier(x1: float, y1: float, x2: float, y2: float):
    """CSS-style cubic-bezier easing factory (Newton-Raphson + bisection)."""
    cx, bx = 3 * x1, 3 * (x2 - x1) - 3 * x1
    ax = 1 - cx - bx
    cy, by = 3 * y1, 3 * (y2 - y1) - 3 * y1
    ay = 1 - cy - by

    def sx(t): return ((ax * t + bx) * t + cx) * t
    def sy(t): return ((ay * t + by) * t + cy) * t
    def dsx(t): return (3 * ax * t + 2 * bx) * t + cx

    def solve(x):
        t = x
        for _ in range(8):
            err = sx(t) - x
            if abs(err) < 1e-6:
                return t
            d = dsx(t)
            if abs(d) < 1e-6:
                break
            t -= err / d
        lo, hi, t = 0.0, 1.0, x
        for _ in range(30):
            v = sx(t)
            if abs(v - x) < 1e-6:
                break
            if x > v:
                lo = t
            else:
                hi = t
            t = (lo + hi) / 2
        return t

    def f(x):
        x = clamp01(x)
        return sy(solve(x))

    return f


_PRESETS = {
    "linear": linear, "sine_in": sine_in, "sine_out": sine_out, "sine_in_out": sine_in_out,
    "quad_in": quad_in, "quad_out": quad_out, "quad_in_out": quad_in_out,
    "cubic_in": cubic_in, "cubic_out": cubic_out, "cubic_in_out": cubic_in_out,
    "quart_out": quart_out, "quint_out": quint_out, "quint_in_out": quint_in_out,
    "expo_in": expo_in, "expo_out": expo_out, "expo_in_out": expo_in_out, "circ_out": circ_out,
    "back_out": back_out, "back_in": back_in, "back_in_out": back_in_out, "elastic_out": elastic_out,
    "spring": spring, "bump": bump, "smoothstep": smoothstep,
    # design-system aliases
    "smooth": cubic_bezier(0.16, 1.0, 0.3, 1.0),      # signature ease-out
    "swift": cubic_bezier(0.55, 0.0, 0.1, 1.0),       # strong in-out for moves / camera travel
    "snappy": cubic_bezier(0.2, 0.9, 0.1, 1.0),
    "gentle": cubic_bezier(0.4, 0.0, 0.2, 1.0),       # material standard
    "anticipate": cubic_bezier(0.36, -0.25, 0.3, 1.0),
}


@lru_cache(maxsize=256)
def get(name: str | None):
    """Return an easing callable from a preset name or 'cubic-bezier(a,b,c,d)'."""
    if not name:
        return _PRESETS["smooth"]
    if callable(name):
        return name
    key = str(name).strip().lower().replace("-", "_")
    if key in _PRESETS:
        return _PRESETS[key]
    m = re.match(r"cubic_bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", key)
    if m:
        return cubic_bezier(*(float(g) for g in m.groups()))
    return _PRESETS["smooth"]


def names() -> list[str]:
    return sorted(_PRESETS)


def progress(t: float, t0: float, dur: float, ease: str | None = "smooth") -> float:
    if dur <= 0:
        return 1.0 if t >= t0 else 0.0
    return get(ease)((t - t0) / dur)


def tween(t: float, t0: float, t1: float, v0: float, v1: float, ease: str | None = "smooth") -> float:
    if t1 <= t0:
        return v1 if t >= t1 else v0
    return v0 + (v1 - v0) * get(ease)((t - t0) / (t1 - t0))


def keyframes(t: float, keys: list[tuple[float, float]], ease: str | None = "smooth", eases: list | None = None) -> float:
    """Piecewise eased interpolation over [(t, value), ...] sorted by t."""
    if not keys:
        return 0.0
    if t <= keys[0][0]:
        return keys[0][1]
    for i in range(1, len(keys)):
        if t <= keys[i][0]:
            e = eases[i - 1] if eases and i - 1 < len(eases) and eases[i - 1] else ease
            return tween(t, keys[i - 1][0], keys[i][0], keys[i - 1][1], keys[i][1], e)
    return keys[-1][1]
