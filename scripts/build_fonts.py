#!/usr/bin/env python
"""Instantiate static weights from the variable fonts in assets/fonts (Inter, JetBrains Mono).

Pillow can render variable fonts, but static files are faster to load and give exact weights
(roles in theme.yaml point to e.g. "Inter-Black", "JetBrainsMono-Medium").

    python scripts/build_fonts.py            # build missing instances
    python scripts/build_fonts.py --force    # rebuild all
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.paths import FONTS_DIR  # noqa: E402

# variable file -> {static name: axis values}
INSTANCES = {
    "Inter-Variable.ttf": {
        "Inter-Black": {"wght": 900, "opsz": 32},
        "Inter-ExtraBold": {"wght": 800, "opsz": 32},
        "Inter-Bold": {"wght": 700, "opsz": 28},
        "Inter-SemiBold": {"wght": 600, "opsz": 20},
        "Inter-Medium": {"wght": 500, "opsz": 14},
        "Inter-Regular": {"wght": 400, "opsz": 14},
        "Inter-Light": {"wght": 300, "opsz": 28},
    },
    "JetBrainsMono-Variable.ttf": {
        "JetBrainsMono-Regular": {"wght": 400},
        "JetBrainsMono-Medium": {"wght": 500},
        "JetBrainsMono-Bold": {"wght": 700},
    },
}


def build(force: bool = False) -> list[Path]:
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    made = []
    for var_name, statics in INSTANCES.items():
        src = FONTS_DIR / var_name
        if not src.exists():
            print(f"[skip] {var_name} not found in {FONTS_DIR}")
            continue
        for name, axes in statics.items():
            out = FONTS_DIR / f"{name}.ttf"
            if out.exists() and not force:
                continue
            vf = TTFont(str(src))
            limits = {k: v for k, v in axes.items() if k in {a.axisTag for a in vf["fvar"].axes}}
            try:
                inst = instancer.instantiateVariableFont(vf, limits, updateFontNames=True)
            except Exception:
                inst = instancer.instantiateVariableFont(TTFont(str(src)), limits)
            family, _, style = name.partition("-")
            for rec in inst["name"].names:  # make family/style unique so OS font pickers keep them apart
                if rec.nameID in (1, 16):
                    rec.string = family
                elif rec.nameID in (2, 17):
                    rec.string = style
                elif rec.nameID in (4,):
                    rec.string = f"{family} {style}"
                elif rec.nameID == 6:
                    rec.string = name
            inst.save(str(out))
            made.append(out)
            print(f"[ok] {out.name}")
    return made


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    build(ap.parse_args().force)
