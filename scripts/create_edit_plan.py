#!/usr/bin/env python
"""Cria edit_plan.json + EDIT_PLAN.md + captions.srt/.ass a partir da análise (cache) e do estilo/ritmo.

  python scripts/create_edit_plan.py -p projeto --style engineering --pacing fast
  python scripts/create_edit_plan.py -p projeto --set zoom_intensity=1.2 --set theme.colors.primary=#00FFA3
"""
from _common import add_project, parser, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--style", default=None)
    ap.add_argument("--pacing", choices=["calm", "normal", "fast", "aggressive"])
    ap.add_argument("--captions", dest="caption_mode")
    ap.add_argument("--layout", choices=["auto", "full", "split"])
    ap.add_argument("--hook", dest="hook_strategy", choices=["keep", "cold_open"])
    ap.add_argument("--target", dest="target_duration", type=float)
    ap.add_argument("--set", dest="sets", action="append", default=[])
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import pipeline as P
    from engine.schema import Parameters
    pr = P.Project(a.project)
    style = a.style or pr.meta.get("style", "tech_motion")
    params = P.build_params(Parameters(), pacing=a.pacing, caption_mode=a.caption_mode, layout=a.layout,
                            hook_strategy=a.hook_strategy, target_duration=a.target_duration)
    params, style, theme_over = P.resolve_variant(params, style, None, a.sets, None)
    P.stage_plan(a.project, style, params, theme_over or None)
    print((pr.dir / "EDIT_PLAN.md").read_text(encoding="utf-8")[:4000])
