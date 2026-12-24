#!/usr/bin/env python
"""Detecta cortes/mudanças de cena (FFmpeg scdet com limiar adaptativo)."""
from _common import add_project, parser, setup_logging  # noqa: E402

from pathlib import Path

if __name__ == "__main__":
    ap = parser(__doc__)
    ap.add_argument("input")
    add_project(ap, required=False)
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.analysis import detect_scenes
    from engine.pipeline import Project, slug
    pr = Project(a.project or slug(Path(a.input).stem))
    r = detect_scenes(a.input, pr.analysis, pr.tmp)
    print(f"{len(r['cuts'])} cortes · plano médio {r.get('mean_shot', 0)}s · cortes: {r['cuts'][:40]}")
