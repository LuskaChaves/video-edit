"""Filesystem layout and external binary resolution."""
from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
ASSETS = SKILL_ROOT / "assets"
FONTS_DIR = ASSETS / "fonts"
SFX_DIR = ASSETS / "sfx"
MUSIC_DIR = ASSETS / "music"
TEMPLATES = SKILL_ROOT / "templates"
REFERENCES = SKILL_ROOT / "references"
# pasta dos projetos e dos vídeos prontos: VIDEO_EDIT_OUTPUT (ou VIDEO_SKILL_OUTPUT), senão <skill>/output
OUTPUT = Path(os.environ.get("VIDEO_EDIT_OUTPUT") or os.environ.get("VIDEO_SKILL_OUTPUT") or SKILL_ROOT / "output")
OUTPUT = OUTPUT.expanduser().resolve()
TEMP = Path(os.environ.get("VIDEO_SKILL_TEMP", SKILL_ROOT / "temp"))
THEME_FILE = SKILL_ROOT / "theme.yaml"


@lru_cache(maxsize=1)
def ffmpeg_bin() -> str:
    """Locate ffmpeg: env override -> PATH -> imageio-ffmpeg bundled binary -> WinGet links."""
    for env in ("VIDEO_SKILL_FFMPEG", "FFMPEG_BINARY"):
        p = os.environ.get(env)
        if p and Path(p).exists():
            return p
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    if links.exists():
        return str(links)
    raise RuntimeError(
        "FFmpeg not found. Install it (winget install Gyan.FFmpeg | brew install ffmpeg | apt install ffmpeg) "
        "or `pip install imageio-ffmpeg`."
    )


@lru_cache(maxsize=1)
def ffprobe_bin() -> str | None:
    """ffprobe is optional: probing falls back to parsing `ffmpeg -i`."""
    p = os.environ.get("VIDEO_SKILL_FFPROBE")
    if p and Path(p).exists():
        return p
    found = shutil.which("ffprobe")
    if found:
        return found
    sibling = Path(ffmpeg_bin()).with_name("ffprobe" + Path(ffmpeg_bin()).suffix)
    return str(sibling) if sibling.exists() else None


_CUDA_READY: bool | None = None


def enable_cuda_dlls() -> bool:
    """Expose pip-installed NVIDIA runtimes (nvidia-cublas-cu12, nvidia-cudnn-cu12) to ctranslate2 on Windows.

    Those wheels put DLLs under site-packages/nvidia/<lib>/bin, which is not on the DLL search path.
    Returns True when at least one NVIDIA bin folder was registered (or on non-Windows systems).
    """
    global _CUDA_READY
    if _CUDA_READY is not None:
        return _CUDA_READY
    _CUDA_READY = False
    if os.name != "nt":
        _CUDA_READY = True
        return True
    try:
        import nvidia  # namespace package from the nvidia-* wheels
    except ImportError:
        return False
    bins = [b for root in getattr(nvidia, "__path__", []) for b in Path(root).glob("*/bin") if b.is_dir()]
    for b in bins:
        try:
            os.add_dll_directory(str(b))
        except OSError:
            continue
        os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")
        _CUDA_READY = True
    return _CUDA_READY


def project_dir(project: str) -> Path:
    d = OUTPUT / project
    d.mkdir(parents=True, exist_ok=True)
    (d / "analysis").mkdir(exist_ok=True)
    return d


def temp_dir(project: str) -> Path:
    d = TEMP / project
    d.mkdir(parents=True, exist_ok=True)
    return d
