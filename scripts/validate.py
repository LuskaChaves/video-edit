#!/usr/bin/env python
"""Validação automática do render (resolução, FPS, duração, áudio, loudness, frames pretos/congelados, safe zone, assets).

--fix corrige o que for possível (SFX faltantes, re-mix de áudio, reposiciona textos fora da safe zone no plano).
"""
from _common import add_project, parser, plan_dir, setup_logging  # noqa: E402

import sys
from pathlib import Path

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--quality", default="high", choices=["draft", "preview", "high", "final"])
    ap.add_argument("--file", default=None)
    ap.add_argument("--fix", action="store_true")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import pipeline as P
    d = plan_dir(a.project, a.variant)
    f = Path(a.file) if a.file else d / ("preview.mp4" if a.quality in ("draft", "preview") else "final.mp4")
    rep = P.stage_validate(d, f, a.quality, a.fix)
    for c in rep["checks"]:
        print(f"  {c['status']:5s}  {c['name']}: {c.get('detail', '')}")
    sys.exit(1 if rep["status"] == "fail" else 0)
