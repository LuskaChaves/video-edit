#!/usr/bin/env python
"""Instala o Blender portátil para as cenas fotorrealistas (Cycles) — DOWNLOAD só com permissão do usuário.

  python scripts/setup_blender.py --check
  python scripts/setup_blender.py --zip <blender-4.5.x-windows-x64.zip>      # já baixado (confira o .sha256 oficial)
  python scripts/setup_blender.py --download 4.5.14                          # baixa de download.blender.org + confere SHA-256

Destino: %LOCALAPPDATA%/Programs/video-edit/blender/blender-<versão>-windows-x64/ (fora da pasta da skill). ~400 MB zip, ~1,2 GB instalado.
"""
from _common import parser, setup_logging  # noqa: E402

import hashlib
import sys
import urllib.request
import zipfile
from pathlib import Path


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = parser(__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--zip", default=None)
    ap.add_argument("--download", default=None, metavar="VERSAO")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import blender as B
    if a.check or not (a.zip or a.download):
        e = B.exe()
        print(f"Blender: {e} (versão {B.version()})" if e else "Blender: não instalado")
        return 0 if e else 1
    dest = B.base()
    dest.mkdir(parents=True, exist_ok=True)
    if a.download:
        v = a.download
        major = ".".join(v.split(".")[:2])
        url = f"https://download.blender.org/release/Blender{major}/blender-{v}-windows-x64.zip"
        dl = dest / "_download"
        dl.mkdir(parents=True, exist_ok=True)
        zp = dl / Path(url).name
        print(f"baixando {url} ...")
        urllib.request.urlretrieve(url, zp)
        sums = urllib.request.urlopen(f"https://download.blender.org/release/Blender{major}/blender-{v}.sha256").read().decode()
        want = next(line.split()[0] for line in sums.splitlines() if zp.name in line)
        if sha256(zp) != want:
            sys.exit("SHA-256 não confere — arquivo descartado")
        a.zip = str(zp)
    zp = Path(a.zip)
    with zipfile.ZipFile(zp) as z:
        top = z.namelist()[0].split("/")[0]
        if (dest / top / "blender.exe").exists():
            print(f"já instalado: {dest / top}")
        else:
            print(f"extraindo {zp.name} -> {dest} ...")
            z.extractall(dest)
    print(f"ok: {B.exe()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
