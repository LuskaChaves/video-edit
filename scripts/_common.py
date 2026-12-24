"""Shared bootstrap for CLI scripts: puts the skill root on sys.path, UTF-8 stdout, logging, arg helpers."""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def setup_logging(verbose: bool = False):
    logging.basicConfig(level=logging.DEBUG if verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")


def parser(desc: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=desc, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def add_project(p: argparse.ArgumentParser, required: bool = True):
    p.add_argument("--project", "-p", required=required, help="nome do projeto (pasta em output/)")


def project_dir(name: str) -> Path:
    from engine import paths
    return paths.OUTPUT / name


def plan_dir(project: str, variant: str | None = None) -> Path:
    d = project_dir(project)
    if variant:
        from engine.pipeline import slug
        d = d / "variants" / slug(variant)
    return d
