"""Minimal automated tests: units (easing, theme, semantics, schema, captions, components) + one end-to-end
integration (synthetic clip -> analysis -> plan -> draft render -> validation), without Whisper.

    python -m pytest tests -q
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_TMP = Path(tempfile.mkdtemp(prefix="video_skill_test_"))
os.environ.pop("VIDEO_EDIT_OUTPUT", None)
os.environ["VIDEO_SKILL_OUTPUT"] = str(_TMP / "output")
os.environ["VIDEO_SKILL_TEMP"] = str(_TMP / "temp")
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from engine import easing  # noqa: E402
from engine.theme import load_theme  # noqa: E402


# --------------------------------------------------------------------------- units
def test_easing_endpoints_and_curves():
    for name in easing.names():
        f = easing.get(name)
        if name == "bump":
            continue
        assert abs(f(0.0)) < 1e-6, name
        assert abs(f(1.0) - 1.0) < 1e-6, name
    smooth = easing.get("smooth")
    assert smooth(0.3) > 0.6            # expo-out family: fast start
    assert easing.get("cubic-bezier(.16,1,.3,1)")(0.5) == pytest.approx(smooth(0.5))
    assert easing.keyframes(0.5, [(0, 1.0), (1, 1.15)], "linear") == pytest.approx(1.075)


def test_theme_inheritance_and_override():
    road = load_theme("road_engineering")
    assert road["name"] == "ROAD_ENGINEERING"
    assert road["captions"]["mode"] == "karaoke_box"          # from engineering
    assert road["colors"]["background"] == "#050505"          # from theme.yaml
    t = load_theme("tech_motion", {"colors": {"primary": "#00FFC3"}})
    assert t["colors"]["primary"] == "#00FFC3"
    for st in ("tech_motion", "engineering", "road_engineering", "cinematic", "corporate", "high_retention"):
        assert load_theme(st)["style_id"] == st


def _words(text: str, t0: float = 0.0, step: float = 0.32, gap_after_punct: float = 0.35):
    out, t = [], t0
    for w in text.split():
        out.append({"text": w, "start": round(t, 3), "end": round(t + step * 0.85, 3)})
        t += step + (gap_after_punct if w.endswith((".", "?", "!")) else 0)
    return out


TRANSCRIPT = ("Você sabia que dá pra projetar a drenagem em minutos? O problema é que isso demora horas manualmente. "
              "São três etapas. Primeiro, o levantamento com drone. Segundo, o modelo no Civil 3D. "
              "Terceiro, um script em Python. Antes, eram 8 horas de trabalho. Agora, leva 15 minutos. "
              "Isso reduziu o tempo em isso reduziu o tempo em 90%. No trecho da BR 000 km 142 a água escoa pela sarjeta. "
              "Comenta DRENAGEM que eu te mando o script.")


def test_semantic_intents_and_cleanup():
    from engine import semantic
    words = _words(TRANSCRIPT)
    sem = semantic.analyze({"words": words, "duration": words[-1]["end"], "language": "pt"})
    intents = {i["type"]: i for p in sem["phrases"] for i in p["intents"]}
    assert intents["steps"]["n"] == 3 and len(intents["steps"]["items"]) == 3
    assert "time" in intents and "before_after" in intents and "percent" in intents
    assert intents["location"]["km"] == "142" and intents["location"]["road"] == "BR-000"
    assert intents["cta"]["kind"] == "comment" and intents["cta"]["keyword"].upper() == "DRENAGEM"
    assert sem["phrases"][0]["role"] == "hook" and sem["phrases"][-1]["role"] == "cta"
    retake = [w["text"] for w in sem["words"] if w["retake"]]
    assert retake[:3] == ["Isso", "reduziu", "o"]               # in-phrase restart detected
    assert not any(i["type"] == "quantity" and i.get("value") == 116 for p in sem["phrases"] for i in p["intents"])


def test_schema_rejects_overlapping_segments():
    from engine.schema import EditPlan
    base = {"project": "x", "duration": 2.0, "sources": {"main": {"path": "a.mp4"}},
            "segments": [{"id": "a", "start": 0, "end": 1.2, "src_in": 0, "src_out": 1.2},
                         {"id": "b", "start": 1.0, "end": 2.0, "src_in": 2, "src_out": 3}]}
    with pytest.raises(Exception):
        EditPlan.model_validate(base)
    base["segments"][1]["start"] = 1.2
    plan = EditPlan.model_validate(base)
    assert plan.segments[1].start == 1.2


def test_caption_grouping_and_exports():
    from components.captions import group_words, to_ass, to_srt
    words = _words("Esse processo demora horas para ser feito manualmente. São três etapas simples.")
    groups = group_words(words, max_words=6, max_chars=34)
    assert len(groups) >= 2 and all(len(g["words"]) <= 7 for g in groups)
    assert groups[0]["words"][-1]["text"].endswith(".") or len(groups[0]["words"]) <= 6
    srt = to_srt(groups)
    assert "-->" in srt and "manualmente" in srt
    ass = to_ass(groups, load_theme("tech_motion"))
    assert "[V4+ Styles]" in ass and "\\kf" in ass


def test_every_component_renders():
    import components
    from components.base import REGISTRY, RenderContext, create
    from engine.gallery import DEMO_PROPS, SKIP
    from engine.raster import Canvas, scene_background
    th = load_theme("tech_motion")
    ctx = RenderContext(th, 270, 480, 30)
    bg = scene_background(270, 480, th)
    names = sorted({c.name for c in REGISTRY.values()} - SKIP)
    assert len(names) >= 55
    for n in names:
        comp = create({"id": n, "component": n, "start": 0, "end": 2, "props": DEMO_PROPS.get(n, {})}, ctx)
        cv = Canvas(bg.copy())
        for t in (0.05, 0.6, 1.95):
            comp.render(cv, t)
        assert cv.to_u8().shape == (480, 270, 3)


def test_transitions_shapes():
    from components import transitions
    a = np.full((64, 36, 3), 30, np.uint8)
    b = np.full((64, 36, 3), 200, np.uint8)
    for k in transitions.KINDS:
        out = transitions.apply(k, a, b, 0.5)
        assert out.shape == a.shape and out.dtype == np.uint8, k
        assert transitions.apply(k, a, b, 1.0).mean() > 150, k   # always ends on the incoming shot


# --------------------------------------------------------------------------- integration
@pytest.fixture(scope="module")
def synthetic_clip():
    from engine import ffmpeg as ff
    path = _TMP / "clip.mp4"
    ff.run(["-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=7",
            "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=7", "-af", "volume=0.3",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)])
    return path


def test_end_to_end_draft(synthetic_clip):
    from engine import analysis as A
    from engine import pipeline as P
    from engine import semantic
    from engine.schema import Parameters, load_plan
    pr = P.Project("it_test")
    A.analyze_video(synthetic_clip, pr.analysis, samples=8)
    A.analyze_audio(synthetic_clip, pr.analysis, pr.tmp)
    text = "São três etapas. Primeiro, medir. Segundo, projetar. Terceiro, executar. Comenta OBRA."
    words = _words(text, t0=0.3, step=0.28)
    tr = {"words": words, "segments": [], "duration": 7.0, "language": "pt", "engine": "fake"}
    A.save_json(tr, pr.analysis / "transcript.json")
    A.save_json(semantic.analyze(tr), pr.analysis / "semantic.json")
    A.save_json({"cuts": [], "shots": []}, pr.analysis / "scenes.json")
    pr.save_meta(input=str(synthetic_clip), style="tech_motion")
    plan = P.stage_plan("it_test", "tech_motion", Parameters(pacing="fast"))
    assert plan.duration > 3 and plan.segments and any(o.component == "steps" for o in plan.overlays)
    assert all(o.reason for o in plan.overlays)                       # every element has a narrative reason
    assert (pr.dir / "EDIT_PLAN.md").read_text(encoding="utf-8").count("Gate de aprovação") == 1
    out = P.stage_render(pr.dir, "draft", workers=2)
    assert out.exists() and out.stat().st_size > 10_000
    rep = P.stage_validate(pr.dir, out, "draft", fix=False)
    statuses = {c["name"]: c["status"] for c in rep["checks"]}
    for key in ("resolução", "proporção 9:16", "FPS", "codec H.264 / yuv420p", "duração", "áudio", "decodificação completa"):
        assert statuses[key] == "pass", (key, statuses[key])
    variant, vdir = P.stage_variant("it_test", "agressiva", "aggressive")
    assert variant.parameters.pacing == "aggressive" and variant.parameters.cut_intensity > 1.0
    assert load_plan(vdir / "edit_plan.json").duration <= plan.duration + 0.01


# --------------------------------------------------------------------------- formats, logos, presentation
def test_formats_share_the_same_scale():
    from components.base import RenderContext
    v = load_theme("tech_motion", fmt="vertical")
    land = load_theme("engineering", fmt="16:9")
    assert (v["format"]["width"], v["format"]["height"]) == (1080, 1920)
    assert (land["format"]["width"], land["format"]["height"], land["format"]["name"]) == (1920, 1080, "landscape")
    assert land["motion"]["split_dir"] == "horizontal" and land["spacing"]["safe_zone"]["bottom"] < 0.12
    assert RenderContext(v, 1080, 1920, 60).px == RenderContext(land, 1920, 1080, 60).px == 1.0   # px@1080 on the short side
    assert load_theme("tech_motion", {"format": {"name": "square"}})["format"]["height"] == 1080


def test_logos_and_glyph_fallback():
    from components.base import RenderContext
    from components.media import logo_tile, perspective
    from engine.logos import info, tools_in
    from engine.raster import text_sprite
    from engine import fonts
    th = load_theme("tech_motion")
    ctx = RenderContext(th, 540, 960, 30)
    assert info("Civil 3D")["mono"] == "C3D" and info("python")["slug"] == "python"
    assert tools_in("modelo no Civil 3D e script em Python") == ["Civil 3D", "Python"]
    assert tools_in("um resultado excelente") == []
    for name in ("python", "Civil 3D", "Ferramenta Nova"):            # svg, monogram, unknown
        t = logo_tile(ctx, name, 120)
        assert t.img.shape[2] == 4 and t.img[..., 3].max() > 0.9
    img, cx, cy = perspective(np.ones((40, 80, 4), np.float32), 10, -30)
    assert img.shape[0] > 0 and 0 < cx < img.shape[1]
    s = text_sprite("★ ✓", fonts.get(th, "mono", 40))                 # glyphs missing in JetBrains Mono -> fallback
    assert s.img[..., 3].sum() > 50


def test_new_components_render_in_landscape():
    import components  # noqa: F401
    from components.base import RenderContext, create
    from engine.gallery import DEMO_PROPS
    from engine.raster import Canvas, scene_background
    th = load_theme("tech_motion", fmt="landscape")
    ctx = RenderContext(th, 480, 270, 30)
    bg = scene_background(480, 270, th)
    for n in ("app_icons", "logo_reveal", "terminal", "app_window", "device", "option_cards", "comparison_table",
              "gantt", "bar_compare", "kpi_row", "callouts", "compare_slider", "title_card", "section_title", "scene_heading",
              "carousel", "end_card", "chat_poll", "file_chip"):
        comp = create({"id": n, "component": n, "start": 0, "end": 3, "props": DEMO_PROPS.get(n, {})}, ctx)
        cv = Canvas(bg.copy())
        for t in (0.05, 1.2, 2.9):
            comp.render(cv, t)
        assert cv.to_u8().shape == (270, 480, 3), n


def test_presentation_deck_to_plan(tmp_path):
    from engine import pipeline as P
    from engine.schema import Parameters
    deck = tmp_path / "deck.yaml"
    deck.write_text("""
