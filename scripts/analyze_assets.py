#!/usr/bin/env python
"""Indexa B-roll/fotos/screenshots/PDF/KMZ/DXF/música/código -> assets_index.json + assets_sheet.jpg (para o Claude ver)."""
from _common import add_project, parser, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    ap.add_argument("paths", nargs="+")
    add_project(ap)
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.analysis import analyze_assets
    from engine.pipeline import Project
    pr = Project(a.project)
    r = analyze_assets(a.paths, pr.analysis)
    for e in r["assets"]:
        print(f"{e['id']}  {e['kind']:8s} {e['filename'][:40]:40s} q={e.get('quality')}  tags={e['tags'][:8]}")
    print(f"\nsheet: {r.get('sheet')}")
