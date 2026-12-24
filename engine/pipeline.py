"""Pipeline orchestration — the stages behind /video-edit.

INPUT -> ANALYZE (video, audio, transcription, silences, scenes, assets, semantics)
      -> PLAN (edit_plan.json + EDIT_PLAN.md + captions)      <- approval gate (Claude/user)
      -> PREVIEW (compose -> mix -> render 720p -> review sheet -> validate)
      -> FINAL (compose -> render 1080p -> validate --fix)

Never jumps straight to the final render: `final` refuses to run without a plan.
Variants re-plan from the cached analysis (no re-transcription), e.g. "mais agressiva".
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import time
import unicodedata
from pathlib import Path

from . import analysis as A
from . import paths
from .report import plan_markdown, validation_markdown
from .schema import EditPlan, Parameters, load_plan, save_plan
from .theme import deep_merge, load_theme, normalize_style, theme_for_plan

log = logging.getLogger("engine.pipeline")

VARIANT_PRESETS = {
    "aggressive": {"pacing": "aggressive", "cut_intensity": 1.3, "zoom_intensity": 1.2, "text_density": 1.15, "sfx_density": 1.1,
                   "transition_intensity": 1.2, "motion_density": 1.1},
    "clean": {"pacing": "-1", "zoom_intensity": 0.6, "text_density": 0.7, "sfx_density": 0.5, "motion_density": 0.7,
              "transition_intensity": 0.6, "theme": {"hud": {"enabled": False}, "grade": {"grain": 0.0, "vignette": 0.18}}},
    "institutional": {"style": "corporate", "pacing": "calm", "sfx_density": 0.4, "caption_mode": "minimal",
                      "theme": {"music": {"gain_db": -14}}},
    "calm": {"pacing": "calm"}, "fast": {"pacing": "fast"}, "high_retention": {"style": "high_retention", "pacing": "fast"},
    "landscape": {"format": "landscape"}, "vertical": {"format": "vertical"}, "square": {"format": "square"},
    "portrait": {"format": "portrait"}, "fps60": {"fps": 60},
}
PACING_ORDER = ["calm", "normal", "fast", "aggressive"]
DELTA_KEYS = {"cuts": "cut_intensity", "cortes": "cut_intensity", "zoom": "zoom_intensity", "zoom_intensity": "zoom_intensity",
              "text": "text_density", "texto": "text_density", "text_density": "text_density", "sfx": "sfx_density",
              "sfx_density": "sfx_density", "motion": "motion_density", "transitions": "transition_intensity",
              "transicoes": "transition_intensity", "cut_intensity": "cut_intensity"}


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()[:48] or "project"


class Project:
    def __init__(self, name: str, base: Path | None = None):
        self.name = name
        self.dir = (base or paths.OUTPUT) / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.analysis = self.dir / "analysis"
        self.analysis.mkdir(exist_ok=True)
        self.tmp = paths.TEMP / name
        self.tmp.mkdir(parents=True, exist_ok=True)
        self.meta_path = self.dir / "project.json"
        self.meta = A.load_json(self.meta_path, {}) or {}

    def save_meta(self, **kw):
        self.meta.update(kw)
        A.save_json(self.meta, self.meta_path)

    @property
    def plan_path(self):
        return self.dir / "edit_plan.json"


# =========================================================================== ANALYZE
def stage_analyze(input_path: str, project: str | None = None, assets: list[str] | None = None, style: str = "tech_motion",
                  language: str = "pt", whisper_model: str = "auto", device: str = "auto", force: bool = False,
                  force_semantics: bool = False) -> Project:
    from . import semantic
    import numpy as np
    inp = Path(input_path).resolve()
    if not inp.exists():
        raise FileNotFoundError(inp)
    pr = Project(project or slug(inp.stem))
    theme = load_theme(style)
    t0 = time.time()
    _say(f"[ANALYZE] {inp.name} -> {pr.dir}")
    vj = pr.analysis / "video.json"
    video = A.load_json(vj) if (vj.exists() and not force and A.load_json(vj, {}).get("path") == str(inp)) else None
    if video is None:
        video = A.analyze_video(inp, pr.analysis)
    _say(f"  video: {video['info']['width']}x{video['info']['height']} {video['info']['duration']:.1f}s · "
         f"{video['content_type']} · face {video['face_ratio']:.0%} · storyboard {Path(video['storyboard']).name if video.get('storyboard') else '-'}")
    audio = A.analyze_audio(inp, pr.analysis, pr.tmp)
    if not audio.get("has_audio"):
        _say("  áudio: (sem trilha)")
        transcript = {"words": [], "segments": [], "duration": video["info"]["duration"], "language": language}
        A.save_json(transcript, pr.analysis / "transcript.json")
    else:
        _say(f"  áudio: {audio['loudness'].get('integrated_lufs')} LUFS · SNR {audio['snr_db']} dB · clip {audio['clipping_ratio']:.4f}")
        lex_terms = theme.get("semantic", {}).get("extra_terms", [])
        prompt = theme.get("semantic", {}).get("whisper_prompt") or (", ".join(lex_terms[:40]) if lex_terms else None)
        transcript = A.transcribe(audio["wav16"], pr.analysis, language, whisper_model, device, prompt, force)
        _say(f"  transcrição: {len(transcript['words'])} palavras ({transcript.get('engine')}/{transcript.get('device', '')})")
        A.detect_silences(audio["wav48"], pr.analysis, audio_info=audio)
    A.detect_scenes(inp, pr.analysis, pr.tmp)
    if assets:
        idx = A.analyze_assets(assets, pr.analysis)
        _say(f"  assets: {idx['count']} indexados -> assets_index.json")
    sem_path = pr.analysis / "semantic.json"
    old = A.load_json(sem_path, {})
    if old and old.get("reviewed_by", "heuristic") != "heuristic" and not force_semantics:
        _say(f"  semântica: mantida (revisada por {old['reviewed_by']})")
    else:
        energy = None
        if audio.get("rms_file") and transcript.get("words"):
            energy = A.word_energy(transcript["words"], np.load(audio["rms_file"]))
        lex = semantic.Lexicon(theme.get("semantic", {}).get("extra_terms"), theme.get("semantic", {}).get("domains"))
        sem = semantic.analyze(transcript, lex, energy)
        A.save_json(sem, sem_path)
        _say(f"  semântica: {len(sem['phrases'])} frases · estrutura {' > '.join(dict.fromkeys(sem['structure']))}")
    pr.save_meta(input=str(inp), assets=[str(Path(a).resolve()) for a in (assets or [])], style=normalize_style(style),
                 language=language, analyzed_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    _say(f"  ok ({time.time() - t0:.1f}s)")
    return pr


# =========================================================================== PLAN
def build_params(base: Parameters | None = None, **over) -> Parameters:
    data = (base or Parameters()).model_dump()
    for k, v in over.items():
        if v is not None:
            data[k] = v
    return Parameters(**data)


def stage_plan(project: str, style: str | None = None, params: Parameters | None = None, theme_overrides: dict | None = None,
               out_dir: Path | None = None, analysis_dir: Path | None = None) -> EditPlan:
    from .planner import Planner
    pr = Project(project)
    if not pr.meta.get("input"):
        raise RuntimeError(f"Projeto '{project}' não analisado. Rode o estágio ANALYZE primeiro.")
    style = normalize_style(style or pr.meta.get("style", "tech_motion"))
    pl = Planner(project, pr.meta["input"], style, params or Parameters(), theme_overrides, analysis_dir or pr.analysis)
    plan = pl.run()
    out = out_dir or pr.dir
    out.mkdir(parents=True, exist_ok=True)
    save_plan(plan, out / "edit_plan.json")
    (out / "EDIT_PLAN.md").write_text(plan_markdown(plan), encoding="utf-8")
    export_captions(plan, out)
    from .sfx_synth import build_library
    build_library()
    _say(f"[PLAN] {len(plan.segments)} segmentos · {len(plan.overlays)} overlays · {len(plan.audio.sfx)} SFX · "
         f"{plan.duration:.1f}s -> {out / 'edit_plan.json'}")
    return plan


def export_captions(plan: EditPlan, out: Path):
    from components.captions import to_ass, to_srt
    theme = theme_for_plan(plan)
    groups = plan.captions.groups
    (out / "captions.srt").write_text(to_srt(groups), encoding="utf-8")
    (out / "captions.ass").write_text(to_ass(groups, theme, plan.format.width, plan.format.height), encoding="utf-8")


# =========================================================================== RENDER
def _audio_key(plan: EditPlan) -> str:
    from .audio import _fkey   # path + size + mtime: a re-recorded narration with the same file name gets a new mix
    d = {"a": plan.audio.model_dump(mode="json"), "s": [(s.src_in, s.src_out, s.start, s.end) for s in plan.segments],
         "src": plan.sources["main"].path, "src_sig": _fkey(plan.sources["main"].path), "dur": plan.duration}
    return hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()[:12]


def stage_mix(plan: EditPlan, out_dir: Path, tmp: Path) -> Path:
    from .audio import mix
    key = _audio_key(plan)
    wav = out_dir / "audio" / f"mix_{key}.wav"
    if wav.exists():
        return wav
    wav.parent.mkdir(parents=True, exist_ok=True)
    for old in wav.parent.glob("mix_*.wav"):
        old.unlink(missing_ok=True)
    t0 = time.time()
    stats = mix(plan, tmp, wav)
    _say(f"  mix: {wav.name} ({time.time() - t0:.1f}s) · música {Path(stats['music'].get('path', '-')).name} · {stats['sfx_cues']} SFX")
    return wav


def stage_render(plan_dir: Path, quality: str = "preview", workers: int | None = None, tmp: Path | None = None) -> Path:
    from .compositor import render
    from .timeline import compose, save_timeline
    plan_path = plan_dir / "edit_plan.json"
    if not plan_path.exists():
        raise RuntimeError("edit_plan.json não existe — o render nunca roda sem um plano (rode PLAN).")
    plan = load_plan(plan_path)
    tmp = tmp or (paths.TEMP / plan.project)
    tmp.mkdir(parents=True, exist_ok=True)
    _say(f"[RENDER:{quality}] {plan.project}")
    wav = stage_mix(plan, plan_dir, tmp)
    tl = compose(plan, quality, str(wav))
    from .hyperframes import prerender_overlays
    prerender_overlays(tl, tl["theme"], quality, _say)   # HTML/GSAP pieces: rendered once, before the parallel workers
    from .blender import prerender_overlays as prerender_blender
    prerender_blender(tl, tl["theme"], quality, _say)    # Cycles shots (photoreal 3D), same idea
    tl_path = plan_dir / ("timeline.json" if quality in ("preview", "draft") else f"timeline_{quality}.json")
    save_timeline(tl, tl_path)
    name = {"draft": "draft.mp4", "preview": "preview.mp4", "high": "final.mp4", "final": "final.mp4"}[quality]
    out = plan_dir / name
    res = render(tl, tl_path, out, wav, workers=workers, tmp=tmp / f"chunks_{quality}")
    _say(f"  render: {res['frames']} frames em {res['seconds']}s ({res['fps']} fps, {res['workers']} workers) -> {out}")
    return out


def stage_review(plan_dir: Path, video: Path | None = None, max_frames: int = 24) -> Path:
    """Contact sheet of the render at narratively meaningful instants, for the director to inspect."""
    from . import ffmpeg as ff
    plan = load_plan(plan_dir / "edit_plan.json")
    video = video or (plan_dir / "preview.mp4")
    times = []
    for s in plan.segments:
        times.append((round((s.start + s.end) / 2, 2), f"{s.id} {s.type[:5]} {s.visual}"))
    for o in plan.overlays:
        if o.component not in ("captions", "hud_frame", "perspective_grid", "particle_field", "glow_orb"):
            times.append((round(min(o.end - 0.05, o.start + 0.6), 2), f"{o.id} {o.component}"))
    times.sort()
    if len(times) > max_frames:
        step = len(times) / max_frames
        times = [times[int(i * step)] for i in range(max_frames)]
    frames = []
    tw = 270 if plan.format.height >= plan.format.width else 480
    th_ = int(round(tw * plan.format.height / plan.format.width / 2)) * 2
    for t, label in times:
        fr = ff.read_frame_at(video, t, size=(tw, th_))
        if fr is not None:
            frames.append((t, fr, label))
    out = plan_dir / "review" / f"contact_sheet_{video.stem}.jpg"
    A.contact_sheet(frames, out, cols=6 if tw == 270 else 4, tile_w=tw)
    _say(f"[REVIEW] {out}")
    return out


def stage_validate(plan_dir: Path, video: Path, quality: str, fix: bool = True) -> dict:
    from .validate import validate
    plan_path = plan_dir / "edit_plan.json"
    plan = load_plan(plan_path)
    rep = validate(video, plan, quality, plan_path, fix, paths.TEMP / plan.project)
    A.save_json(rep, plan_dir / f"validation_{quality}.json")
    (plan_dir / f"VALIDATION_{quality}.md").write_text(validation_markdown(rep), encoding="utf-8")
    bad = [c["name"] for c in rep["checks"] if c["status"] in ("fail", "warn")]
    _say(f"[VALIDATE:{quality}] {rep['status']}" + (f" · atenção: {', '.join(bad)}" if bad else "") +
         (f" · fixes: {len(rep['fixes'])}" if rep["fixes"] else ""))
    return rep


# =========================================================================== PRESENTATION
def stage_present(deck_path: str, project: str | None = None, params: Parameters | None = None,
                  theme_overrides: dict | None = None, deck_overrides: dict | None = None, out_dir: Path | None = None) -> EditPlan:
    """Deck (deck.yaml) -> edit_plan.json + EDIT_PLAN.md: presentations with no camera footage."""
    from .presentation import create_presentation_plan
    deck = Path(deck_path).resolve()
    project = project or slug(deck.stem)
    pr = Project(project)
    plan = create_presentation_plan(deck, project, params, theme_overrides, deck_overrides)
    out = out_dir or pr.dir
    out.mkdir(parents=True, exist_ok=True)
    save_plan(plan, out / "edit_plan.json")
    (out / "EDIT_PLAN.md").write_text(plan_markdown(plan), encoding="utf-8")
    export_captions(plan, out)
    from .sfx_synth import build_library
    build_library()
    pr.save_meta(input=str(deck), mode="presentation", style=plan.style, deck=str(deck),
                 analyzed_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    _say(f"[PLAN:apresentação] {len(plan.segments)} cenas · {len(plan.overlays)} overlays · {len(plan.audio.sfx)} SFX · "
         f"{plan.format.width}x{plan.format.height}@{plan.format.fps:g} · {plan.duration:.1f}s -> {out / 'edit_plan.json'}")
    return plan


# =========================================================================== VARIANTS
def resolve_variant(base: Parameters, base_style: str, preset: str | None = None, sets: list[str] | None = None,
                    deltas: list[str] | None = None) -> tuple[Parameters, str, dict]:
    data = base.model_dump()
    style = base_style
    theme_over: dict = {}
    spec = dict(VARIANT_PRESETS.get(preset, {})) if preset else {}
    if preset and preset not in VARIANT_PRESETS:
        raise ValueError(f"preset desconhecido: {preset} ({', '.join(VARIANT_PRESETS)})")
    for k, v in spec.items():
        if k == "style":
            style = v
        elif k == "theme":
            theme_over = deep_merge(theme_over, v)
        elif k == "pacing":
            if v in ("+1", "-1"):
                i = PACING_ORDER.index(data["pacing"] or "normal") + (1 if v == "+1" else -1)
                data["pacing"] = PACING_ORDER[max(0, min(3, i))]
            else:
                data["pacing"] = v
        elif isinstance(v, (int, float)) and k in data and isinstance(data[k], (int, float)):
            data[k] = round(data[k] * v, 3)
        else:
            data[k] = v
    for d in deltas or []:
        k, _, v = d.partition("=")
        key = DELTA_KEYS.get(k.strip().lower(), k.strip())
        v = v.strip()
        if v.endswith("%"):
            data[key] = round(data[key] * (1 + float(v[:-1]) / 100), 3)
        else:
            data[key] = float(v)
    for s_ in sets or []:
        k, _, v = s_.partition("=")
        k, v = k.strip(), v.strip()
        if k == "style":
            style = v
            continue
        if k.startswith("theme."):
            node = theme_over
            parts = k.split(".")[1:]
            for p in parts[:-1]:
                node = node.setdefault(p, {})
            node[parts[-1]] = _coerce(v)
            continue
        data[k] = _coerce(v)
    return Parameters(**data), normalize_style(style), theme_over


def _coerce(v: str):
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    if v.lower() in ("none", "null"):
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def stage_variant(project: str, name: str, preset: str | None = None, sets: list[str] | None = None,
                  deltas: list[str] | None = None) -> tuple[EditPlan, Path]:
    pr = Project(project)
    base_plan = load_plan(pr.plan_path) if pr.plan_path.exists() else None
    base_params = base_plan.parameters if base_plan else Parameters()
    base_style = base_plan.style if base_plan else pr.meta.get("style", "tech_motion")
    params, style, theme_over = resolve_variant(base_params, base_style, preset, sets, deltas)
    if base_plan and base_plan.theme_overrides:
        theme_over = deep_merge(base_plan.theme_overrides, theme_over)
    out = pr.dir / "variants" / slug(name)
    _say(f"[VARIANT] {name}: style={style} format={params.format or 'vertical'} fps={params.fps or 30:g} pacing={params.pacing} "
         f"cuts×{params.cut_intensity} zoom×{params.zoom_intensity} text×{params.text_density} sfx×{params.sfx_density}")
    if pr.meta.get("mode") == "presentation":
        plan = stage_present(pr.meta["deck"], project, params, theme_over, {"style": style}, out_dir=out)
    else:
        plan = stage_plan(project, style, params, theme_over, out_dir=out, analysis_dir=pr.analysis)
    return plan, out


def _say(msg: str):
    print(msg, flush=True)
    log.info(msg)
