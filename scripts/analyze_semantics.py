#!/usr/bin/env python
"""Análise semântica (papéis HOOK..CTA, palavras-chave, intenções visuais) -> semantic.json.

Imprime uma visão compacta para o diretor (Claude) revisar. Depois de editar semantic.json,
marque "reviewed_by": "claude" para que re-análises não sobrescrevam a revisão.
"""
from _common import add_project, parser, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    add_project(ap)
    ap.add_argument("--style", default=None)
    ap.add_argument("--force", action="store_true", help="recalcula mesmo se já revisado")
    a = ap.parse_args()
    setup_logging(a.verbose)
    import numpy as np
    from engine import semantic
    from engine.analysis import load_json, save_json, word_energy
    from engine.pipeline import Project
    from engine.theme import load_theme
    pr = Project(a.project)
    path = pr.analysis / "semantic.json"
    sem = load_json(path, {}) or {}
    if a.force or not sem:
        tr = load_json(pr.analysis / "transcript.json", {}) or {}
        au = load_json(pr.analysis / "audio.json", {}) or {}
        th = load_theme(a.style or pr.meta.get("style", "tech_motion"))
        en = word_energy(tr["words"], np.load(au["rms_file"])) if au.get("rms_file") and tr.get("words") else None
        lex = semantic.Lexicon(th.get("semantic", {}).get("extra_terms"), th.get("semantic", {}).get("domains"))
        sem = semantic.analyze(tr, lex, en)
        save_json(sem, path)
    print(f"revisado por: {sem.get('reviewed_by')} · tópicos: {sem.get('topics')} · domínios: {sem.get('domains')}")
    h = sem.get("hook") or {}
    print(f"hook: {h.get('phrase')} · cold open sugerido: {h.get('cold_open_suggestion')}\n")
    for p in sem.get("phrases", []):
        parts = []
        for i in p["intents"]:
            arg = i.get("n") or i.get("value") or i.get("object") or i.get("name") or ""
            parts.append(f"{i['type']}({arg})" if arg else i["type"])
        flag = " [RETAKE]" if p.get("is_retake") else ""
        print(f"{p['id']} {p['start']:6.2f}-{p['end']:6.2f} {p['role']:11s} kw={p['keywords']} intents=[{', '.join(parts)}]{flag}")
        print(f"      “{p['text']}”")
