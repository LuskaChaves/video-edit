"""Human-readable reports: EDIT_PLAN.md (the approval gate) and VALIDATION.md."""
from __future__ import annotations

from .schema import EditPlan

ROLE_PT = {"hook": "GANCHO", "context": "CONTEXTO", "problem": "PROBLEMA", "explanation": "EXPLICAÇÃO",
           "example": "EXEMPLO", "proof": "PROVA", "result": "RESULTADO", "cta": "CTA"}


def _ts(t: float) -> str:
    m, s = divmod(max(0.0, t), 60)
    return f"{int(m):02d}:{s:05.2f}"


def _cut(s: str, n: int) -> str:
    s = (s or "").replace("|", "/").replace("\n", " ")
    return s if len(s) <= n else s[: n - 1] + "…"


def plan_markdown(plan: EditPlan) -> str:
    p = plan.parameters
    nar = plan.narrative or {}
    src_d = nar.get("source_duration") or 0
    if nar.get("mode") == "presentation":
        main = plan.sources.get("main")
        narr = ("voz-guia TTS" if main and str(main.path).endswith("narration_tts.wav") else
                ("sem narração (só música)" if main and not main.has_audio else f"gravada: `{main.path}`" if main else "—"))
        lines = [f"# EDIT PLAN — {plan.project} (apresentação)", "",
                 f"- **Roteiro:** `{nar.get('deck', '')}` — {nar.get('title', '')}",
                 f"- **Estilo:** `{plan.style}` · **Formato:** {plan.format.width}×{plan.format.height} ({plan.format.aspect}) @ {plan.format.fps:g} fps",
                 f"- **Duração:** **{plan.duration:.1f}s** em {len(plan.segments)} cenas · **Narração:** {narr}",
                 f"- **Legendas:** `{plan.captions.mode}` ({len(plan.captions.groups)} grupos) · **Música:** "
                 f"`{plan.audio.music.track if plan.audio.music.enabled else 'desligada'}`", ""]
        lines += ["## Cenas", "", "| # | início | fim | duração | tipo | fala |", "|---|---|---|---|---|---|"]
        for i, s in enumerate(nar.get("scenes") or [], 1):
            lines.append(f"| {i} | {_ts(s['start'])} | {_ts(s['end'])} | {s['end'] - s['start']:.1f}s | `{s['intent']}` | {_cut(s['text'], 80)} |")
        lines += [""]
        return _rest(plan, lines)
    lines = [f"# EDIT PLAN — {plan.project}", "",
             f"- **Estilo:** `{plan.style}` · **Formato:** {plan.format.width}×{plan.format.height} ({plan.format.aspect}) @ {plan.format.fps:g} fps",
             f"- **Duração:** bruto {src_d:.1f}s → final **{plan.duration:.1f}s** (removido {nar.get('removed_seconds', 0)}s de pausas/vícios/retakes)",
             f"- **Ritmo:** `{p.pacing}` · cortes ×{p.cut_intensity:g} · zoom ×{p.zoom_intensity:g} · texto ×{p.text_density:g} · SFX ×{p.sfx_density:g} · motion ×{p.motion_density:g}",
             f"- **Layout:** `{nar.get('layout', 'full')}` · **Legendas:** `{plan.captions.mode}` ({len(plan.captions.groups)} grupos) · **Hook:** `{p.hook_strategy}`",
             f"- **Semântica revisada por:** `{nar.get('semantic_reviewed_by', 'heuristic')}`", ""]
    struct = nar.get("structure") or []
    if struct:
        compact = []
        for r in struct:
            if not compact or compact[-1] != r:
                compact.append(r)
        lines += ["## Narrativa", "", " → ".join(ROLE_PT.get(r, r) for r in compact), ""]
    hook = nar.get("hook") or {}
    if hook:
        lines += [f"**Gancho:** “{_cut(hook.get('text', ''), 120)}”"]
        if hook.get("cold_open_suggestion"):
            lines += [f"> Sugestão: cold open com a frase `{hook['cold_open_suggestion']}` (use `--hook cold_open`)."]
        lines += [""]
    if nar.get("scenes"):
        lines += ["## Cenas de motion (intenção → visual)", "", "| início | fim | intenção | fala |", "|---|---|---|---|"]
        for s in nar["scenes"]:
            lines.append(f"| {_ts(s['start'])} | {_ts(s['end'])} | `{s['intent']}` | {_cut(s['text'], 80)} |")
        lines += [""]
    if nar.get("broll"):
        lines += ["## B-roll", ""] + [f"- {_ts(b['start'])} → `{b['asset']}` (score {b['score']})" for b in nar["broll"]] + [""]
    else:
        lines += ["## B-roll", "", "_Nenhum B-roll compatível — usando motion graphics (nada inventado)._", ""]
    return _rest(plan, lines)


