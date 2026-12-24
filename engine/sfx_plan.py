"""Sound design planning: visual events -> SFX cues, thinned by priority, spacing and density.

Rules (references/sound_design.md):
* SFX follow *events that move*: transitions, hero entrances, UI elements appearing, counters
  finishing, typing, negation strikes, CTA. Never every word.
* Priority decides conflicts (impact > riser > whoosh > swish > pop > click > tick).
* `min_gap` and `max_per_10s` scale with density; calm pacing gets fewer, aggressive more.
"""
from __future__ import annotations

from engine.schema import Overlay, SfxCue, Segment

TRANSITION_SFX = {"whip": "whoosh", "zoom_blur": "whoosh", "directional_blur": "swish", "light_sweep": "swish",
                  "mask_wipe": "swish", "iris": "reverse", "tape_wipe": "whoosh", "flash": "hit", "glitch": "glitch"}


def _cue(t, typ, gains, event, reason, offset_db=0.0):
    return {"t": round(max(0.0, t), 3), "type": typ, "gain_db": gains.get(typ, -18) + offset_db, "event": event,
            "reason": reason}


def plan_sfx(segments: list[Segment], overlays: list[Overlay], theme: dict, density: float, duration: float,
             pacing: str = "normal") -> list[SfxCue]:
    cfg = theme.get("sfx", {})
    gains = cfg.get("gains_db", {})
    prio = cfg.get("priority", {})
    ev = cfg.get("events", {})
    cues = []
    prev_vis = None
    for sg in segments:
        tr = sg.transition_in
        entering = sg.visual != prev_vis
        prev_vis = sg.visual
        if tr and tr.type in TRANSITION_SFX:
            typ = TRANSITION_SFX[tr.type]
            lead = 0.12 if typ in ("whoosh", "swish") else 0.0
            cues.append(_cue(sg.start - tr.duration / 2 - lead, typ, gains, "transition", f"Transição {tr.type}"))
        elif sg.visual in ("motion", "split") and entering and (tr is None or tr.type == "cut"):
            cues.append(_cue(sg.start, ev.get("scene_in", "swish"), gains, "scene_in", "Entrada de motion scene"))
        if sg.action == "punch_in" and pacing in ("fast", "aggressive") and sg.intensity >= 0.55:
            cues.append(_cue(sg.start + 0.02, "hit", gains, "punch_in", "Punch-in de ênfase", -4))
    for ov in overlays:
        c, s, p = ov.component, ov.start, ov.props or {}
        if c == "hero_word":
            if pacing in ("fast", "aggressive") and s > 1.0:
                cues.append(_cue(s - 0.75, ev.get("pre_hero", "riser"), gains, "pre_hero", "Riser antecipa a hero word", -3))
            cues.append(_cue(s + 0.02, ev.get("hero_in", "impact"), gains, "hero_in", f"Hero word “{p.get('text', '')}”"))
        elif c == "cta":
            cues.append(_cue(s + 0.15, ev.get("cta", "chime"), gains, "cta", "CTA"))
            cues.append(_cue(s + 0.3, "bass_hit", gains, "cta", "Peso no CTA", -4))
        elif c in ("steps", "checklist", "card_row"):
            times = p.get("times") or [0.35 + i * (p.get("stagger", 0.45)) for i in range(len(p.get("items", [])) or 3)]
            for i, tt in enumerate(times):
                cues.append(_cue(s + tt, ev.get("ui_in", "click") if c != "card_row" else "pop", gains, "ui_in",
                                 f"{c}: item {i + 1} aparece"))
        elif c == "flow":
            n = len(p.get("nodes", [])) or 3
            st = p.get("stagger", 0.35)
            for i in range(n):
                cues.append(_cue(s + i * st, "click", gains, "ui_in", f"flow: nó {i + 1}"))
        elif c in ("counter", "data_card", "circular_progress", "progress_bar"):
            dur = p.get("count_dur", p.get("fill_dur", 1.1))
            cues.append(_cue(s + 0.1 + dur, ev.get("counter", "beep"), gains, "counter", f"{c} conclui"))
        elif c in ("prompt_box", "typewriter", "code_block"):
            cues.append(_cue(s + p.get("delay", 0.3), ev.get("typing", "typing"), gains, "typing", f"Digitação ({c})"))
        elif c == "strike":
            cues.append(_cue(s, ev.get("strike", "glitch"), gains, "strike", "Negação (risco)"))
        elif c in ("chip", "text_pop", "km_marker", "callout"):
            cues.append(_cue(s, "pop", gains, "ui_in", f"{c} aparece"))
        elif c in ("hud_card", "before_after", "spec_table"):
            cues.append(_cue(s, "click", gains, "ui_in", f"{c} aparece"))
        elif c in ("road_section", "map_route", "dxf_plot", "profile_chart", "layer_stack", "light_sweep_text"):
            cues.append(_cue(s, "swish", gains, "ui_in", f"{c} constrói"))
        elif c == "target":
            cues.append(_cue(s + 0.3, "beep", gains, "ui_in", "Mira trava no detalhe"))
        elif c == "app_icons":
            for i in range(min(5, len(p.get("items", [])) or 1)):
                cues.append(_cue(s + 0.05 + i * p.get("stagger", 0.11), "pop", gains, "ui_in", f"logo {i + 1} aparece", -2 if i else 0))
        elif c == "logo_reveal":
            lt0 = float(p.get("logo_t", 0.45))
            cues.append(_cue(s, "reverse", gains, "pre_hero", "Partículas convergem para o logo", -3))
            cues.append(_cue(s + lt0, ev.get("hero_in", "impact"), gains, "hero_in", f"Logo {p.get('name', '')}"))
        elif c == "terminal":
            for ln in p.get("lines", []) or []:
                ln = ln if isinstance(ln, dict) else {"text": ln}
                tt = float(ln.get("t", 0) if not isinstance(ln.get("t"), str) else 0)
                k = ln.get("kind", "text")
                if k == "prompt":
                    d = len(str(ln.get("text", ""))) / 38.0
                    cues.append(_cue(s + tt - d - 0.1, "typing", gains, "typing", "Prompt sendo digitado"))
                    cues.append(_cue(s + tt, "click", gains, "ui_in", "Prompt enviado"))
                elif k in ("tool", "ok", "question", "progress"):
                    cues.append(_cue(s + tt, "ui_tick" if k == "tool" else ("chime" if k == "ok" else "click"), gains, "ui_in", f"terminal: {k}"))
        elif c in ("app_window", "device", "media_showcase"):
            cues.append(_cue(s - 0.1, "whoosh", gains, "ui_in", f"{c} entra em 3D", -3))
            for cu in p.get("cutouts", []) or []:
                tt = cu.get("t", 1.0) if not isinstance(cu.get("t"), str) else 1.0
                cues.append(_cue(s + float(tt or 1.0), "swish", gains, "ui_in", "Recorte sai da janela"))
                cues.append(_cue(s + float(tt or 1.0) + 0.55, "pop", gains, "ui_in", "Recorte assenta", -3))
        elif c == "file_chip":
            cues.append(_cue(s + 0.1, "swish", gains, "ui_in", "Arquivo arrastado"))
            cues.append(_cue(s + float(p.get("t_drop", 0.9)), "pop", gains, "ui_in", "Arquivo solto"))
        elif c == "chat_poll":
            cues.append(_cue(s, "pop", gains, "ui_in", "Balão de chat"))
            if p.get("select") is not None:
                cues.append(_cue(s + float(p.get("select_t", 1.8) or 1.8), "chime", gains, "ui_in", "Resposta escolhida", -3))
        elif c == "stamp":
            cues.append(_cue(s + 0.18, "impact", gains, "hero_in", f"Carimbo “{p.get('text', '')}”", -2))
        elif c in ("end_card",):
            cues.append(_cue(s + 0.1, ev.get("cta", "chime"), gains, "cta", "Card final"))
            cues.append(_cue(s + 0.8, "pop", gains, "ui_in", "Botão seguir", -2))
        elif c in ("title_card", "section_title", "scene_heading"):
            cues.append(_cue(s + 0.2, "swish" if c == "scene_heading" else "whoosh", gains, "ui_in", f"{c}", -4 if c == "scene_heading" else 0))
            if c == "section_title":
                cues.append(_cue(s + 0.25, "bass_hit", gains, "ui_in", "Peso na abertura do capítulo", -4))
        elif c == "option_cards":
            n = len(p.get("items", [])) or 3
            for i in range(n):
                cues.append(_cue(s + 0.1 + i * p.get("stagger", 0.18), "swish", gains, "ui_in", f"Alternativa {i + 1}", -4))
            if p.get("winner") is not None:
                wt = p.get("winner_t")
                wt = float(wt) if isinstance(wt, (int, float)) else 0.6 + n * 0.18 + 0.9
                cues.append(_cue(s + wt, "chime", gains, "hero_in", "Alternativa recomendada"))
        elif c in ("comparison_table", "bar_compare", "kpi_row", "gantt", "pros_cons", "callouts", "keyframe_track", "thumb_strip"):
            n = len(p.get("criteria") or p.get("items") or p.get("phases") or (p.get("pros", []) + p.get("cons", [])) or []) or 3
            st = p.get("row_stagger", p.get("stagger", 0.25))
            for i in range(min(n, 6)):
                cues.append(_cue(s + 0.35 + i * st, "ui_tick" if c != "callouts" else "pop", gains, "ui_in", f"{c}: item {i + 1}", -2))
            if c in ("comparison_table", "kpi_row", "bar_compare"):
                cues.append(_cue(s + 0.35 + n * st + 0.6, ev.get("counter", "beep"), gains, "counter", f"{c} conclui"))
        elif c == "compare_slider":
            cues.append(_cue(s + 0.6, "swish", gains, "ui_in", "Divisor antes/depois"))
        elif c == "carousel":
            iv = float(p.get("interval", 1.6))
            for k in range(1, len(p.get("items", []) or [])):
                cues.append(_cue(s + k * iv - 0.2, "swish", gains, "ui_in", "Galeria avança", -3))
        elif c in ("hyperframes", "html", "hf", "html_clip", "hyperframes_clip"):
            tpl = str(p.get("template") or "")
            var = p.get("variables") or {}
            tags = set()
            if p.get("block"):
                try:
                    from .hf_blocks import load_meta
                    tags = set(load_meta(p["block"]).get("tags", []))
                except (OSError, ValueError):
                    tags = set()
            if p.get("block"):   # catalog block: generic cues by kind (its internal timing is not known to the engine)
                if tags & {"transition", "3d-motion", "title-card", "logo", "branding", "intro", "outro"}:
                    cues.append(_cue(s, "whoosh", gains, "ui_in", f"Bloco {p['block']} entra", -2))
                elif tags & {"data", "chart", "data-viz", "stat", "diagram", "flowchart", "list", "ranking", "graph"}:
                    cues.append(_cue(s + 0.05, "swish", gains, "ui_in", f"Bloco {p['block']} entra", -3))
                    for i in range(4):
                        cues.append(_cue(s + 0.7 + i * 0.4, "ui_tick", gains, "ui_in", f"{p['block']}: elemento {i + 1}", -5))
                else:
                    cues.append(_cue(s + 0.05, "swish", gains, "ui_in", f"Bloco {p['block']} entra", -3))
            elif tpl == "logo_sting":
                cues.append(_cue(s, "reverse", gains, "pre_hero", "Partículas convergem (HyperFrames)", -3))
                cues.append(_cue(s + 1.55, ev.get("hero_in", "impact"), gains, "hero_in", "Marca se forma (HyperFrames)"))
            elif tpl == "kpi_odometer":
                cues.append(_cue(s + 0.05, "swish", gains, "ui_in", "Card do número entra", -3))
                cues.append(_cue(s + 1.7, ev.get("counter", "beep"), gains, "counter", "Odômetro trava no valor"))
            elif tpl == "cards_3d":
                for i in range(len(str(var.get("items", "")).split("|"))):
                    cues.append(_cue(s + 0.15 + i * 0.16, "swish", gains, "ui_in", f"Card 3D {i + 1}", -4))
                ht = var.get("highlight_at")
                if isinstance(ht, (int, float)) and ht >= 0:
                    cues.append(_cue(s + ht, "chime", gains, "hero_in", "Card recomendado sobe"))
            elif tpl == "code_typing":
                cues.append(_cue(s + 0.5, ev.get("typing", "typing"), gains, "typing", "Código digitando (HyperFrames)"))
            elif tpl in ("title_reveal", "lower_third"):
                cues.append(_cue(s + 0.25, "whoosh" if tpl == "title_reveal" else "swish", gains, "ui_in", f"{tpl} (HyperFrames)", -2))
            else:
                cues.append(_cue(s, "swish", gains, "ui_in", "Peça HyperFrames entra", -3))
        elif c == "captions" and density >= 1.25:
            for g in p.get("groups", []):
                for w in g.get("words", []):
                    if w.get("highlight"):
                        cues.append(_cue(w["start"], ev.get("keyword", "pop"), gains, "keyword", f"Palavra-chave “{w['text']}”", -4))
    # thinning
    min_gap = float(cfg.get("min_gap", 0.3)) / max(0.4, density) ** 0.5
    cap = float(cfg.get("max_per_10s", 9)) * density
    cues.sort(key=lambda c: (-prio.get(c["type"], 1), c["t"]))
    accepted = []
    for c in cues:
        if c["t"] >= duration - 0.05:
            continue
        if any(abs(c["t"] - a["t"]) < min_gap and not (c["type"] == "typing" or a["type"] == "typing") for a in accepted):
            continue
        if sum(1 for a in accepted if abs(a["t"] - c["t"]) < 5.0) >= cap:
            continue
        accepted.append(c)
    accepted.sort(key=lambda c: c["t"])
    return [SfxCue(**c) for c in accepted]
