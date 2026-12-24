#!/usr/bin/env python
"""Blocos do catálogo HyperFrames (HeyGen) no roteiro: procurar, instalar, inspecionar, testar, adaptar.

  python scripts/hf_blocks.py catalog                      # todos os blocos (snapshot local, offline)
  python scripts/hf_blocks.py catalog mapa --tag data      # busca por palavras / tag
  python scripts/hf_blocks.py catalog --refresh            # atualiza o snapshot pelo CLI do HyperFrames (internet)
  python scripts/hf_blocks.py add exploded-stack flowchart # BAIXA os blocos (GitHub da HeyGen + CDN) — pergunte antes
  python scripts/hf_blocks.py list                         # instalados
  python scripts/hf_blocks.py info mk-specs-list           # variáveis, chaves do CONFIG, tamanho, duração
  python scripts/hf_blocks.py preview exploded-stack --format landscape --var title="Estrutura do pavimento"
  python scripts/hf_blocks.py fork data-chart output/meu_projeto/blocos/grafico   # cópia editável junto do projeto
  python scripts/hf_blocks.py remove flowchart

No plano:  {"component": "hyperframes", "props": {"block": "exploded-stack", "variables": {...}}}
No roteiro: cena `type: html` com `block: exploded-stack`. Guia: references/hyperframes.md (seção Blocos do catálogo).
"""
from _common import ROOT, parser, setup_logging  # noqa: E402

import json
import sys


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "preview":   # same options as hyperframes_preview.py
        import hyperframes_preview
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        return hyperframes_preview.main()
    ap = parser(__doc__)
    ap.add_argument("cmd", choices=["catalog", "add", "list", "info", "preview", "fork", "remove", "md"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import hf_blocks as hb
    inst = {b["name"] for b in hb.installed()}
    if a.cmd == "catalog":
        items = hb.catalog(refresh=a.refresh) if a.refresh else hb.search(" ".join(a.args), a.tag)
        if a.refresh:
            items = hb.search(" ".join(a.args), a.tag)
        if a.json:
            print(json.dumps(items, ensure_ascii=False, indent=1))
            return 0
        for it in items:
            d = it.get("dimensions") or {}
            mark = "●" if it["name"] in inst else " "
            print(f"{mark} {it['name']:<30} {d.get('width', '?')}x{d.get('height', '?')}  {it.get('duration', 0):>5g}s  "
                  f"{', '.join(it.get('tags', [])[:5])}\n      {it.get('description', '')[:150]}")
        print(f"\n{len(items)} blocos · ● = instalado · instalar: python scripts/hf_blocks.py add <nome> (baixa do GitHub da HeyGen)")
        return 0
    if a.cmd == "add":
        if not a.args:
            ap.error("informe os blocos")
        known = {it["name"] for it in hb.catalog()}
        unknown = [n for n in a.args if known and n not in known]
        if unknown:
            print(f"⚠ fora do snapshot do catálogo (tentando mesmo assim): {', '.join(unknown)}")
        total = 0
        for n in a.args:
            meta = hb.install(n, force=a.force)
            total += meta.get("bytes", 0)
        print(f"\nok — {len(a.args)} bloco(s), {total / 1024:.0f} KB em {hb.blocks_dir()}")
        return 0
    if a.cmd == "list":
        blocks = hb.installed()
        for m in blocks:
            print(hb.describe(m))
        print(f"{len(blocks)} bloco(s) em {hb.blocks_dir()}")
        return 0
    if a.cmd == "info":
        for n in a.args:
            m = hb.load_meta(n)
            print(json.dumps(m, ensure_ascii=False, indent=1) if a.json else hb.describe(m))
            if not a.json and m.get("vendored"):
                print(f"    offline: {len(m['vendored'])} módulo(s) vendorizado(s) · fontes {', '.join(m.get('fonts_aliased') or ['—'])} → Inter/JetBrains")
        return 0
    if a.cmd == "fork":
        if len(a.args) != 2:
            ap.error("fork <bloco> <pasta>")
        d = hb.fork(a.args[0], a.args[1])
        print(f"fork em {d} — no plano use \"block\": \"{d.as_posix()}\" e edite o HTML à vontade")
        return 0
    if a.cmd == "remove":
        for n in a.args:
            print(f"{n}: {'removido' if hb.remove(n) else 'não instalado'}")
        return 0
    if a.cmd == "md":   # regenerate references/hyperframes_catalog.md from the snapshot
        p = write_catalog_md(hb)
        print(f"ok: {p}")
        return 0
    return 1


GROUPS = [
    ("Dados, gráficos e mapas", {"data", "chart", "data-viz", "statistics", "map", "stat", "ranking", "leaderboard", "graph"}),
    ("Diagramas e processos", {"diagram", "flowchart", "annotation", "list"}),
    ("Títulos e tipografia", {"title-card", "typography", "kinetic-type", "text", "title", "handwritten"}),
    ("Lower thirds, overlays e social", {"lower-third", "overlay", "social", "notification", "news"}),
    ("Código e software", {"code", "developer", "terminal", "mock-ui", "app", "product-demo"}),
    ("3D, objetos e produto", {"3d", "3d-object", "3d-motion", "three-js", "webgl", "product", "logo", "branding"}),
    ("Galerias e carrosséis", {"carousel", "gallery", "images"}),
    ("Transições", {"transition"}),
    ("Fundos, shaders e texturas", {"background", "webgpu", "webgpu-shader", "shader", "texture"}),
]


def write_catalog_md(hb):
    items = hb.catalog()
    seen, lines = set(), []
    lines += ["# Catálogo de blocos HyperFrames (snapshot)", "",
              "Gerado por `python scripts/hf_blocks.py md` a partir de `hyperframes/catalog.json` "
              f"({len(items)} blocos do registro github.com/heygen-com/hyperframes, Apache-2.0).",
              "Instalar = download (pergunte ao usuário): `python scripts/hf_blocks.py add <nome>`. "
              "Variáveis e chaves do CONFIG aparecem em `hf_blocks.py info <nome>` depois de instalado.", "",
              "Escolha pelo conteúdo FALADO/dos arquivos do usuário — blocos com dados de exemplo (gráficos, mapas dos EUA etc.)",
              "só entram com os dados reais via variables/config/replace ou fork. Nunca deixe o texto de exemplo no vídeo.", ""]
    for title, tags in GROUPS:
        sel = [it for it in items if it["name"] not in seen and tags & set(it.get("tags", []))]
        if not sel:
            continue
        lines += [f"## {title}", "", "| bloco | tamanho | s | o que faz |", "|---|---|---|---|"]
        for it in sel:
            seen.add(it["name"])
            d = it.get("dimensions") or {}
            desc = it.get("description", "").replace("|", "/").replace("\n", " ")
            desc = desc[:150] + ("…" if len(desc) > 150 else "")
            lines.append(f"| `{it['name']}` | {d.get('width')}x{d.get('height')} | {it.get('duration', 0):g} | {desc} |")
        lines.append("")
    rest = [it for it in items if it["name"] not in seen]
    if rest:
        lines += ["## Outros", "", "| bloco | tamanho | s | o que faz |", "|---|---|---|---|"]
        for it in rest:
            d = it.get("dimensions") or {}
            desc = it.get("description", "").replace("|", "/").replace("\n", " ")[:150]
            lines.append(f"| `{it['name']}` | {d.get('width')}x{d.get('height')} | {it.get('duration', 0):g} | {desc} |")
    p = ROOT / "references" / "hyperframes_catalog.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


if __name__ == "__main__":
    sys.exit(main())
