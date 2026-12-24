#!/usr/bin/env python
"""Renderiza (mix de áudio + vídeo) — preview 720x1280 ou final 1080x1920 H.264. Exige edit_plan.json.

  python scripts/render.py -p projeto --quality preview
  python scripts/render.py -p projeto --quality final --workers 8
"""
from _common import add_project, parser, plan_dir, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--quality", default="preview", choices=["draft", "preview", "high", "final"])
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--no-review", action="store_true")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import pipeline as P
    d = plan_dir(a.project, a.variant)
    out = P.stage_render(d, a.quality, a.workers)
    if a.quality in ("draft", "preview") and not a.no_review:
        P.stage_review(d, out)
    print(out)
