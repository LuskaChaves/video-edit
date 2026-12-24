#!/usr/bin/env python
"""/video-edit — orchestrator.

  python scripts/video_edit.py input.mp4 --style tech_motion            # ANALYZE + PLAN (pára no gate)
  python scripts/video_edit.py input.mp4 --stage preview                # + render preview + review + validate
  python scripts/video_edit.py --project input --stage final            # render final 1080x1920 + validate --fix
  python scripts/video_edit.py input.mp4 --stage all --yes              # tudo, sem gate (só se o usuário pedir)
  python scripts/video_edit.py input.mp4 --format landscape --fps 60    # 16:9 (YouTube/apresentação) a 60 fps

Estágios: analyze | plan (padrão: analyze+plan) | preview | final | all
"""
from _common import add_project, parser, plan_dir, setup_logging  # noqa: E402

import sys
from pathlib import Path


def main():
    ap = parser(__doc__)
    ap.add_argument("input", nargs="?", help="vídeo bruto")
    add_project(ap, required=False)
    ap.add_argument("--stage", default="plan", choices=["analyze", "plan", "preview", "final", "all"])
    ap.add_argument("--style", default=None, help="tech_motion | engineering | road_engineering | cinematic | corporate | high_retention")
    ap.add_argument("--pacing", choices=["calm", "normal", "fast", "aggressive"])
    ap.add_argument("--quality", default="high", choices=["high", "final"], help="qualidade do render final")
    ap.add_argument("--format", dest="format", default=None,
                    help="vertical (9:16, padrão) | landscape (16:9) | square (1:1) | portrait (4:5)")
    ap.add_argument("--fps", type=float, default=None, help="30 (padrão) ou 60 para movimento mais fluido")
    ap.add_argument("--assets", nargs="*", default=None, help="B-roll, fotos, screenshots, PDF, KMZ, DXF, música, código")
    ap.add_argument("--captions", dest="caption_mode", choices=["kinetic_phrase", "word_pop", "karaoke_box", "minimal", "none"])
    ap.add_argument("--layout", choices=["auto", "full", "split"])
    ap.add_argument("--hook", dest="hook_strategy", choices=["keep", "cold_open"])
    ap.add_argument("--target", dest="target_duration", type=float, help="duração alvo em segundos")
    ap.add_argument("--music", default=None, help="auto | none | caminho de arquivo")
    ap.add_argument("--primary", default=None, help="cor primária (ex.: #00FFA3)")
    ap.add_argument("--set", dest="sets", action="append", default=[], help="parâmetro=valor (ex.: zoom_intensity=1.2, theme.hud.enabled=false)")
    ap.add_argument("--language", default="pt")
    ap.add_argument("--whisper-model", default="auto", help="auto = melhor modelo já baixado (turbo > large-v3 > medium > small)")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--gpu", action="store_true", help="codifica o render final na placa NVIDIA (NVENC), liberando a CPU")
    ap.add_argument("--force", action="store_true", help="refaz a análise (ignora cache)")
    ap.add_argument("--yes", action="store_true", help="pula o gate de aprovação em --stage all")
    ap.add_argument("--config", default=None, help="YAML de projeto (ver examples/config.example.yaml)")
    a = ap.parse_args()
    cfg = {}
    if a.config:
        import yaml
        cfg = yaml.safe_load(open(a.config, encoding="utf-8")) or {}
        a.input = a.input or cfg.get("input")
        a.project = a.project or cfg.get("project")
        a.style = a.style or cfg.get("style")
        a.assets = a.assets if a.assets is not None else cfg.get("assets")
        if a.language == "pt" and cfg.get("language"):
            a.language = cfg["language"]
        if a.whisper_model == "auto" and cfg.get("whisper_model"):
            a.whisper_model = cfg["whisper_model"]
    setup_logging(a.verbose)
    if a.gpu:
        import os
        os.environ["VIDEO_SKILL_ENCODER"] = "nvenc"
    from engine import pipeline as P
    from engine.schema import Parameters, load_plan

    if not a.input and not a.project:
        ap.error("informe o vídeo de entrada ou --project")
    project = a.project or P.slug(Path(a.input).stem)
    pr = P.Project(project)
    style = a.style or pr.meta.get("style") or "tech_motion"
    need_analyze = a.stage in ("analyze", "all") or (a.input and (a.force or not (pr.analysis / "semantic.json").exists()))
    if a.stage in ("plan",) and a.input and not (pr.analysis / "semantic.json").exists():
        need_analyze = True
    if need_analyze:
        if not a.input and not pr.meta.get("input"):
            ap.error("vídeo de entrada necessário para ANALYZE")
        P.stage_analyze(a.input or pr.meta["input"], project, a.assets, style, a.language, a.whisper_model, a.device, a.force)
    if a.stage == "analyze":
        return
    if a.stage in ("plan", "all") or not pr.plan_path.exists():
        prev = load_plan(pr.plan_path) if pr.plan_path.exists() else None
        base = prev.parameters if prev else Parameters()
        if cfg.get("parameters"):
            base = P.build_params(base, **cfg["parameters"])
        over = {k: getattr(a, k) for k in ("pacing", "caption_mode", "layout", "hook_strategy", "target_duration", "format", "fps")}
        if over.get("format"):
            from engine.theme import normalize_format
            over["format"] = normalize_format(over["format"])
        if a.music == "none":
            over["music"] = False
        params = P.build_params(base, **over)
        theme_over = P.deep_merge(prev.theme_overrides if prev else {}, cfg.get("theme_overrides") or {})
        if a.primary:
            theme_over = P.deep_merge(theme_over, {"colors": {"primary": a.primary}})
        if a.music not in (None, "auto", "none"):
            theme_over.setdefault("music", {})["track"] = a.music
        if a.sets:
            params, style, extra = P.resolve_variant(params, style, None, a.sets, None)
            theme_over = P.deep_merge(theme_over, extra)
        P.stage_plan(project, style, params, theme_over or None)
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
            print(">> Correções aplicadas ao plano; renderizando novamente...")
            out = P.stage_render(d, a.quality, a.workers)
            P.stage_validate(d, out, a.quality, fix=False)
        print(f"\n>> FINAL: {out}")


if __name__ == "__main__":
    sys.exit(main())
