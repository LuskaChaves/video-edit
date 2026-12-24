"""Planner: analysis + semantics + style + parameters -> EditPlan.

Principle: NARRATIVA -> INFORMAÇÃO -> ÊNFASE -> MOVIMENTO. Every overlay, transition and SFX
carries a `reason`. Cuts follow speech and pauses (never a blind every-N-seconds rule); shot
frequency, zoom energy, text and SFX density come from the pacing level x user multipliers.

The plan is deterministic for a given input + parameters (seeded), so variants
("mais agressiva", "mais clean") re-plan instantly from cached analysis.
"""
from __future__ import annotations

import logging
import math
import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from components import zoom as cam
from components.captions import group_words
from engine import paths
from engine.analysis import load_json
from engine.schema import (AudioSpec, CaptionSpec, EditPlan, FormatSpec, GradeSpec, MusicSpec, Overlay, Parameters,
                           SfxCue, Segment, SourceRef, TransitionSpec)
from engine.semantic import STOPWORDS, norm, short_label
from engine.theme import load_theme

log = logging.getLogger("engine.planner")

ROLE_PT = {"hook": "GANCHO", "context": "CONTEXTO", "problem": "PROBLEMA", "explanation": "EXPLICAÇÃO",
           "example": "EXEMPLO", "proof": "PROVA", "result": "RESULTADO", "cta": "CTA"}

# intent -> priority for becoming a motion scene (higher wins)
INTENT_PRIORITY = {"cta": 100, "steps": 90, "before_after": 85, "location": 82, "drainage": 80, "percent": 78,
                   "quantity": 76, "time": 74, "pavement": 72, "profile": 70, "process": 68, "negation": 66,
                   "problem": 64, "code": 62, "geotech": 60, "survey": 58, "design": 56, "road": 54, "result": 52,
                   "impact": 50, "question": 46, "tool": 44, "data": 40, "before": 38, "after": 38}


def _h(s: str) -> float:
    """Deterministic pseudo-random in [0,1) from a string."""
    return (zlib.crc32(s.encode()) % 10000) / 10000.0


@dataclass
class Chunk:
    src_in: float
    src_out: float
    out_in: float = 0.0
    words: list = field(default_factory=list)

    @property
    def dur(self):
        return self.src_out - self.src_in


