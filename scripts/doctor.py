#!/usr/bin/env python
"""Verifica o ambiente: FFmpeg, bibliotecas Python, GPU/CUDA para o Whisper, fontes, biblioteca de SFX."""
from _common import ROOT, parser, setup_logging  # noqa: E402

import importlib
import os
import platform
import shutil
import subprocess
import sys

PKGS = [("numpy", True), ("cv2", True), ("PIL", True), ("scipy", True), ("soundfile", True), ("yaml", True),
        ("pydantic", True), ("faster_whisper", True), ("librosa", False), ("pymupdf", False), ("ezdxf", False),
        ("imageio_ffmpeg", False), ("pytest", False)]


def main():
    ap = parser(__doc__)
    a = ap.parse_args()
    setup_logging(a.verbose)
    ok = True
    print(f"Python {sys.version.split()[0]} · {platform.system()} {platform.release()}")
    for mod, required in PKGS:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", getattr(m, "VERSION", ""))
            extra = ""
            if mod == "cv2" and not hasattr(m, "CascadeClassifier"):
                extra = "  ⚠ sem CascadeClassifier (instale opencv-python<5 para detecção de rosto)"
            print(f"  ✔ {mod:15s} {ver}{extra}")
        except Exception as e:
            print(f"  {'✘' if required else '·'} {mod:15s} {'FALTANDO (obrigatório)' if required else 'opcional ausente'}")
            ok &= not required
    from engine import paths
    try:
        ff = paths.ffmpeg_bin()
        v = subprocess.run([ff, "-version"], capture_output=True, text=True).stdout.splitlines()[0]
        enc = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
        print(f"  ✔ ffmpeg  {v[:60]} · libx264={'libx264' in enc} · nvenc={'h264_nvenc' in enc}")
        print(f"  {'✔' if paths.ffprobe_bin() else '·'} ffprobe {'ok' if paths.ffprobe_bin() else 'ausente (usa fallback via ffmpeg -i)'}")
        from engine import ffmpeg as _ffm
        print(f"  {'✔' if _ffm.has_zscale() else '·'} zscale (vídeo HDR de celular): "
              f"{'ok' if _ffm.has_zscale() else 'ausente: vídeo HDR sai com cor lavada (winget install Gyan.FFmpeg)'}")
    except Exception as e:
        print(f"  ✘ ffmpeg: {e}")
        ok = False
    try:
        import ctranslate2
        n = ctranslate2.get_cuda_device_count()
        libs = []
        if n and os.name == "nt":
            import ctypes
            paths.enable_cuda_dlls()
            for dll in ("cublas64_12.dll", "cudnn64_9.dll"):
                try:
                    ctypes.WinDLL(dll)
                    libs.append(dll)
                except OSError:
                    pass
        gpu_ok = n and (os.name != "nt" or len(libs) == 2)
        print(f"  {'✔' if gpu_ok else '·'} Whisper na GPU: {n} GPU(s), libs {', '.join(libs) or 'ausentes'}"
              f"{'' if gpu_ok else '  (pip install nvidia-cublas-cu12 nvidia-cudnn-cu12==9.* — senão usa CPU)'}")
    except Exception:
        pass
    try:
        from engine import blender as BL
        e = BL.exe()
        print(f"  {'✔' if e else '·'} Blender/Cycles (3D fotorrealista): " + (f"{BL.version()} em {e}" if e else
              "não instalado — python scripts/setup_blender.py --download 4.5.14 (~400 MB, peça permissão)"))
    except Exception:
        pass
    try:
        from engine.analysis import WHISPER_MODELS, resolve_whisper_model, whisper_cached
        have = [m for m in WHISPER_MODELS if whisper_cached(m)]
        best = resolve_whisper_model("auto")
        print(f"  {'✔' if best != 'small' else '·'} Whisper: usando '{best}' (baixados: {', '.join(have) or 'nenhum'})"
              + ("" if best != "small" else "  — para PT-BR técnico: python scripts/fetch_whisper.py large-v3-turbo (~1,6 GB, grátis)"))
    except Exception:
        pass
    from engine import ffmpeg as ffm
    print(f"  {'✔' if ffm.nvenc_available() else '·'} NVENC (render final na GPU com --gpu): "
          f"{'disponível' if ffm.nvenc_available() else 'indisponível — usa x264 na CPU'}")
    from engine.analysis import YUNET_MODEL
    print(f"  {'✔' if YUNET_MODEL.exists() else '·'} detector de rosto: {'YuNet' if YUNET_MODEL.exists() else 'Haar (coloque o modelo YuNet em assets/models)'}")
    from engine import hyperframes as hfm
    hs = hfm.status()
    missing = [k for k in ("cli", "gsap", "ffmpeg", "ffprobe", "node") if not hs.get(k)]
    print(f"  {'✔' if hs['ready'] else '·'} HyperFrames (peças HTML/GSAP): "
          f"{'v' + str(hs['version']) + ' pronto' if hs['ready'] else 'indisponível — falta ' + ', '.join(missing) + ' (scripts/setup_hyperframes.py)'}"
          f" · {len(hfm.list_templates())} templates")
    from engine import hf_blocks
    print(f"  ✔ blocos do catálogo HyperFrames: {len(hf_blocks.installed())} instalados de {len(hf_blocks.catalog())} "
          f"(python scripts/hf_blocks.py catalog | add <nome>)")
    from engine.logos import LOGOS_DIR
    n_logos = len(list(LOGOS_DIR.glob("*.svg"))) + len(list(LOGOS_DIR.glob("*.png"))) if LOGOS_DIR.exists() else 0
    print(f"  ✔ logos em assets/logos: {n_logos} (demais ferramentas viram tile com sigla; baixe com fetch_logos.py)")
    from engine import fonts
    from engine.theme import load_theme
    rep = fonts.report(load_theme("tech_motion"))
    for role, r in rep.items():
        mark = "✔" if not r["fallback_used"] else "·"
        print(f"  {mark} fonte {role:9s} {r['file'] or 'Pillow default'}{'  (fallback)' if r['fallback_used'] else ''}")
    from engine.sfx_synth import SFX
    miss = [k for k in SFX if not (paths.SFX_DIR / f"{k}.wav").exists()]
    if miss:
        from engine.sfx_synth import build_library
        build_library()
        print(f"  ✔ biblioteca de SFX gerada ({len(SFX)} sons)")
    else:
        print(f"  ✔ biblioteca de SFX ({len(SFX)} sons)")
    import components
    print(f"  ✔ {len(components.catalog())} componentes de motion registrados")
    print("\nOK" if ok else "\nPROBLEMAS ENCONTRADOS — instale: pip install -r requirements.txt")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