title: Teste
format: landscape
fps: 60
narration: none
music: none
scenes:
  - {type: title, title: Alternativas, subtitle: duas opções}
  - type: alternatives
    heading: Opções
    items: [{name: Bueiro, metric: "R$ 1,0 mi"}, {name: Galeria, metric: "R$ 2,0 mi"}]
    recommend: 0
  - {type: matrix, options: [A, B], criteria: [Custo, Prazo], scores: [[5, 2], [4, 3]]}
  - {type: bars, items: [{label: A, value: 1.0}, {label: B, value: 2.0}], prefix: "R$ ", suffix: " mi"}
  - {type: end, handle: "@teste"}
""", encoding="utf-8")
    plan = P.stage_present(str(deck), "deck_test", Parameters())
    assert (plan.format.width, plan.format.height, plan.format.fps) == (1920, 1080, 60)
    assert len(plan.segments) == 5 and all(s.visual == "motion" for s in plan.segments)
    comps = {o.component for o in plan.overlays}
    assert {"title_card", "option_cards", "comparison_table", "bar_compare", "end_card", "scene_heading"} <= comps
    assert all(o.reason for o in plan.overlays)
    ends = [s.end for s in plan.segments]
    bar = 60 / 100 * 2                                                   # no narration -> cuts on the bar grid
    assert all(abs(e / bar - round(e / bar)) < 1e-6 for e in ends)
    vplan, _ = P.stage_variant("deck_test", "reel", "vertical")
    assert (vplan.format.width, vplan.format.height) == (1080, 1920)


# --------------------------------------------------------------------------- HyperFrames bridge
def test_hyperframes_templates_follow_the_contract():
    import re
    from engine import hyperframes as hf
    names = hf.list_templates()
    assert len(names) >= 7
    css = hf.theme_css(load_theme("tech_motion"))
    assert "--primary: #5BFF4A" in css and "--primary-rgb: 91, 255, 74" in css and "@font-face" in css
    for n in names:
        html = hf.template_path(n).read_text(encoding="utf-8")
        assert isinstance(hf.template_variables(n), list) and hf.template_variables(n), n      # declared variables (valid JSON)
        for token in ('data-composition-id="main"', 'data-duration="{{DURATION}}"', 'data-width="{{W}}"', 'data-height="{{H}}"',
                      "window.__timelines.main", "paused: true", 'src="gsap.min.js"', 'href="theme.css"', "scale({{S}})"):
            assert token in html, (n, token)
        code = re.sub(r"//.*", "", html)
        for banned in ("Math.random", "Date.now", "requestAnimationFrame", "setTimeout", "setInterval", "cdn.", 'src="http', "fetch("):
            assert banned not in code, (n, banned)                                             # deterministic + offline
        filled = hf._fill(html, 720, 1280, 30, 3.0)
        assert "{{" not in filled and 'data-width="720"' in filled, n


def test_hyperframes_piece_renders_with_alpha():
    from engine import hyperframes as hf
    if not hf.available():
        pytest.skip("HyperFrames não instalado (scripts/setup_hyperframes.py)")
    from components.hyperframes_clip import _RGBAReader
    out = hf.render_piece("kpi_odometer", {"value": 42, "decimals": 0, "label": "TESTE"}, 360, 640, 15, 1.2,
                          load_theme("tech_motion"), alpha=True, quality="draft")
    r = _RGBAReader(str(out), (360, 640), 15)
    frames = []
    while (f := r.read()) is not None:
        frames.append(f)
    assert len(frames) >= 16
    a = frames[-1][..., 3]
    assert a.min() == 0 and a.max() > 200            # transparent background, opaque card
    assert hf.render_piece("kpi_odometer", {"value": 42, "decimals": 0, "label": "TESTE"}, 360, 640, 15, 1.2,
                           load_theme("tech_motion"), quality="draft") == out   # same inputs -> cache hit


# --------------------------------------------------------------------------- HyperFrames catalog blocks
TEST_BLOCK = """<!doctype html>
<html lang="en" data-composition-variables='[{"id":"title","type":"string","default":"Ola"},
  {"id":"accent","type":"color","role":"style","default":"#0a84ff"}]'>
