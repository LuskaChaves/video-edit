"""Virtual camera: preset builders + evaluator. Never linear — every move eases.

Camera keys live on a segment (seconds relative to the segment start):
    {"t": 0.0, "zoom": 1.0, "x": 0.0, "y": 0.0, "rot": 0.0, "ease": "smooth"}
`x`/`y` are pan offsets as fractions of the output frame; `ease` is the curve used to
ARRIVE at that key. Presets return such key lists; the planner composes them.

Example (the classic step zoom):  100% -> 108% -> 115% -> 100%
    step_zoom([1.0, 1.08, 1.15, 1.0], [0.0, 0.8, 1.6, 2.6])
"""
from __future__ import annotations

import math

from engine import easing

FIELDS = ("zoom", "x", "y", "rot")


def key(t, zoom=1.0, x=0.0, y=0.0, rot=0.0, ease="smooth") -> dict:
    return {"t": float(t), "zoom": float(zoom), "x": float(x), "y": float(y), "rot": float(rot), "ease": ease}


def evaluate(keys: list[dict], t: float) -> tuple[float, float, float, float]:
    """(zoom, x, y, rot) at local time t."""
    if not keys:
        return 1.0, 0.0, 0.0, 0.0
    ks = sorted(keys, key=lambda k: k["t"])
    if t <= ks[0]["t"]:
        k = ks[0]
        return k.get("zoom", 1.0), k.get("x", 0.0), k.get("y", 0.0), k.get("rot", 0.0)
    for a, b in zip(ks, ks[1:]):
        if t <= b["t"]:
            span = b["t"] - a["t"]
            e = easing.get(b.get("ease", "smooth"))((t - a["t"]) / span) if span > 0 else 1.0
            return tuple(a.get(f, 1.0 if f == "zoom" else 0.0) + (b.get(f, 1.0 if f == "zoom" else 0.0) -
                                                                 a.get(f, 1.0 if f == "zoom" else 0.0)) * e for f in FIELDS)
    k = ks[-1]
    return k.get("zoom", 1.0), k.get("x", 0.0), k.get("y", 0.0), k.get("rot", 0.0)


def velocity(keys, t, dt=1 / 60) -> float:
    a = evaluate(keys, t - dt)
    b = evaluate(keys, t + dt)
    return abs(b[0] - a[0]) / (2 * dt) + (abs(b[1] - a[1]) + abs(b[2] - a[2])) / (2 * dt)


# --------------------------------------------------------------------------- presets
def static(zoom=1.0, x=0.0, y=0.0):
    return [key(0, zoom, x, y)]


def punch_in(z0=1.0, z1=1.08, at=0.0, dur=0.16, x=0.0, y=0.0, ease="expo_out"):
    return [key(0, z0, x, y), key(at, z0, x, y), key(at + dur, z1, x, y, ease=ease)]


def punch_out(z0=1.12, z1=1.0, at=0.0, dur=0.22, ease="expo_out"):
    return [key(0, z0), key(at, z0), key(at + dur, z1, ease=ease)]


def slow_push(z0=1.0, z1=1.04, dur=3.0, x=0.0, y=0.0):
    return [key(0, z0, x, y), key(dur, z1, x, y, ease="sine_in_out")]


def pan(dx=0.04, dur=3.0, zoom=1.1, ease="sine_in_out"):
    return [key(0, zoom, -dx / 2, 0), key(dur, zoom, dx / 2, 0, ease=ease)]


def tilt(dy=0.04, dur=3.0, zoom=1.1, ease="sine_in_out"):
    return [key(0, zoom, 0, -dy / 2), key(dur, zoom, 0, dy / 2, ease=ease)]


def ken_burns(z0=1.0, z1=1.12, dx=0.02, dy=-0.015, dur=4.0):
    return [key(0, z0, 0, 0), key(dur, z1, dx, dy, ease="sine_in_out")]


def step_zoom(levels: list[float], times: list[float], ease="smooth"):
    return [key(t, z, ease=ease) for z, t in zip(levels, times)]


def follow(track: list[tuple[float, float, float]], zoom=1.15, smooth=0.35):
    """track: [(t, cx, cy)] in source-normalized coords -> pan keys centering the subject."""
    out = []
    for t, cx, cy in track:
        out.append(key(t, zoom, (0.5 - cx) * zoom, (0.45 - cy) * zoom, ease="sine_in_out"))
    return out


def focus(px: float, py: float, zoom: float = 1.12, at: float = 0.0, dur: float = 0.6, ease: str = "swift",
          base_zoom: float = 1.0):
    """Camera that travels to frame a point (x, y in frame fractions) — 'câmera seguindo texto/objeto'."""
    return [key(0, base_zoom), key(at, base_zoom),
            key(at + dur, zoom, (0.5 - px) * zoom, (0.5 - py) * zoom, ease=ease)]


def follow_track(track: list[tuple[float, float]], k_out: float, zoom: float = 1.0, smooth: int = 3):
    """Pan keys that keep a moving subject centered. track = [(t_local, dx_source_norm)], k_out converts source
    normalized x to output-frame fractions (see planner)."""
    if not track:
        return [key(0, zoom)]
    xs = [d for _, d in track]
    sm = []
    for i in range(len(xs)):
        lo, hi = max(0, i - smooth // 2), min(len(xs), i + smooth // 2 + 1)
        sm.append(sum(xs[lo:hi]) / (hi - lo))
    return [key(t, zoom, max(-0.12, min(0.12, d * k_out)), 0.0, ease="sine_in_out") for (t, _), d in zip(track, sm)]


def add_bumps(keys: list[dict], times: list[float], scale=1.035, dur=0.38) -> list[dict]:
    """Emphasis bumps (spring-like push) at keyword timestamps, layered on top of existing keys."""
    if not times:
        return keys
    base = sorted(keys, key=lambda k: k["t"])
    out = list(base)
    for tb in times:
        z0, x0, y0, r0 = evaluate(base, tb)
        zp = evaluate(base, tb + dur)[0]
        out += [key(tb, z0, x0, y0, r0, ease="linear"),
                key(tb + dur * 0.3, z0 * scale, x0, y0, r0, ease="expo_out"),
                key(tb + dur, zp, x0, y0, r0, ease="sine_in_out")]
    out.sort(key=lambda k: k["t"])
    dedup = []
    for k in out:
        if dedup and abs(k["t"] - dedup[-1]["t"]) < 1e-3:
            dedup[-1] = k
        else:
            dedup.append(k)
    return dedup


def shake(dur=0.35, amp=0.01, freq=24.0, at=0.0, zoom=1.0):
    """Short decaying impact shake (deterministic)."""
    out = [key(0, zoom)]
    n = int(dur * freq)
    for i in range(1, n + 1):
        t = at + i / freq
        d = math.exp(-4 * i / n)
        out.append(key(t, zoom, amp * d * math.sin(i * 2.1), amp * d * math.cos(i * 1.7), ease="sine_in_out"))
    out.append(key(at + dur + 0.05, zoom))
    return out


PRESETS = {"focus": focus, "follow_track": follow_track, "static": static, "punch_in": punch_in, "punch_out": punch_out, "slow_push": slow_push, "pan": pan,
           "tilt": tilt, "ken_burns": ken_burns, "step_zoom": step_zoom, "shake": shake}
