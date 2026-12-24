#!/usr/bin/env python
"""Renderiza uma peça HyperFrames isolada (template, HTML seu ou bloco do catálogo) e gera uma folha de quadros.

  python scripts/hyperframes_preview.py title_reveal --var title="Drenagem do km 142" --var kicker="BR-000"
  python scripts/hyperframes_preview.py caminho/minha_cena.html --format landscape --duration 6
  python scripts/hyperframes_preview.py exploded-stack --var title="Estrutura do pavimento"   # bloco instalado
  python scripts/hyperframes_preview.py --list                     # templates e variáveis

Saída: a peça no cache + <skill>/output/_hyperframes/<nome>_<formato>_sheet.jpg (quadros já compostos no
formato, sobre o fundo do tema — o mesmo encaixe/cartão que a engine usa no vídeo).
Use antes de colocar a peça no plano: é o "render do trecho mais difícil" recomendado nos guias de produção.
"""
from _common import ROOT, parser, setup_logging  # noqa: E402

import json
import sys
from pathlib import Path


def parse_vars(pairs: list[str], vars_json: str | None) -> dict:
    variables = json.loads(open(vars_json, encoding="utf-8").read()) if vars_json else {}
    for kv in pairs:
        k, _, v = kv.partition("=")
        try:
            variables[k] = json.loads(v)
        except ValueError:
            variables[k] = v
    return variables


def contact_sheet(props: dict, W: int, H: int, fps: float, duration: float, theme: dict, name: str, fmt: str,
                  pos=(0.5, 0.5)) -> Path:
    """Frames of a prepared overlay (props with _file/_size…) composited like components/hyperframes_clip."""
    import numpy as np
    from PIL import Image, ImageDraw
    from components.hyperframes_clip import _RGBAReader
    from engine.raster import premult, rounded_rect_mask, scene_background
    bg = scene_background(W, H, theme).astype(np.float32) / 255
    w, h = props["_size"]
    card = ring = None
    if props.get("_card"):
        s = min(W, H) / 1080.0
        card = rounded_rect_mask(w, h, 26 * s)[..., None]
        c = theme["colors"]["primary"].lstrip("#")
        ring = premult(tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)), rounded_rect_mask(w, h, 26 * s, stroke=2.2 * s), 0.7)
    rate = float(props.get("_rate") or 1.0)
    rd = _RGBAReader(props["_file"], (w, h), fps, props.get("_crop"))
    want = [int(round(fps * duration * k / 8 * rate)) for k in range(8)]
    frames, last = [], None
    for k, target in enumerate(want):
        while rd.index < target:
            fr = rd.read()
            if fr is None:
                break
            last = fr
        if last is None:
            continue
        f = last.astype(np.float32) / 255
        if card is not None:
            f[..., 3:4] *= card
        f[..., :3] *= f[..., 3:4]
        if ring is not None:
            f = ring + f * (1 - ring[..., 3:4])
        comp = bg.copy()
        x0, y0 = int(round(pos[0] * W - w / 2)), int(round(pos[1] * H - h / 2))
        if props.get("_full"):
            x0 = y0 = 0
        cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        src = f[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
        comp[cy0:cy1, cx0:cx1] = comp[cy0:cy1, cx0:cx1] * (1 - src[..., 3:4]) + src[..., :3]
        frames.append((duration * k / 8, (np.clip(comp, 0, 1) * 255).astype(np.uint8)))
    rd.close()
    tw = 270 if H > W else 400
    th_ = int(tw * H / W)
    sheet = Image.new("RGB", (4 * tw, 2 * (th_ + 22)), (10, 10, 10))
    for i, (t, fr) in enumerate(frames[:8]):
        x, y = (i % 4) * tw, (i // 4) * (th_ + 22)
        sheet.paste(Image.fromarray(fr).resize((tw, th_)), (x, y + 22))
        ImageDraw.Draw(sheet).text((x + 6, y + 4), f"{t:.2f}s", fill=(255, 230, 80))
    od = paths.OUTPUT / "_hyperframes"
    od.mkdir(parents=True, exist_ok=True)
    p = od / f"{name}_{fmt}_sheet.jpg"
    sheet.save(p, quality=88)
    return p


def main():
    ap = parser(__doc__)
    ap.add_argument("source", nargs="?")
    ap.add_argument("--var", action="append", default=[], help="variável=valor (números viram número)")
    ap.add_argument("--vars-json", default=None)
    ap.add_argument("--config-json", default=None, help="bloco: JSON mesclado no CONFIG do bloco")
    ap.add_argument("--timing", default="native", help="bloco: native | stretch | fit")
    ap.add_argument("--fit", default="contain", help="bloco: contain | cover | width | height")
    ap.add_argument("--skin", default="accent", help="bloco: accent | full | off")
    ap.add_argument("--crop", default=None, help="bloco: x0,y0,x1,y1 (frações) — recorte mostrado")
    ap.add_argument("--css", default=None, help="bloco: CSS extra")
    ap.add_argument("--format", default="vertical")
    ap.add_argument("--style", default="tech_motion")
    ap.add_argument("--duration", type=float, default=None, help="padrão: 4 s (template) ou a duração nativa (bloco)")
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--scale", type=float, default=0.5, help="fração da resolução (0.5 = rápido)")
    ap.add_argument("--opaque", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import hf_blocks, hyperframes as hf
    if a.list:
        for t in hf.list_templates():
            vs = ", ".join(f"{v['id']}={v.get('default')!r}" for v in hf.template_variables(t))
            print(f"{t}\n    {vs}")
        blocks = hf_blocks.installed()
        if blocks:
            print("\nblocos do catálogo instalados (python scripts/hf_blocks.py info <nome>):")
            print("  " + ", ".join(b["name"] for b in blocks))
        return 0
    if not a.source:
        ap.error("informe o template, o .html ou o bloco")
    variables = parse_vars(a.var, a.vars_json)
    from engine.theme import load_theme
    th = load_theme(a.style, fmt=a.format)
    W = int(round(th["format"]["width"] * a.scale / 2) * 2)
    H = int(round(th["format"]["height"] * a.scale / 2) * 2)
    is_block = (a.source not in hf.list_templates() and not a.source.endswith(".html") and hf_blocks.available(a.source))
    if is_block:
        meta = hf_blocks.load_meta(a.source)
        dur = a.duration or float(meta["duration"])
        props = {"block": a.source, "variables": variables, "timing": a.timing, "fit": a.fit, "skin": a.skin,
                 "config": json.loads(open(a.config_json, encoding="utf-8").read()) if a.config_json else None,
                 "crop": [float(v) for v in a.crop.split(",")] if a.crop else None, "css": a.css}
        if a.opaque:
            props["alpha"] = False
        name = meta["name"]
    else:
        dur = a.duration or 4.0
        props = {"html" if a.source.endswith(".html") else "template": a.source, "variables": variables, "alpha": not a.opaque}
        name = Path(a.source).stem
    hf.prepare_overlay(props, dur, W, H, a.fps, th, "draft", print)
    print(f"peça: {props['_file']}")
    p = contact_sheet(props, W, H, a.fps, dur, th, name, a.format)
    print(f"folha: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
