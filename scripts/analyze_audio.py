#!/usr/bin/env python
"""Analisa o áudio: loudness EBU R128, piso de ruído, nível de fala, SNR, segmentos de voz (VAD), clipping."""
from _common import add_project, parser, setup_logging  # noqa: E402

import json
from pathlib import Path

if __name__ == "__main__":
    ap = parser(__doc__)
    ap.add_argument("input")
    add_project(ap, required=False)
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.analysis import analyze_audio
    from engine.pipeline import Project, slug
    pr = Project(a.project or slug(Path(a.input).stem))
    r = analyze_audio(a.input, pr.analysis, pr.tmp)
    r.pop("speech_segments", None)
    print(json.dumps(r, ensure_ascii=False, indent=2))
