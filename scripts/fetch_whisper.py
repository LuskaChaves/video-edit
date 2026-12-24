#!/usr/bin/env python
"""Baixa um modelo do faster-whisper (Hugging Face, licença MIT, gratuito) — DOWNLOAD: só com permissão do usuário.

  python scripts/fetch_whisper.py --list
  python scripts/fetch_whisper.py large-v3-turbo        # ~1,6 GB, recomendado para PT-BR técnico

Depois de baixado, a engine usa sozinha o melhor modelo disponível (`--whisper-model auto`, padrão).
Custo: só disco + o download uma vez; roda local na GPU (sem API, sem cobrança).
"""
from _common import parser, setup_logging  # noqa: E402

import sys


def main():
    ap = parser(__doc__)
    ap.add_argument("model", nargs="?", default=None)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.analysis import WHISPER_MODELS, whisper_cache_dir, whisper_cached
    if a.list or not a.model:
        for m, i in WHISPER_MODELS.items():
            print(f"  {'✔' if whisper_cached(m) else '·'} {m:15s} {i['gb']:.1f} GB disco · ~{i['vram_gb']:.1f} GB VRAM · {i['note']}")
        print(f"  cache: {whisper_cache_dir()}")
        return 0
    if whisper_cached(a.model):
        print(f"{a.model} já está baixado.")
        return 0
    from faster_whisper import download_model
    path = download_model(a.model)
    print(f"ok: {a.model} -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
