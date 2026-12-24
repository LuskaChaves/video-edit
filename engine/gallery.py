"""Visual catalog of every registered component (docs + regression eyeballing), in 9:16 or 16:9."""
from __future__ import annotations

from pathlib import Path

from .paths import SKILL_ROOT

_A = SKILL_ROOT / "examples" / "test_input" / "assets"
SHOT = str(_A / "tela_projeto_civil3d_bueiro.png")
FOTOS = [str(_A / "fotos" / f"foto_trecho_{i}.jpg") for i in (1, 2, 3)]
DRONE = str(_A / "drone_rodovia_br000.mp4")
PDF = str(_A / "planta_drenagem.pdf")

DEMO_PROPS = {
    "kinetic_headline": {"words": [{"text": t, "start": 0.1 + i * 0.2, "end": 0.3 + i * 0.2, "highlight": t == "etapas"}
                                   for i, t in enumerate("São três etapas simples".split())]},
    "hero_word": {"text": "ABSURDO"}, "split_text": {"text": "DETALHE"}, "tracking_text": {"text": "ENGENHARIA"},
    "light_sweep_text": {"text": "E se eu te dissesse"}, "text_pop": {"text": "TEMPO ↑", "bg": "chip", "highlight": True},
    "typewriter": {"text": "calcula a vazão", "highlight": ["vazão"]}, "label": {"text": "MOTION / 001", "dot": True},
    "captions": {"groups": [{"start": 0, "end": 2, "words": [{"text": t, "start": 0.1 + i * 0.2, "end": 0.3 + i * 0.2,
                                                             "highlight": t == "horas"} for i, t in enumerate("isso demora horas".split())]}]},
    "hud_frame": {"scene": 3, "context": "prompt · 1 linha", "metric": "30 fps"}, "data_readout": {},
    "chapter_bar": {"chapters": [{"start": 0, "end": 1, "name": "grava"}, {"start": 1, "end": 3, "name": "plano"}]},
    "arrow": {"bend": 0.3}, "trend_arrow": {"value": "8h"},
    "underline": {"rect": [0.2, 0.4, 0.8, 0.45]}, "box_highlight": {"rect": [0.2, 0.4, 0.8, 0.5]},
    "bracket_focus": {"rect": [0.2, 0.4, 0.8, 0.5]}, "strike": {"rect": [0.2, 0.4, 0.8, 0.5]},
    "marker": {"rect": [0.2, 0.4, 0.8, 0.5]}, "circle_highlight": {"rect": [0.3, 0.4, 0.7, 0.5]},
    "hud_card": {"label": "etapa 01", "title": "Levantamento topográfico", "body": "Drone + GNSS RTK", "index": 1},
    "data_card": {"value": 87, "suffix": "%", "label": "economia", "spark": [1, 3, 2, 5, 4, 7], "delta": "+32%"},
    "steps": {"items": ["Levantar", "Projetar", "Executar"]},
    "prompt_box": {"text": "cria uma sequência cinematográfica", "highlight": ["cinematográfica"]},
    "chip": {"text": "Civil 3D"}, "cta": {"keyword": "DRENAGEM"}, "counter": {"value": 1250, "suffix": " m³", "label": "volume"},
    "progress_bar": {"value": 72, "label": "concluído"}, "circular_progress": {"value": 10, "max": 15, "center": "count", "suffix": "s"},
    "km_marker": {"direction": "SENTIDO NORTE"}, "road_section": {"bueiro": True}, "flow_arrows": {"label": "fluxo"},
    "profile_chart": {"stations": ["km 0", "km 1", "km 2"]},
    "custom": {"elements": [{"type": "card", "x": 1.2, "y": 0.45, "w": 0.3, "h": 0.06, "text": "#101",
                             "keys": [{"t": 0, "x": 1.2}, {"t": 0.5, "x": 0.5}]}, {"type": "arrow", "x": 0.2, "y": 0.6, "to": [0.8, 0.6]}]},
    # ---- software / interface
    "app_icons": {"items": ["Civil 3D", "AutoCAD", "QGIS", "Python", "Excel"], "highlight": 0, "highlight_t": 1.2},
    "logo_reveal": {"name": "python", "title": "Python", "subtitle": "automação de projeto", "orbit": ["qgis", "excel", "autocad"]},
    "terminal": {"title": "claude · ~/drenagem", "header": {"app": "claude", "name": "Claude Code", "subtitle": "~/drenagem"},
                 "lines": [{"t": 0.3, "kind": "prompt", "text": "calcula a vazão do bueiro do km 142"},
                           {"t": 0.6, "kind": "tool", "text": "Read(planta_drenagem.pdf · 3 pág.)"},
                           {"t": 0.8, "kind": "row", "cols": ["bacia", "2,4 km²"], "tags": [{"text": "área", "color": "info"}]},
                           {"t": 0.95, "kind": "row", "cols": ["chuva", "120 mm/h"], "tags": [{"text": "IDF", "color": "warning"}]},
                           {"t": 1.1, "kind": "chips", "chips": [{"text": "área × chuva"}, "=", {"text": "vazão", "color": "negative"}]},
                           {"t": 1.3, "kind": "ok", "text": "Q = 3,1 m³/s → BSTC 1,20 m"}]},
    "app_window": {"path": SHOT, "title": "Civil 3D — drenagem_km142.dwg", "app": "civil3d",
                   "cutouts": [{"t": 1.0, "region": [0.58, 0.45, 0.82, 0.62], "to": [0.5, 0.74], "scale": 1.8, "label": "bueiro"}]},
    "device": {"kind": "laptop", "path": SHOT}, "file_chip": {"name": "projeto_km142.dwg", "meta": "4,2 MB", "t_drop": 0.9},
    "chat_poll": {"question": "qual você usaria?", "options": ["Bueiro", "Galeria", "Sarjeta"], "select": 0, "select_t": 1.5},
    "stamp": {"text": "aprovado"}, "thumb_strip": {"path": DRONE, "n": 4, "labels": ["km 140", "km 141", "km 142", "km 143"]},
    "keyframe_track": {}, "end_card": {"handle": "@seu.perfil", "logo": "autocad"},
    # ---- project presentation
    "title_card": {"kicker": "BR-000 · km 142", "title": "Drenagem do trecho", "subtitle": "3 alternativas comparadas",
                   "watermark": "drenagem"},
    "section_title": {"number": "02", "title": "Alternativas", "subtitle": "custo, prazo e risco"},
    "media_showcase": {"path": FOTOS[1], "label": "trecho atual"},
    "callouts": {"path": SHOT, "items": [{"x": 0.62, "y": 0.52, "label": "Bueiro BSTC", "sub": "Ø 1,00 m"},
                                         {"x": 0.3, "y": 0.75, "label": "Talvegue"}], "start": 0.2},
    "compare_slider": {"before": FOTOS[0], "after": SHOT, "before_filter": "gray"},
    "option_cards": {"items": [{"name": "Bueiro simples", "tag": "A", "bullets": ["menor custo", "obra rápida"], "metric": "R$ 1,2 mi"},
                               {"name": "Bueiro duplo", "tag": "B", "bullets": ["folga hidráulica"], "metric": "R$ 1,8 mi"},
                               {"name": "Galeria", "tag": "C", "bullets": ["vida útil longa"], "metric": "R$ 2,9 mi"}],
                     "winner": 1, "winner_t": 1.3},
    "comparison_table": {"options": ["A", "B", "C"], "criteria": ["Custo", "Prazo", "Capacidade", "Manutenção"],
                         "scores": [[5, 4, 2], [5, 4, 2], [2, 4, 5], [3, 4, 4]], "row_stagger": 0.15},
    "pros_cons": {"pros": ["Menor custo", "Obra em 30 dias"], "cons": ["Pouca folga hidráulica"]},
    "gantt": {"phases": [{"name": "Projeto", "start": 0, "end": 2}, {"name": "Licença", "start": 1, "end": 3},
                         {"name": "Obra", "start": 3, "end": 7}], "today": 2.5},
    "kpi_row": {"items": [{"value": 3.1, "suffix": " m³/s", "label": "vazão"}, {"value": 30, "suffix": " dias", "label": "obra"}]},
    "bar_compare": {"items": [{"label": "Alternativa A", "value": 1.2}, {"label": "Alternativa B", "value": 1.8},
                              {"label": "Alternativa C", "value": 2.9}], "prefix": "R$ ", "suffix": " mi", "stagger": 0.1},
    "carousel": {"items": FOTOS + [SHOT], "labels": ["km 140", "km 141", "km 142", "projeto"], "interval": 0.8},
}
DEMO_T = {"terminal": 1.9, "app_window": 2.2, "option_cards": 2.2, "comparison_table": 2.4, "logo_reveal": 1.6,
          "app_icons": 1.8, "chat_poll": 2.4, "keyframe_track": 2.4, "gantt": 2.2, "callouts": 2.0, "carousel": 2.0}
