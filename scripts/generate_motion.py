#!/usr/bin/env python
"""Renderiza quadros estáticos do plano (sem encode) para conferir motion graphics rapidamente.

  python scripts/generate_motion.py -p projeto                 # um quadro por overlay
  python scripts/generate_motion.py -p projeto --at 3.2 7.5     # tempos específicos
  python scripts/generate_motion.py --gallery                   # catálogo visual de todos os componentes (9:16)
  python scripts/generate_motion.py --gallery --format landscape  # idem em 16:9
"""
from _common import ROOT, add_project, parser, plan_dir, setup_logging  # noqa: E402

SKIP = ("captions", "hud_frame", "perspective_grid", "particle_field", "glow_orb")

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap, required=False)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--at", nargs="*", type=float, default=None)
    ap.add_argument("--quality", default="preview")
    ap.add_argument("--gallery", action="store_true")
    ap.add_argument("--format", default="vertical")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from PIL import Image
    if a.gallery:
        from engine.gallery import render_gallery
        from engine.theme import normalize_format
        fmt = normalize_format(a.format)
        name = "component_gallery.jpg" if fmt == "vertical" else f"component_gallery_{fmt}.jpg"
        print(render_gallery(ROOT / "references" / name, fmt=fmt))
    else:
        if not a.project:
            ap.error("--project é obrigatório (ou use --gallery)")
        from engine.analysis import contact_sheet
        from engine.compositor import Compositor
        from engine.schema import load_plan
        from engine.timeline import compose
        d = plan_dir(a.project, a.variant)
        plan = load_plan(d / "edit_plan.json")
        tl = compose(plan, a.quality)
        comp = Compositor(tl)
        times = a.at or sorted({round(o.start + min(0.9, (o.end - o.start) * 0.5), 2) for o in plan.overlays
                                if o.component not in SKIP})[:24]
        outd = d / "motion_frames"
        outd.mkdir(exist_ok=True)
        frames = []
        for t in times:
            fr = comp.frame(int(t * tl["render"]["fps"]))
            Image.fromarray(fr).save(outd / f"t_{t:07.2f}.png")
            frames.append((t, fr, ""))
        comp.pool.close()
        print(contact_sheet(frames, outd / "motion_sheet.jpg", cols=6, tile_w=270))
