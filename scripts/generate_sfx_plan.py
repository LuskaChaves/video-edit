#!/usr/bin/env python
"""Recalcula os cues de SFX do plano (após edições em overlays/transições) e garante a biblioteca de SFX."""
from _common import add_project, parser, plan_dir, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--density", type=float, default=None)
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.report import plan_markdown
    from engine.schema import load_plan, save_plan
    from engine.sfx_plan import plan_sfx
    from engine.sfx_synth import build_library
    from engine.theme import theme_for_plan
    d = plan_dir(a.project, a.variant)
    plan = load_plan(d / "edit_plan.json")
    th = theme_for_plan(plan)
    dens = a.density or th["pacing"]["levels"][plan.parameters.pacing]["sfx_density"] * plan.parameters.sfx_density
    plan.audio.sfx = plan_sfx(plan.segments, plan.overlays, th, dens, plan.duration, plan.parameters.pacing)
    save_plan(plan, d / "edit_plan.json")
    (d / "EDIT_PLAN.md").write_text(plan_markdown(plan), encoding="utf-8")
    build_library()
    for c in plan.audio.sfx:
        print(f"{c.t:7.2f}  {c.type:9s} {c.gain_db:+.0f} dB  {c.reason}")
