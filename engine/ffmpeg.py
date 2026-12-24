"""FFmpeg wrappers: probing, raw-frame decode/encode pipes, audio analysis and loudness.

FFmpeg is the processing backbone: it decodes every source, resamples to the
project frame rate, encodes the final H.264 stream and does all loudness work.
Python only touches pixels inside the compositor frame loop.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from .paths import ffmpeg_bin, ffprobe_bin

log = logging.getLogger("engine.ffmpeg")

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mts", ".m2ts", ".wmv", ".flv"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus"}

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(args: list, check: bool = True, capture: bool = True, text: bool = True, timeout: float | None = None):
    cmd = [ffmpeg_bin()] + [str(a) for a in args]
    log.debug("ffmpeg %s", " ".join(cmd[1:]))
    res = subprocess.run(
        cmd,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        text=text,
        encoding="utf-8" if text else None,
        errors="replace" if text else None,
        timeout=timeout,
        creationflags=_NO_WINDOW,
    )
    if check and res.returncode != 0:
        tail = (res.stderr or "")[-2500:] if capture else ""
        raise RuntimeError(f"ffmpeg failed ({res.returncode}): {' '.join(map(str, args))[:400]}\n{tail}")
    return res


# --------------------------------------------------------------------------- probe
def probe(path: str | Path) -> dict:
    """Return normalized media info. Uses ffprobe when present, else parses `ffmpeg -i`."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    info = {
        "path": str(path), "kind": kind_of(path), "duration": 0.0, "width": 0, "height": 0, "fps": 0.0,
        "vcodec": None, "pix_fmt": None, "color_transfer": None, "rotation": 0, "has_video": False, "has_audio": False,
        "acodec": None, "sample_rate": 0, "channels": 0, "bitrate": 0, "size_bytes": path.stat().st_size,
    }
    fp = ffprobe_bin()
    if fp:
        try:
            res = subprocess.run([fp, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 creationflags=_NO_WINDOW)
            data = json.loads(res.stdout or "{}")
            return _from_ffprobe(info, data)
        except Exception as e:  # pragma: no cover - fallback path
            log.debug("ffprobe failed, falling back: %s", e)
    res = run(["-hide_banner", "-i", str(path)], check=False)
    return _from_ffmpeg_banner(info, res.stderr or "")


def _from_ffprobe(info: dict, data: dict) -> dict:
    fmt = data.get("format", {})
    info["duration"] = float(fmt.get("duration") or 0.0)
    info["bitrate"] = int(float(fmt.get("bit_rate") or 0))
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and not info["has_video"]:
            if s.get("disposition", {}).get("attached_pic"):
                continue
            info["has_video"] = True
            info["vcodec"] = s.get("codec_name")
            info["pix_fmt"] = s.get("pix_fmt")
            info["color_transfer"] = s.get("color_transfer")
            w, h = int(s.get("width", 0)), int(s.get("height", 0))
            rot = 0
            for sd in s.get("side_data_list", []) or []:
                if "rotation" in sd:
                    rot = int(round(float(sd["rotation"])))
            rot = int(s.get("tags", {}).get("rotate", rot))
            if abs(rot) % 180 == 90:
                w, h = h, w
            info.update(width=w, height=h, rotation=rot)
            num, _, den = (s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1").partition("/")
            try:
                info["fps"] = float(num) / float(den or 1)
            except ZeroDivisionError:
                info["fps"] = 0.0
            if not info["duration"]:
                info["duration"] = float(s.get("duration") or 0.0)
        elif s.get("codec_type") == "audio" and not info["has_audio"]:
            info["has_audio"] = True
            info["acodec"] = s.get("codec_name")
            info["sample_rate"] = int(s.get("sample_rate") or 0)
            info["channels"] = int(s.get("channels") or 0)
    return info


def _hms(s: str) -> float:
    h, m, sec = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def _from_ffmpeg_banner(info: dict, txt: str) -> dict:
    m = re.search(r"Duration:\s*(\d+:\d+:\d+(?:\.\d+)?)", txt)
    if m:
        info["duration"] = _hms(m.group(1))
    m = re.search(r"bitrate:\s*(\d+)\s*kb/s", txt)
    if m:
        info["bitrate"] = int(m.group(1)) * 1000
    for line in txt.splitlines():
        if "Video:" in line and not info["has_video"] and "attached pic" not in line:
            info["has_video"] = True
            m = re.search(r"Video:\s*([^\s,]+)", line)
            info["vcodec"] = m.group(1) if m else None
            m = re.search(r",\s*([a-z0-9_]+)(?:\(|,)", line.split("Video:")[1])
            info["pix_fmt"] = m.group(1) if m else None
            m = re.search(r"\b(arib-std-b67|smpte2084)\b", line)
            info["color_transfer"] = m.group(1) if m else None
            m = re.search(r"\s(\d{2,5})x(\d{2,5})[\s,\[]", line + " ")
            if m:
                info["width"], info["height"] = int(m.group(1)), int(m.group(2))
            m = re.search(r"([\d.]+)\s*fps", line) or re.search(r"([\d.]+)\s*tbr", line)
            if m:
                info["fps"] = float(m.group(1))
        elif "Audio:" in line and not info["has_audio"]:
            info["has_audio"] = True
            m = re.search(r"Audio:\s*([^\s,]+)", line)
            info["acodec"] = m.group(1) if m else None
            m = re.search(r"(\d+)\s*Hz", line)
            info["sample_rate"] = int(m.group(1)) if m else 0
            info["channels"] = 1 if "mono" in line else 2 if "stereo" in line else (6 if "5.1" in line else 2)
    m = re.search(r"rotation of (-?[\d.]+) degrees", txt)
    if m:
        rot = int(round(float(m.group(1))))
        info["rotation"] = rot
        if abs(rot) % 180 == 90:
            info["width"], info["height"] = info["height"], info["width"]
    if info["kind"] == "image":
        info["duration"] = 0.0
    return info


def kind_of(path: str | Path) -> str:
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext == ".pdf":
        return "pdf"
    if ext in (".kml", ".kmz"):
        return "geo"
    if ext in (".dxf",):
        return "cad"
    if ext in (".dwg",):
        return "cad_dwg"
    if ext in (".py", ".js", ".ts", ".tsx", ".json", ".sql", ".m", ".r", ".cs", ".cpp"):
        return "code"
    if ext in (".csv", ".xlsx"):
        return "data"
    return "other"


# --------------------------------------------------------------------------- decode
# --------------------------------------------------------------------------- HDR -> SDR
# Celulares (iPhone em HDR) gravam 10 bits BT.2020 com curva HLG ou PQ. Lido direto, o vídeo sai com cor lavada.
HDR_TRANSFERS = ("arib-std-b67", "smpte2084")
_warned_no_zscale = False


@lru_cache(maxsize=1)
def has_zscale() -> bool:
    res = run(["-hide_banner", "-filters"], check=False)
    return re.search(r"\szscale\s", res.stdout or "") is not None


def tonemap_filter(transfer: str) -> str:
    return (f"zscale=tin={transfer}:pin=bt2020:min=bt2020nc:rin=tv:t=linear:npl=100,format=gbrpf32le,"
            "zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")


@lru_cache(maxsize=64)
def _transfer_of(path: str, mtime: float) -> str | None:
    return probe(path).get("color_transfer")


def hdr_filter(path: str | Path) -> str | None:
    """Filtro de conversão se o arquivo for HDR (HLG/PQ); None se for SDR ou se o FFmpeg não tiver zscale."""
    global _warned_no_zscale
    p = Path(path)
    if not p.is_file() or kind_of(p) != "video":
        return None
    transfer = _transfer_of(str(p), p.stat().st_mtime)
    if transfer not in HDR_TRANSFERS:
        return None
    if not has_zscale():
        if not _warned_no_zscale:
            _warned_no_zscale = True
            log.warning("o vídeo %s é HDR (%s) e este FFmpeg não tem o filtro zscale: a cor vai sair lavada. "
                        "Instale um FFmpeg completo (winget install Gyan.FFmpeg) ou grave em SDR "
                        "(iPhone: Ajustes > Câmera > Formatos / Gravar Vídeo > desligar Vídeo HDR).", p.name, transfer)
        return None
    return tonemap_filter(transfer)


class FrameReader:
    """Sequential raw RGB frame reader over an FFmpeg pipe.

    `start`/`duration` are in source seconds; frames are resampled to `fps`
    and scaled to `size` (w, h) with lanczos so the compositor receives
    frames already near the working resolution.
    """

    def __init__(self, path: str | Path, start: float = 0.0, duration: float | None = None, fps: float = 30.0,
                 size: tuple[int, int] | None = None, vf_extra: str | None = None, threads: int | None = None,
                 crop: tuple[int, int, int, int] | None = None):
        self.path = str(path)
        self.start = max(0.0, float(start))
        self.fps = fps
        self.size = size
        filters = [f"crop={crop[0]}:{crop[1]}:{crop[2]}:{crop[3]}"] if crop else []
        filters.append(f"fps={fps}")
        if size:
            filters.append(f"scale={size[0]}:{size[1]}:flags=lanczos")
        tm = hdr_filter(self.path)
        if tm:
            filters.append(tm)
        if vf_extra:
            filters.append(vf_extra)
        filters.append("format=rgb24")
        args = [ffmpeg_bin(), "-v", "error", "-nostdin"]
        threads = threads or int(os.environ.get("VIDEO_SKILL_FF_THREADS", "0") or 0)
        if threads:
            args += ["-threads", str(threads)]
        if self.start > 0:
            args += ["-ss", f"{self.start:.4f}"]
        args += ["-i", self.path]
        if duration is not None:
            args += ["-t", f"{max(duration, 1.0 / fps):.4f}"]
        args += ["-an", "-sn", "-vf", ",".join(filters), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        if size is None:
            info = probe(self.path)
            self.size = (info["width"], info["height"])
        self.frame_bytes = self.size[0] * self.size[1] * 3
        self.proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     bufsize=self.frame_bytes * 2, creationflags=_NO_WINDOW)
        self.index = -1
        self.last: np.ndarray | None = None
        self.eof = False

    def read(self) -> np.ndarray | None:
        if self.eof:
            return None
        buf = self.proc.stdout.read(self.frame_bytes)
        if not buf or len(buf) < self.frame_bytes:
            self.eof = True
            return None
        self.index += 1
        self.last = np.frombuffer(buf, np.uint8).reshape(self.size[1], self.size[0], 3)
        return self.last

    def close(self):
        try:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.stdout.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def read_frame_at(path: str | Path, t: float, size: tuple[int, int] | None = None) -> np.ndarray | None:
    r = FrameReader(path, start=t, duration=0.2, fps=10, size=size)
    try:
        return r.read()
    finally:
        r.close()


# --------------------------------------------------------------------------- encode
ENCODER_PROFILES = {
    "final": {"vcodec": "libx264", "preset": "slow", "crf": 17, "maxrate": "14M", "bufsize": "28M", "abitrate": "320k"},
    "high": {"vcodec": "libx264", "preset": "medium", "crf": 18, "maxrate": "12M", "bufsize": "24M", "abitrate": "256k"},
    "preview": {"vcodec": "libx264", "preset": "veryfast", "crf": 24, "maxrate": "4M", "bufsize": "8M", "abitrate": "160k"},
    "draft": {"vcodec": "libx264", "preset": "ultrafast", "crf": 28, "maxrate": "3M", "bufsize": "6M", "abitrate": "128k"},
    "nvenc": {"vcodec": "h264_nvenc", "preset": "p6", "cq": 19, "maxrate": "14M", "bufsize": "28M", "abitrate": "320k"},
}


def _rate(r: str, k: float) -> str:
    """Scale an FFmpeg bitrate string ('14M') by k."""
    num, unit = (float(r[:-1]), r[-1]) if r[-1].isalpha() else (float(r), "")
    return f"{num * k:g}{unit}"


_NVENC_OK: bool | None = None


def nvenc_available() -> bool:
    """True when this FFmpeg build can open an NVENC session on the GPU (tested once)."""
    global _NVENC_OK
    if _NVENC_OK is None:
        try:
            r = subprocess.run([ffmpeg_bin(), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:r=30", "-frames:v", "3",
                                "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True, timeout=30, creationflags=_NO_WINDOW)
            _NVENC_OK = r.returncode == 0
        except Exception:
            _NVENC_OK = False
    return _NVENC_OK


def resolve_profile(profile: str | dict) -> dict:
    """Encoder profile; VIDEO_SKILL_ENCODER=nvenc moves high/final renders to the GPU encoder (same quality targets)."""
    prof = dict(ENCODER_PROFILES[profile]) if isinstance(profile, str) else dict(profile)
    if os.environ.get("VIDEO_SKILL_ENCODER", "").lower() == "nvenc" and profile in ("high", "final") and nvenc_available():
        nv = dict(ENCODER_PROFILES["nvenc"])
        nv.update({"maxrate": prof["maxrate"], "bufsize": prof["bufsize"], "abitrate": prof["abitrate"],
                   "cq": prof.get("crf", 18) + 1})
        prof = nv
    return prof


def video_codec_args(profile: dict, fps: float) -> list:
    v = profile["vcodec"]
    gop = int(round(fps * 2))
    if fps > 40:   # 60 fps: same quality per frame needs ~1.5x the bitrate ceiling
        profile = dict(profile, maxrate=_rate(profile["maxrate"], 1.5), bufsize=_rate(profile["bufsize"], 1.5))
    if v == "h264_nvenc":
        args = ["-c:v", v, "-preset", profile.get("preset", "p6"), "-rc", "vbr", "-cq", str(profile.get("cq", 19)),
                "-b:v", "0", "-maxrate", profile["maxrate"], "-bufsize", profile["bufsize"], "-profile:v", "high"]
    else:
        args = ["-c:v", v, "-preset", profile.get("preset", "medium"), "-crf", str(profile.get("crf", 18)),
                "-maxrate", profile["maxrate"], "-bufsize", profile["bufsize"], "-profile:v", "high", "-level", "4.2",
                "-x264-params", "aq-mode=3"]
    args += ["-g", str(gop), "-bf", "2", "-pix_fmt", "yuv420p",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
    return args


def pixel_upscale() -> int:
    """VIDEO_SKILL_PIXEL_UPSCALE=k: frames are composed at low resolution (pixel art) and enlarged k× with nearest
    neighbour right before encoding — crisp k×k pixel blocks and no chroma bleeding between art pixels (yuv420p
    subsamples inside each block). 1 = off."""
    try:
        return max(1, int(os.environ.get("VIDEO_SKILL_PIXEL_UPSCALE", "1") or 1))
    except ValueError:
        return 1


class FrameWriter:
    """Pipes RGB24 frames into FFmpeg -> H.264 (yuv420p, BT.709)."""

    def __init__(self, out_path: str | Path, width: int, height: int, fps: float, profile: str | dict = "high",
                 audio_path: str | Path | None = None):
        prof = resolve_profile(profile)
        self.out_path = str(out_path)
        self.frame_bytes = width * height * 3
        args = [ffmpeg_bin(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
                "-r", str(fps), "-i", "-"]
        if audio_path:
            args += ["-i", str(audio_path)]
        k = pixel_upscale()
        up = f"scale=iw*{k}:ih*{k}:flags=neighbor:" if k > 1 else "scale="
        args += ["-vf", up + "out_color_matrix=bt709:out_range=tv"]
        args += video_codec_args(prof, fps)
        threads = int(os.environ.get("VIDEO_SKILL_FF_THREADS", "0") or 0)
        if threads:
            args += ["-threads", str(threads)]
        if audio_path:
            args += ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", prof["abitrate"], "-ar", "48000", "-shortest"]
        args += ["-movflags", "+faststart", self.out_path]
        self._stderr = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=self._stderr, bufsize=self.frame_bytes * 2,
                                     creationflags=_NO_WINDOW)
        self.count = 0

    def write(self, frame: np.ndarray):
        if frame.dtype != np.uint8:
            frame = np.clip(frame * 255.0 + 0.5, 0, 255).astype(np.uint8)
        self.proc.stdin.write(np.ascontiguousarray(frame).tobytes())
        self.count += 1

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        rc = self.proc.wait()
        if rc != 0:
            self._stderr.seek(0)
            err = self._stderr.read().decode("utf-8", "replace")[-2000:]
            raise RuntimeError(f"Encoder failed ({rc}): {err}")
        self._stderr.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *a):
        if exc_type is None:
            self.close()
        else:
            try:
                self.proc.kill()
            except Exception:
                pass


def mux(video_path, audio_path, out_path, abitrate="320k"):
    run(["-y", "-v", "error", "-i", video_path, "-i", audio_path, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
         "-c:a", "aac", "-b:a", abitrate, "-ar", "48000", "-shortest", "-movflags", "+faststart", out_path])


def concat_videos(paths: list, out_path, workdir: Path):
    lst = workdir / "concat_list.txt"
    lst.write_text("".join(f"file '{Path(p).resolve().as_posix()}'\n" for p in paths), encoding="utf-8")
    run(["-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out_path])


# --------------------------------------------------------------------------- audio helpers
def extract_audio(src, out_wav, sr: int = 48000, mono: bool = True, af: str | None = None, start: float | None = None,
                  duration: float | None = None):
    args = ["-y", "-v", "error"]
    if start:
        args += ["-ss", f"{start:.4f}"]
    args += ["-i", str(src)]
    if duration:
        args += ["-t", f"{duration:.4f}"]
    args += ["-vn", "-ac", "1" if mono else "2", "-ar", str(sr)]
    if af:
        args += ["-af", af]
    args += ["-c:a", "pcm_s16le", str(out_wav)]
    run(args)
    return out_wav


def silencedetect(src, noise_db: float = -35.0, min_dur: float = 0.3) -> list[tuple[float, float]]:
    res = run(["-hide_banner", "-nostats", "-i", str(src), "-af", f"silencedetect=n={noise_db}dB:d={min_dur}", "-vn",
               "-f", "null", "-"], check=False)
    out, cur = [], None
    for line in (res.stderr or "").splitlines():
        m = re.search(r"silence_start:\s*(-?[\d.]+)", line)
        if m:
            cur = max(0.0, float(m.group(1)))
        m = re.search(r"silence_end:\s*([\d.]+)", line)
        if m and cur is not None:
            out.append((cur, float(m.group(1))))
            cur = None
    if cur is not None:
        out.append((cur, probe(src)["duration"]))
    return out


def loudness(src) -> dict:
    """EBU R128 integrated loudness / LRA / true peak via the ebur128 filter."""
    res = run(["-hide_banner", "-nostats", "-i", str(src), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
              check=False)
    txt = (res.stderr or "").split("Summary:")[-1]

    def grab(pat):
        m = re.search(pat, txt)
        return float(m.group(1)) if m else None

    return {"integrated_lufs": grab(r"I:\s*(-?[\d.]+)\s*LUFS"), "lra": grab(r"LRA:\s*(-?[\d.]+)\s*LU"),
            "true_peak_dbtp": grab(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS")}


def loudnorm(src, out_wav, target_i: float = -14.0, target_tp: float = -1.0, target_lra: float = 11.0, sr: int = 48000):
    """Two-pass linear loudnorm (precise and transparent)."""
    res = run(["-hide_banner", "-nostats", "-i", str(src), "-af",
               f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json", "-f", "null", "-"], check=False)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr or "", re.S)
    if not m:
        run(["-y", "-v", "error", "-i", str(src), "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}",
             "-ar", str(sr), "-c:a", "pcm_s16le", str(out_wav)])
        return out_wav
    meas = json.loads(m.group(0))
    gain = target_i - float(meas["input_i"])
    # O loudnorm só fica linear se o pico depois do ganho couber no TP e o LRA couber no alvo; senão ele troca SOZINHO
    # pro modo dinâmico, que começa o arquivo com ganho baixo e sobe em rampa (os
    # primeiros segundos saem 10–14 dB abaixo do resto). Nesse caso: ganho fixo + limitador de pico (sem rampa).
    if float(meas["input_tp"]) + gain <= target_tp and float(meas["input_lra"]) <= target_lra:
        af = (f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:measured_I={meas['input_i']}:"
              f"measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:"
              f"offset={meas['target_offset']}:linear=true")
        run(["-y", "-v", "error", "-i", str(src), "-af", af, "-ar", str(sr), "-c:a", "pcm_s16le", str(out_wav)])
        return out_wav
    lim = 10 ** ((target_tp - 0.5) / 20)          # margem de 0,5 dB (o alimiter mede pico de amostra, não true peak)
    for _ in range(3):
        af = f"volume={gain:.2f}dB,alimiter=limit={lim:.4f}:attack=5:release=60:level=0:latency=1"
        run(["-y", "-v", "error", "-i", str(src), "-af", af, "-ar", str(sr), "-c:a", "pcm_s16le", str(out_wav)])
        chk = run(["-hide_banner", "-nostats", "-i", str(out_wav), "-af",
                   f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json", "-f", "null", "-"], check=False)
        mm = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", chk.stderr or "", re.S)
        if not mm:
            break
        err = target_i - float(json.loads(mm.group(0))["input_i"])
        if abs(err) <= 0.3:
            break
        gain += err
    log.info("loudnorm: ganho fixo %.2f dB + limitador (o modo linear não cabia: TP %s, LRA %s)", gain, meas["input_tp"],
             meas["input_lra"])
    return out_wav


# --------------------------------------------------------------------------- video QC helpers
def blackdetect(src, min_dur: float = 0.1, pix_th: float = 0.08) -> list[tuple[float, float]]:
    res = run(["-hide_banner", "-nostats", "-i", str(src), "-vf", f"blackdetect=d={min_dur}:pix_th={pix_th}", "-an",
               "-f", "null", "-"], check=False)
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)", res.stderr or "")]


def freezedetect(src, noise_db: float = -60, min_dur: float = 1.0) -> list[tuple[float, float]]:
    res = run(["-hide_banner", "-nostats", "-i", str(src), "-vf", f"freezedetect=n={noise_db}dB:d={min_dur}", "-an",
               "-f", "null", "-"], check=False)
    starts = [float(x) for x in re.findall(r"freeze_start:\s*([\d.]+)", res.stderr or "")]
    ends = [float(x) for x in re.findall(r"freeze_end:\s*([\d.]+)", res.stderr or "")]
    if len(ends) < len(starts):
        ends.append(probe(src)["duration"])
    return list(zip(starts, ends))


def scene_scores(src, workdir: Path, scale_w: int = 320) -> list[tuple[float, float]]:
    """Per-frame scene-change score (0-100) using the scdet filter."""
    out = Path(workdir) / "scd_scores.txt"
    fname = out.as_posix().replace(":", "\\:")
    run(["-hide_banner", "-nostats", "-i", str(src), "-an", "-vf",
         f"scale={scale_w}:-2,scdet=threshold=100,metadata=print:key=lavfi.scd.score:file='{fname}'",
         "-f", "null", "-"], check=False)
    if not out.exists():
        return []
    txt = out.read_text(encoding="utf-8", errors="replace")
    ts = [float(x) for x in re.findall(r"pts_time:([\d.]+)", txt)]
    sc = [float(x) for x in re.findall(r"lavfi\.scd\.score=([\d.]+)", txt)]
    return list(zip(ts, sc))


def decode_check(src) -> list[str]:
    """Full decode pass; returns error lines (empty list == clean)."""
    res = run(["-v", "error", "-i", str(src), "-f", "null", "-"], check=False)
    return [l for l in (res.stderr or "").splitlines() if l.strip()]