SKIP = {"screen_focus", "media_card", "dxf_plot", "spotlight", "sparks", "light_sweep", "scan_line", "lens_flare",
        "hyperframes", "blender3d"}   # external renders (browser / Blender): see hyperframes_preview.py and engine/blender.py


def render_gallery(out: Path, style: str = "tech_motion", t: float = 1.7, cols: int | None = None, fmt: str = "vertical",
                   only: list[str] | None = None) -> str:
    from PIL import Image, ImageDraw
    import components  # noqa: F401
    from components.base import REGISTRY, RenderContext, create
    from .raster import Canvas, scene_background
    from .theme import load_theme
    th = load_theme(style, fmt=fmt)
    W, H = (540, 960) if th["format"]["height"] > th["format"]["width"] else (960, 540)
    tw, tht = (216, 384) if H > W else (384, 216)
    cols = cols or (8 if H > W else 5)
    ctx = RenderContext(th, W, H, 30)
    bg = scene_background(W, H, th)
    names = sorted({cls.name for cls in REGISTRY.values()} - SKIP)
    if only:
        names = [n for n in names if n in only]
    tiles = []
    for n in names:
        try:
            c = create({"id": n, "component": n, "start": 0, "end": 4, "props": DEMO_PROPS.get(n, {})}, ctx)
            cv = Canvas(bg.copy())
            c.render(cv, DEMO_T.get(n, t))
            im = Image.fromarray(cv.to_u8()).resize((tw, tht))
        except Exception as e:  # keep the catalog going
            im = Image.new("RGB", (tw, tht), (40, 0, 0))
            ImageDraw.Draw(im).text((6, 30), f"{type(e).__name__}: {e}"[:70], fill=(255, 120, 120))
        ImageDraw.Draw(im).text((6, 6), n, fill=(255, 230, 80))
        tiles.append(im)
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * tht), (8, 8, 8))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * tw, (i // cols) * tht))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)
    return str(out)
