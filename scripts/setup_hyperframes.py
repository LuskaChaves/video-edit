#!/usr/bin/env python
"""Instala / verifica o HyperFrames (motor HTML + GSAP) usado pela skill — fora da pasta da skill.

  python scripts/setup_hyperframes.py            # instala o que faltar e mostra o status
  python scripts/setup_hyperframes.py --check    # só mostra o status

Instala em %LOCALAPPDATA%/video-edit/ (ou VIDEO_SKILL_HF_HOME):
  hyperframes/  npm install das versões fixadas em hyperframes/package.json (hyperframes CLI + gsap)
  bin/          ffmpeg.exe + ffprobe.exe (o CLI exige os dois no PATH)
Telemetria do HyperFrames: desligada. Downloads (npm, navegador chrome-headless-shell, FFmpeg) só acontecem
quando faltam — e o Claude deve pedir permissão ao usuário antes de rodar este script numa máquina nova.
"""
from _common import ROOT, parser, setup_logging  # noqa: E402

import json
import shutil
import subprocess
import sys


def main():
    ap = parser(__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--ffmpeg-dir", default=None, help="pasta com ffmpeg.exe e ffprobe.exe (ex.: build portátil já baixado)")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import hyperframes as hf
    st = hf.status()
    if not a.check:
        home = hf.home()
        home.mkdir(parents=True, exist_ok=True)
        if not st["node"]:
            print("✘ Node.js 22+ não encontrado (https://nodejs.org) — instale e rode de novo.")
            return 1
        src_pkg = ROOT / "hyperframes" / "package.json"
        dst_pkg = home / "package.json"
        pkg_changed = not dst_pkg.exists() or dst_pkg.read_text(encoding="utf-8") != src_pkg.read_text(encoding="utf-8")
        if not st["cli"] or not st["gsap"] or pkg_changed:
            shutil.copy2(src_pkg, home / "package.json")
            print("· npm install (hyperframes + gsap)…")
            npm = "npm.cmd" if sys.platform.startswith("win") else "npm"
            subprocess.run([npm, "install", "--no-fund", "--no-audit"], cwd=str(home), env=hf.env(), check=True)
        if hf.cli():
            subprocess.run([str(hf.cli()), "telemetry", "disable"], env=hf.env(), capture_output=True, shell=sys.platform.startswith("win"))
            r = subprocess.run([str(hf.cli()), "browser", "path"], env=hf.env(), capture_output=True, text=True,
                               shell=sys.platform.startswith("win"))
            if "chrome-headless-shell" not in (r.stdout or ""):
                print("· baixando o navegador de render (chrome-headless-shell)…")
                subprocess.run([str(hf.cli()), "browser", "ensure", "--force"], env=hf.env(), shell=sys.platform.startswith("win"))
        bindir = hf.bin_dir()
        bindir.mkdir(parents=True, exist_ok=True)
        if a.ffmpeg_dir:
            from pathlib import Path
            for exe in ("ffmpeg.exe", "ffprobe.exe") if sys.platform.startswith("win") else ("ffmpeg", "ffprobe"):
                f = next(Path(a.ffmpeg_dir).rglob(exe), None)
                if f:
                    shutil.copy2(f, bindir / exe)
                    print(f"· {exe} ← {f}")
        st = hf.status()
    print(json.dumps(st, indent=1, ensure_ascii=False))
    if not st["ffprobe"]:
        print("✘ falta ffprobe: baixe um FFmpeg completo (ex.: gyan.dev ffmpeg-release-essentials.zip), descompacte e rode\n"
              "  python scripts/setup_hyperframes.py --ffmpeg-dir <pasta descompactada>")
    print("OK — HyperFrames pronto" if st["ready"] else "HyperFrames ainda não está pronto")
    return 0 if st["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
