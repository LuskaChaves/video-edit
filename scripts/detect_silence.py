#!/usr/bin/env python
"""Detecta pausas/silêncios (limiar adaptativo ao ruído medido, ou --threshold dB)."""
from _common import add_project, parser, setup_logging  # noqa: E402

from pathlib import Path

if __name__ == "__main__":
    ap = parser(__doc__)
    ap.add_argument("input")
    add_project(ap, required=False)
    ap.add_argument("--threshold", type=float, default=None)
    ap.add_argument("--min", type=float, default=0.25)
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.analysis import detect_silences, load_json
    from engine.pipeline import Project, slug
    pr = Project(a.project or slug(Path(a.input).stem))
    info = load_json(pr.analysis / "audio.json", {}) or {}
    r = detect_silences(info.get("wav48", a.input), pr.analysis, a.threshold, a.min, info)
    tot = sum(s["duration"] for s in r["silences"])
    print(f"limiar {r['threshold_db']} dB · {len(r['silences'])} pausas · {tot:.1f}s no total")
    for s in r["silences"][:60]:
        print(f"  {s['start']:7.2f} - {s['end']:7.2f}  ({s['duration']:.2f}s)")
