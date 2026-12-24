"""Audio engine: voice assembly from cuts, voice chain, SFX placement, music ducking, loudness.

Levels (references/sound_design.md):
* voice is normalized to -18 LUFS before mixing (reference level)
* music.gain_db = music level in pauses relative to the voice; duck_db = extra reduction while speaking
* SFX files peak at -1 dBFS; cue gain_db sets their peak
* final mix: two-pass loudnorm to -14 LUFS integrated, -1 dBTP (Instagram / TikTok / Shorts)
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import numpy as np
import soundfile as sf

from . import ffmpeg as ff
from .schema import EditPlan

log = logging.getLogger("engine.audio")
SR = 48000


def _db(x):
    return 10 ** (x / 20.0)


def _fkey(path, extra: str = "") -> str:
    """Cache key of a file: path + size + mtime (a re-recorded narration saved under the same name gets a new key)."""
    p = Path(path)
    try:
        st = p.stat()
        sig = f"{p.resolve()}|{st.st_size}|{st.st_mtime_ns}"
    except OSError:
        sig = str(p)
    return hashlib.sha1((sig + extra).encode()).hexdigest()[:10]


def _load(path: Path, tmp: Path, stereo: bool) -> np.ndarray:
    """Load any audio as float32 at 48 kHz (decoding/resampling with FFmpeg when needed)."""
    path = Path(path)
    try:
        info = sf.info(str(path))
        ok = info.samplerate == SR
    except Exception:
        ok = False
    if not ok:
        conv = tmp / f"dec_{_fkey(path)}_{'st' if stereo else 'mo'}.wav"
        if not conv.exists():
            ff.extract_audio(path, conv, sr=SR, mono=not stereo)
        path = conv
    y, _ = sf.read(str(path), dtype="float32", always_2d=True)
    if stereo:
        return y if y.shape[1] == 2 else np.repeat(y[:, :1], 2, axis=1)
    return y.mean(axis=1)


def voice_snr(path: Path, tmp: Path) -> dict:
    """Noise floor (3rd pct of 10 ms RMS), speech level (90th pct) and their difference, in dBFS / dB."""
    y = _load(path, tmp, stereo=False)
    hop = SR // 100
    n = max(1, len(y) // hop)
    db = 20 * np.log10(np.sqrt((y[: n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-9)
    live = db[db > -75]                      # ignore digital silence inserted by edits (gaps between cuts)
    db = live if len(live) > 50 else db
    # 3rd percentile: robust when pauses were already compressed (few noise-only frames left)
    floor, speech = float(np.percentile(db, 3)), float(np.percentile(db, 90))
    return {"floor_db": round(floor, 1), "speech_db": round(speech, 1), "snr_db": round(speech - floor, 1)}


def adapt_voice_chain(chain: str, path: Path, tmp: Path, mode: str = "auto") -> tuple[str, dict]:
    """Denoise only when the recording needs it.

    A fixed `afftdn=nf=-30` treats everything below -30 dBFS as noise: on a clean recording (floor ~ -50 dBFS) it eats
    consonants and word tails and the voice turns watery/robotic. auto: SNR >= 30 dB -> no afftdn; otherwise afftdn
    tuned to the measured floor with a gentle reduction. on: always (tuned); off: never."""
    if not chain or "afftdn" not in chain or mode == "on_fixed":
        return chain, {}
    parts = [p for p in chain.split(",") if p]
    if mode == "off":
        return ",".join(p for p in parts if not p.startswith("afftdn")), {"denoise": "off"}
    m = voice_snr(path, tmp)
    if mode == "auto" and m["snr_db"] >= 30:
        return ",".join(p for p in parts if not p.startswith("afftdn")), {**m, "denoise": "off (gravação limpa)"}
    nf = int(max(-80, min(-25, round(m["floor_db"] + 4))))
    nr = 8 if m["snr_db"] >= 20 else 12
    tuned = ",".join(f"afftdn=nf={nf}:nr={nr}:tn=1" if p.startswith("afftdn") else p for p in parts)
    return tuned, {**m, "denoise": f"afftdn nf={nf} nr={nr}"}


def voice_source(plan: EditPlan, tmp: Path) -> Path:
    main = plan.sources["main"]
    chain = plan.audio.voice.get("chain") or ""
    chain, info = adapt_voice_chain(chain, Path(main.path), tmp, plan.audio.voice.get("denoise", "auto"))
    if info:
        log.info("voice chain: %s", info)
    key = _fkey(main.path, chain)
    raw = tmp / f"voice_chain_{key}.wav"
    norm = tmp / f"voice_norm_{key}.wav"
    if not norm.exists():
        if not raw.exists():
            ff.extract_audio(main.path, raw, sr=SR, mono=True, af=chain or None)
        ff.loudnorm(raw, norm, target_i=-18.0, target_tp=-2.0, target_lra=11)
    return norm


def build_voice(plan: EditPlan, tmp: Path) -> np.ndarray:
    n_out = int(round(plan.duration * SR)) + 1
    if not plan.sources["main"].has_audio:   # presentation without narration: music + SFX only
        return np.zeros(n_out, np.float32)
    y = _load(voice_source(plan, tmp), tmp, stereo=False)
    out = np.zeros(n_out, np.float32)
    xf = max(16, int(SR * plan.audio.voice.get("crossfade_ms", 12) / 1000))
    prev_src_end = None
    for seg in plan.segments:
        if seg.source != "main":
            continue
        a = int(round(seg.src_in * SR))
        L = int(round((seg.end - seg.start) * SR))
        o = int(round(seg.start * SR))
        piece = y[a:a + L].copy()
        if len(piece) < L:
            piece = np.pad(piece, (0, L - len(piece)))
        discontinuous = prev_src_end is None or abs(seg.src_in - prev_src_end) > 0.02
        if discontinuous:
            k = min(xf, len(piece) // 2)
            piece[:k] *= np.linspace(0, 1, k, dtype=np.float32)
            if o > 0:
                kk = min(xf, o)
                out[o - kk:o] *= np.linspace(1, 0, kk, dtype=np.float32)
        end = min(n_out, o + L)
        out[o:end] += piece[: end - o]
        prev_src_end = seg.src_out
    return out


def activity_envelope(voice: np.ndarray, attack: float, release: float, threshold_db: float = -42.0) -> np.ndarray:
    """0..1 'voice is active' curve at audio rate, smoothed with attack/release (for ducking)."""
    hop = int(SR * 0.01)
    n = len(voice) // hop + 1
    pad = np.pad(voice, (0, n * hop - len(voice)))
    rms = np.sqrt((pad.reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    act = (db > threshold_db).astype(np.float32)
    # hold gaps shorter than 250 ms so the music doesn't pump between words
    hold = int(0.25 / 0.01)
    last = -10 ** 9
    for i in range(n):
        if act[i]:
            if i - last <= hold:
                act[last:i] = 1.0
            last = i
    env = np.zeros(n, np.float32)
    a_k = 1 - np.exp(-0.01 / max(1e-3, attack))
    r_k = 1 - np.exp(-0.01 / max(1e-3, release))
    v = 0.0
    for i in range(n):
        k = a_k if act[i] > v else r_k
        v += (act[i] - v) * k
        env[i] = v
    return np.repeat(env, hop)[: len(voice)]


def build_music(plan: EditPlan, n: int, activity: np.ndarray, tmp: Path) -> tuple[np.ndarray | None, dict]:
    m = plan.audio.music
    info = {}
    if not m.enabled or not m.track:
        return None, info
    if m.track.startswith("generated:"):
        from .sfx_synth import generate_music
        style = m.track.split(":", 1)[1]
        path = generate_music(m.bpm or 100, plan.duration + m.offset + 2, style)
        info["bpm"] = m.bpm or 100
    else:
        path = Path(m.track)
        if not path.exists():
            log.warning("music track not found: %s", path)
            return None, info
    normed = tmp / f"music_norm_{_fkey(path)}.wav"
    if not normed.exists():
        ff.loudnorm(path, normed, target_i=-18.0, target_tp=-2.0, target_lra=14)
    y = _load(normed, tmp, stereo=True)
    off = int(m.offset * SR)
    y = y[off:]
    if len(y) < n:  # loop with 1 s crossfade
        xf = SR
        reps = [y]
        total = len(y)
        while total < n:
            nxt = y.copy()
            reps[-1][-xf:] *= np.linspace(1, 0, xf)[:, None]
            nxt[:xf] *= np.linspace(0, 1, xf)[:, None]
            reps.append(nxt)
            total += len(y) - xf
        out = np.zeros((total + xf, 2), np.float32)
        pos = 0
        for r in reps:
            out[pos:pos + len(r)] += r
            pos += len(r) - xf
        y = out
    y = y[:n].copy()
    gain = _db(m.gain_db) * _db(m.duck_db * activity)   # dB-linear duck
    y *= gain[:, None].astype(np.float32)
    fi, fo = int(m.fade_in * SR), int(m.fade_out * SR)
    if fi:
        y[:fi] *= np.linspace(0, 1, fi)[:, None]
    if fo:
        y[-fo:] *= np.linspace(1, 0, fo)[:, None]
    info["path"] = str(path)
    if m.beat_sync and not m.beats:
        try:
            import librosa
            yy, sr = librosa.load(str(normed), sr=22050, mono=True, duration=min(120, plan.duration + m.offset + 2))
            tempo, beats = librosa.beat.beat_track(y=yy, sr=sr, units="time")
            info["beats"] = [round(float(b) - m.offset, 3) for b in beats if b >= m.offset]
            info["bpm"] = round(float(np.atleast_1d(tempo)[0]), 1)
        except Exception as e:
            log.debug("beat tracking failed: %s", e)
    return y, info


def build_sfx(plan: EditPlan, n: int, tmp: Path) -> np.ndarray:
    from .sfx_synth import sfx_path
    out = np.zeros((n, 2), np.float32)
    cache: dict[str, np.ndarray] = {}
    for cue in plan.audio.sfx:
        try:
            path = Path(cue.file) if cue.file else sfx_path(cue.type)
            k = str(path)
            if k not in cache:
                cache[k] = _load(path, tmp, stereo=True)
            x = cache[k] * _db(cue.gain_db if cue.gain_db is not None else -18)
            i = int(cue.t * SR)
            if i >= n:
                continue
            L = min(len(x), n - i)
            out[i:i + L] += x[:L]
        except Exception as e:
            log.warning("sfx cue %s failed: %s", cue.type, e)
    return out


def mix(plan: EditPlan, tmp: Path, out_wav: Path) -> dict:
    tmp.mkdir(parents=True, exist_ok=True)
    voice = build_voice(plan, tmp)
    n = len(voice)
    act = activity_envelope(voice, plan.audio.music.attack, plan.audio.music.release)
    music, minfo = build_music(plan, n, act, tmp)
    sfx = build_sfx(plan, n, tmp)
    stereo = np.repeat(voice[:, None], 2, axis=1) + sfx
    if music is not None:
        stereo += music
    peak = float(np.abs(stereo).max() or 1.0)
    if peak > 0.98:
        stereo *= 0.98 / peak
    raw = tmp / "mix_raw.wav"
    sf.write(str(raw), stereo, SR, subtype="FLOAT")
    ff.loudnorm(raw, out_wav, plan.audio.loudness_target, plan.audio.true_peak, 11, sr=SR)
    stats = {"voice_rms_db": round(float(20 * np.log10(np.sqrt((voice ** 2).mean()) + 1e-9)), 2),
             "music": minfo, "sfx_cues": len(plan.audio.sfx), "pre_norm_peak": round(peak, 3), "out": str(out_wav)}
    (tmp / "mix_stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return stats
