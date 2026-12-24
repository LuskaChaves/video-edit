#!/usr/bin/env python
"""Analisa o vídeo: metadados, rostos/enquadramento, exposição, WB, tipo de conteúdo, reframe 9:16 e storyboard.jpg."""
from _common import add_project, parser, setup_logging  # noqa: E402

import json
from pathlib import Path

if __name__ == "__main__":
    ap = parser(__doc__)
    ap.add_argument("input")
    add_project(ap, required=False)
    ap.add_argument("--samples", type=int, default=36)
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.analysis import analyze_video
    from engine.pipeline import Project, slug
    pr = Project(a.project or slug(Path(a.input).stem))
    r = analyze_video(a.input, pr.analysis, a.samples)
    keys = ("content_type", "face", "face_ratio", "reframe", "caption_slot", "exposure_correction", "wb_gains", "storyboard")
    print(json.dumps({k: r[k] for k in keys}, ensure_ascii=False, indent=2))
