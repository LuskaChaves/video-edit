#!/usr/bin/env python
"""Cria uma variante do mesmo vídeo SEM refazer a análise: altera parâmetros e replaneja.

  python scripts/variant.py -p projeto --preset aggressive
  python scripts/variant.py -p projeto --name v2 --delta cuts=+30% --delta zoom=+20% --delta text=+15% --delta sfx=+10%
  python scripts/variant.py -p projeto --preset institutional --render preview
  python scripts/variant.py -p projeto --preset landscape --set fps=60     # mesma edição em 16:9 a 60 fps
Presets: aggressive | clean | institutional | calm | fast | high_retention | landscape | square | portrait | fps60
"""
from _common import add_project, parser, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--preset", default=None)
    ap.add_argument("--name", default=None)
    ap.add_argument("--set", dest="sets", action="append", default=[])
    ap.add_argument("--delta", dest="deltas", action="append", default=[])
    ap.add_argument("--render", choices=["none", "preview", "final"], default="none")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import pipeline as P
    name = a.name or a.preset or "variant"
    plan, out = P.stage_variant(a.project, name, a.preset, a.sets, a.deltas)
    print(f"plano: {out / 'edit_plan.json'}")
    if a.render != "none":
        q = "preview" if a.render == "preview" else "high"
        f = P.stage_render(out, q)
        if q == "preview":
            P.stage_review(out, f)
        P.stage_validate(out, f, q, fix=True)
