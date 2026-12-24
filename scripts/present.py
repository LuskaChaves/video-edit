#!/usr/bin/env python
"""Apresentações em vídeo (projetos, alternativas de solução, produtos) a partir de um roteiro deck.yaml.

  python scripts/present.py deck.yaml                                   # PLAN (pára no gate de aprovação)
  python scripts/present.py deck.yaml --stage preview                   # + preview 720p/30 + review + validação
  python scripts/present.py --project deck --stage final                # final (resolução cheia, fps do deck)
  python scripts/present.py deck.yaml --format vertical --project deck_reel   # mesma apresentação em 9:16
  python scripts/present.py deck.yaml --fps 60 --narration minha_voz.wav     # 60 fps + narração gravada

O roteiro (ver examples/deck.example.yaml) lista cenas: title, section, media, device, window, callouts,
compare, alternatives, matrix, bars, kpis, schedule, pros_cons, map, profile, logos, terminal, steps,
flow, statement, gallery, end — cada uma com `say:` (fala) e os dados que a cena mostra.
"""
from _common import parser, plan_dir, setup_logging  # noqa: E402

import sys
from pathlib import Path


def main():
    ap = parser(__doc__)
    ap.add_argument("deck", nargs="?", help="roteiro deck.yaml")
    ap.add_argument("--project", "-p", default=None)
    ap.add_argument("--stage", default="plan", choices=["plan", "preview", "final", "all"])
    ap.add_argument("--format", default=None, help="landscape (16:9, padrão do deck) | vertical | square | portrait")
    ap.add_argument("--fps", type=float, default=None, help="30 ou 60")
    ap.add_argument("--style", default=None)
    ap.add_argument("--narration", default=None, help="tts | none | caminho da sua narração (wav/mp3/m4a/mp4)")
    ap.add_argument("--music", default=None, help="auto | none | caminho")
    ap.add_argument("--captions", default=None, help="auto | true | false | kinetic_phrase | minimal | karaoke_box")
    ap.add_argument("--primary", default=None, help="cor primária (ex.: #00B4FF)")
    ap.add_argument("--quality", default="high", choices=["high", "final"])
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--gpu", action="store_true", help="codifica o render final na placa NVIDIA (NVENC), liberando a CPU")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    setup_logging(a.verbose)
    if a.gpu:
        import os
        os.environ["VIDEO_SKILL_ENCODER"] = "nvenc"
    from engine import pipeline as P
    from engine.schema import Parameters
    from engine.theme import normalize_format

    if not a.deck and not a.project:
        ap.error("informe o deck.yaml ou --project")
    project = a.project or P.slug(Path(a.deck).stem)
    pr = P.Project(project)
    deck = a.deck or pr.meta.get("deck")
    if a.stage in ("plan", "all") or not pr.plan_path.exists():
        over = {}
        for k in ("narration", "music", "style"):
            v = getattr(a, k)
            if v is not None:
                over[k] = v
        if a.captions is not None:
            over["captions"] = {"true": True, "false": False}.get(a.captions.lower(), a.captions)
        params = Parameters(format=normalize_format(a.format) if a.format else None, fps=a.fps)
        theme_over = {"colors": {"primary": a.primary}} if a.primary else None
        P.stage_present(deck, project, params, theme_over, over)
        print(f"\n>> Revise {pr.dir / 'EDIT_PLAN.md'} — gate de aprovação antes do render.")
        if a.stage == "plan" or (a.stage == "all" and not a.yes):
            return
    d = plan_dir(project)
    if a.stage in ("preview", "all"):
        out = P.stage_render(d, "preview", a.workers)
        P.stage_review(d, out)
        P.stage_validate(d, out, "preview", fix=True)
        if a.stage == "preview":
            return
    if a.stage in ("final", "all"):
        out = P.stage_render(d, a.quality, a.workers)
        rep = P.stage_validate(d, out, a.quality, fix=True)
        if rep.get("needs_rerender"):
            out = P.stage_render(d, a.quality, a.workers)
            P.stage_validate(d, out, a.quality, fix=False)
        print(f"\n>> FINAL: {out}")


if __name__ == "__main__":
    sys.exit(main())
