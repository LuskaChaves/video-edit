#!/usr/bin/env python
"""(Re)gera a biblioteca procedural de SFX em assets/sfx e uma trilha 'tech pulse' em assets/music."""
from _common import parser, setup_logging  # noqa: E402

if __name__ == "__main__":
    ap = parser(__doc__)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--bpm", type=float, default=100)
    ap.add_argument("--duration", type=float, default=90)
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine.sfx_synth import build_library, generate_music
    for k, v in build_library(a.force).items():
        print(f"{k:9s} {v}")
    print(generate_music(a.bpm, a.duration))
