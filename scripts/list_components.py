#!/usr/bin/env python
"""Gera references/components.md a partir do código (docstrings + props default de cada componente)."""
from _common import ROOT, parser  # noqa: E402

import json


def main():
    ap = parser(__doc__)
    ap.add_argument("--out", default=str(ROOT / "references" / "components.md"))
    a = ap.parse_args()
    import components
    from components.base import REGISTRY, RenderContext
    from engine.theme import load_theme
    th = load_theme("tech_motion")
    ctx = RenderContext(th, 1080, 1920, 30)
    by_module: dict[str, list] = {}
    for name, cls in sorted(REGISTRY.items()):
        if cls.name != name:
            continue
        aliases = sorted(n for n, c in REGISTRY.items() if c is cls and n != name)
        try:
            obj = cls.__new__(cls)
            obj.ctx, obj.theme, obj.scale = ctx, th, 1.0
            defaults = cls.defaults(obj)
        except Exception:
            defaults = {}
        by_module.setdefault(cls.__module__.split(".")[-1], []).append((name, cls, aliases, defaults))
    lines = ["# Catálogo de componentes de motion", "",
             "Gerado por `scripts/list_components.py`. Cada componente é usado num overlay do `edit_plan.json`:", "",
             "```json", '{"id": "ov_100", "component": "<nome>", "start": 3.2, "end": 5.0, "layer": 30,',
             ' "position": {"anchor": "middle"} | {"x": 0.47, "y": 0.4}, "scale": 1.0,',
             ' "animation": {"in": "blur_sharp", "out": "fade", "in_dur": 0.34, "ease": "smooth"},',
             ' "props": {...}, "reason": "por que este elemento existe"}', "```", "",
             "**Entradas** (`animation.in`): fade, rise, drop, slide_left, slide_right, scale, pop, blur_sharp, zoom_in/scale_blur, slam, wipe, none.  ",
             "**Saídas** (`animation.out`): fade, rise_out, fall, blur_out, scale_down, zoom_out, wipe, none.  ",
             "**Easings**: smooth (cubic-bezier .16,1,.3,1), swift, snappy, gentle, anticipate, expo_out, back_out, spring, … ou `cubic-bezier(a,b,c,d)`.  ",
             "**Camadas** sugeridas: 2–5 atmosfera (grid, partículas, glow) · 20–40 conteúdo · 42–45 acentos · 60 legendas · 80 HUD.", ""]
    for mod in ("text", "captions", "cards", "counters", "arrows", "highlights", "hud", "grid", "glow", "particles", "screen",
                "ui", "showcase", "hyperframes_clip", "engineering", "scene"):
        items = by_module.get(mod, [])
        if not items:
            continue
        lines += [f"## {mod}", ""]
        for name, cls, aliases, defaults in items:
            doc = (cls.__doc__ or "").strip().splitlines()[0] if cls.__doc__ else ""
            al = f" (aliases: {', '.join(aliases)})" if aliases else ""
            lines += [f"### `{name}`{al}", "", doc, "",
                      f"- entrada/saída padrão: `{cls.default_in}` / `{cls.default_out}` · âncora padrão: `{cls.default_anchor}`"
                      + (" · texto (checado na safe zone)" if cls.is_text else ""), ""]
            if defaults:
                lines += ["```json", json.dumps(defaults, ensure_ascii=False, default=str)[:900], "```", ""]
    out = ROOT / "references" / "components.md" if not a.out else a.out
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    print(out)


if __name__ == "__main__":
    main()
