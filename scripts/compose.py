#!/usr/bin/env python
"""Resolve o plano em timeline.json (frames, tema resolvido, ordem de camadas) — o que o compositor consome."""
from _common import add_project, parser, plan_dir, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--quality", default="preview", choices=["draft", "preview", "high", "final"])
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.schema import load_plan
    from engine.timeline import compose, save_timeline
    d = plan_dir(a.project, a.variant)
    tl = compose(load_plan(d / "edit_plan.json"), a.quality)
    name = "timeline.json" if a.quality in ("draft", "preview") else f"timeline_{a.quality}.json"
    save_timeline(tl, d / name)
    print(f"{tl['n_frames']} frames @ {tl['render']['width']}x{tl['render']['height']} · {len(tl['segments'])} segmentos · "
          f"{len(tl['overlays'])} overlays -> {d / name}")
