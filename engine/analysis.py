"""Material analysis: video, audio, transcription, silences, scenes, assets.

Every function writes a JSON into <project>/analysis/ and returns the dict, so the planner
(and Claude) can work from files. Visual summaries (storyboard / assets sheet) are saved as
JPGs so the director can *look* at the footage — like reading 6 frames of the recording.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from pathlib import Path

import cv2
import numpy as np

from . import ffmpeg as ff

log = logging.getLogger("engine.analysis")


def _np_default(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return str(o)
    raise TypeError(f"{type(o).__name__} is not JSON serializable")


def save_json(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=_np_default)
    return obj


def load_json(path: Path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def file_hash(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha1()
    p = Path(path)
    h.update(str(p.stat().st_size).encode())
    with open(p, "rb") as f:
        h.update(f.read(chunk))
        if p.stat().st_size > 2 * chunk:
            f.seek(-chunk, 2)
            h.update(f.read(chunk))
    return h.hexdigest()[:16]


# =========================================================================== frame metrics
_FACE = None
YUNET_MODEL = Path(__file__).resolve().parents[1] / "assets" / "models" / "face_detection_yunet_2023mar.onnx"


class _YuNet:
    """OpenCV YuNet (DNN) face detector: handles profile/tilted faces and low light far better than Haar."""
    name = "yunet"

    def __init__(self, model: Path):
        # OpenCV cannot open non-ASCII paths ("Área de Trabalho") -> hand it the model bytes instead
        buf = np.fromfile(str(model), dtype=np.uint8)
        self.det = cv2.FaceDetectorYN.create("onnx", buf, np.zeros(0, np.uint8), (320, 320), 0.72, 0.3, 50)
        self.size = None

    def detect(self, rgb_small: np.ndarray, gray_small: np.ndarray):
        h, w = rgb_small.shape[:2]
        if self.size != (w, h):
            self.det.setInputSize((w, h))
            self.size = (w, h)
        _, faces = self.det.detect(cv2.cvtColor(rgb_small, cv2.COLOR_RGB2BGR))
        if faces is None:
            return []
        return [(f[0], f[1], f[2], f[3], float(f[14])) for f in faces]


class _Haar:
    """Haar frontal + profile cascades (fallback when the YuNet model is missing)."""
    name = "haar"

    def __init__(self):
        root = cv2.data.haarcascades
        self.front = cv2.CascadeClassifier(root + "haarcascade_frontalface_default.xml")
        self.profile = cv2.CascadeClassifier(root + "haarcascade_profileface.xml")

    def detect(self, rgb_small: np.ndarray, gray_small: np.ndarray):
        found = [(*r, 0.8) for r in self.front.detectMultiScale(gray_small, 1.1, 5, minSize=(24, 24))]
        if not found and not self.profile.empty():
            found = [(*r, 0.6) for r in self.profile.detectMultiScale(gray_small, 1.1, 5, minSize=(24, 24))]
            if not found:  # profile cascade only sees faces turned one way -> also try mirrored
                fl = cv2.flip(gray_small, 1)
                W = gray_small.shape[1]
                found = [(W - x - w, y, w, h, 0.6) for x, y, w, h in self.profile.detectMultiScale(fl, 1.1, 5, minSize=(24, 24))]
        return found


def _face_detector():
    """YuNet when assets/models has the ONNX model, else Haar (OpenCV 4.x). None disables faces."""
    global _FACE
    if _FACE is None:
        _FACE = False
        if YUNET_MODEL.exists() and hasattr(cv2, "FaceDetectorYN"):
            try:
                _FACE = _YuNet(YUNET_MODEL)
            except cv2.error as e:
                log.warning("YuNet indisponível (%s); usando Haar", e)
        if not _FACE:
            try:
                _FACE = _Haar()
            except AttributeError:
                log.warning("OpenCV sem CascadeClassifier (use opencv-python<5); detecção de rosto desativada")
    return _FACE or None


def frame_metrics(rgb: np.ndarray, prev_gray: np.ndarray | None = None) -> dict:
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    small = cv2.resize(gray, (320, int(320 * h / w))) if w > 320 else gray
    luma = float(small.mean() / 255)
    contrast = float(small.std() / 255)
    sharp = float(cv2.Laplacian(small, cv2.CV_64F).var())
    hsv = cv2.cvtColor(cv2.resize(rgb, (small.shape[1], small.shape[0])), cv2.COLOR_RGB2HSV)
    sat = float(hsv[..., 1].mean() / 255)
    means = rgb.reshape(-1, 3).mean(0) / 255
    gx = cv2.Sobel(small, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(small, cv2.CV_32F, 0, 1)
    mag = np.sqrt(gx * gx + gy * gy)
    strong = mag > 120
    edge_density = float(strong.mean())
    axis_aligned = float(((np.abs(gx) > 120) & (np.abs(gy) < 30) | (np.abs(gy) > 120) & (np.abs(gx) < 30)).mean() /
                         max(1e-6, edge_density)) if edge_density > 0 else 0.0
    screen_score = float(min(1.0, edge_density * 6) * axis_aligned * (1.0 - min(1.0, sat * 1.4)) * (0.5 + contrast))
    det = _face_detector()
    faces = []
    if det is not None:
        rgb_small = cv2.resize(rgb, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_AREA) if w > 320 else rgb
        faces = det.detect(rgb_small, small)
    face = None
    if len(faces):
        fx, fy, fw, fh, score = max(faces, key=lambda r: r[2] * r[3] * (0.5 + r[4]))
        s = w / small.shape[1]
        face = {"cx": float((fx + fw / 2) * s / w), "cy": float((fy + fh / 2) * s / h), "w": float(fw * s / w),
                "h": float(fh * s / h), "score": round(float(score), 3)}
    motion = None
    if prev_gray is not None and prev_gray.shape == small.shape:
        motion = float(cv2.absdiff(small, prev_gray).mean() / 255)
    return {"luma": round(luma, 4), "contrast": round(contrast, 4), "sharpness": round(sharp, 1), "saturation": round(sat, 4),
            "rgb_mean": [round(float(c), 4) for c in means], "edge_density": round(edge_density, 4),
            "screen_score": round(screen_score, 4), "face": face, "motion": None if motion is None else round(motion, 4),
            "_gray": small}


def contact_sheet(frames: list[tuple[float, np.ndarray, str]], out: Path, cols: int = 4, tile_w: int = 270):
    from PIL import Image, ImageDraw, ImageFont
    if not frames:
        return None
    h0, w0 = frames[0][1].shape[:2]
    tile_h = int(tile_w * h0 / w0)
    rows = math.ceil(len(frames) / cols)
    sheet = Image.new("RGB", (cols * tile_w, rows * (tile_h + 26)), (12, 12, 12))
    try:
        font = ImageFont.truetype("arial.ttf", 15)
    except Exception:
        font = ImageFont.load_default()
    for i, (t, fr, label) in enumerate(frames):
        im = Image.fromarray(fr).resize((tile_w, tile_h))
        x, y = (i % cols) * tile_w, (i // cols) * (tile_h + 26)
        sheet.paste(im, (x, y + 26))
        d = ImageDraw.Draw(sheet)
        d.text((x + 6, y + 5), f"{t:6.2f}s  {label}"[:40], fill=(255, 230, 80), font=font)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)
    return str(out)


# =========================================================================== video
def analyze_video(path: str | Path, out_dir: Path, samples: int = 36) -> dict:
    info = ff.probe(path)
    dur = info["duration"]
    W, H = info["width"], info["height"]
    n = int(min(samples, max(6, dur * 1.0)))
    times = [dur * (i + 0.5) / n for i in range(n)]
    sw = 640
    size = (sw, int(round(sw * H / max(1, W) / 2)) * 2)
    metrics, frames_for_sheet = [], []
    prev = None
    # one sequential decode at low fps is far faster than seeking for each sample
    fps_sample = n / max(dur, 1e-3)
    reader = ff.FrameReader(path, 0, dur, fps=fps_sample, size=size)
    i = 0
    while True:
        fr = reader.read()
        if fr is None or i >= n:
            break
        t = min(dur, (i + 0.5) / fps_sample)
        m = frame_metrics(fr, prev)
        prev = m.pop("_gray")
        m["t"] = round(t, 3)
        metrics.append(m)
        if i % max(1, n // 12) == 0 and len(frames_for_sheet) < 12:
            draw = fr.copy()
            if m["face"]:
                f = m["face"]
                x0, y0 = int((f["cx"] - f["w"] / 2) * size[0]), int((f["cy"] - f["h"] / 2) * size[1])
                cv2.rectangle(draw, (x0, y0), (x0 + int(f["w"] * size[0]), y0 + int(f["h"] * size[1])), (90, 255, 74), 2)
            frames_for_sheet.append((t, draw, "face" if m["face"] else ("screen" if m["screen_score"] > 0.25 else "")))
        i += 1
    reader.close()
    faces = [m["face"] for m in metrics if m["face"]]
    face_ratio = len(faces) / max(1, len(metrics))
    face_summary = None
    if faces:
        face_summary = {k: round(float(np.median([f[k] for f in faces])), 4) for k in ("cx", "cy", "w", "h")}
    lumas = [m["luma"] for m in metrics] or [0.45]
    med_luma = float(np.median(lumas))
    exposure = float(np.clip(0.6 * math.log2(0.44 / max(0.05, med_luma)), -0.5, 0.5)) if (med_luma < 0.34 or med_luma > 0.58) else 0.0
    rgbm = np.median(np.array([m["rgb_mean"] for m in metrics]), axis=0) if metrics else np.array([0.5, 0.5, 0.5])
    gray = rgbm.mean()
    wb = [float(np.clip((gray / max(1e-3, c)) ** 0.5, 0.92, 1.08)) for c in rgbm]
    screen = float(np.median([m["screen_score"] for m in metrics])) if metrics else 0.0
    if face_ratio > 0.5 and face_summary and face_summary["w"] > 0.08:
        content = "talking_head"
    elif screen > 0.22:
        content = "screen_recording"
    else:
        content = "broll"
    target_aspect = 9 / 16
    src_aspect = W / max(1, H)
    if content == "screen_recording" and src_aspect > 1.2:
        reframe = {"mode": "fit_blur", "cx": 0.5, "cy": 0.5}
    else:
        cx = face_summary["cx"] if face_summary else 0.5
        cy = face_summary["cy"] if face_summary else 0.45
        reframe = {"mode": "cover", "cx": round(cx, 4), "cy": round(min(0.6, max(0.3, cy + 0.02)), 4),
                   "face_h": face_summary["h"] if face_summary else None}
    # where is the face in the 9:16 output? -> caption/graphic placement
    face_out_y = None
    if face_summary:
        if src_aspect <= target_aspect + 0.02:
            face_out_y = face_summary["cy"]
        else:
            face_out_y = face_summary["cy"]  # cover crop keeps vertical position
    caption_slot = "lower" if (face_out_y is None or face_out_y < 0.55) else "top"
    track = [(m["t"], m["face"]["cx"], m["face"]["cy"]) for m in metrics if m["face"]]
    sheet = contact_sheet(frames_for_sheet, out_dir / "storyboard.jpg")
    res = {"path": str(path), "info": info, "content_type": content, "face_ratio": round(face_ratio, 3),
           "face": face_summary, "face_track": track, "median_luma": round(med_luma, 4), "exposure_correction": round(exposure, 3),
           "wb_gains": [round(x, 4) for x in wb], "screen_score": round(screen, 4), "reframe": reframe,
           "caption_slot": caption_slot, "face_out_y": face_out_y,
           "sharpness_median": float(np.median([m["sharpness"] for m in metrics])) if metrics else 0,
           "motion_median": float(np.median([m["motion"] for m in metrics if m["motion"] is not None] or [0])),
           "samples": metrics, "storyboard": sheet}
    return save_json(res, out_dir / "video.json")


def salient_region(path: str | Path, size: tuple[float, float] = (0.26, 0.18)) -> list[float]:
    """Most 'interesting' window of a UI screenshot (colored labels, markers, dense detail) -> normalized
    [x0, y0, x1, y1]. Used to pick a default zoom/cutout when nobody said where to look."""
    from .ffmpeg import kind_of
    if kind_of(str(path)) == "pdf":
        from .ingest import pdf_page_image
        img = pdf_page_image(str(path), 0)
    else:
        img = cv2.cvtColor(cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    h, w = img.shape[:2]
    s = 480 / max(h, w)
    small = cv2.resize(img, (max(8, int(w * s)), max(8, int(h * s))), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV).astype(np.float32) / 255
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    edges = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
    sal = hsv[..., 1] * hsv[..., 2] * 1.6 + edges * 0.8
    sh, sw = sal.shape
    kw, kh = max(3, int(sw * size[0])), max(3, int(sh * size[1]))
    box = cv2.boxFilter(sal, -1, (kw, kh), normalize=True)
    m = int(sw * 0.08)  # ignore window chrome / side bars at the borders
    box[:, :m] = 0
    box[:int(sh * 0.08)] = 0
    y, x = np.unravel_index(int(np.argmax(box)), box.shape)
    cx, cy = x / sw, y / sh
    x0, y0 = min(max(cx - size[0] / 2, 0.0), 1 - size[0]), min(max(cy - size[1] / 2, 0.0), 1 - size[1])
    return [round(x0, 4), round(y0, 4), round(x0 + size[0], 4), round(y0 + size[1], 4)]


# =========================================================================== audio
def analyze_audio(path: str | Path, out_dir: Path, tmp_dir: Path) -> dict:
    import soundfile as sf
    info = ff.probe(path)
    if not info["has_audio"]:
        return save_json({"has_audio": False}, out_dir / "audio.json")
    wav16 = tmp_dir / "audio_16k.wav"
    wav48 = tmp_dir / "audio_48k.wav"
    if not wav16.exists() or wav16.stat().st_mtime < Path(path).stat().st_mtime:
        ff.extract_audio(path, wav16, sr=16000, mono=True)
    if not wav48.exists() or wav48.stat().st_mtime < Path(path).stat().st_mtime:
        ff.extract_audio(path, wav48, sr=48000, mono=True)
    y, sr = sf.read(str(wav16), dtype="float32")
    hop = int(sr * 0.02)
    nfr = max(1, len(y) // hop)
    rms = np.sqrt(np.mean(y[: nfr * hop].reshape(nfr, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms + 1e-9)
    noise_floor = float(np.percentile(db, 10))
    speech_level = float(np.percentile(db, 90))
    thr = max(noise_floor + 8, speech_level - 24)
    active = db > thr
    # smooth: fill gaps < 150 ms, drop blips < 80 ms
    act = active.copy()
    k_gap, k_blip = 8, 4
    i = 0
    while i < len(act):
        if not act[i]:
            j = i
            while j < len(act) and not act[j]:
                j += 1
            if 0 < i and j < len(act) and j - i < k_gap:
                act[i:j] = True
            i = j
        else:
            i += 1
    segs, i = [], 0
    while i < len(act):
        if act[i]:
            j = i
            while j < len(act) and act[j]:
                j += 1
            if j - i >= k_blip:
                segs.append((round(i * 0.02, 3), round(j * 0.02, 3)))
            i = j
        else:
            i += 1
    clip_ratio = float(np.mean(np.abs(y) > 0.995))
    np.save(out_dir / "rms_db_50hz.npy", db.astype(np.float32))
    loud = ff.loudness(wav48)
    res = {"has_audio": True, "duration": info["duration"], "sample_rate": info["sample_rate"],
           "channels": info["channels"], "loudness": loud, "noise_floor_db": round(noise_floor, 2),
           "speech_level_db": round(speech_level, 2), "snr_db": round(speech_level - noise_floor, 2),
           "silence_threshold_db": round(thr, 2), "speech_segments": segs, "clipping_ratio": clip_ratio,
           "wav16": str(wav16), "wav48": str(wav48), "rms_file": str(out_dir / "rms_db_50hz.npy")}
    return save_json(res, out_dir / "audio.json")


def word_energy(words: list[dict], rms_db: np.ndarray) -> list[float]:
    """Per-word loudness z-score (vocal stress cue for emphasis)."""
    vals = []
    for w in words:
        a, b = int(w["start"] / 0.02), max(int(w["start"] / 0.02) + 1, int(w["end"] / 0.02))
        seg = rms_db[a:b]
        vals.append(float(seg.mean()) if len(seg) else -80.0)
    v = np.array(vals)
    if len(v) < 3:
        return [0.0] * len(v)
    out = np.zeros_like(v)
    win = 12
    for i in range(len(v)):
        loc = v[max(0, i - win):i + win + 1]
        out[i] = (v[i] - loc.mean()) / (loc.std() + 1e-6)
    return [round(float(x), 3) for x in out]


# =========================================================================== transcription
# best first; sizes = disk (CTranslate2 weights, one-time download from Hugging Face, MIT license, free)
WHISPER_MODELS = {"large-v3-turbo": {"gb": 1.6, "vram_gb": 3.0, "note": "quase a precisão do large-v3, ~6x mais rápido — recomendado PT-BR"},
                  "large-v3": {"gb": 3.1, "vram_gb": 4.5, "note": "o mais preciso; mais lento"},
                  "medium": {"gb": 1.5, "vram_gb": 2.5, "note": "intermediário"},
                  "small": {"gb": 0.48, "vram_gb": 1.0, "note": "rápido, erra termos técnicos (protensão→proteção)"}}


def whisper_cache_dir() -> Path:
    try:
        from huggingface_hub import constants
        return Path(constants.HF_HUB_CACHE)
    except Exception:
        return Path.home() / ".cache" / "huggingface" / "hub"


def whisper_cached(name: str) -> bool:
    """Is this faster-whisper model already on disk (no download needed)?"""
    if Path(name).is_dir():
        return (Path(name) / "model.bin").exists()
    try:
        from faster_whisper.utils import _MODELS
        repo = _MODELS.get(name)
    except Exception:
        repo = None
    if not repo:
        return False
    snaps = whisper_cache_dir() / f"models--{repo.replace('/', '--')}" / "snapshots"
    return snaps.exists() and any((d / "model.bin").exists() for d in snaps.iterdir())


def resolve_whisper_model(model: str | None) -> str:
    """`auto` (default): the best model already downloaded — never triggers a download by itself."""
    if model and model != "auto":
        return model
    for name in WHISPER_MODELS:
        if whisper_cached(name):
            return name
    return "small"


def transcribe(wav16: str | Path, out_dir: Path, language: str = "pt", model: str = "auto", device: str = "auto",
               initial_prompt: str | None = None, force: bool = False) -> dict:
    model = resolve_whisper_model(model)
    out_path = out_dir / "transcript.json"
    h = file_hash(wav16)
    cached = load_json(out_path)
    if cached and not force and cached.get("audio_hash") == h and cached.get("model") == model:
        log.info("transcript cache hit")
        return cached
    import soundfile as sf
    audio, sr = sf.read(str(wav16), dtype="float32")
    result = None
    errors = []
    try:
        from .paths import enable_cuda_dlls
        if device in ("auto", "cuda"):
            enable_cuda_dlls()
        from faster_whisper import WhisperModel
        tries = []
        if device in ("auto", "cuda"):
            tries.append(("cuda", "float16"))
        if device in ("auto", "cpu"):
            tries.append(("cpu", "int8"))
        for dev, ct in tries:
            try:
                m = WhisperModel(model, device=dev, compute_type=ct)
                segs, inf = m.transcribe(audio, language=language or None, word_timestamps=True, vad_filter=True,
                                         vad_parameters={"min_silence_duration_ms": 300}, initial_prompt=initial_prompt,
                                         condition_on_previous_text=False, beam_size=5)
                segments, words = [], []
                for s in segs:
                    segments.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip()})
                    for w in s.words or []:
                        txt = w.word.strip()
                        if txt:
                            words.append({"text": txt, "start": round(w.start, 3), "end": round(w.end, 3),
                                          "prob": round(w.probability, 3)})
                result = {"engine": "faster-whisper", "model": model, "device": dev, "language": inf.language,
                          "language_probability": round(inf.language_probability, 3), "segments": segments, "words": words}
                break
            except Exception as e:  # CUDA libs missing etc. -> next option
                errors.append(f"{dev}: {e}")
                log.warning("faster-whisper on %s failed: %s", dev, e)
    except ImportError as e:
        errors.append(f"faster-whisper not installed: {e}")
    if result is None:
        try:
            import whisper  # openai-whisper fallback
            m = whisper.load_model(model)
            r = m.transcribe(audio, language=language, word_timestamps=True)
            words = [{"text": w["word"].strip(), "start": w["start"], "end": w["end"], "prob": w.get("probability", 1)}
                     for s in r["segments"] for w in s.get("words", [])]
            result = {"engine": "openai-whisper", "model": model, "language": r.get("language"),
                      "segments": [{"start": s["start"], "end": s["end"], "text": s["text"].strip()} for s in r["segments"]],
                      "words": words}
        except Exception as e:
            errors.append(f"openai-whisper: {e}")
    if result is None:
        log.error("No transcription engine available: %s", errors)
        result = {"engine": None, "model": model, "language": language, "segments": [], "words": [], "errors": errors}
    result["duration"] = round(len(audio) / sr, 3)
    result["audio_hash"] = h
    result["text"] = " ".join(s["text"] for s in result["segments"])
    return save_json(result, out_path)


# =========================================================================== silences / scenes
def detect_silences(wav: str | Path, out_dir: Path, threshold_db: float | None = None, min_dur: float = 0.25,
                    audio_info: dict | None = None) -> dict:
    thr = threshold_db
    if thr is None:
        thr = (audio_info or {}).get("silence_threshold_db", -35.0)
        thr = float(np.clip(thr, -55, -22))
    sil = ff.silencedetect(wav, thr, min_dur)
    res = {"threshold_db": round(thr, 2), "min_duration": min_dur,
           "silences": [{"start": round(a, 3), "end": round(b, 3), "duration": round(b - a, 3)} for a, b in sil]}
    return save_json(res, out_dir / "silences.json")


def detect_scenes(path: str | Path, out_dir: Path, tmp_dir: Path) -> dict:
    scores = ff.scene_scores(path, tmp_dir)
    if not scores:
        return save_json({"cuts": [], "shots": []}, out_dir / "scenes.json")
    s = np.array([v for _, v in scores])
    thr = max(8.0, float(s.mean() + 4 * s.std()))
    cuts, last = [], -1.0
    for t, v in scores:
        if v >= thr and t - last > 0.4:
            cuts.append(round(t, 3))
            last = t
    dur = ff.probe(path)["duration"]
    bounds = [0.0] + cuts + [dur]
    shots = [{"start": bounds[i], "end": bounds[i + 1]} for i in range(len(bounds) - 1)]
    return save_json({"threshold": round(thr, 2), "cuts": cuts, "shots": shots, "mean_shot": round(dur / len(shots), 3)},
                     out_dir / "scenes.json")


# =========================================================================== assets
def fit_tile(img: np.ndarray, w: int = 480, h: int = 270) -> np.ndarray:
    """Letterbox any image into a w x h tile (keeps aspect; vertical footage gets side bars)."""
    ih, iw = img.shape[:2]
    s = min(w / iw, h / ih)
    r = cv2.resize(img, (max(1, int(iw * s)), max(1, int(ih * s))), interpolation=cv2.INTER_AREA)
    out = np.full((h, w, 3), 12, np.uint8)
    y0, x0 = (h - r.shape[0]) // 2, (w - r.shape[1]) // 2
    out[y0:y0 + r.shape[0], x0:x0 + r.shape[1]] = r
    return out


def _tags_from_name(p: Path) -> list[str]:
    toks = re.split(r"[\s_\-\.]+", (p.parent.name + " " + p.stem).lower())
    return [t for t in toks if len(t) > 2 and not t.isdigit()]


def analyze_assets(paths: list[str | Path], out_dir: Path) -> dict:
    """Index B-roll / photos / screenshots / PDFs / KMZ / DXF / music / code for the planner (and Claude)."""
    files = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            files += [q for q in sorted(p.rglob("*")) if q.is_file()]
        elif p.exists():
            files.append(p)
    thumbs_dir = out_dir / "asset_thumbs"
    entries, sheet_frames = [], []
    for idx, f in enumerate(files):
        kind = ff.kind_of(f)
        e = {"id": f"asset_{idx:02d}", "filename": f.name, "path": str(f.resolve()), "kind": kind,
             "tags": _tags_from_name(f), "content": None, "scene": None, "objects": [], "quality": None}
        side = f.with_suffix(".txt")
        if side.exists():
            e["content"] = side.read_text(encoding="utf-8", errors="replace").strip()[:500]
            e["tags"] += [t for t in re.findall(r"[\wÀ-ÿ]{4,}", e["content"].lower())][:20]
        side_j = f.with_suffix(".json")
        if side_j.exists() and kind != "code":
            meta = load_json(side_j, {}) or {}
            e.update({k: meta[k] for k in ("content", "scene", "objects") if k in meta})
            e["tags"] += meta.get("tags", [])
        try:
            if kind in ("video", "image"):
                info = ff.probe(f)
                e.update({"duration": info["duration"], "width": info["width"], "height": info["height"],
                          "fps": info["fps"], "has_audio": info["has_audio"]})
                ts = [0.0] if kind == "image" else [info["duration"] * q for q in (0.15, 0.5, 0.85)]
                ms, frs = [], []
                for t in ts:
                    if kind == "image":
                        fr = cv2.cvtColor(cv2.imdecode(np.fromfile(str(f), np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
                    else:
                        fr = ff.read_frame_at(f, t, size=(480, int(480 * info["height"] / max(1, info["width"])) // 2 * 2))
                    if fr is None:
                        continue
                    m = frame_metrics(fr)
                    m.pop("_gray")
                    ms.append(m)
                    frs.append(fr)
                if ms:
                    sharp = float(np.median([m["sharpness"] for m in ms]))
                    luma = float(np.median([m["luma"] for m in ms]))
                    res_score = min(1.0, min(info["width"], info["height"]) / 1080)
                    q = 0.45 * res_score + 0.35 * min(1.0, sharp / 300) + 0.2 * (1 - min(1.0, abs(luma - 0.45) * 2.5))
                    e["quality"] = round(q, 3)
                    e["metrics"] = {"luma": round(luma, 3), "sharpness": round(sharp, 1),
                                    "screen_score": round(float(np.median([m["screen_score"] for m in ms])), 3),
                                    "faces": sum(1 for m in ms if m["face"])}
                    name_l = f.stem.lower()
                    if e["metrics"]["screen_score"] > 0.22 or any(k in name_l for k in ("tela", "print", "screen", "captura", "screenshot")):
                        e["tags"].append("screen")
                        e["screen"] = True
                        from .logos import CATALOG, key_of
                        e["software"] = next((CATALOG[k]["name"] for k in CATALOG if k in key_of(f.stem)), None)
                    if e["metrics"]["faces"]:
                        e["tags"].append("person")
                    e["orientation"] = "vertical" if info["height"] > info["width"] else "horizontal"
                    thumb = frs[len(frs) // 2]
                    thumbs_dir.mkdir(parents=True, exist_ok=True)
                    tp = thumbs_dir / f"{e['id']}.jpg"
                    cv2.imencode('.jpg', cv2.cvtColor(thumb, cv2.COLOR_RGB2BGR))[1].tofile(str(tp))  # unicode-safe
                    e["thumbnail"] = str(tp)
                    sheet_frames.append((info["duration"], fit_tile(thumb), f"{e['id']} {f.name}"))
            elif kind == "pdf":
                from .ingest import pdf_info, pdf_page_image
                pi = pdf_info(f)
                e.update({"pages": pi["pages"], "page_info": pi["page_info"][:20]})
                img = pdf_page_image(f, 0, dpi=60)
                sheet_frames.append((0.0, fit_tile(img), f"{e['id']} {f.name}"))
                e["quality"] = 1.0
                e["tags"] += ["documento", "pdf"]
            elif kind == "geo":
                from .ingest import kml_features, polyline_length_m, project_lonlat
                ft = kml_features(f)
                e.update({"lines": len(ft["lines"]), "points": [p_["name"] for p_ in ft["points"]][:30]})
                if ft["lines"]:
                    xy = project_lonlat(max(ft["lines"], key=lambda l: len(l["coords"]))["coords"])
                    e["length_km"] = round(polyline_length_m(xy) / 1000, 3)
                e["tags"] += ["mapa", "traçado", "rota"]
            elif kind == "cad":
                from .ingest import dxf_polylines
                d = dxf_polylines(f, max_entities=5000)
                e.update({"polylines": len(d["polylines"]), "extents": d["extents"], "layers": d["layers"][:40]})
                e["tags"] += ["desenho", "cad", "planta"]
            elif kind == "cad_dwg":
                e["note"] = "DWG não é lido diretamente: converta para DXF (ODA File Converter) ou exporte PDF."
            elif kind == "audio":
                info = ff.probe(f)
                e.update({"duration": info["duration"]})
                try:
                    import librosa
                    yy, sr = librosa.load(str(f), sr=22050, mono=True, duration=90)
                    tempo, beats = librosa.beat.beat_track(y=yy, sr=sr)
                    e["bpm"] = round(float(np.atleast_1d(tempo)[0]), 1)
                except Exception:
                    e["bpm"] = None
                e["tags"] += ["music"]
            elif kind == "code":
                e["snippet"] = f.read_text(encoding="utf-8", errors="replace")[:1500]
                e["tags"] += ["código", "code", f.suffix.lstrip(".")]
        except Exception as ex:
            e["error"] = str(ex)
        e["tags"] = sorted(set(e["tags"]))
        entries.append(e)
    sheet = contact_sheet(sheet_frames, out_dir / "assets_sheet.jpg", cols=3, tile_w=360) if sheet_frames else None
    return save_json({"count": len(entries), "assets": entries, "sheet": sheet,
                      "note": "Claude: veja assets_sheet.jpg e preencha 'content', 'scene', 'objects' e 'tags' de cada asset."},
                     out_dir / "assets_index.json")
