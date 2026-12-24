"""Automatic QA of a rendered file against its plan, with auto-fixes where possible.

Checks: file/decoding, resolution, aspect, fps, codec/pix_fmt, duration, audio stream, loudness,
true peak/clipping, black frames, frozen frames, text inside platform safe zones, missing sources /
assets / SFX / music, font fallbacks.
Fixes: regenerate missing SFX/music, re-mix + remux audio when loudness is off, nudge text overlays
back inside the safe zone (requires re-render; returned in `needs_rerender`).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import ffmpeg as ff
from . import fonts
from .schema import EditPlan, save_plan
from .theme import theme_for_plan


def _check(name, status, detail=""):
    return {"name": name, "status": status, "detail": detail}


def validate(video: Path, plan: EditPlan, quality: str = "final", plan_path: Path | None = None, fix: bool = False,
             tmp: Path | None = None) -> dict:
    checks, fixes = [], []
    needs_rerender = False
    theme = theme_for_plan(plan)
    from .timeline import QUALITY
    sc = QUALITY[quality]["scale"]
    expW = int(round(plan.format.width * sc / 2) * 2)
    expH = int(round(plan.format.height * sc / 2) * 2)
    k = ff.pixel_upscale()          # pixel-art render: composed small, encoded k× larger (nearest neighbour)
    expW, expH = expW * k, expH * k
    # ------------------------------------------------------------ inputs & assets
    missing = [k for k, s in plan.sources.items() if not Path(s.path).exists()]
    checks.append(_check("fontes de mídia (sources)", "fail" if missing else "pass", ", ".join(missing) or f"{len(plan.sources)} ok"))
    asset_missing = []
    for o in plan.overlays:
        for key in ("path", "kml", "dxf", "html"):
            v = (o.props or {}).get(key)
            if isinstance(v, str) and v and not Path(v).exists():
                asset_missing.append(f"{o.id}:{key}")
        if (o.props or {}).get("block"):
            from .hf_blocks import available as block_ok
            if not block_ok(o.props["block"]):
                asset_missing.append(f"{o.id}:bloco {o.props['block']} (hf_blocks.py add)")
    checks.append(_check("assets dos componentes", "fail" if asset_missing else "pass", ", ".join(asset_missing) or "ok"))
    from .paths import SFX_DIR
    sfx_missing = sorted({c.type for c in plan.audio.sfx if not (Path(c.file).exists() if c.file else (SFX_DIR / f"{c.type}.wav").exists())})
    if sfx_missing and fix:
        from .sfx_synth import build_library
        build_library()
        fixes.append(f"Biblioteca de SFX regenerada ({', '.join(sfx_missing)})")
        sfx_missing = []
    checks.append(_check("SFX", "fail" if sfx_missing else "pass", ", ".join(sfx_missing) or f"{len(plan.audio.sfx)} cues ok"))
    if plan.audio.music.enabled and plan.audio.music.track and not plan.audio.music.track.startswith("generated:"):
        ok = Path(plan.audio.music.track).exists()
        checks.append(_check("música", "pass" if ok else "fail", plan.audio.music.track))
    fr = fonts.report(theme)
    fb = [f"{k}→{Path(v['file']).name if v['file'] else 'default'}" for k, v in fr.items() if v["fallback_used"]]
    checks.append(_check("fontes tipográficas", "warn" if fb else "pass",
                         ("fallback: " + ", ".join(fb) + " (coloque Inter/JetBrains Mono em assets/fonts)") if fb else "preferidas"))
    # ------------------------------------------------------------ the render
    if not video.exists() or video.stat().st_size == 0:
        checks.append(_check("render", "fail", "arquivo não existe"))
        return _finish(video, checks, fixes, needs_rerender)
    errs = ff.decode_check(video)
    checks.append(_check("decodificação completa", "fail" if errs else "pass", "; ".join(errs[:3]) or "sem erros"))
    info = ff.probe(video)
    checks.append(_check("resolução", "pass" if (info["width"], info["height"]) == (expW, expH) else "fail",
                         f"{info['width']}×{info['height']} (esperado {expW}×{expH})"))
    ar = info["width"] / max(1, info["height"])
    exp_ar = plan.format.width / max(1, plan.format.height)
    checks.append(_check(f"proporção {plan.format.aspect}", "pass" if abs(ar - exp_ar) < 0.01 else "fail", f"{ar:.4f}"))
    max_fps = QUALITY[quality].get("max_fps")
    exp_fps = min(plan.format.fps, max_fps) if max_fps else plan.format.fps
    checks.append(_check("FPS", "pass" if abs(info["fps"] - exp_fps) < 0.05 else "fail", f"{info['fps']:.3f} (esperado {exp_fps:g})"))
    checks.append(_check("codec H.264 / yuv420p", "pass" if info["vcodec"] == "h264" and (info["pix_fmt"] or "").startswith("yuv420p") else "fail",
                         f"{info['vcodec']} / {info['pix_fmt']}"))
    dd = abs(info["duration"] - plan.duration)
    checks.append(_check("duração", "pass" if dd < 3 / exp_fps + 0.08 else ("warn" if dd < 0.5 else "fail"),
                         f"{info['duration']:.2f}s (plano {plan.duration:.2f}s)"))
    br = info.get("bitrate", 0)
    checks.append(_check("bitrate", "pass" if (quality != "final" or br >= 3_000_000) else "warn", f"{br / 1e6:.1f} Mb/s"))
    if not info["has_audio"]:
        checks.append(_check("áudio", "fail", "sem trilha de áudio"))
    else:
        checks.append(_check("áudio", "pass" if info["acodec"] == "aac" and info["sample_rate"] == 48000 else "warn",
                             f"{info['acodec']} {info['sample_rate']} Hz {info['channels']}ch"))
        loud = ff.loudness(video)
        I, TP = loud.get("integrated_lufs"), loud.get("true_peak_dbtp")
        tgt = plan.audio.loudness_target
        ok_i = I is not None and abs(I - tgt) <= 1.0
        ok_tp = TP is not None and TP <= plan.audio.true_peak + 0.5
        st = "pass" if ok_i and ok_tp else "warn"
        if not (ok_i and ok_tp) and fix and tmp is not None:
            try:
                from .audio import mix
                mix_wav = tmp / "mix_fix.wav"
                mix(plan, tmp, mix_wav)
                fixed = video.with_name(video.stem + "_audiofix" + video.suffix)
                ff.run(["-y", "-v", "error", "-i", str(video), "-i", str(mix_wav), "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest",
                        "-movflags", "+faststart", str(fixed)])
                fixed.replace(video)
                loud = ff.loudness(video)
                I, TP = loud.get("integrated_lufs"), loud.get("true_peak_dbtp")
                fixes.append(f"Áudio re-mixado e remuxado: {I} LUFS / {TP} dBTP")
                st = "fixed"
            except Exception as e:
                fixes.append(f"Falha ao corrigir áudio: {e}")
        checks.append(_check("loudness / true peak / clipping", st, f"{I} LUFS (alvo {tgt}) · TP {TP} dBTP · LRA {loud.get('lra')}"))
    blacks = ff.blackdetect(video, 0.25)
    tot = sum(b - a for a, b in blacks)
    checks.append(_check("frames pretos", "pass" if not blacks else ("warn" if tot < 1.0 else "fail"),
                         ", ".join(f"{a:.2f}-{b:.2f}s" for a, b in blacks[:5]) or "nenhum"))
    frz = ff.freezedetect(video, -60, 2.5)
    checks.append(_check("frames congelados", "pass" if not frz else "warn",
                         ", ".join(f"{a:.2f}-{b:.2f}s" for a, b in frz[:5]) or "nenhum"))
    # ------------------------------------------------------------ safe zones
    log_path = video.parent / f"render_log_{quality}.json"
    if log_path.exists():
        rl = json.loads(log_path.read_text(encoding="utf-8"))
        Wr, Hr = rl["render_size"]
        szn = theme["spacing"]["safe_zone"]
        tol = 0.012
        bad = []
        for oid, (x0, y0, x1, y1) in rl.get("text_bboxes", {}).items():
            nx0, ny0, nx1, ny1 = x0 / Wr, y0 / Hr, x1 / Wr, y1 / Hr
            if nx0 < szn["left"] - tol or ny0 < szn["top"] - tol or nx1 > 1 - szn["right"] + tol or ny1 > 1 - szn["bottom"] + tol:
                bad.append((oid, (nx0, ny0, nx1, ny1)))
        if bad and fix and plan_path is not None:
            moved = _fix_safe(plan, bad, szn)
            if moved:
                save_plan(plan, plan_path)
                fixes.append(f"Overlays reposicionados para a safe zone: {', '.join(moved)} (re-render necessário)")
                needs_rerender = True
        checks.append(_check("textos dentro da safe zone", "pass" if not bad else ("fixed" if needs_rerender else "warn"),
                             ", ".join(f"{o}" for o, _ in bad[:8]) or "todos dentro"))
    else:
        checks.append(_check("textos dentro da safe zone", "warn", "render_log ausente"))
    return _finish(video, checks, fixes, needs_rerender)


def _fix_safe(plan: EditPlan, bad, szn) -> list[str]:
    moved = []
    by_id = {o.id: o for o in plan.overlays}
    for oid, (x0, y0, x1, y1) in bad:
        base = oid.split("_g")[0]
        o = by_id.get(base)
        if o is None:
            continue
        dy = 0.0
        if y0 < szn["top"]:
            dy = szn["top"] - y0 + 0.01
        elif y1 > 1 - szn["bottom"]:
            dy = (1 - szn["bottom"]) - y1 - 0.01
        dx = 0.0
        if x0 < szn["left"]:
            dx = szn["left"] - x0 + 0.01
        elif x1 > 1 - szn["right"]:
            dx = (1 - szn["right"]) - x1 - 0.01
        if o.component == "captions" and "_g" in oid:
            gi = int(oid.split("_g")[1])
            groups = plan.captions.groups
            if gi < len(groups):
                groups[gi]["y"] = round(float(groups[gi].get("y", 0.7)) + dy, 4)
                moved.append(oid)
            continue
        safe_w = 1 - szn["left"] - szn["right"]
        safe_cx = szn["left"] + safe_w / 2
        width = x1 - x0
        cur_x = o.position.x if o.position.x is not None else (x0 + x1) / 2
        cur_y = o.position.y if o.position.y is not None else (y0 + y1) / 2
        if width > safe_w * 0.95:          # nearly full width: shrink and center on the safe area
            o.scale = round(o.scale * min(0.95, 0.92 * safe_w / max(1e-3, width)), 3)
            new_x = safe_cx
        else:
            new_x = cur_x + dx
        o.position.x = round(new_x, 4)
        o.position.y = round(cur_y + dy, 4)
        moved.append(oid)
    return moved


def _finish(video, checks, fixes, needs_rerender):
    st = "pass"
    if any(c["status"] == "fail" for c in checks):
        st = "fail"
    elif any(c["status"] == "warn" for c in checks):
        st = "warn"
    return {"file": str(video), "status": st, "checks": checks, "fixes": fixes, "needs_rerender": needs_rerender}
