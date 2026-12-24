"""HyperFrames bridge: HTML + GSAP motion pieces rendered by HyperFrames, composited by our engine.

    plan overlay {"component": "hyperframes", "props": {"template": "title_reveal", "variables": {...}}}
             or {"component": "hyperframes", "props": {"block": "exploded-stack", ...}}   (catalog block: engine/hf_blocks.py)
        └─ stage_render -> prerender_overlays(): one HyperFrames render per piece (cached), transparent MOV
              └─ components/hyperframes_clip.py reads the RGBA frames and composites them like any layer

Why a bridge (and not a second engine): cuts, audio, captions, transitions, safe zones and validation
stay in one place; HyperFrames contributes what a browser does best — real typography, CSS 3D, SVG,
canvas/WebGL, its catalog blocks — with the same design tokens (theme.yaml -> CSS custom properties).

Runtime lives OUTSIDE the skill folder: %LOCALAPPDATA%/video-edit/
    hyperframes/   npm project (hyperframes CLI + gsap, versions pinned in SKILL_ROOT/hyperframes/package.json)
    bin/           ffmpeg.exe + ffprobe.exe (portable build) put on PATH for the CLI
    %TEMP%/video-edit-hf/  one folder per rendered piece (key = hash of html + variables + size + fps + duration + theme)
Install / repair: `python scripts/setup_hyperframes.py`.

Composition convention used by our templates (and recommended for compositions Claude writes):
* root `#root` has data-width/data-height = the RENDER size ({{W}} x {{H}}) and data-duration ({{DURATION}});
* everything is laid out inside `#stage`, authored at the base size where the frame's SHORT side is 1080 px
  ({{BW}} x {{BH}}), scaled by `transform: scale({{S}})` — so the same HTML renders preview (720p) and final;
* background stays unpainted for overlays (alpha); colors/fonts come from `theme.css` variables
  (--primary, --text, --bg, --font-display…); data comes from HyperFrames variables (data-var-text, getVariables()).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .paths import FONTS_DIR, SKILL_ROOT

log = logging.getLogger("engine.hyperframes")

TEMPLATES_DIR = SKILL_ROOT / "hyperframes" / "templates"
COMPONENT_NAMES = {"hyperframes", "html", "hf", "html_clip", "hyperframes_clip"}


def _base() -> Path:
    env = os.environ.get("VIDEO_SKILL_HF_HOME")
    if env:
        return Path(env).parent
    if sys.platform.startswith("win"):
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "video-edit"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "video-edit"


def home() -> Path:
    return Path(os.environ.get("VIDEO_SKILL_HF_HOME") or (_base() / "hyperframes"))


def bin_dir() -> Path:
    return _base() / "bin"


def cache_dir() -> Path:
    # %TEMP%: outside synced folders, and HyperFrames' atomic rename (EXDEV) fails in some redirected AppData folders
    import tempfile
    d = Path(os.environ.get("VIDEO_SKILL_HF_CACHE") or (Path(tempfile.gettempdir()) / "video-edit-hf"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def cli() -> Path | None:
    name = "hyperframes.cmd" if sys.platform.startswith("win") else "hyperframes"
    p = home() / "node_modules" / ".bin" / name
    return p if p.exists() else None


def gsap_js() -> Path | None:
    p = home() / "node_modules" / "gsap" / "dist" / "gsap.min.js"
    return p if p.exists() else None


def version() -> str | None:
    pj = home() / "node_modules" / "hyperframes" / "package.json"
    try:
        return json.loads(pj.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None


def env() -> dict:
    e = dict(os.environ)
    e["PATH"] = str(bin_dir()) + os.pathsep + e.get("PATH", "")
    e.setdefault("HYPERFRAMES_NO_TELEMETRY", "1")
    e.setdefault("DO_NOT_TRACK", "1")
    e.setdefault("HYPERFRAMES_SKIP_SKILLS", "1")
    return e


def status() -> dict:
    """What is installed — used by doctor.py and to decide whether HyperFrames pieces can render."""
    ff = shutil.which("ffmpeg", path=env()["PATH"])
    fp = shutil.which("ffprobe", path=env()["PATH"])
    st = {"cli": str(cli()) if cli() else None, "version": version(), "gsap": bool(gsap_js()), "ffmpeg": ff, "ffprobe": fp,
          "node": shutil.which("node")}
    st["ready"] = bool(st["cli"] and st["gsap"] and ff and fp and st["node"])
    return st


def available() -> bool:
    return status()["ready"]


# --------------------------------------------------------------------------- design tokens -> CSS
FONT_FILES = {  # family, weight, file stem in assets/fonts
    ("Inter", 300): "Inter-Light", ("Inter", 400): "Inter-Regular", ("Inter", 500): "Inter-Medium",
    ("Inter", 600): "Inter-SemiBold", ("Inter", 700): "Inter-Bold", ("Inter", 800): "Inter-ExtraBold",
    ("Inter", 900): "Inter-Black", ("JetBrains Mono", 400): "JetBrainsMono-Regular",
    ("JetBrains Mono", 500): "JetBrainsMono-Medium", ("JetBrains Mono", 700): "JetBrainsMono-Bold",
}


def theme_css(theme: dict) -> str:
    """theme.yaml tokens as CSS custom properties + local @font-face (fonts are copied next to the HTML)."""
    c = theme.get("colors", {})
    lines = []
    for (fam, wt), stem in FONT_FILES.items():
        if (FONTS_DIR / f"{stem}.ttf").exists():
            lines.append(f"@font-face {{ font-family: '{fam}'; font-weight: {wt}; src: url('fonts/{stem}.ttf') format('truetype'); }}")
    var = [f"  --{k.replace('_', '-')}: {v};" for k, v in c.items() if isinstance(v, str) and v.startswith("#")]
    # namespaced copies: the HyperFrames runtime injects its own UI tokens (e.g. --background: white) that win over ours
    var += [f"  --vs-{k.replace('_', '-')}: {v};" for k, v in c.items() if isinstance(v, str) and v.startswith("#")]
    rgb = []
    for k, v in c.items():
        if isinstance(v, str) and v.startswith("#") and len(v) == 7:
            rgb.append(f"  --{k.replace('_', '-')}-rgb: {int(v[1:3], 16)}, {int(v[3:5], 16)}, {int(v[5:7], 16)};")
    sp = theme.get("spacing", {})
    rad = sp.get("radius", {})
    anim = theme.get("animation", {})
    lines.append(":root {")
    lines += var + rgb
    lines += [
        "  --font-display: 'Inter', 'Segoe UI', Arial, sans-serif; --w-display: 900;",
        "  --font-heading: 'Inter', 'Segoe UI', Arial, sans-serif; --w-heading: 700;",
        "  --font-body: 'Inter', 'Segoe UI', Arial, sans-serif; --w-body: 500;",
        "  --font-mono: 'JetBrains Mono', Consolas, monospace;",
        f"  --radius-card: {rad.get('card', 30)}px; --radius-box: {rad.get('box', 18)}px;",
        f"  --surface-alpha: {c.get('surface_alpha', 0.74)};",
        f"  --ease-enter: cubic-bezier(.16,1,.3,1); --rise: {anim.get('rise_px', 26)}px; --blur-in: {anim.get('blur_in_px', 18)}px;",
        "}",
        ".glow { text-shadow: 0 0 6px rgba(var(--primary-rgb), .85), 0 0 22px rgba(var(--primary-rgb), .55), 0 0 60px rgba(var(--primary-rgb), .3); }",
        ".glass { background: rgba(var(--surface-rgb), var(--surface-alpha)); border: 2px solid rgba(var(--primary-rgb), .85);"
        " border-radius: var(--radius-card); box-shadow: 0 0 24px rgba(var(--primary-rgb), .25), 0 20px 44px rgba(0,0,0,.55); }",
        ".mono-label { font-family: var(--font-mono); letter-spacing: .16em; text-transform: uppercase; color: var(--muted); }",
    ]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- projects
def template_path(name: str) -> Path:
    p = TEMPLATES_DIR / f"{name}.html"
    if not p.exists():
        raise FileNotFoundError(f"HyperFrames template '{name}' not found. Available: {', '.join(list_templates())}")
    return p


def list_templates() -> list[str]:
    return sorted(p.stem for p in TEMPLATES_DIR.glob("*.html"))


def template_variables(name_or_path: str | Path) -> list[dict]:
    """Variables declared in a composition (data-composition-variables JSON)."""
    p = Path(name_or_path)
    html = (p if p.suffix == ".html" else template_path(str(name_or_path))).read_text(encoding="utf-8")
    m = re.search(r"data-composition-variables='(\[.*?\])'", html, re.S)
    return json.loads(m.group(1)) if m else []


def _fill(html: str, W: int, H: int, fps: float, duration: float, scale: float | None = None) -> str:
    s = scale or min(W, H) / 1080.0   # px@1080 of the FRAME (a smaller box keeps the frame's scale)
    rep = {"{{W}}": str(W), "{{H}}": str(H), "{{DURATION}}": f"{duration:.3f}", "{{FPS}}": f"{fps:g}",
           "{{S}}": f"{s:.6f}", "{{BW}}": f"{W / s:.2f}", "{{BH}}": f"{H / s:.2f}"}
    for k, v in rep.items():
        html = html.replace(k, v)
    return html


def _localize_variables(variables: dict, work: Path) -> dict:
    """Copy file values (logos, screenshots, renders) into the project so the HyperFrames server can serve them."""
    out = {}
    adir = work / "assets"
    for k, v in (variables or {}).items():
        if isinstance(v, str) and len(v) < 400 and Path(v).suffix and Path(v).exists():
            adir.mkdir(exist_ok=True)
            dst = adir / (hashlib.sha1(v.encode()).hexdigest()[:8] + Path(v).suffix.lower())
            if not dst.exists():
                shutil.copy2(v, dst)
            out[k] = f"assets/{dst.name}"
        else:
            out[k] = v
    return out


def piece_key(html: str, variables: dict, W: int, H: int, fps: float, duration: float, alpha: bool, css: str, quality: str) -> str:
    blob = json.dumps({"h": html, "v": variables, "W": W, "H": H, "fps": fps, "d": round(duration, 3), "a": alpha,
                       "css": css, "q": quality, "hf": version()}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]


def render_piece(source: str | Path, variables: dict | None, W: int, H: int, fps: float, duration: float, theme: dict,
                 alpha: bool = True, quality: str = "looks", workers: int | None = None, force: bool = False,
                 scale: float | None = None) -> Path:
    """Render one composition (template name or .html path) at W x H / fps for `duration` seconds.

    Returns the cached MOV (ProRes 4444 with alpha) or MP4 (opaque). Raises RuntimeError with the CLI log on failure.
    """
    if not available():
        raise RuntimeError("HyperFrames não está pronto (rode scripts/setup_hyperframes.py): " + json.dumps(status()))
    src = Path(source) if str(source).endswith(".html") else template_path(str(source))
    html = _fill(src.read_text(encoding="utf-8"), int(W), int(H), float(fps), float(duration), scale)
    css = theme_css(theme)
    key = piece_key(html, variables or {}, W, H, fps, duration, alpha, css, quality)
    work = cache_dir() / f"{src.stem}_{key}"
    out = work / ("piece.mov" if alpha else "piece.mp4")
    if out.exists() and out.stat().st_size > 0 and not force:
        return out
    work.mkdir(parents=True, exist_ok=True)
    (work / "index.html").write_text(html, encoding="utf-8")
    (work / "theme.css").write_text(css, encoding="utf-8")
    shutil.copy2(gsap_js(), work / "gsap.min.js")
    (work / "fonts").mkdir(exist_ok=True)
    for stem in FONT_FILES.values():
        f = FONTS_DIR / f"{stem}.ttf"
        if f.exists() and not (work / "fonts" / f.name).exists():
            shutil.copy2(f, work / "fonts" / f.name)
    for extra in src.parent.glob(f"{src.stem}.*"):   # sidecar files of a custom composition (js/css/json)
        if extra.suffix in (".js", ".css", ".json", ".svg", ".hdr", ".exr", ".png", ".jpg", ".webp", ".glb", ".bin", ".ktx2") and extra.name != src.name:
            shutil.copy2(extra, work / extra.name)
    vars_local = _localize_variables(variables or {}, work)
    log.info("hyperframes render %s (%dx%d@%g, %.2fs)", src.stem, W, H, fps, duration)
    run_cli(work, out, alpha=alpha, fps=fps, quality=quality, variables=vars_local, duration=duration, workers=workers,
            label=src.name)
    return out


def run_cli(work: Path, out: Path, *, alpha: bool, fps: float, quality: str, variables: dict | None, duration: float,
            workers: int | None = None, label: str = "") -> Path:
    """`hyperframes render` of work/index.html -> out (MOV ProRes 4444 with alpha, or MP4). Log in work/render.log."""
    cmd = [str(cli()), "render", "--format", "mov" if alpha else "mp4", "--fps", f"{fps:g}", "--quality", quality,
           "--output", out.name, "--quiet"]
    if variables:
        vf = work / "variables.json"
        vf.write_text(json.dumps(variables, ensure_ascii=False), encoding="utf-8")
        cmd += ["--variables-file", vf.name]
    if workers:
        cmd += ["--workers", str(workers)]
    r = subprocess.run(cmd, cwd=str(work), env=env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=max(240, int(duration * 90)), shell=sys.platform.startswith("win"))
    (work / "render.log").write_text((r.stdout or "") + "\n--- stderr ---\n" + (r.stderr or ""), encoding="utf-8")
    if r.returncode != 0 or not out.exists():
        tail = ((r.stdout or "") + (r.stderr or ""))[-1500:]
        raise RuntimeError(f"HyperFrames falhou em {label} (código {r.returncode}). Log: {work / 'render.log'}\n{tail}")
    return out


def prune_cache(max_gb: float | None = None, keep: set[str] | None = None) -> float:
    """Keep the piece cache under a size budget (ProRes 4444 is heavy: ~60 MB/s at 1080p60). Oldest pieces go first."""
    budget = float(max_gb if max_gb is not None else os.environ.get("VIDEO_SKILL_HF_CACHE_GB", 8)) * 1024 ** 3
    dirs = [d for d in cache_dir().iterdir() if d.is_dir()]
    sizes = {d: sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) for d in dirs}
    total = sum(sizes.values())
    for d in sorted(dirs, key=lambda d: d.stat().st_mtime):
        if total <= budget:
            break
        if keep and d.name in keep:
            continue
        shutil.rmtree(d, ignore_errors=True)
        total -= sizes[d]
    return total / 1024 ** 3


HF_QUALITY = {"draft": "draft", "preview": "draft", "high": "looks", "final": "high"}


def prepare_overlay(p: dict, dur: float, W: int, H: int, fps: float, theme: dict, quality: str = "looks", say=None) -> dict:
    """Render one HyperFrames overlay (template, own html, or catalog block) and attach what the compositor needs:
    _file (cached MOV/MP4), _size (composited px), _full (covers the frame), _rate (block time per overlay second),
    _card (opaque block smaller than the frame -> rounded card)."""
    s = min(W, H) / 1080.0
    if p.get("block"):
        from .hf_blocks import fit_size, render_block
        timing = p.get("timing", "native")
        r = render_block(p["block"], p.get("variables") or {}, fps, dur, theme, quality=quality, alpha=p.get("alpha"),
                         timing=timing, config=p.get("config"), replace=p.get("replace"), css=p.get("css"),
                         skin=p.get("skin", "accent"))
        crop = p.get("crop")   # [x0, y0, x1, y1] fractions of the block: show only that region (e.g. 16:9 block in 9:16)
        if crop:
            x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in crop)
            if x1 - x0 < 0.05 or y1 - y0 < 0.05:
                raise ValueError(f"crop inválido: {crop}")
            crop = [x0, y0, x1, y1]
        cw, ch = (r["size"][0] * (crop[2] - crop[0]), r["size"][1] * (crop[3] - crop[1])) if crop else r["size"]
        pw, ph = fit_size((cw, ch), (W, H), p.get("fit", "contain"), p.get("box"), p.get("scale", 1.0))
        p.update({"_file": str(r["file"]), "_size": [pw, ph], "_full": (pw, ph) == (W, H),
                  "_rate": (r["native"] / dur) if timing == "stretch" and dur > 0 else 1.0,
                  "_card": bool(p.get("card", True)) and not r["alpha"] and (pw < W or ph < H),
                  "_native": r["native"], "_crop": crop})
        if say:
            say(f"  hyperframes: bloco {r['meta']['name']} → {Path(str(r['file'])).parent.name} "
                f"({r['size'][0]}x{r['size'][1]} → {pw}x{ph}, {r['native']:g}s nativo, {timing})")
        return p
    src = p.get("html") or p.get("template")
    if not src:
        raise ValueError("hyperframes precisa de 'template', 'html' ou 'block'")
    box = p.get("box")   # optional [w, h] in px@1080: render a smaller canvas composited at the overlay position
    pw, ph = (int(round(box[0] * s / 2) * 2), int(round(box[1] * s / 2) * 2)) if box else (W, H)
    f = render_piece(src, p.get("variables") or {}, pw, ph, fps, dur, theme, alpha=p.get("alpha") is not False,
                     quality=quality, scale=s)
    p.update({"_file": str(f), "_size": [pw, ph], "_full": not box, "_rate": 1.0, "_card": False})
    if say:
        say(f"  hyperframes: {Path(str(src)).stem} → {f.parent.name} ({pw}x{ph}@{fps:g}, {dur:.1f}s)")
    return p


def prerender_overlays(tl: dict, theme: dict, quality: str, say=print) -> int:
    """Render every HyperFrames overlay of a timeline (before the parallel compositor starts) and attach `_file`."""
    pieces = [o for o in tl.get("overlays", []) if o.get("component") in COMPONENT_NAMES]
    if not pieces:
        return 0
    if not available():
        say("  ⚠ HyperFrames indisponível — peças HTML puladas (rode scripts/setup_hyperframes.py)")
        for o in pieces:
            o["props"]["_skip"] = True
        return 0
    W, H, fps = tl["render"]["width"], tl["render"]["height"], tl["render"]["fps"]
    hq = HF_QUALITY.get(quality, "looks")
    for o in pieces:
        try:
            prepare_overlay(o.setdefault("props", {}), float(o["end"]) - float(o["start"]), W, H, fps, theme, hq, say)
        except (ValueError, FileNotFoundError) as e:
            raise type(e)(f"{o['id']}: {e}") from e
    keep = set()
    for o in pieces:
        f = o["props"].get("_file")
        if f:   # piece folder = direct child of the cache (blocks may render from a subfolder)
            q = Path(f).parent
            while q.parent != cache_dir() and q.parent != q:
                q = q.parent
            keep.add(q.name)
    prune_cache(keep=keep)
    return len(pieces)
