#!/usr/bin/env python
"""Gera contact sheet do preview nos instantes narrativos (meio de cada segmento + entrada de cada motion) para revisão."""
from _common import add_project, parser, plan_dir, setup_logging  # noqa: E402

from pathlib import Path

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--file", default=None)
    ap.add_argument("--max", type=int, default=24)
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import pipeline as P
    d = plan_dir(a.project, a.variant)
    print(P.stage_review(d, Path(a.file) if a.file else None, a.max))
