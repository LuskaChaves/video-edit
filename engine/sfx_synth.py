"""Procedural, license-free sound design library (48 kHz stereo).

`build_library()` writes assets/sfx/<type>.wav for every cue type the planner uses and
`generate_music()` renders a minimal 'tech pulse' bed (kick, hats, sub, pad, pluck arp) at any BPM.
Drop your own files with the same names into assets/sfx or any track into assets/music to override.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from scipy import signal

from .paths import MUSIC_DIR, SFX_DIR

SR = 48000
RNG = np.random.default_rng(1234)


def _t(d):
    return np.arange(int(SR * d)) / SR


def _env(n, a=0.01, d=0.2, curve=4.0):
    t = np.arange(n) / SR
    att = np.clip(t / max(a, 1e-4), 0, 1)
    dec = np.exp(-np.maximum(0, t - a) * curve / max(d, 1e-4))
    return att * dec


def _bandpass(x, lo, hi, order=2):
    sos = signal.butter(order, [max(20, lo), min(SR / 2 - 100, hi)], btype="band", fs=SR, output="sos")
    return signal.sosfilt(sos, x)


def _lowpass(x, f, order=2):
    sos = signal.butter(order, min(SR / 2 - 100, f), btype="low", fs=SR, output="sos")
    return signal.sosfilt(sos, x)


def _highpass(x, f, order=2):
    sos = signal.butter(order, max(20, f), btype="high", fs=SR, output="sos")
    return signal.sosfilt(sos, x)


def _sweep_noise(d, f0, f1, width=0.6, shape=None):
    """Noise through a band-pass whose center sweeps f0 -> f1 (STFT masking)."""
    n = int(SR * d)
    x = RNG.normal(0, 1, n)
    f, tt, Z = signal.stft(x, SR, nperseg=1024, noverlap=768)
    prog = np.linspace(0, 1, Z.shape[1])
    if shape is not None:
        prog = shape(prog)
    fc = f0 * (f1 / f0) ** prog
    lf = np.log(np.maximum(f, 1))[:, None]
    mask = np.exp(-((lf - np.log(fc)[None, :]) / width) ** 2)
    _, y = signal.istft(Z * mask, SR, nperseg=1024, noverlap=768)
    return y[:n]


def _stereo(x, pan=0.0, width=0.0):
    l = x * math.cos((pan + 1) * math.pi / 4)
    r = x * math.sin((pan + 1) * math.pi / 4)
    if width:
        d = int(SR * 0.0007 * width)
        r = np.concatenate([np.zeros(d), r[:-d]]) if d else r
    return np.stack([l, r], axis=1)


def _pan_sweep(x, p0=-0.7, p1=0.7):
    pan = np.linspace(p0, p1, len(x))
    return np.stack([x * np.cos((pan + 1) * np.pi / 4), x * np.sin((pan + 1) * np.pi / 4)], axis=1)


def _reverb(x, decay=0.6, mix=0.18):
    n = int(SR * decay)
    ir = RNG.normal(0, 1, n) * np.exp(-np.arange(n) / (SR * decay / 5))
    ir = _lowpass(ir, 6000)
    ir /= np.abs(ir).sum() ** 0.5 * 4
    L = len(x) + n

    def conv(ch):
        w = signal.fftconvolve(ch, ir)
        return np.pad(w, (0, max(0, L - len(w))))[:L]
    if x.ndim == 1:
        return np.concatenate([x, np.zeros(n)]) + mix * conv(x)
    return np.stack([np.concatenate([x[:, c], np.zeros(n)]) + mix * conv(x[:, c]) for c in range(2)], axis=1)


def _norm(x, peak_db=-1.0):
    m = np.abs(x).max() or 1.0
    return x / m * 10 ** (peak_db / 20)


def _fade_out(x, d=0.02):
    n = min(len(x), int(SR * d))
    if n > 0:
        x[-n:] *= np.linspace(1, 0, n)[:, None] if x.ndim == 2 else np.linspace(1, 0, n)
    return x


# --------------------------------------------------------------------------- sfx
def whoosh(d=0.62):
    x = _sweep_noise(d, 350, 3800, 0.55, lambda p: np.sin(p * np.pi / 2) ** 1.4)
    t = np.linspace(0, 1, len(x))
    env = np.where(t < 0.7, (t / 0.7) ** 2.2, np.exp(-(t - 0.7) * 14))
    return _fade_out(_pan_sweep(x * env, -0.6, 0.6))


def swish(d=0.32):
    x = _sweep_noise(d, 1500, 7000, 0.5)
    t = np.linspace(0, 1, len(x))
    env = np.where(t < 0.55, (t / 0.55) ** 1.6, np.exp(-(t - 0.55) * 18))
    return _fade_out(_pan_sweep(x * env, 0.4, -0.4))


def reverse(d=0.7):
    w = whoosh(d)[::-1].copy()
    t = np.linspace(0, 1, len(w))[:, None]
    return _fade_out(w * (t ** 1.5) / max(1e-6, np.abs(w).max()))


def riser(d=1.3):
    n = int(SR * d)
    t = _t(d)
    noise = _sweep_noise(d, 300, 9000, 0.45, lambda p: p ** 1.8)
    f = 180 * (1300 / 180) ** (t / d) ** 1.6
    tone = signal.sawtooth(2 * np.pi * np.cumsum(f) / SR) * 0.25
    tone = _lowpass(tone, 4000)
    env = (t / d) ** 2.4
    return _fade_out(_stereo((noise * 0.8 + tone) * env, 0, 1), 0.01)


def impact(d=1.4):
    t = _t(d)
    f = 45 + 55 * np.exp(-t * 18)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.42)
    body = np.sin(2 * np.pi * 170 * t) * np.exp(-t / 0.09) * 0.5
    trans = _lowpass(RNG.normal(0, 1, len(t)), 3500) * np.exp(-t / 0.025) * 0.9
    x = np.tanh((sub + body + trans) * 1.6)
    return _norm(_reverb(_stereo(x, 0, 1), 0.9, 0.22))


def bass_hit(d=1.1):
    t = _t(d)
    f = 38 + 30 * np.exp(-t * 10)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.5)
    x = np.tanh(x * 2.2) + _lowpass(RNG.normal(0, 1, len(t)), 900) * np.exp(-t / 0.02) * 0.4
    return _norm(_stereo(x, 0, 0.5))


def hit(d=0.4):
    t = _t(d)
    trans = _bandpass(RNG.normal(0, 1, len(t)), 900, 6000) * np.exp(-t / 0.018)
    body = np.sin(2 * np.pi * 140 * t) * np.exp(-t / 0.07)
    return _norm(_reverb(_stereo(np.tanh((trans + body) * 1.4), 0, 0.8), 0.35, 0.12))


def click(d=0.06):
    n = int(SR * d)
    x = np.zeros(n)
    x[0], x[int(SR * 0.008)] = 1.0, 0.45
    x = _bandpass(x, 1800, 7000, 2) * 6
    return _norm(_stereo(x, 0.1))


def pop(d=0.14):
    t = _t(d)
    f = 320 + 650 * np.exp(-t * 45)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.045)
    x += _bandpass(RNG.normal(0, 1, len(t)), 2000, 8000) * np.exp(-t / 0.006) * 0.3
    return _norm(_stereo(x, -0.1))


def beep(d=0.16):
    t = _t(d)
    x = (np.sin(2 * np.pi * 1320 * t) + 0.25 * np.sin(2 * np.pi * 2640 * t)) * _env(len(t), 0.004, 0.09, 3.5)
    return _norm(_stereo(x, 0.15), -3)


def ui_tick(d=0.03):
    n = int(SR * d)
    x = np.zeros(n)
    x[0] = 1
    x = _bandpass(x, 5500, 11000, 2) * 8
    return _norm(_stereo(x))


def typing(d=1.8):
    n = int(SR * d)
    out = np.zeros((n, 2))
    t = 0.0
    while t < d - 0.05:
        k = ui_tick() * RNG.uniform(0.4, 1.0)
        k = _bandpass(k[:, 0], RNG.uniform(2500, 4500), 10000) * 4
        i = int(t * SR)
        seg = _stereo(k, RNG.uniform(-0.3, 0.3))
        out[i:i + len(seg)] += seg[: n - i]
        t += RNG.uniform(0.05, 0.12)
    return _norm(out, -2)


def glitch(d=0.38):
    n = int(SR * d)
    x = np.zeros(n)
    i = 0
    while i < n:
        L = int(SR * RNG.uniform(0.01, 0.05))
        kind = RNG.integers(0, 3)
        tt = np.arange(L) / SR
        if kind == 0:
            seg = np.sign(np.sin(2 * np.pi * RNG.uniform(200, 1800) * tt))
        elif kind == 1:
            seg = RNG.normal(0, 1, L)
        else:
            seg = np.round(np.sin(2 * np.pi * RNG.uniform(60, 400) * tt) * 4) / 4
        x[i:i + L] = seg[: n - i] * RNG.uniform(0.3, 1.0)
        i += L + int(SR * RNG.uniform(0, 0.02))
    x = _highpass(x, 200)
    return _norm(_stereo(x * np.exp(-np.arange(n) / (SR * 0.25)), 0, 0.6))


def chime(d=1.6):
    t = _t(d)
    x = np.zeros_like(t)
    for f, a in ((1318.5, 1.0), (1975.5, 0.6), (2637, 0.25), (3951, 0.1)):
        x += a * np.sin(2 * np.pi * f * t + 0.3 * np.sin(2 * np.pi * 5 * t)) * np.exp(-t / (0.5 if f < 2000 else 0.25))
    second = np.zeros_like(t)
    o = int(SR * 0.09)
    second[o:] = x[: len(x) - o] * 0.7
    y = x + second
    return _norm(_reverb(_stereo(y * _env(len(t), 0.004, 1.0, 1.5), 0, 1), 1.2, 0.25), -2)


SFX = {"whoosh": whoosh, "swish": swish, "reverse": reverse, "riser": riser, "impact": impact, "bass_hit": bass_hit,
       "hit": hit, "click": click, "pop": pop, "beep": beep, "ui_tick": ui_tick, "typing": typing, "glitch": glitch,
       "chime": chime}


def write_wav(path: Path, x: np.ndarray):
    import soundfile as sf
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(x, -1, 1).astype(np.float32), SR, subtype="PCM_24")


def build_library(force: bool = False) -> dict:
    out = {}
    for name, fn in SFX.items():
        p = SFX_DIR / f"{name}.wav"
        if force or not p.exists():
            write_wav(p, fn())
        out[name] = str(p)
    return out


def sfx_path(name: str) -> Path:
    p = SFX_DIR / f"{name}.wav"
    if not p.exists():
        fn = SFX.get(name)
        if fn is None:
            raise KeyError(f"unknown sfx '{name}'")
        write_wav(p, fn())
    return p


# --------------------------------------------------------------------------- music
def _note(freq, d, kind="saw", detune=0.0):
    t = _t(d)
    if kind == "sine":
        return np.sin(2 * np.pi * freq * t)
    w = np.zeros_like(t)
    for dt in (-detune, 0.0, detune):
        w += signal.sawtooth(2 * np.pi * freq * (1 + dt) * t)
    return w / 3


MUSIC_STYLES = {"tech_pulse": "dark tech bed (A minor, kick + hats + arp)"}


def generate_music(bpm: float = 100.0, duration: float = 75.0, style: str = "tech_pulse", out: Path | None = None) -> Path:
    """Procedural music bed. tech_pulse: minimal dark tech bed in A minor (Am - F - C - G), sidechain-pumped by a
    soft kick."""
    out = out or (MUSIC_DIR / f"{style}_{int(bpm)}bpm.wav")
    if out.exists():
        import soundfile as sf
        if sf.info(str(out)).duration >= duration:
            return out
    beat = 60.0 / bpm
    bar = beat * 4
    n_bars = int(math.ceil((duration + 2) / bar))
    N = int(SR * n_bars * bar) + SR
    drums = np.zeros((N, 2))
    mix = np.zeros((N, 2))  # melodic bed (sidechained)
    chords = [(220.0, [220.0, 261.63, 329.63]), (174.61, [174.61, 220.0, 261.63]), (130.81, [261.63, 329.63, 392.0]),
              (196.0, [196.0, 246.94, 293.66])]
    pump = np.ones(N)
    kick = None
    for b in range(n_bars):
        for k in range(4):
            i = int(SR * (b * bar + k * beat))
            if kick is None:
                tt = _t(0.4)
                f = 48 + 70 * np.exp(-tt * 30)
                kick = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / 0.16)
            seg = kick * (0.9 if k in (0, 2) else 0.55) * (0.0 if b < 2 and k % 2 else 1.0)
            drums[i:i + len(seg)] += _stereo(seg)[: N - i] * 0.55
            L = int(SR * beat * 0.75)
            pump[i:i + L] = np.minimum(pump[i:i + L], 0.35 + 0.65 * (np.arange(L) / L) ** 0.6)
    hat = _highpass(RNG.normal(0, 1, int(SR * 0.05)), 7500) * np.exp(-np.arange(int(SR * 0.05)) / (SR * 0.012))
    for b in range(n_bars):
        if b < 1:
            continue
        for s in range(8):
            i = int(SR * (b * bar + s * beat / 2))
            v = 0.16 if s % 2 else 0.07
            drums[i:i + len(hat)] += _stereo(hat * v, 0.35 if s % 2 else -0.25)[: N - i]
    for b in range(n_bars):
        root, triad = chords[b % 4]
        i0 = int(SR * b * bar)
        # sub bass 8ths
        for s in range(8):
            i = i0 + int(SR * s * beat / 2)
            d = beat / 2 * 0.9
            nt = _note(root / 2, d, "sine") * _env(int(SR * d), 0.005, d * 0.6, 3)
            mix[i:i + len(nt)] += _stereo(nt * 0.32)[: N - i]
        # pad
        pad = sum(_note(f, bar, "saw", 0.004) for f in triad) / 3
        pad = _lowpass(pad, 1400) * _env(len(pad), bar * 0.25, bar, 0.6)
        mix[i0:i0 + len(pad)] += _stereo(pad * 0.16, 0, 1)[: N - i0]
        # pluck arp 16ths (from bar 4)
        if b >= 4:
            seq = triad + [triad[1] * 2]
            for s in range(16):
                i = i0 + int(SR * s * beat / 4)
                d = beat / 4
                f = seq[s % len(seq)] * 2
                pl = _lowpass(_note(f, d, "saw", 0.002), 2600) * _env(int(SR * d), 0.002, 0.06, 4)
                mix[i:i + len(pl)] += _stereo(pl * 0.07, 0.3 * math.sin(s))[: N - i]
    mix[:, 0] *= pump
    mix[:, 1] *= pump
    mix = _reverb(mix, 1.4, 0.12)[:N] + drums
    mix = _norm(mix, -3.0)
    write_wav(out, mix[: int(SR * (duration + 2))])
    return out
