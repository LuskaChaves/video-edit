#!/usr/bin/env python
"""Baixa logos (SVG, CC0) do Simple Icons para assets/logos — só os que você pedir.

  python scripts/fetch_logos.py python qgis autocad "google earth"
  python scripts/fetch_logos.py --list            # catálogo conhecido (nome -> slug / sigla)

Fonte: https://simpleicons.org (ícones CC0; as marcas continuam sendo de seus donos — use para citar a
ferramenta, nunca para sugerir patrocínio). Nomes sem ícone público viram blocos com sigla, sem download.
Logos próprios (empresa, cliente): coloque PNG/SVG em assets/logos/<nome>.png.
"""
from _common import parser, setup_logging  # noqa: E402

import json
import sys
import urllib.error
import urllib.request


def fetch(names: list[str], force: bool = False) -> dict:
    from engine.logos import CATALOG, LOGOS_DIR, SIMPLE_ICONS_CDN, info
    LOGOS_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = LOGOS_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    report = {}
    for n in names:
        meta = info(n)
        slug = meta.get("slug") or (meta["key"] if meta["key"] not in CATALOG else None)
        if not slug:
            report[n] = f"sem ícone público -> sigla '{meta['mono']}'"
            continue
        out = LOGOS_DIR / f"{slug}.svg"
        if out.exists() and not force:
            report[n] = f"já existe ({out.name})"
            continue
        url = SIMPLE_ICONS_CDN.format(slug=slug)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "video-edit-skill"}), timeout=20) as r:
                data = r.read(200_000)
        except urllib.error.HTTPError as e:
            report[n] = f"não encontrado no Simple Icons ({e.code}) -> sigla '{meta['mono']}'"
            continue
        except Exception as e:  # offline etc.
            report[n] = f"falha de rede ({e}) -> sigla '{meta['mono']}'"
            continue
        if not data.lstrip().startswith(b"<svg"):
            report[n] = "resposta não é SVG -> ignorado"
            continue
        out.write_bytes(data)
        manifest[slug] = {"name": meta["name"], "source": url, "license": "CC0 (Simple Icons); marca de seu titular",
                          "bytes": len(data)}
        report[n] = f"ok {out.name} ({len(data)} B)"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


if __name__ == "__main__":
    ap = parser(__doc__)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    setup_logging(a.verbose)
    if a.list:
        from engine.logos import CATALOG
        for k, v in CATALOG.items():
            print(f"{v['name']:<16} slug={v['slug'] or '-':<20} sigla={v['mono']}")
        sys.exit(0)
    if not a.names:
        ap.error("informe os nomes (ex.: python qgis autocad)")
    for k, v in fetch(a.names, a.force).items():
        print(f"{k:<16} {v}")