class Planner:
    def __init__(self, project: str, input_path: str, style: str = "tech_motion", params: Parameters | None = None,
                 theme_overrides: dict | None = None, analysis_dir: Path | None = None):
        self.project = project
        self.input_path = str(Path(input_path).resolve())
        self.params = params or Parameters()
        self.style = style
        self.theme = load_theme(style, theme_overrides, self.params.format)
        self.theme_overrides = theme_overrides or {}
        self.adir = analysis_dir or (paths.project_dir(project) / "analysis")
        self.video = load_json(self.adir / "video.json", {}) or {}
        self.audio = load_json(self.adir / "audio.json", {}) or {}
        self.transcript = load_json(self.adir / "transcript.json", {}) or {}
        self.sem = load_json(self.adir / "semantic.json", {}) or {}
        self.assets = (load_json(self.adir / "assets_index.json", {}) or {}).get("assets", [])
        if self.params.pacing is None:
            self.params.pacing = self.theme["pacing"].get("default", "normal")
        pl = self.theme["pacing"]["levels"][self.params.pacing]
        self.P = dict(pl)
        self.P["max_shot"] = pl["max_shot"] / max(0.3, self.params.cut_intensity)
        self.P["min_shot"] = pl["min_shot"] / max(0.5, self.params.cut_intensity) ** 0.5
        self.P["motion_density"] = pl["motion_density"] * self.params.motion_density
        self.P["text_density"] = pl["text_density"] * self.params.text_density
        self.P["sfx_density"] = pl["sfx_density"] * self.params.sfx_density
        self.P["zoom"] = pl.get("zoom", 1.0) * self.params.zoom_intensity
        self.P["transition_rate"] = pl["transition_rate"] * self.params.transition_intensity
        fmt = self.theme["format"]
        self.fmt_name = fmt.get("name", "vertical")
        self.W, self.H = fmt["width"], fmt["height"]
        self.fps = float(self.params.fps or fmt["fps"])
        self.L = self.theme.get("layout", {})
        self.notes: list[str] = []
        self._ov = 0
        self.layout = self.params.layout if self.params.layout != "auto" else self.theme.get("motion", {}).get("layout", "full")
        if self.layout == "split" and self.video.get("content_type") != "talking_head":
            self.layout = "full"

    # ------------------------------------------------------------------ helpers
    def dx(self, f: float) -> float:
        """A width/offset tuned as a fraction of a 9:16 frame -> same pixel size as a fraction of this frame."""
        return f * min(self.W, self.H) / self.W

    def dy(self, f: float) -> float:
        return f * 1920 / 1080 * min(self.W, self.H) / self.H

    @property
    def cx(self) -> float:
        return float(self.L.get("center_x", 0.47))

    def face_out(self) -> dict | None:
        """Face center in OUTPUT-frame fractions (cover reframe), or None."""
        face = self.video.get("face")
        info = self.video.get("info", {})
        rf = self.video.get("reframe") or {}
        if not face or not info.get("width"):
            return None
        sw, sh = info["width"], info["height"]
        sc = max(self.W / sw, self.H / sh)
        vis_w, vis_h = self.W / sc, self.H / sc
        x0 = min(max(rf.get("cx", 0.5) * sw - vis_w / 2, 0), sw - vis_w)
        y0 = min(max(rf.get("cy", 0.5) * sh - vis_h / 2, 0), sh - vis_h)
        return {"cx": (face["cx"] * sw - x0) / vis_w, "cy": (face["cy"] * sh - y0) / vis_h,
                "w": face["w"] * sw / vis_w, "h": face["h"] * sh / vis_h}

    def accent_pos(self) -> dict:
        """Where light overlays go on footage: top band in 9:16, the free side of the frame in 16:9."""
        if self.L.get("side_text"):
            f = self.face_out()
            sx = 0.72 if (f is None or f["cx"] < 0.5) else 0.28
            return {"x": sx, "y": float(self.L.get("accent_y", 0.3))}
        if self.video.get("caption_slot", "lower") == "lower":
            return {"x": self.cx, "y": float(self.L.get("accent_y", 0.2))}
        return {"x": self.cx, "y": 0.66}

    def oid(self) -> str:
        self._ov += 1
        return f"ov_{self._ov:03d}"

    def src_to_out(self, t: float) -> float | None:
        for c in self.chunks:
            if c.src_in - 1e-3 <= t <= c.src_out + 1e-3:
                return c.out_in + (min(max(t, c.src_in), c.src_out) - c.src_in)
        return None

    # ------------------------------------------------------------------ 1. keep intervals
    def build_chunks(self):
        words = self.sem.get("words") or [dict(w, i=i) for i, w in enumerate(self.transcript.get("words", []))]
        phrases = self.sem.get("phrases", [])
        drop = set()
        if self.params.remove_fillers:
            drop |= {w["i"] for w in words if w.get("filler")}
        if self.params.remove_retakes:
            drop |= {w["i"] for w in words if w.get("retake")}
            for ph in phrases:
                if ph.get("is_retake"):
                    a, b = ph["word_idx"]
                    drop |= set(range(a, b + 1))
                    self.notes.append(f"Retake removido: “{ph['text'][:60]}”")
        dur = self.video.get("info", {}).get("duration") or self.transcript.get("duration") or 0
        kept = [w for w in words if w["i"] not in drop]
        pad, max_gap = self.P["pad"], self.P["max_gap"]
        chunks: list[Chunk] = []
        if kept:
            for w in kept:
                s, e = max(0.0, w["start"] - pad), min(dur, w["end"] + pad * 1.4)
                if chunks and s - chunks[-1].src_out <= max_gap:
                    chunks[-1].src_out = max(chunks[-1].src_out, e)
                    chunks[-1].words.append(w["i"])
                else:
                    if chunks and s < chunks[-1].src_out:
                        s = chunks[-1].src_out
                    chunks.append(Chunk(s, e, words=[w["i"]]))
        else:
            segs = self.audio.get("speech_segments") or [(0.0, dur)]
            for a, b in segs:
                s, e = max(0.0, a - pad), min(dur, b + pad)
                if chunks and s - chunks[-1].src_out <= max_gap:
                    chunks[-1].src_out = e
                else:
                    chunks.append(Chunk(s, e))
            self.notes.append("Sem transcrição: cortes baseados em atividade de voz (VAD).")
        chunks = [c for c in chunks if c.dur >= 0.12]
        # target duration: drop low-value phrases
        tgt = self.params.target_duration
        if tgt and sum(c.dur for c in chunks) > tgt and phrases:
            ranked = sorted([p for p in phrases if p["role"] in ("explanation", "example", "context") and not p.get("is_retake")],
                            key=lambda p: (p.get("emphasis", 0), -len(p["text"])))
            removed = 0.0
            excess = sum(c.dur for c in chunks) - tgt
            cut_words = set()
            for ph in ranked:
                if removed >= excess:
                    break
                a, b = ph["word_idx"]
                cut_words |= set(range(a, b + 1))
                removed += ph["end"] - ph["start"]
                self.notes.append(f"Cortado para caber em {tgt:.0f}s: “{ph['text'][:50]}”")
            if cut_words:
                return self._rebuild_without(cut_words | drop, words, dur)
        self.words = {w["i"]: w for w in words}
        self.dropped = drop
        return self._finalize_chunks(chunks)

    def _rebuild_without(self, drop, words, dur):
        kept = [w for w in words if w["i"] not in drop]
        pad, max_gap = self.P["pad"], self.P["max_gap"]
        chunks = []
        for w in kept:
            s, e = max(0.0, w["start"] - pad), min(dur, w["end"] + pad * 1.4)
            if chunks and s - chunks[-1].src_out <= max_gap:
                chunks[-1].src_out = max(chunks[-1].src_out, e)
                chunks[-1].words.append(w["i"])
            else:
                if chunks and s < chunks[-1].src_out:
                    s = chunks[-1].src_out
                chunks.append(Chunk(s, e, words=[w["i"]]))
        self.words = {w["i"]: w for w in words}
        self.dropped = drop
        return self._finalize_chunks(chunks)

    def _finalize_chunks(self, chunks):
        # hook strategy: cold open
        hook = self.sem.get("hook") or {}
        if self.params.hook_strategy == "cold_open" and hook.get("cold_open_suggestion"):
            ph = next((p for p in self.sem["phrases"] if p["id"] == hook["cold_open_suggestion"]), None)
            if ph and ph["end"] - ph["start"] <= 5.0:
                s, e = ph["start"] - 0.05, ph["end"] + 0.12
                rest = []
                for c in chunks:
                    if c.src_out <= s or c.src_in >= e:
                        rest.append(c)
                    else:
                        if c.src_in < s - 0.1:
                            rest.append(Chunk(c.src_in, s, words=[i for i in c.words if self.words[i]["end"] <= s]))
                        if c.src_out > e + 0.1:
                            rest.append(Chunk(e, c.src_out, words=[i for i in c.words if self.words[i]["start"] >= e]))
                a, b = ph["word_idx"]
                chunks = [Chunk(s, e, words=list(range(a, b + 1)))] + rest
                self.notes.append(f"Cold open: frase de gancho movida para o início — “{ph['text'][:60]}”")
        t = 0.0
        for c in chunks:
            c.out_in = t
            t += c.dur
        self.chunks = chunks
        self.duration = round(t, 3)
        return chunks

    # ------------------------------------------------------------------ 2. phrases in output time
    def map_phrases(self):
        out = []
        for ph in self.sem.get("phrases", []):
            a, b = ph["word_idx"]
            ws = [self.words[i] for i in range(a, b + 1) if i in self.words and i not in self.dropped]
            if not ws:
                continue
            s, e = self.src_to_out(ws[0]["start"]), self.src_to_out(ws[-1]["end"])
            if s is None or e is None or e <= s:
                continue
            out.append({**ph, "o_start": s, "o_end": e, "o_words": [
                {"text": w["text"], "start": self.src_to_out(w["start"]), "end": self.src_to_out(w["end"]),
                 "highlight": bool(w.get("highlight")), "emphasis": w.get("emphasis", 0)} for w in ws
                if self.src_to_out(w["start"]) is not None]})
        out.sort(key=lambda p: p["o_start"])
        self.phr = out
        return out

    def role_at(self, t: float) -> str:
        r = "explanation"
        for p in self.phr:
            if p["o_start"] - 0.2 <= t:
                r = p["role"]
        return r

    # ------------------------------------------------------------------ 3. motion scenes & b-roll windows
    def pick_scenes(self):
        budget = self.P["motion_density"] * self.duration
        cands = []
        for p in self.phr:
            for it in p.get("intents", []):
                pr = INTENT_PRIORITY.get(it["type"])
                if pr is None:
                    continue
                if it["type"] in ("question", "result", "impact", "data") and not p.get("keywords") and not it.get("word"):
                    continue  # no real keyword -> a hero/card would show filler words; let captions carry it
                score = pr + 20 * p.get("emphasis", 0)
                cands.append((score, p, it))
        if not any(it["type"] == "cta" for _, _, it in cands) and self.phr and self.phr[-1]["role"] == "cta":
            cands.append((100, self.phr[-1], {"type": "cta", "kind": "follow", "keyword": None}))
        cands.sort(key=lambda c: -c[0])
        chosen, used = [], 0.0
        mn, mx = self.theme["motion"]["min_scene"], self.theme["motion"]["max_scene"]
        taken_phr = set()
        for score, p, it in cands:
            if p["id"] in taken_phr:
                continue
            s = p["o_start"] - 0.1
            e = p["o_end"] + 0.25
            if it["type"] == "before_after" and it.get("until"):
                e = (self.src_to_out(it["until"]) or e) + 0.3
            if it["type"] == "steps" and it.get("items"):
                last = max([self.src_to_out(x["t"]) or e for x in it["items"]] + [e])
                e = min(last + 2.0, s + mx * 2.2)
            e = min(max(e, s + mn), s + (mx * 2.2 if it["type"] in ("steps", "before_after") else mx))
            if it["type"] == "cta":
                e = self.duration
            s, e = max(0.0, s), min(self.duration, e)
            if e - s < 0.9:
                continue
            if any(not (e + 1.0 <= c["start"] or s >= c["end"] + 1.0) for c in chosen):
                continue
            if s < 1.4 and self.video.get("content_type") == "talking_head":
                s = 1.4  # open on the face for human connection
                if e - s < mn:
                    continue
            pr_ = INTENT_PRIORITY.get(it["type"], 0)
            soft = budget * (1.3 if pr_ >= 80 else 1.0)
            # structural intents (cta, steps, before/after) always get their visual, even in short videos
            if pr_ < 85 and used + (e - s) > soft:
                continue
            chosen.append({"start": round(s, 3), "end": round(e, 3), "intent": it, "phrase": p})
            used += e - s
            taken_phr.add(p["id"])
        chosen.sort(key=lambda c: c["start"])
        self.scenes = chosen
        # b-roll matches (only real matches; never invented)
        self.broll = []
        vids = [a for a in self.assets if a["kind"] in ("video", "image") and not a.get("error")]
        talking = self.video.get("content_type") == "talking_head"
        for p in self.phr:
            if any(c["start"] - 0.5 <= p["o_start"] <= c["end"] for c in chosen):
                continue
            if talking and p["o_start"] < 2.0:
                continue  # the hook opens on the face (human connection)
            terms = {norm(k) for k in p.get("keywords", [])} | {norm(w["text"]) for w in p["o_words"] if w["emphasis"] >= 0.6}
            terms -= STOPWORDS
            best, best_s = None, 0.0
            for a in vids:
                tags = {norm(t) for t in a.get("tags", [])} | set(norm(a.get("content") or "").split())
                s = len(terms & tags) + 0.5 * sum(1 for t in terms for g in tags if len(t) > 4 and (t in g or g in t))
                s *= 0.6 + 0.4 * (a.get("quality") or 0.5)
                if s > best_s:
                    best, best_s = a, s
            if best and best_s >= 1.0:
                dur = min(max(1.6, p["o_end"] - p["o_start"] + 0.3), 4.0)
                if any(not (p["o_start"] + dur <= b["start"] or p["o_start"] >= b["end"]) for b in self.broll):
                    continue
                if best.get("screen") and best["kind"] == "image":
                    # a software screenshot reads badly as full-frame B-roll: show it as the app window, with a cutout
                    s0, e0 = p["o_start"] - 0.1, min(self.duration, p["o_start"] + max(3.2, dur + 0.8))
                    if not any(not (e0 + 1.0 <= c["start"] or s0 >= c["end"] + 1.0) for c in self.scenes):
                        self.scenes.append({"start": round(s0, 3), "end": round(e0, 3), "phrase": p,
                                            "intent": {"type": "screen", "asset": best, "terms": sorted(terms)[:4]}})
                        self.scenes.sort(key=lambda c: c["start"])
                    continue
                self.broll.append({"start": p["o_start"], "end": p["o_start"] + dur, "asset": best, "phrase": p,
                                   "score": round(best_s, 2)})
        return chosen

    # ------------------------------------------------------------------ 4. segments
    def build_segments(self) -> list[Segment]:
        th = self.theme
        levels = th["camera"]["framing_levels"]
        zi = self.P["zoom"]
        windows = []  # (start, end, kind, payload)
        for sc in self.scenes:
            windows.append((sc["start"], sc["end"], "motion", sc))
        for b in self.broll:
            windows.append((b["start"], b["end"], "broll", b))
        windows.sort(key=lambda w: w[0])
        # snap window edges to nearby true jump cuts so no 0.1 s slivers remain between them
        jumps = [round(c.out_in, 3) for c in self.chunks[1:]] + [0.0, self.duration]

        def snap(t, lo, hi):
            near = [j for j in jumps if abs(j - t) <= 0.6 and lo < j < hi]
            return min(near, key=lambda j: abs(j - t)) if near else t
        snapped = []
        for (s0, e0, kind, pay) in windows:
            s1 = snap(s0, -1, e0 - 0.8)
            e1 = snap(e0, s1 + 0.8, self.duration + 1)
            if isinstance(pay, dict):
                pay["start"], pay["end"] = s1, e1
            snapped.append((s1, e1, kind, pay))
        windows = snapped
        # candidate cut points: chunk boundaries (true jump cuts) + phrase starts + window edges
        cuts = {0.0, self.duration}
        jump = set()
        for c in self.chunks[1:]:
            cuts.add(round(c.out_in, 3))
            jump.add(round(c.out_in, 3))
        for p in self.phr:
            cuts.add(round(max(0.0, p["o_start"] - 0.04), 3))
        for s, e, _, _ in windows:
            cuts.add(round(s, 3))
            cuts.add(round(e, 3))
        pts = sorted(cuts)
        # merge too-close cut points (keep jump cuts & window edges)
        hard = jump | {round(w[0], 3) for w in windows} | {round(w[1], 3) for w in windows} | {0.0, self.duration}
        merged = [pts[0]]
        for t in pts[1:]:
            if t - merged[-1] < self.P["min_shot"] and t not in hard and t != self.duration:
                continue
            if t - merged[-1] < 0.25 and merged[-1] not in hard:
                merged[-1] = t
                continue
            merged.append(t)
        # split long shots at emphasis words
        final = [merged[0]]
        emph_times = sorted(w["start"] for p in self.phr for w in p["o_words"] if w["highlight"])
        for t in merged[1:]:
            a = final[-1]
            while t - a > self.P["max_shot"]:
                target = a + self.P["max_shot"] * 0.85
                near = [x for x in emph_times if a + self.P["min_shot"] < x - 0.05 < t - self.P["min_shot"]]
                cut = min(near, key=lambda x: abs(x - target)) - 0.05 if near else target
                if cut - a < self.P["min_shot"] * 0.8:
                    break
                final.append(round(cut, 3))
                a = cut
            final.append(t)
        final = sorted(set(round(x, 3) for x in final))
        segs: list[Segment] = []
        lvl_i = 0
        prev_visual, prev_role = None, None
        trans_times: list[float] = []
        for k in range(len(final) - 1):
            s, e = final[k], final[k + 1]
            if e - s < 0.05:
                continue
            mid = (s + e) / 2
            win = next((w for w in windows if w[0] - 1e-3 <= mid <= w[1] + 1e-3), None)
            visual = "source"
            payload = None
            if win:
                visual = "motion" if win[2] == "motion" else "broll"
                payload = win[3]
                if visual == "motion" and self.layout == "split":
                    visual = "split"
            src_in = self._out_to_src(s)
            src_out = src_in + (e - s)
            role = self.role_at(s + 0.05)
            seg = Segment(id=f"seg_{len(segs) + 1:03d}", start=round(s, 3), end=round(e, 3), source="main",
                          src_in=round(src_in, 3), src_out=round(src_out, 3), type=role, visual=visual)
            seg.text = " ".join(w["text"] for p in self.phr for w in p["o_words"] if s <= w["start"] < e)[:300]
            seg.keywords = [w["text"].strip(".,!?") for p in self.phr for w in p["o_words"] if s <= w["start"] < e and w["highlight"]]
            seg.intensity = round(min(1.0, 0.35 + 0.4 * (role in ("hook", "cta", "result")) + 0.1 * len(seg.keywords)), 2)
            # camera
            is_jump = round(s, 3) in jump
            dur = e - s
            if visual == "source":
                if is_jump or k == 0 or prev_visual != "source":
                    lvl_i = (lvl_i + 1) % len(levels) if k else 0
                else:
                    lvl_i = (lvl_i + 1) % len(levels)
                z = 1 + (levels[lvl_i] - 1) * zi
                kws = [w["start"] - s for p in self.phr for w in p["o_words"] if s <= w["start"] < e and w["highlight"]]
                punch = _h(seg.id + self.project) < self.P["punch_rate"] and kws
                if role == "hook" and k == 0:
                    keys = cam.punch_in(z, z * (1 + 0.07 * zi), at=max(0.0, (kws[0] if kws else 0.4) - 0.04), dur=0.18)
                    seg.action = "punch_in"
                elif punch:
                    keys = cam.punch_in(z, z * (1 + 0.06 * zi), at=max(0.0, kws[0] - 0.04), dur=th["camera"]["punch"]["dur"])
                    seg.action = "punch_in"
                elif dur > 2.6:
                    keys = cam.slow_push(z, z * (1 + th["camera"]["slow_push"] * zi), dur)
                    seg.action = "slow_push"
                else:
                    keys = cam.static(z)
                    seg.action = "static"
                fk = self._follow_keys(src_in, src_out, z)
                if fk and seg.action in ("static", "slow_push"):
                    keys, seg.action = fk, "follow_face"
                if kws and self.P["text_density"] >= 1.0 and seg.action != "punch_in":
                    keys = cam.add_bumps(keys, kws[:1], th["camera"]["emphasis_bump"]["scale"], th["camera"]["emphasis_bump"]["dur"])
                seg.camera = keys
                seg.reason = ("Jump cut mascarado por mudança de enquadramento" if is_jump else
                              "Novo enquadramento acompanha mudança de frase") + (f"; punch-in em “{seg.keywords[0]}”" if seg.action == "punch_in" and seg.keywords else "")
            elif visual in ("motion", "split"):
                seg.camera = cam.slow_push(1.0, 1.0 + 0.03 * zi, dur)
                seg.action = "slow_push"
                it = payload["intent"]
                seg.scene = {"background": th["motion"].get("scene_background", "dark_grid"), "intent": it["type"],
                             "pip": bool(th["motion"].get("speaker_pip", False)) and visual == "motion",
                             "split_ratio": th["motion"].get("split_ratio", 0.56)}
                seg.reason = f"Motion scene para intenção “{it['type']}” na frase “{payload['phrase']['text'][:50]}”"
            elif visual == "broll":
                a = payload["asset"]
                off = s - payload["start"]
                seg.broll = {"source": a["id"], "src_in": round(min(max(0.0, (a.get("duration") or 0) * 0.2 + off),
                                                                    max(0.0, (a.get("duration") or 0) - dur - 0.1)), 3),
                             "mode": "full", "reason": f"B-roll “{a['filename']}” combina com {sorted(set(a.get('tags', [])))[:4]} (score {payload['score']})"}
                seg.camera = cam.ken_burns(1.0, 1.0 + 0.08 * zi, 0.01, -0.01, dur) if a["kind"] == "image" else cam.slow_push(1.02, 1.06, dur)
                seg.action = "ken_burns" if a["kind"] == "image" else "slow_push"
                seg.reason = seg.broll.reason
            # transition into this segment
            if segs:
                seg.transition_in = self._choose_transition(prev_visual, visual, prev_role, role, is_jump, s, trans_times,
                                                            segs[-1], seg)
                if seg.transition_in.type not in ("cut", "match_cut"):
                    trans_times.append(s)
            segs.append(seg)
            prev_visual, prev_role = visual, role
        self.segments = segs
        return segs

    def _follow_keys(self, src_in: float, src_out: float, zoom: float):
        """If the presenter moves noticeably inside this shot, pan to keep the face centered (smoothed)."""
        track = [(t, cx) for (t, cx, cy) in self.video.get("face_track", []) if src_in - 0.3 <= t <= src_out + 0.3]
        ref = (self.video.get("reframe") or {}).get("cx")
        if len(track) < 2 or ref is None or src_out - src_in < 2.5:
            return None
        if max(c for _, c in track) - min(c for _, c in track) < 0.035:
            return None
        info = self.video.get("info", {})
        sw, sh = info.get("width") or self.W, info.get("height") or self.H
        k_out = max(1.0, (self.H * sw) / (sh * self.W)) * zoom   # source-normalized x -> output-frame fraction
        return cam.follow_track([(max(0.0, t - src_in), ref - cx) for t, cx in track], k_out, zoom)

    def _out_to_src(self, t: float) -> float:
        for c in self.chunks:
            if c.out_in - 1e-4 <= t < c.out_in + c.dur - 1e-4:
                return c.src_in + (t - c.out_in)
        c = self.chunks[-1]
        return c.src_in + min(c.dur, max(0.0, t - c.out_in))

    def _choose_transition(self, pv, v, pr, r, is_jump, t, recent, a: Segment, b: Segment) -> TransitionSpec:
        th = self.theme["transitions"]
        allowed = set(th.get("allowed", []))
        rules = th.get("by_role_change", {})
        kind, why = "cut", "Continuidade"
        vk = {"motion": "motion", "split": "motion", "broll": "broll"}.get(v, None)
        pvk = {"motion": "motion", "split": "motion", "broll": "broll"}.get(pv, None)
        if vk and vk != pvk and f"*>{vk}" in rules:
            kind, why = rules[f"*>{vk}"], f"Entrada em {vk}"
        elif pvk and pvk != vk and f"{pvk}>*" in rules:
            kind, why = rules[f"{pvk}>*"], f"Saída de {pvk}"
        elif r != pr:
            for key in (f"{pr}>{r}", f"*>{r}", f"{pr}>*"):
                if key in rules:
                    kind, why = rules[key], f"Mudança narrativa {ROLE_PT.get(pr, pr)} → {ROLE_PT.get(r, r)}"
                    break
        elif is_jump and self.params.pacing in ("fast", "aggressive") and _h(b.id) < 0.25 * self.P["transition_rate"]:
            kind, why = ("flash" if self.params.pacing == "aggressive" else "whip"), "Energia em jump cut (ritmo rápido)"
        if kind not in allowed:
            kind = "cut"
        spacing = th.get("min_spacing", {}).get(self.params.pacing, 2.0) / max(0.3, self.params.transition_intensity)
        if kind != "cut" and recent and t - recent[-1] < spacing and not (vk or pvk):
            kind, why = "cut", why + " (corte seco: transição recente)"
        window = [x for x in recent if t - x < 10.0]
        if kind != "cut" and len(window) >= th.get("max_per_10s", 2.5) * self.params.transition_intensity:
            kind, why = "cut", why + " (limitado por densidade de transições)"
        if kind != "cut" and self.P["transition_rate"] < 1.0 and _h(b.id + "t") > self.P["transition_rate"] + 0.25 and not (vk or pvk):
            kind, why = "cut", why + " (corte seco por ritmo)"
        dur = float(th.get("durations", {}).get(kind, 0.3))
        dur = min(dur, 0.8 * min(a.end - a.start, b.end - b.start))
        direction = "left" if kind == "whip" and _h(b.id + "d") < 0.5 else ("right" if kind == "whip" else None)
        return TransitionSpec(type=kind, duration=round(dur, 3) if kind != "cut" else 0.0, ease="swift",
                              direction=direction, reason=why)

    # ------------------------------------------------------------------ 5. overlays
    def build_overlays(self) -> list[Overlay]:
        th = self.theme
        ovs: list[Overlay] = []
        split = self.layout == "split"
        L = self.L
        top_y = float(L.get("title_y", 0.215))
        mid_y = float(L.get("scene_y", 0.48)) if not split else float(L.get("scene_y_split", 0.34))
        scale_scene = 1.0 if not split else 0.95
        side_split = split and th["motion"].get("split_dir", "vertical") == "horizontal"
        self.scene_x = self.cx if not side_split else round(float(th["motion"].get("split_ratio", 0.58)) / 2, 4)
        # HUD frame with per-scene labels
        if th.get("hud", {}).get("enabled", False):
            hud_scenes = []
            n = 0
            for sg in self.segments:
                if not hud_scenes or sg.type != hud_scenes[-1]["role"] or sg.visual in ("motion", "split"):
                    n += 1
                    metric = f"{self.fps} FPS · {self.W}×{self.H}"
                    if sg.scene:
                        metric = {"steps": "ETAPAS", "time": "TEMPO ↑", "quantity": "DADOS", "percent": "DADOS",
                                  "drainage": "DRENAGEM", "pavement": "PAVIMENTO", "location": "LOCAL",
                                  "cta": "COMENTÁRIOS"}.get(sg.scene.get("intent"), metric)
                    hud_scenes.append({"start": sg.start, "end": sg.end, "scene": n, "role": sg.type,
                                       "context": ROLE_PT.get(sg.type, sg.type), "metric": metric})
            ovs.append(Overlay(id=self.oid(), component="hud_frame", start=0.0, end=self.duration, layer=80,
                               props={"scenes": hud_scenes}, reason="Moldura HUD (linguagem de interface da referência)"))
        # captions
        cap_mode = self.params.caption_mode or th["captions"]["mode"]
        groups = []
        if cap_mode != "none":
            all_words = [w for p in self.phr for w in p["o_words"]]
            cta_spans = [(s.start, s.end) for s in self.segments if s.scene and s.scene.get("intent") == "cta"]
            raw = group_words(all_words, max_words=th["captions"].get("max_words", 6),
                              max_chars=th["captions"].get("max_chars_line", 17) * 2)
            base_y = float(L.get("caption_y", 0.70)) if self.video.get("caption_slot", "lower") == "lower" else float(L.get("caption_y_alt", 0.25))
            if L.get("side_text"):
                base_y = float(L.get("caption_y", 0.86))
            foot_y = base_y
            if split:
                base_y = float(L.get("caption_y_split", 0.595))
            for g in raw:
                if any(a - 0.05 <= g["start"] < b for a, b in cta_spans):
                    continue
                mid_t = (g["start"] + g["end"]) / 2
                seg = next((s for s in self.segments if s.start - 1e-3 <= mid_t < s.end), None)
                y = base_y
                if seg and seg.visual == "motion":
                    y = float(L.get("caption_y_motion", top_y))
                elif seg and seg.visual in ("source", "broll") and split:
                    y = foot_y
                groups.append({"start": round(g["start"], 3), "end": round(g["end"], 3), "y": y,
                               "words": [{"text": w["text"], "start": round(w["start"], 3), "end": round(w["end"], 3),
                                          "highlight": w["highlight"]} for w in g["words"]]})
            if groups:
                ovs.append(Overlay(id=self.oid(), component="captions", start=0.0, end=self.duration, layer=60,
                                   props={"groups": groups, "mode": cap_mode, "size": th["captions"].get("size", 70)},
                                   reason=f"Legendas modo {cap_mode}: palavras-chave destacadas a partir da semântica"))
        self.caption_groups = groups
        # motion scenes content (one set of overlays per scene, even if it spans several segments)
        done = set()
        for sg in self.segments:
            if sg.visual not in ("motion", "split") or not sg.scene:
                continue
            k = next((i for i, c in enumerate(self.scenes) if c["start"] - 1e-3 <= sg.start < c["end"]), None)
            if k is None or k in done:
                continue
            done.add(k)
            ovs += self.scene_overlays(self.scenes[k], mid_y, scale_scene, split)
        # hook emphasis on footage
        if self.phr:
            hp = self.phr[0]
            seg0 = self.segments[0] if self.segments else None
            hw = [w for w in hp["o_words"] if w["highlight"]]
            if seg0 and seg0.visual == "source" and hw and self.P["text_density"] >= 0.7:
                w = max(hw, key=lambda x: x["emphasis"])
                s = max(0.05, w["start"] - 0.05)
                if any(c["start"] < s + 1.5 and s < c["end"] for c in self.scenes):
                    hw = []  # a motion scene already carries this moment: one main idea at a time
            if seg0 and seg0.visual == "source" and hw and self.P["text_density"] >= 0.7:
                face = self.face_out() or {}
                hx, props_x = self.cx, {}
                if L.get("side_text"):
                    ap = self.accent_pos()
                    hx, hy, props_x = ap["x"], float(L.get("hero_y", 0.45)), {"max_width": 0.46}
                else:
                    hy = 0.6 if self.video.get("caption_slot") != "lower" else (
                        min(0.3, max(0.17, face.get("cy", 0.42) - face.get("h", 0.25) / 2 - 0.06)) if face else 0.24)
                ovs.append(Overlay(id=self.oid(), component="hero_word", start=s, end=min(s + 1.5, hp["o_end"] + 0.4),
                                   layer=40, position={"x": hx, "y": round(hy, 3)},
                                   props={"text": w["text"].strip(".,!?"), "size": 170, **props_x}, keyword=w["text"],
                                   animation={"in": "slam", "out": "blur_out"},
                                   reason="Hook: palavra de maior ênfase vira hero word com impacto"))
        # footage extras: tools cited -> app icon tiles (real logo when available, monogram otherwise)
        for p in self.phr:
            tools = [it["name"] for it in p.get("intents", []) if it["type"] == "tool"]
            if not tools:
                continue
            seg = next((s for s in self.segments if s.start <= p["o_start"] < s.end), None)
            if seg and seg.visual == "source":
                ap = self.accent_pos()
                ovs.append(Overlay(id=self.oid(), component="app_icons", start=p["o_start"], end=min(p["o_end"] + 0.8, p["o_start"] + 2.8),
                                   layer=45, position={"x": ap["x"], "y": ap["y"]}, props={"items": tools[:4], "size": 132 if len(tools) > 1 else 150},
                                   animation={"out": "fade"}, reason=f"Ferramenta citada: {', '.join(tools)} (logo)"))
        ovs += self.footage_accents()
        # ambient for motion scenes
        for sg in self.segments:
            if sg.visual == "motion":
                ovs.append(Overlay(id=self.oid(), component="perspective_grid", start=sg.start, end=sg.end, layer=2,
                                   props={"alpha": 0.28}, animation={"in": "fade", "out": "none" if self._next_is_motion(sg) else "fade"},
                                   reason="Piso em perspectiva (profundidade da motion scene)"))
                if th["motion"].get("particles", True):
                    ovs.append(Overlay(id=self.oid(), component="particle_field", start=sg.start, end=sg.end, layer=3,
                                       props={"count": 40, "alpha": 0.5}, reason="Partículas sutis (atmosfera)"))
            elif sg.visual == "split" and th["motion"].get("particles", True):
                ratio = float(th["motion"].get("split_ratio", 0.56))
                region = [0, 0, ratio - 0.01, 1] if side_split else [0, 0, 1, ratio - 0.01]
                ovs.append(Overlay(id=self.oid(), component="particle_field", start=sg.start, end=sg.end, layer=3,
                                   props={"count": 28, "alpha": 0.45, "region": region},
                                   reason="Partículas sutis no painel de motion"))
        self.overlays = ovs
        return ovs

    def footage_accents(self) -> list[Overlay]:
        """Light overlays on footage for intents that did not get a motion scene (every accent has a reason)."""
        out = []
        ap = self.accent_pos()
        hero_budget = max(1, int(self.theme["motion"].get("hero_max_per_30s", 3) * self.duration / 30 * self.P["text_density"]))
        last_t = -9.0
        for p in self.phr:
            if any(c["start"] - 0.2 <= p["o_start"] <= c["end"] for c in self.scenes) or p["o_start"] - last_t < 2.5:
                continue
            seg = next((s for s in self.segments if s.start <= p["o_start"] < s.end), None)
            if not seg or seg.visual not in ("source", "broll"):
                continue
            s, e = p["o_start"] + 0.1, min(p["o_end"] + 0.5, p["o_start"] + 2.8)
            pos = dict(ap)
            for it in p.get("intents", []):
                t = it["type"]
                ov = None
                if t in ("quantity", "percent") and it.get("value") is not None:
                    unit = it.get("unit")
                    suf = "%" if t == "percent" else (" " + unit if unit and unit != "x" else "")
                    ov = Overlay(id=self.oid(), component="counter", start=s, end=e, layer=42, position=pos,
                                 props={"value": it["value"], "suffix": suf, "size": 150, "prefix": it.get("prefix", "")},
                                 reason="Número falado vira contador animado")
                elif t == "time" and it.get("value") is None:
                    ov = Overlay(id=self.oid(), component="text_pop", start=s, end=e, layer=42, position=pos,
                                 props={"text": "TEMPO ↑" if it.get("direction") != "down" else "TEMPO ↓", "bg": "chip",
                                        "highlight": True}, reason="Fala sobre tempo/demora: indicador de tempo")
                elif t == "location":
                    parts = [it.get("road"), ("KM " + str(it["km"])) if it.get("km") else None]
                    label = " · ".join(x for x in parts if x)
                    if label:
                        ov = Overlay(id=self.oid(), component="chip", start=s, end=e + 0.6, layer=42, position=pos,
                                     props={"text": label, "size": 46}, reason="Localização citada: marcador do trecho")
                elif t == "problem":
                    ov = Overlay(id=self.oid(), component="text_pop", start=s, end=e, layer=42, position=pos,
                                 props={"text": "PROBLEMA", "bg": "box", "border": "negative", "color": "negative"},
                                 reason="Frase de problema: rótulo de alerta")
                elif t == "negation" and it.get("object"):
                    ov = Overlay(id=self.oid(), component="chip", start=s, end=e, layer=42, position=pos,
                                 props={"text": it["object"], "accent": "negative"}, reason="Negação: item riscado")
                elif t == "impact" and hero_budget > 0:
                    hero_budget -= 1
                    t0 = self.src_to_out(it.get("t", 0)) or s
                    hero_props = {"max_width": 0.46} if self.L.get("side_text") else {}
                    ov = Overlay(id=self.oid(), component="hero_word", start=max(0.0, t0 - 0.05), end=e, layer=42,
                                 position={"x": ap["x"], "y": float(self.L.get("hero_y", 0.42))},
                                 props={"text": it.get("word", ""), "size": 170, **hero_props},
                                 animation={"in": "slam"}, reason="Palavra de impacto: hero word")
                if ov is not None:
                    out.append(ov)
                    last_t = p["o_start"]
                    break
        return out

    def _next_is_motion(self, sg):
        i = self.segments.index(sg)
        return i + 1 < len(self.segments) and self.segments[i + 1].visual == "motion"

    def scene_overlays(self, sc: dict, y: float, scale: float, split: bool) -> list[Overlay]:
        it, ph = sc["intent"], sc["phrase"]
        s, e = sc["start"], sc["end"]
        t = it["type"]
        kw = (ph.get("keywords") or [short_label(ph)])[0].strip(".,!?")
        out = []
        X = getattr(self, "scene_x", self.cx)
        pos = {"x": X, "y": y}
        dx, dy = self.dx, self.dy
        reason = f"{ROLE_PT.get(ph['role'], ph['role'])} · intenção {t}: “{ph['text'][:70]}”"

        def add(comp, props, start=None, end=None, position=None, anim=None, layer=30, sc_=None, why=None):
            out.append(Overlay(id=self.oid(), component=comp, start=round(start if start is not None else s + 0.15, 3),
                               end=round(end if end is not None else e, 3), layer=layer, position=position or pos,
                               scale=sc_ or scale, props=props, animation=anim or {}, keyword=kw, reason=why or reason))
        assets = self.assets
        if t == "steps":
            n = it.get("n", 3)
            items = it.get("items") or []
            labels = []
            from engine.logos import tools_in
            for x in items[:n]:
                src_ph = next((q for q in self.sem.get("phrases", []) if q["id"] == x.get("phrase")), None)
                tools = tools_in(src_ph["text"]) if src_ph else []
                lab = self._step_label(src_ph["text"]) if src_ph else x["label"]
                labels.append({"label": lab or x["label"], "icon": tools[0] if tools else None})
            labels += [f"Etapa {i + 1}" for i in range(len(labels), n)]
            times = []
            for i in range(n):
                tt = self.src_to_out(items[i]["t"]) if i < len(items) and items[i].get("t") is not None else None
                times.append(round(max(0.15, (tt - s) if tt else 0.35 + i * 0.5), 3))
            noun = (it.get("noun") or "etapas").upper()
            add("steps", {"items": labels, "times": times, "title": f"{n} {noun}"})
        elif t == "time":
            if it.get("direction") == "down":
                add("trend_arrow", {"direction": "down", "label": "TEMPO", "value": None, "color": "primary"})
            elif it.get("value") is not None:   # only show a number that was actually spoken
                add("timer", {"from": 0, "to": it["value"], "unit": it.get("unit") or "h", "label": "TEMPO"})
            else:
                add("trend_arrow", {"direction": "up", "label": "TEMPO", "value": None, "color": "warning"})
        elif t == "quantity":
            add("counter", {"value": it["value"], "suffix": f" {it.get('unit', '')}".rstrip() if it.get("unit") not in ("x",) else "x",
                            "prefix": it.get("prefix", ""), "label": kw})
        elif t == "percent":
            add("circular_progress", {"value": it["value"], "max": 100, "center": "percent", "label": kw})
        elif t == "before_after":
            if it.get("before") and it.get("after"):
                bt = re.sub(r"^\W*antes\W*", "", it["before"], flags=re.I).strip(" .,")
                at = re.sub(r"^\W*(agora|depois|hoje|com isso|e agora)\W*", "", it["after"], flags=re.I).strip(" .,")
                pair = next((q for q in self.phr if q["id"] == it.get("pair")), None)
                delay = max(0.6, (pair["o_start"] - s) if pair else 1.2)
            else:
                txt = ph["text"]
                m = re.search(r"antes\s*,?\s*(.+?)(?:,|\.|\s+(?:depois|agora|hoje))", txt, re.I)
                m2 = re.search(r"(?:depois|agora|hoje)\s*,?\s*(.+?)(?:[.,!?]|$)", txt, re.I)
                bt, at, delay = (m.group(1) if m else "Como era"), (m2.group(1) if m2 else "Como fica"), 0.6
            add("before_after", {"before": bt[:34].capitalize(), "after": at[:34].capitalize(), "after_delay": round(delay, 2)})
        elif t in ("before", "after"):
            add("hud_card", {"label": "ANTES" if t == "before" else "DEPOIS", "title": short_label(ph, 5),
                             "accent": "negative" if t == "before" else "primary"})
        elif t == "problem":
            add("hud_card", {"label": "PROBLEMA", "title": short_label(ph, 5), "accent": "negative"})
            add("bracket_focus", {"rect": [X - dx(0.35), y - dy(0.09), X + dx(0.35), y + dy(0.09)], "color": "negative"},
                start=s + 0.35, layer=31)
        elif t == "negation":
            obj = it.get("object", kw)
            add("chip", {"text": obj, "size": 64}, anim={"in": "pop", "out": "fade"})
            add("strike", {"rect": [X - dx(0.29), y - dy(0.035), X + dx(0.29), y + dy(0.035)], "style": "x"}, start=s + 0.55, layer=32,
                why="Negação: risco vermelho sobre o que NÃO é necessário")
        elif t == "process":
            kws = [k for k in ph.get("keywords", [])]
            for w in ph.get("o_words", []):
                tok = w["text"].strip(".,!?;:").lower()
                if (w.get("emphasis", 0) >= 0.3 or len(tok) >= 6) and tok not in STOPWORDS and tok not in [k.lower() for k in kws]:
                    kws.append(tok)
            kws = kws[:3]
            nodes = [{"label": k} for k in kws] if len(kws) >= 2 else [{"label": "entrada"}, {"label": "processo"}, {"label": "resultado"}]
            add("flow", {"nodes": nodes, "direction": "horizontal" if len(nodes) <= 3 else "vertical"})
        elif t == "code":
            code_asset = next((a for a in assets if a["kind"] == "code"), None)
            if code_asset:
                add("code_block", {"code": code_asset.get("snippet", "")[:600], "filename": code_asset["filename"]})
            else:
                add("prompt_box", {"text": ph["text"][:90], "highlight": ph.get("keywords", [])})
        elif t == "location":
            add("km_marker", {"road": it.get("road") or "RODOVIA", "km": it.get("km") or "—"})
        elif t == "drainage":
            terms = set(it.get("terms", []))
            pdf = next((a for a in assets if a["kind"] == "pdf"), None)
            acts = self._pdf_actions(pdf["path"], ph, list(terms)) if pdf else []
            if acts:  # the project drawing mentions what is being said -> show it, zoomed on the term
                add("screen_focus", {"path": pdf["path"], "w": min(0.88, dx(0.88) * 1.5), "h": min(0.62, dy(0.42)), "invert": True,
                                     "actions": acts})
            else:
                add("road_section", {"bueiro": bool(terms & {"bueiro", "bueiros", "galeria"}), "drainage": True})
        elif t == "pavement":
            add("layer_stack", {"layers": [{"name": "Revestimento"}, {"name": "Base"}, {"name": "Sub-base"}, {"name": "Subleito"}]})
        elif t == "profile":
            add("profile_chart", {})
        elif t == "geotech":
            add("road_section", {"drainage": False, "labels": True})
        elif t == "survey":
            add("target", {"label": "LEVANTAMENTO", "radius": 230})
            add("scan_line", {"region": [max(0.0, X - dx(0.45)), y - dy(0.15), min(1.0, X + dx(0.45)), y + dy(0.15)]}, layer=29)
        elif t == "design":
            dxf = next((a for a in assets if a["kind"] == "cad"), None)
            pdf = next((a for a in assets if a["kind"] == "pdf"), None)
            if dxf:
                add("dxf_plot", {"path": dxf["path"]})
            elif pdf:
                add("screen_focus", {"path": pdf["path"], "w": min(0.88, dx(0.88) * 1.5), "h": min(0.62, dy(0.42)), "invert": True,
                                     "actions": self._pdf_actions(pdf["path"], ph)})
            else:
                add("hud_card", {"label": "PROJETO", "title": kw.capitalize()})
                add("grid", {"alpha": 0.4}, layer=4)
        elif t == "road":
            kml = next((a for a in assets if a["kind"] == "geo"), None)
            if kml:
                add("map_route", {"kml": kml["path"]})
            else:
                add("flow_arrows", {"points": [[X - dx(0.35), y + dy(0.04)], [X + dx(0.35), y - dy(0.04)]], "label": "SENTIDO",
                                    "color": "primary"})
        elif t == "result":
            if ph.get("numbers"):
                n0 = ph["numbers"][0]["value"]
                add("data_card", {"value": n0, "label": kw})
            else:
                add("hero_word", {"text": kw, "size": 170}, anim={"in": "scale_blur"})
                add("light_rays", {"intensity": 0.35}, layer=5)
        elif t == "impact":
            add("hero_word", {"text": it.get("word", kw), "size": 190}, start=max(s, (it.get("t") and self.src_to_out(it["t"]) or s) - 0.05),
                anim={"in": "slam"})
            add("light_rays", {"intensity": 0.4}, layer=5)
        elif t == "question":
            add("hero_word", {"text": f"{kw}?", "size": 170}, anim={"in": "scale_blur"})
        elif t == "tool":
            names = [x["name"] for x in ph.get("intents", []) if x["type"] == "tool"]
            others = []
            for q in self.phr:
                for x in q.get("intents", []):
                    if x["type"] == "tool" and x["name"] not in names and x["name"] not in others:
                        others.append(x["name"])
            if len(names) > 1:
                add("app_icons", {"items": names[:5], "size": 190, "highlight": None})
            else:
                add("logo_reveal", {"name": names[0] if names else it["name"], "size": 260, "orbit": others[:4],
                                    "subtitle": short_label(ph, 4) if ph.get("keywords") else None}, anim={"out": "blur_out"})
        elif t == "screen":
            a = it["asset"]
            try:
                from engine.analysis import salient_region
                reg = salient_region(a["path"])
            except Exception:
                reg = [0.35, 0.35, 0.65, 0.6]
            cx_, cy_ = (reg[0] + reg[2]) / 2, (reg[1] + reg[3]) / 2
            zoom = [max(0.0, cx_ - 0.3), max(0.0, cy_ - 0.26), min(1.0, cx_ + 0.3), min(1.0, cy_ + 0.26)]
            label = (it.get("terms") or [None])[0]
            land = self.W > self.H
            add("app_window", {"path": a["path"], "title": a["filename"], "app": a.get("software"),
                               "zoom": [{"t": 1.0, "region": zoom, "dur": 0.8}],
                               "cutouts": [{"t": 1.9, "region": reg, "scale": 1.7, "label": label,
                                            "to": [X + (0.16 if land else 0.0), y + (0.16 if land else 0.2)]}]},
                position={"x": X, "y": y - (0.0 if land else 0.05)}, why=f"Tela do software citada na fala ({a['filename']}): janela + recorte")
        elif t == "data":
            add("card_row", {"items": [{"title": k, "glyph": g} for k, g in zip((ph.get("keywords") or ["dados"]) + ["análise", "resultado"],
                                                                                 ["bars", "curve", "grid"])][:3], "cols": 3,
                             "counter": None})
        elif t == "cta":
            kwd = it.get("keyword") or ((self.sem.get("topics") or ["link"])[0] if it.get("kind", "comment") == "comment" else None)
            line2 = None
            m = re.search(re.escape(str(kwd)) + r"\W+(.+?)[.!?]*$", ph["text"], re.I)
            if m and 2 <= len(m.group(1).split()) <= 7:
                line2 = m.group(1).strip()
            brand = self.theme.get("brand") or {}
            if it.get("kind") == "follow" and brand.get("handle"):
                add("end_card", {"handle": brand["handle"], "subtitle": brand.get("tagline"), "logo": brand.get("logo"),
                                 "avatar": brand.get("avatar"), "button": brand.get("button", "seguir")}, start=s + 0.1,
                    position={"x": X, "y": 0.5}, sc_=1.0, why="CTA seguir: card final com o perfil (theme.brand)")
            else:
                narrow = X < 0.45 or X > 0.55   # side-by-side split: the CTA must fit the motion panel
                add("cta", {"kind": it.get("kind", "comment"), "keyword": kwd, "line2": line2}, start=s + 0.1,
                    position={"x": X, "y": 0.47}, sc_=0.72 if narrow else 1.0)
            side = X < 0.45 or X > 0.55
            ratio = float(self.theme["motion"].get("split_ratio", 0.58))
            add("warp_lines", {"alpha": 0.35, "region": [0, 0, ratio - 0.004, 1] if side else None}, start=s, layer=4,
                position={"x": X, "y": 0.45})
        if t not in ("cta",):
            add("glow_orb", {"intensity": 0.22, "radius": 520}, start=s, layer=3, why="Luz de fundo da cena")
        return out

    @staticmethod
    def _step_label(text: str, max_chars: int = 34) -> str:
        """'Segundo, o modelo de terreno no Civil 3D.' -> 'Modelo de terreno no Civil 3D' (keeps tool names whole)."""
        t = re.sub(r"^\W*(primeir[oa]|segund[oa]|terceir[oa]|quart[oa]|quint[oa]|depois|em seguida|por fim|"
                   r"finalmente|etapa \w+|passo \w+|\d+)\W+", "", text.strip(), flags=re.I)
        t = re.sub(r"^(o|a|os|as|um|uma)\s+", "", t, flags=re.I).strip(" .,;:!?")
        words, out = t.split(), []
        for w in words:
            if len(" ".join(out + [w])) > max_chars:
                break
            out.append(w)
        while out and norm(out[-1]) in STOPWORDS:
            out.pop()
        s = " ".join(out).strip(" ,;:")
        return s[:1].upper() + s[1:]

    def _pdf_actions(self, path: str, ph: dict, extra_terms: list | None = None) -> list:
        """Find the spoken terms inside the PDF and script zoom -> highlight -> spotlight on the first hit."""
        try:
            from engine.ingest import pdf_find_terms
        except Exception:
            return []
        terms = [k for k in (ph.get("keywords") or []) if len(k) > 3] + list(extra_terms or [])
        terms += [w["text"].strip(".,!?") for w in ph.get("o_words", []) if w.get("emphasis", 0) >= 0.6]
        seen, uniq = set(), []
        for t in terms:
            if t.lower() not in seen and len(t) > 3:
                seen.add(t.lower())
                uniq.append(t)
        try:
            hits = pdf_find_terms(path, uniq[:8])
        except Exception:
            return []
        if not hits:
            return []
        r = hits[0]["region"]
        pad_x, pad_y = 0.08, 0.1
        zr = [max(0, r[0] - pad_x), max(0, r[1] - pad_y), min(1, r[2] + pad_x), min(1, r[3] + pad_y)]
        return [{"t": 0.35, "action": "zoom", "region": zr}, {"t": 1.05, "action": "highlight", "region": r},
                {"t": 1.3, "action": "spotlight", "region": r, "box": False}]

    def snap_to_beats(self, beats: list[float]):
        """Beat sync: nudge free-floating accents (not tied to a word) onto the nearest beat within tolerance."""
        tol = float(self.theme.get("music", {}).get("beat_tolerance", 0.09)) * (1.5 if self.params.pacing in ("fast", "aggressive") else 1.0)
        movable = {"text_pop", "chip", "counter", "km_marker", "light_rays", "warp_lines", "glow_orb", "data_card",
                   "circular_progress", "timer", "trend_arrow"}
        moved = 0
        for o in self.overlays:
            if o.component not in movable or not beats:
                continue
            b = min(beats, key=lambda x: abs(x - o.start))
            if abs(b - o.start) <= tol and b < o.end - 0.3:
                o.start = round(b, 3)
                moved += 1
        if moved:
            self.notes.append(f"Beat sync: {moved} entradas de elementos alinhadas ao beat da música")

    def music_beats(self, music) -> list[float]:
        if not music.enabled:
            return []
        if music.track and music.track.startswith("generated:") and music.bpm:
            period = 60.0 / music.bpm
            return [round(k * period - music.offset, 3) for k in range(int((self.duration + music.offset) / period) + 1)
                    if k * period - music.offset >= 0]
        try:
            import librosa
            import numpy as np
            y, sr = librosa.load(music.track, sr=22050, mono=True, duration=self.duration + music.offset + 1)
            _, bt = librosa.beat.beat_track(y=y, sr=sr, units="time")
            return [round(float(b) - music.offset, 3) for b in bt if b >= music.offset]
        except Exception:
            return []

    # ------------------------------------------------------------------ 6. audio
    def build_audio(self) -> AudioSpec:
        from engine.sfx_plan import plan_sfx
        th = self.theme
        mus = th.get("music", {})
        music = MusicSpec(enabled=bool(mus.get("enabled", True) and self.params.music), gain_db=mus.get("gain_db", -10),
                          duck_db=mus.get("duck_db", -10), attack=mus.get("attack", 0.06), release=mus.get("release", 0.45),
                          fade_in=mus.get("fade_in", 0.5), fade_out=mus.get("fade_out", 1.2),
                          beat_sync=mus.get("beat_sync", True))
        if music.enabled:
            track = mus.get("track", "auto")
            user_music = [a for a in self.assets if a["kind"] == "audio"]
            if track not in ("auto", None, "none"):
                music.track = str(track)
            elif user_music:
                music.track = user_music[0]["path"]
                music.bpm = user_music[0].get("bpm")
            else:
                music.track = f"generated:{mus.get('style', 'tech_pulse')}"
                music.bpm = float(mus.get("bpm", 100))
            if track == "none":
                music.enabled = False
        if music.enabled and music.beat_sync:
            beats = self.music_beats(music)
            music.beats = beats[:400]
            self.snap_to_beats(beats)
        sfx = plan_sfx(self.segments, self.overlays, th, self.P["sfx_density"], self.duration, self.params.pacing)
        return AudioSpec(voice={"chain": th["audio"].get("voice_chain"), "crossfade_ms": th["audio"].get("crossfade_ms", 12)},
                         music=music, sfx=sfx, loudness_target=th["audio"].get("loudness_target", -14),
                         true_peak=th["audio"].get("true_peak", -1.0))

    def build_grade(self) -> GradeSpec:
        g = self.theme.get("grade", {})
        exp = self.video.get("exposure_correction", 0.0) if g.get("exposure_auto", True) else 0.0
        wbk = float(g.get("wb_auto", 0.5))
        wb = [1 + (x - 1) * wbk for x in self.video.get("wb_gains", [1, 1, 1])]
        return GradeSpec(preset=g.get("preset", "tech_dark"), exposure=round(exp, 3), wb=[round(x, 4) for x in wb],
                         contrast=g.get("contrast", 1.0), saturation=g.get("saturation", 1.0), lift=g.get("lift", [0, 0, 0]),
                         gamma=g.get("gamma", [1, 1, 1]), gain=g.get("gain", [1, 1, 1]), vignette=g.get("vignette", 0.3),
                         grain=g.get("grain", 0.03))

    # ------------------------------------------------------------------ run
    def run(self) -> EditPlan:
        if not self.sem:
            raise RuntimeError("semantic.json missing — run the ANALYZE stage first")
        self.build_chunks()
        self.map_phrases()
        self.pick_scenes()
        self.build_segments()
        self.build_overlays()
        audio = self.build_audio()
        info = self.video.get("info", {})
        sources = {"main": SourceRef(path=self.input_path, kind="video", duration=info.get("duration", 0),
                                     width=info.get("width", 0), height=info.get("height", 0), fps=info.get("fps", 0),
                                     has_audio=info.get("has_audio", True), reframe=self.video.get("reframe", {}))}
        for a in self.assets:
            if a["kind"] in ("video", "image", "pdf"):
                sources[a["id"]] = SourceRef(path=a["path"], kind=a["kind"], duration=a.get("duration") or 0,
                                             width=a.get("width") or 0, height=a.get("height") or 0, fps=a.get("fps") or 0,
                                             has_audio=bool(a.get("has_audio")), tags=a.get("tags", []))
        th = self.theme
        plan = EditPlan(
            project=self.project, style=th["style_id"],
            format=FormatSpec(name=self.fmt_name, width=self.W, height=self.H, fps=self.fps, aspect=th["format"].get("aspect", "9:16")),
            parameters=self.params, theme_overrides=self.theme_overrides, duration=self.duration, sources=sources,
            segments=self.segments, overlays=self.overlays,
            captions=CaptionSpec(enabled=bool(self.caption_groups), mode=self.params.caption_mode or th["captions"]["mode"],
                                 position="auto", groups=self.caption_groups),
            audio=audio, grade=self.build_grade(),
            narrative={"structure": [p["role"] for p in self.phr], "hook": self.sem.get("hook"),
                       "layout": self.layout, "scenes": [{"start": c["start"], "end": c["end"], "intent": c["intent"]["type"],
                                                          "text": c["phrase"]["text"][:90]} for c in self.scenes],
                       "broll": [{"start": b["start"], "asset": b["asset"]["filename"], "score": b["score"]} for b in self.broll],
                       "source_duration": info.get("duration"), "removed_seconds": round((info.get("duration") or 0) - self.duration, 2),
                       "semantic_reviewed_by": self.sem.get("reviewed_by")},
            notes=self.notes)
        return plan


def create_plan(project: str, input_path: str, style: str = "tech_motion", params: Parameters | None = None,
                theme_overrides: dict | None = None) -> EditPlan:
    return Planner(project, input_path, style, params, theme_overrides).run()