def _rest(plan: EditPlan, lines: list[str]) -> str:
    lines += ["## Segmentos (cortes, câmera, transições)", "",
              "| # | início | fim | papel | visual | câmera | transição de entrada | fala | razão |", "|---|---|---|---|---|---|---|---|---|"]
    for i, s in enumerate(plan.segments, 1):
        tr = s.transition_in
        trs = "corte" if tr.type == "cut" else f"{tr.type} {tr.duration:.2f}s"
        zs = ""
        if s.camera:
            zz = [k.zoom for k in s.camera]
            zs = f"{s.action or ''} {int(min(zz) * 100)}→{int(max(zz) * 100)}%"
        lines.append(f"| {i} | {_ts(s.start)} | {_ts(s.end)} | {ROLE_PT.get(s.type, s.type)} | {s.visual} | {zs} | {trs} | "
                     f"{_cut(s.text, 50)} | {_cut(s.reason or '', 60)} |")
    lines += ["", "## Motion graphics / textos", "", "| id | componente | início | fim | camada | destaque | razão |",
              "|---|---|---|---|---|---|---|"]
    for o in plan.overlays:
        if o.component == "captions":
            lines.append(f"| {o.id} | captions | {_ts(o.start)} | {_ts(o.end)} | {o.layer} | — | {_cut(o.reason or '', 70)} |")
            continue
        hl = o.keyword or (o.props or {}).get("text") or ""
        lines.append(f"| {o.id} | `{o.component}` | {_ts(o.start)} | {_ts(o.end)} | {o.layer} | {_cut(str(hl), 20)} | {_cut(o.reason or '', 70)} |")
    a = plan.audio
    lines += ["", "## Sound design", "", f"Música: `{a.music.track if a.music.enabled else 'desligada'}` · pausas {a.music.gain_db:+g} dB · ducking {a.music.duck_db:+g} dB "
              f"(attack {a.music.attack}s / release {a.music.release}s) · loudness alvo {a.loudness_target} LUFS / {a.true_peak} dBTP", "",
              "| t | SFX | ganho | evento | razão |", "|---|---|---|---|---|"]
    for c in a.sfx:
        lines.append(f"| {_ts(c.t)} | {c.type} | {c.gain_db:+.0f} dB | {c.event or ''} | {_cut(c.reason or '', 60)} |")
    g = plan.grade
    lines += ["", "## Color grading", "", f"`{g.preset}` · exposição {g.exposure:+.2f} EV · WB {[round(x, 3) for x in g.wb]} · contraste {g.contrast} · "
              f"saturação {g.saturation} · vinheta {g.vignette} · grão {g.grain}", ""]
    if plan.notes:
        lines += ["## Notas do editor", ""] + [f"- {n}" for n in plan.notes] + [""]
    lines += ["---", "", "## ✅ Gate de aprovação", "", "**Aprovar o plano antes de renderizar?**", "",
              "1. Sim, renderizar preview", "2. Não, quero ajustar (diga o que mudar — o plano é editado, não refeito do zero)", ""]
    return "\n".join(lines)


def validation_markdown(rep: dict) -> str:
    icon = {"pass": "✅", "warn": "⚠️", "fail": "❌", "fixed": "🔧"}
    lines = [f"# VALIDAÇÃO — {rep.get('file', '')}", "", f"**Status geral:** {icon.get(rep['status'], '')} `{rep['status']}`", "",
             "| verificação | status | detalhe |", "|---|---|---|"]
    for c in rep["checks"]:
        lines.append(f"| {c['name']} | {icon.get(c['status'], '')} {c['status']} | {_cut(str(c.get('detail', '')), 110)} |")
    if rep.get("fixes"):
        lines += ["", "## Correções automáticas", ""] + [f"- {f}" for f in rep["fixes"]]
    return "\n".join(lines) + "\n"
