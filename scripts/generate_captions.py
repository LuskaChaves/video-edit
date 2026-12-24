#!/usr/bin/env python
"""Exporta captions.srt e captions.ass (estilizado: karaoke, palavras-chave na cor primária, safe zone) a partir do plano."""
from _common import add_project, parser, plan_dir, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--mode", default=None, help="troca o modo visual das legendas no plano")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.pipeline import export_captions
    from engine.schema import load_plan, save_plan
    d = plan_dir(a.project, a.variant)
    plan = load_plan(d / "edit_plan.json")
    if a.mode:
        plan.captions.mode = a.mode
        save_plan(plan, d / "edit_plan.json")
    export_captions(plan, d)
    print(f"{len(plan.captions.groups)} grupos -> {d / 'captions.srt'} | {d / 'captions.ass'}")