<head><meta charset="utf-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Libre+Franklin:wght@400;700&display=block" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
<style>
@font-face { font-family: "T Inter"; font-weight: 700; src: url(https://cdn.jsdelivr.net/fontsource/fonts/inter@latest/latin-700-normal.woff2) format("woff2"); }
html, body { margin: 0; width: 480px; height: 270px; overflow: hidden; background: transparent; }
#t-root { --t-accent: #0a84ff; position: relative; width: 480px; height: 270px; font-family: "Libre Franklin", sans-serif; }
#box { position: absolute; left: 140px; top: 60px; width: 200px; height: 100px; border-radius: 16px; opacity: 0; }
#lbl { position: absolute; left: 0; right: 0; top: 190px; text-align: center; color: #fff; font-size: 28px; }
</style></head>
<body><div id="t-root" data-composition-id="t-block" data-start="0" data-duration="1" data-width="480" data-height="270">
<div id="box"></div><div id="lbl"></div></div>
<script>
var CONFIG = { label: "padrao", // comentario {x}
  boxes: 1 };
var v = (window.__hyperframes && window.__hyperframes.getVariables && window.__hyperframes.getVariables()) || {};
document.getElementById("lbl").textContent = CONFIG.label + " " + (v.title || "");
document.getElementById("box").style.background = v.accent || "#0a84ff";
var tl = gsap.timeline({ paused: true });
tl.to("#box", { opacity: 1, duration: 0.4 }, 0);
window.__timelines = window.__timelines || {};
window.__timelines["t-block"] = tl;
</script></body></html>
"""


def _test_block(root: Path) -> Path:
    from engine import hf_blocks as hb
    d = root / "t-block"
    d.mkdir(parents=True, exist_ok=True)
    (d / "t-block.html").write_text(TEST_BLOCK, encoding="utf-8")
    meta = hb._scan_meta({"name": "t-block", "dimensions": {"width": 480, "height": 270}, "duration": 1, "tags": []},
                         d, "t-block.html")
    (d / "block.json").write_text(json.dumps(meta), encoding="utf-8")
    return d


def test_hf_block_adapter_is_offline_and_themed(tmp_path):
    from engine import hf_blocks as hb
    th = load_theme("tech_motion")
    d = _test_block(tmp_path)
    meta = hb.load_meta(d)
    assert meta["transparent"] and meta["config_keys"] == ["label", "boxes"] and meta["fonts_aliased"] == ["Libre Franklin"]
    assert [v["id"] for v in meta["variables"]] == ["title", "accent"]
    html = hb.adapt(TEST_BLOCK, meta, th, config={"label": "Bueiro </script>"}, replace={"font-size: 28px": "font-size: 30px"},
                    css="#lbl{letter-spacing:.1em}", duration=2.5)
    assert "https://" not in html.replace("http://www.w3.org", "")                      # renders offline
    assert 'src="gsap/gsap.min.js"' in html and "fonts/Inter-Bold.ttf" in html
    assert "font-family:'Libre Franklin'" in html                                       # remote family -> local alias
    assert 'Object.assign({ label: "padrao"' in html and "<\\/script>" in html          # config merged, script-safe
    assert "font-size: 30px" in html and 'data-duration="2.500"' in html                  # replace + timing=fit
    assert f"--t-accent:{th['colors']['primary']} !important" in html                    # accent CSS var -> theme
    with pytest.raises(ValueError):
        hb.apply_replace(TEST_BLOCK, {"texto que não existe": "x"})                     # never fails silently
    with pytest.raises(ValueError):
        hb.adapt(TEST_BLOCK.replace("</body>", '<img src="https://example.com/x.png"></body>'), meta, th)
    assert hb.skin_variables(meta, {}, th)["accent"] == th["colors"]["primary"]
    assert hb.skin_variables(meta, {"accent": "#ff0000"}, th)["accent"] == "#ff0000"    # the plan always wins
    assert hb.fit_size((1920, 1080), (1080, 1920)) == (1080, 608)
    assert hb.fit_size((1920, 1080), (1280, 720)) == (1280, 720)
    assert hb.fit_size((1920, 1080), (1920, 1080), box=[960, 540]) == (960, 540)


def test_hf_vendor_rewrites_cdn_modules(tmp_path, monkeypatch):
    from engine import hf_blocks as hb
    monkeypatch.setenv("VIDEO_SKILL_HF_HOME", str(tmp_path / "hf"))
    fake = {"https://cdn.jsdelivr.net/npm/three@0.184.0/+esm": b"export const A = 1;",
            "https://cdn.jsdelivr.net/npm/three@0.184.0/examples/jsm/geo/Box.js/+esm":
                b'import{A as a}from"/npm/three@0.184.0/+esm";export const B=a;'}
    monkeypatch.setattr(hb, "_get", lambda url, limit=0: fake[url])
    d = tmp_path / "blk"
    d.mkdir()
    (d / "b.html").write_text('<script type="importmap">{"imports": {"three": "https://cdn.jsdelivr.net/npm/three@0.184.0/+esm"}}'
                              '</script><script type="module">import * as T from "three";\n'
                              'import { B } from "https://cdn.jsdelivr.net/npm/three@0.184.0/examples/jsm/geo/Box.js/+esm";'
                              '</script>', encoding="utf-8")
    vend = hb._vendor(d, "b.html", say=lambda *a: None)
    assert len(vend) == 2
    html = (d / "b.html").read_text(encoding="utf-8")
    assert "https://" not in html and './vendor/cdn.jsdelivr.net/npm/three@0.184.0/_esm.js' in html
    box = (d / "vendor/cdn.jsdelivr.net/npm/three@0.184.0/examples/jsm/geo/Box.js/_esm.js").read_text(encoding="utf-8")
    assert 'from"../../../../_esm.js"' in box                                            # nested import -> relative


def test_hf_block_renders_fitted_and_cropped(tmp_path):
    from engine import hf_blocks as hb, hyperframes as hf
    if not hf.available():
        pytest.skip("HyperFrames não instalado (scripts/setup_hyperframes.py)")
    from components.hyperframes_clip import _RGBAReader
    th = load_theme("tech_motion", fmt="vertical")
    d = _test_block(tmp_path)
    p = hf.prepare_overlay({"block": str(d), "variables": {"title": "km 142"}, "crop": [0.25, 0, 0.75, 1]}, 1.6,
                           360, 640, 15, th, "draft")
    assert p["_size"] == [360, 404] and not p["_full"] and p["_crop"] == [0.25, 0.0, 0.75, 1.0]
    assert p["_native"] == 1.0 and Path(p["_file"]).suffix == ".mov"                    # transparent block -> MOV
    r = _RGBAReader(p["_file"], tuple(p["_size"]), 15, p["_crop"])
    frames = []
    while (f := r.read()) is not None:
        frames.append(f)
    assert len(frames) >= 14                                                            # native 1 s (held by the clip)
    last = frames[-1]
    assert last[..., 3].min() == 0 and last[..., 3].max() > 200
    c = last[110, 180]                                                                  # box centre: theme primary
    assert c[1] > 180 and c[0] < 140 and c[3] > 200


def test_deck_block_scene_and_per_format_keys(tmp_path):
    from engine import pipeline as P
    from engine.schema import Parameters
    d = _test_block(tmp_path)
    deck = tmp_path / "deck.yaml"
    deck.write_text(f"""
title: Blocos
narration: none
music: none
scenes:
  - type: html
    block: {d.as_posix()}
    heading: Ficha
    config: {{label: Bueiro}}
    vertical: {{crop: [0.1, 0.2, 0.9, 0.8]}}
""", encoding="utf-8")
    land = P.stage_present(str(deck), "deck_block_land", Parameters())
    vert = P.stage_present(str(deck), "deck_block_vert", Parameters(format="vertical"))
    ol = next(o for o in land.overlays if o.component == "hyperframes")
    ov = next(o for o in vert.overlays if o.component == "hyperframes")
    assert Path(ol.props["block"]) == d and ol.props["config"] == {"label": "Bueiro"}
    assert "crop" not in ol.props and ov.props["crop"] == [0.1, 0.2, 0.9, 0.8]
    assert ol.props["scale"] == 0.84                                     # heading on top -> block steps back


def test_hdr_hlg_input_is_tonemapped_to_sdr(tmp_path):
    """Clipe HLG sintético (como o do iPhone): a leitura deve converter para BT.709, sem cor lavada."""
    import numpy as np
    from engine import ffmpeg as ff
    if not ff.has_zscale():
        pytest.skip("FFmpeg sem zscale")
    hlg = tmp_path / "hlg.mp4"
    ff.run(["-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0xB04030:s=320x240:d=0.5:r=30",
            "-vf", "zscale=tin=bt709:pin=bt709:min=bt709:rin=pc:t=arib-std-b67:p=bt2020:m=bt2020nc:r=tv:npl=100,format=yuv420p10le",
            "-c:v", "libx265", "-tag:v", "hvc1",
            "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", str(hlg)])
    assert ff.probe(hlg)["color_transfer"] == "arib-std-b67"
    assert ff.hdr_filter(hlg)
    out = ff.read_frame_at(hlg, 0.1).astype(float)
    raw = np.frombuffer(__import__("subprocess").run(
        [ff.ffmpeg_bin(), "-v", "error", "-i", str(hlg), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True).stdout, np.uint8).reshape(240, 320, 3).astype(float)
    sat = lambda a: float((a.max(axis=2) - a.min(axis=2)).mean())
    assert sat(out) > sat(raw) + 10      # sem conversão a cor sai lavada


def test_sdr_input_is_left_alone(synthetic_clip):
    from engine import ffmpeg as ff
    clip = synthetic_clip[0] if isinstance(synthetic_clip, (tuple, list)) else synthetic_clip
    assert ff.hdr_filter(clip) is None
