"""Presentation mode: a deck (deck.yaml written by Claude from the brief) -> EditPlan -> same render engine.

For project / product / alternatives presentations with no camera footage: title, renders and photos as
3D cards, device and app-window mockups, callouts, alternatives, decision matrix, costs, schedule, map,
logos, KPIs, closing card. Works in 16:9 and 9:16 (and square / 4:5), at 30 or 60 fps.

Timing sources, in order:
  1. narration: <file>   your recorded voice reading the `say` lines -> transcribed; each scene starts
                         where its first words are spoken
  2. narration: tts      local guide voice (Windows SAPI) per scene; scene length = speech + breathing room
  3. narration: none     duration from `duration:` or estimated from on-screen text, snapped to the music beat

Word sync: any timing prop written as "@palavra" (e.g. `recommend_at: "@recomendo"`, step `times`) resolves
to the moment that word is spoken inside the scene.
"""
from __future__ import annotations

import logging
import math
import re
import unicodedata
from pathlib import Path

import yaml

from . import paths
from .analysis import load_json, save_json
from .schema import (AudioSpec, CaptionSpec, EditPlan, FormatSpec, GradeSpec, MusicSpec, Overlay, Parameters,
                     Segment, SourceRef, TransitionSpec)
from .theme import deep_merge, load_theme, normalize_format, normalize_style

log = logging.getLogger("engine.presentation")

SCENE_ALIASES = {"title": "title", "cover": "title", "abertura": "title", "section": "section", "chapter": "section",
                 "capitulo": "section", "media": "media", "image": "media", "photo": "media", "render": "media",
                 "video": "media", "showcase": "media", "device": "device", "mockup": "device", "window": "window",
                 "app": "window", "software": "window", "screen": "window", "callouts": "callouts", "hotspots": "callouts",
                 "compare": "compare", "before_after": "compare", "alternatives": "alternatives", "options": "alternatives",
                 "alternativas": "alternatives", "matrix": "matrix", "comparison": "matrix", "criteria": "matrix",
                 "matriz": "matrix", "bars": "bars", "costs": "bars", "custos": "bars", "kpis": "kpis", "metrics": "kpis",
                 "numbers": "kpis", "schedule": "schedule", "gantt": "schedule", "cronograma": "schedule",
                 "pros_cons": "pros_cons", "proscons": "pros_cons", "map": "map", "mapa": "map", "route": "map",
                 "profile": "profile", "perfil": "profile", "logos": "logos", "tools": "logos", "stack": "logos",
                 "terminal": "terminal", "agent": "terminal", "steps": "steps", "etapas": "steps", "process": "steps",
                 "statement": "statement", "quote": "statement", "frase": "statement", "gallery": "gallery",
                 "carousel": "gallery", "galeria": "gallery", "end": "end", "outro": "end", "cta": "end",
                 "encerramento": "end", "custom": "custom", "section_list": "section", "flow": "flow", "fluxo": "flow",
                 "layers": "layers", "camadas": "layers", "drawing": "drawing", "dxf": "drawing", "planta": "drawing",
                 "html": "html", "hyperframes": "html", "hf": "html", "blender": "blender", "photoreal": "blender",
                 "fotorrealista": "blender", "cycles": "blender", "render3d": "blender"}

# scene type -> default transition INTO it (motion-based, never generic)
SCENE_TRANSITION = {"title": "zoom_blur", "section": "tape_wipe", "media": "light_sweep", "device": "zoom_blur",
                    "window": "zoom_blur", "callouts": "mask_wipe", "compare": "light_sweep", "alternatives": "whip",
                    "matrix": "mask_wipe", "bars": "whip", "kpis": "light_sweep", "schedule": "mask_wipe",
                    "pros_cons": "whip", "map": "zoom_blur", "profile": "mask_wipe", "logos": "zoom_blur",
                    "terminal": "zoom_blur", "steps": "whip", "statement": "blur_dissolve", "gallery": "light_sweep",
                    "end": "iris", "custom": "light_sweep", "flow": "whip", "layers": "mask_wipe", "drawing": "zoom_blur",
                    "html": "light_sweep", "blender": "cut"}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def _words(text: str) -> list[str]:
    # apóstrofo e hífen internos ficam na palavra ("Moody's", "condená-lo", "risco-país"); aspas e travessões soltos não
    return [w for w in re.findall(r"[\wÀ-ÿ%$,.?!:;…]+(?:['’\-][\wÀ-ÿ%$,.?!:;…]+)*", str(text or "")) if _norm(w)]


def _est_read_time(sc: dict) -> float:
    """Seconds needed to read what a scene shows when nobody narrates it."""
    txt = " ".join(str(v) for k, v in sc.items() if isinstance(v, (str, int, float)) and k not in ("type", "path", "say"))
    for k in ("items", "bullets", "criteria", "options", "phases", "pros", "cons", "lines", "steps"):
        v = sc.get(k)
        if isinstance(v, list):
            txt += " " + " ".join(str(x if not isinstance(x, dict) else " ".join(str(y) for y in x.values())) for x in v)
    n = len(_words(txt))
    base = {"title": 4.0, "section": 3.0, "end": 4.5, "statement": 3.2, "media": 4.0, "gallery": 5.5}.get(sc["type"], 4.2)
    return float(min(10.0, max(3.0, base + 0.22 * n)))


class Deck:
    def __init__(self, path: str | Path, overrides: dict | None = None):
        self.path = Path(path).resolve()
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        data = deep_merge(data, overrides or {})
        self.data = data
        self.root = self.path.parent
        if data.get("assets_dir"):
            self.root = (self.path.parent / data["assets_dir"]).resolve()
        self.style = normalize_style(data.get("style", "tech_motion"))
        self.fmt = normalize_format(data.get("format", "landscape"))
        self.fps = float(data.get("fps", 30))
        self.title = data.get("title") or self.path.stem
        self.scenes = []
        for i, sc in enumerate(data.get("scenes") or []):
            sc = dict(sc)
            t = SCENE_ALIASES.get(str(sc.get("type", "statement")).lower(), None)
            if t is None:
                raise ValueError(f"cena {i + 1}: tipo desconhecido '{sc.get('type')}'. Tipos: {sorted(set(SCENE_ALIASES.values()))}")
            sc["type"] = t
            sc["_i"] = i
            self.scenes.append(self._resolve_paths(sc))

    def _resolve_paths(self, obj):
        """Relative media paths in the deck resolve against the deck folder (or assets_dir)."""
        if isinstance(obj, dict):
            return {k: self._resolve_paths(v) if k not in ("path", "image", "before", "after", "kml", "avatar", "dxf", "csv", "html", "block", "model", "env_image")
                    else self._p(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._resolve_paths(v) for v in obj]
        return obj

    def _p(self, v):
        if isinstance(v, list):
            return [self._p(x) for x in v]
        if not isinstance(v, str) or not v or "://" in v:
            return v
        p = Path(v)
        if not p.is_absolute():
            for base in (self.root, self.path.parent):
                if (base / p).exists():
                    return str((base / p).resolve())
        return v   # not a file next to the deck (e.g. a tool name like "autocad"): keep as written


class PresentationPlanner:
    def __init__(self, deck: Deck, project: str, params: Parameters | None = None, theme_overrides: dict | None = None):
        self.deck = deck
        self.project = project
        self.params = params or Parameters()
        self.params.format = self.params.format or deck.fmt
        self.params.fps = self.params.fps or deck.fps
        over = deep_merge(deck.data.get("theme") or {}, theme_overrides or {})
        if deck.data.get("brand"):
            over = deep_merge(over, {"brand": deck.data["brand"]})
        if deck.data.get("primary"):
            over = deep_merge(over, {"colors": {"primary": deck.data["primary"]}})
        self.theme_overrides = over
        self.theme = load_theme(deck.style, over, self.params.format)
        f = self.theme["format"]
        self.W, self.H, self.fps = f["width"], f["height"], float(self.params.fps or f["fps"])
        self.land = self.W > self.H
        # per-format scene keys: `vertical: {crop: [...]}` / `landscape: {...}` merge into the scene for that format only
        fmts = ("vertical", "landscape", "square", "portrait")
        deck.scenes = [deep_merge({k: v for k, v in sc.items() if k not in fmts}, deck._resolve_paths(sc.get(self.params.format) or {}))
                       for sc in deck.scenes]
        self.L = self.theme.get("layout", {})
        self.cx = 0.5 if self.land else float(self.L.get("center_x", 0.47))
        self.pr_dir = paths.OUTPUT / project
        self.tmp = paths.TEMP / project
        self.tmp.mkdir(parents=True, exist_ok=True)
        (self.pr_dir / "analysis").mkdir(parents=True, exist_ok=True)
        self.notes: list[str] = []
        self.words: list[dict] = []
        self._ov = 0
        self._extra_sources: dict[str, str] = {}   # full-frame media scenes -> extra plan sources

    def oid(self):
        self._ov += 1
        return f"ov_{self._ov:03d}"

    # ------------------------------------------------------------------ timing
    def build_timing(self):
        nar = self.deck.data.get("narration", "tts")
        scenes = self.deck.scenes
        pad_in, pad_out = 0.45, 0.55
        self.narration_path = None
        if nar not in (None, "none", False, "tts", "auto") and Path(self.deck._p(nar)).exists():
            self._timing_from_recording(Path(self.deck._p(nar)))
        elif nar in ("tts", "auto") and any(sc.get("say") for sc in scenes):
            self._timing_from_tts(pad_in, pad_out)
        else:
            t = 0.0
            for sc in scenes:
                d = float(sc.get("duration") or _est_read_time(sc))
                sc["_start"], sc["_end"] = t, t + d
                t += d
            self.duration = t
            self.notes.append("Sem narração: duração de cada cena estimada pelo texto na tela e alinhada ao beat da música.")

    def _timing_from_tts(self, pad_in, pad_out):
        from . import tts
        import numpy as np
        import soundfile as sf
        voice = (self.deck.data.get("voice") or {})
        rate = int(voice.get("rate", 2))
        vname = voice.get("name")
        sr = 48000
        pieces, t = [], 0.0
        for sc in self.deck.scenes:
            say = sc.get("say")
            seg = None
            if say:
                wav = tts.synth(say, self.tmp / "tts" / tts.cache_name(say, vname, rate), voice=vname, rate=rate)
                if wav is None:
                    self.notes.append("TTS indisponível: cenas sem voz (tempo estimado).")
                else:
                    from .audio import _load
                    seg = _load(wav, self.tmp, stereo=False)
            sp = len(seg) / sr if seg is not None else 0.0
            d = max(float(sc.get("duration") or 0), (pad_in + sp + pad_out) if seg is not None else _est_read_time(sc))
            sc["_start"], sc["_end"] = t, t + d
            sc["_speech"] = (t + pad_in, t + pad_in + sp) if seg is not None else None
            buf = np.zeros(int(round(d * sr)), np.float32)
            if seg is not None:
                a = int(pad_in * sr)
                buf[a:a + len(seg)] = seg[: len(buf) - a]
            pieces.append(buf)
            t += d
        self.duration = t
        out = self.pr_dir / "narration_tts.wav"
        sf.write(str(out), np.concatenate(pieces) if pieces else np.zeros(sr, np.float32), sr)
        self.narration_path = out
        self.notes.append("Narração com voz-guia local (TTS). Para publicar, grave sua voz lendo as falas `say` e use "
                          "`narration: sua_voz.wav` — as cenas se re-sincronizam sozinhas.")
        self._transcribe_words()
        self._align_script_words()

    def _timing_from_recording(self, path: Path):
        self.narration_path = path
        self._transcribe_words()
        self._snap_to_onsets(path)
        words = self.words
        dur = None
        from .ffmpeg import probe
        dur = probe(path)["duration"]
        # global alignment script (all `say`, in order) x recognized words: robust to misheard words and to short
        # tokens ("a", "e", "o") that a per-scene substring search would match anywhere
        import difflib
        toks = [(i, j, _norm(w)) for i, sc in enumerate(self.deck.scenes) for j, w in enumerate(_words(sc.get("say", "")))]
        rec = [_norm(w["text"]) for w in words]
        sm = difflib.SequenceMatcher(a=[t[2] for t in toks], b=rec, autojunk=False)
        mapped = {}
        for a, b, n in sm.get_matching_blocks():
            for k in range(n):
                mapped[a + k] = b + k
        starts = []
        prev = 0.0
        for i, sc in enumerate(self.deck.scenes):
            hit = None
            for idx, (si, j, _) in enumerate(toks):
                if si == i and j <= 8 and idx in mapped:
                    hit = (j, mapped[idx])
                    break
            if hit is not None:
                j, wk = hit
                st = max(prev, words[wk]["start"] - 0.45 - 0.28 * j)   # unmatched first words: ~0.28 s each
                starts.append(st)
                prev = st + 0.3
            else:
                starts.append(None)
        # explicit cut points reviewed by Claude/the user (`at: 56.45`) win over the automatic detection
        for i, sc in enumerate(self.deck.scenes):
            if sc.get("at") is not None:
                starts[i] = float(sc["at"])
                self.notes.append(f"Cena {i + 1}: início fixado em {float(sc['at']):.2f}s (`at` no roteiro).")
        # fill scenes that weren't found between known neighbours
        t = 0.0
        for i, st in enumerate(starts):
            if st is None:
                nxt = next((x for x in starts[i + 1:] if x is not None), dur)
                prev = starts[i - 1] if i else 0.0
                starts[i] = prev + (nxt - prev) / 2 if i else 0.0
        starts[0] = 0.0
        for i, sc in enumerate(self.deck.scenes):
            sc["_start"] = starts[i]
            sc["_end"] = starts[i + 1] if i + 1 < len(starts) else dur
            sc["_speech"] = (sc["_start"], sc["_end"]) if sc.get("say") else None
        self.duration = dur
        found = sum(1 for sc in self.deck.scenes if sc.get("say"))
        self.notes.append(f"Narração gravada: {path.name} — {found} cenas sincronizadas pelas primeiras palavras de `say`.")
        if self.deck.data.get("align_script", True) and self.words:
            # captions and "@palavra" use the script text (`say` = what was actually said) with the recording's timing,
            # so misheard technical words ("proteção" for "protensão") never reach the screen
            self._align_script_words(keep_recognized=True)

    def _snap_to_onsets(self, path: Path):
        """Whisper often starts the first word after a pause INSIDE the pause (up to ~0.5 s early): captions and cuts
        would lead the voice. Words whose start falls in silence move to the next voice onset measured in the audio."""
        if not self.words:
            return
        try:
            import numpy as np
            from .audio import SR, _load
            y = _load(path, self.tmp, stereo=False)
        except Exception as e:   # pragma: no cover - audio unreadable: keep Whisper's timing
            log.warning("onset snap skipped: %s", e)
            return
        hop = SR // 100
        n = len(y) // hop
        db = 20 * np.log10(np.sqrt((y[: n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-9)
        active = db > float(np.percentile(db, 10)) + 14.0
        moved = 0
        for k, w in enumerate(self.words):
            i = int(w["start"] * 100)
            if i >= n or active[i:i + 6].any():
                continue
            j = i + 6
            lim = min(n, i + 90)
            while j < lim and not active[j]:
                j += 1
            if j >= lim:
                continue
            new = max(w["start"], j / 100 - 0.03)
            nxt = self.words[k + 1]["start"] if k + 1 < len(self.words) else 1e9
            if new >= nxt - 0.05:
                continue
            w["end"] = max(w["end"], new + 0.12)
            w["start"] = round(new, 3)
            moved += 1
        if moved:
            self.notes.append(f"Sincronia: {moved} palavra(s) do Whisper começavam no silêncio — encaixadas no início real da fala.")

    def _transcribe_words(self):
        try:
            from . import analysis as A
            from .ffmpeg import extract_audio
            wav16 = self.tmp / "narr_16k.wav"
            extract_audio(self.narration_path, wav16, sr=16000, mono=True)
            # no initial prompt: feeding the script as prompt makes Whisper regurgitate it (hallucinated text/timing);
            # the script is aligned afterwards instead (_align_script_words)
            tr = A.transcribe(wav16, self.pr_dir / "analysis", self.params.language,
                             self.deck.data.get("whisper_model", "auto"), "auto", None)
            self.words = tr.get("words", [])
        except Exception as e:  # whisper unavailable -> spread words evenly inside each scene's speech
            log.warning("transcription failed (%s); estimating word times", e)
            self.words = []
        if not self.words:
            for sc in self.deck.scenes:
                sp = sc.get("_speech")
                ws = _words(sc.get("say", ""))
                if not sp or not ws:
                    continue
                total = sum(len(w) + 2 for w in ws)
                t = sp[0]
                for w in ws:
                    d = (sp[1] - sp[0]) * (len(w) + 2) / total
                    self.words.append({"text": w, "start": round(t, 3), "end": round(t + d * 0.9, 3)})
                    t += d

    def _align_script_words(self, keep_recognized: bool = False):
        """Replace recognized words by the exact script words (`say`), keeping Whisper's timing.

        Matched tokens take the recognized timestamps; unmatched script words are interpolated between
        their matched neighbours inside the scene's speech window. Captions and "@word" sync then use the
        real text even when the recognizer misheard a word.
        keep_recognized (recorded narration): a scene whose recognition doesn't match its `say` keeps the
        recognized words instead of spreading the script evenly (the recording's timing is the truth)."""
        import difflib
        rec = self.words
        out = []
        for sc in self.deck.scenes:
            script = _words(sc.get("say", ""))
            sp = sc.get("_speech")
            if not script or not sp:
                continue
            # recorded scenes are contiguous: take each recognized word once (its start inside the scene)
            ws = [w for w in rec if (sp[0] <= w["start"] < sp[1] if keep_recognized else sp[0] - 0.3 <= w["start"] < sp[1] + 0.3)]
            times: list[tuple[float, float] | None] = [None] * len(script)
            if ws:
                sm = difflib.SequenceMatcher(a=[_norm(x) for x in script], b=[_norm(w["text"]) for w in ws], autojunk=False)
                for a, b, n in sm.get_matching_blocks():
                    for k in range(n):
                        times[a + k] = (ws[b + k]["start"], ws[b + k]["end"])
                got = [t for t in times if t]
                monotonic = all(x[0] <= y[0] + 1e-3 for x, y in zip(got, got[1:]))
                span = (got[-1][1] - got[0][0]) / max(0.1, sp[1] - sp[0]) if got else 0.0
                if keep_recognized and (sm.ratio() < 0.5 or len(got) < 0.4 * len(script) or not monotonic):
                    out += [dict(w) for w in ws]
                    self.bad_align = getattr(self, "bad_align", 0) + 1
                    continue
                if not keep_recognized and (sm.ratio() < 0.6 or len(got) < 0.5 * len(script) or not monotonic or span < 0.6):
                    # recognition unreliable here -> spread the script over the known speech window instead
                    times = [None] * len(script)
                    self.bad_align = getattr(self, "bad_align", 0) + 1
                if keep_recognized and ws:   # anchor the interpolation on the real first/last spoken words
                    sp = (min(sp[1], ws[0]["start"]), max(sp[0], ws[-1]["end"]))
            # interpolate gaps by character weight between known anchors
            anchors = [(-1, sp[0])] + [(i, t[0]) for i, t in enumerate(times) if t] + [(len(script), sp[1])]
            for (ia, ta), (ib, tb) in zip(anchors, anchors[1:]):
                gap = list(range(ia + 1, ib))
                if not gap:
                    continue
                t0 = times[ia][1] if ia >= 0 and times[ia] else ta
                span = max(0.05, tb - t0)
                tot = sum(len(script[i]) + 1 for i in gap)
                t = t0
                for i in gap:
                    d = span * (len(script[i]) + 1) / tot
                    times[i] = (t, t + d * 0.92)
                    t += d
            for w, tt in zip(script, times):
                out.append({"text": w, "start": round(tt[0], 3), "end": round(max(tt[0] + 0.05, tt[1]), 3)})
        if out:
            self.words = out
        if getattr(self, "bad_align", 0):
            self.notes.append(f"Transcrição pouco confiável em {self.bad_align} cena(s): " +
                              ("legendas com as palavras reconhecidas (o `say` dessas cenas não bate com a gravação)."
                               if keep_recognized else
                               "tempos das palavras distribuídos pela duração da fala (a voz-guia tem tempo conhecido)."))

    def snap_to_beats(self, bpm: float):
        """No narration: move scene boundaries onto the musical bar grid (cuts on the beat)."""
        if self.deck.data.get("narration") not in (None, "none", False) and self.narration_path:
            return
        beat = 60.0 / bpm
        bar = beat * 2
        t = 0.0
        moved = 0
        for sc in self.deck.scenes:
            d = sc["_end"] - sc["_start"]
            end = t + d
            snapped = max(t + bar * 2, round(end / bar) * bar)
            moved += abs(snapped - end) > 1e-3
            sc["_start"], sc["_end"] = t, snapped
            t = snapped
        self.duration = t
        if moved:
            self.notes.append(f"Beat sync: {moved} cortes de cena alinhados à grade de compassos ({bpm:g} BPM).")

    # ------------------------------------------------------------------ word sync
    def word_time(self, token: str, sc: dict) -> float | None:
        """"@palavra" -> first time it is spoken in the scene; "@palavra#2" -> second occurrence, and so on."""
        word, _, nth = token.lstrip("@").partition("#")
        key, n = _norm(word), int(nth) if nth.isdigit() and int(nth) > 0 else 1
        for w in self.words:
            if sc["_start"] - 0.05 <= w["start"] < sc["_end"] and key and (key == _norm(w["text"]) or _norm(w["text"]).startswith(key)):
                n -= 1
                if n == 0:
                    return float(w["start"])
        return None

    @staticmethod
    def _timing_key(k) -> bool:
        k = str(k or "")
        return k in ("t", "at", "times", "start") or k.endswith("_t") or k.endswith("_at")

    def _sync(self, obj, sc: dict, ov_start: float, key=None):
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                r = self._sync(v, sc, ov_start, k)
                if r is None and isinstance(v, str) and v.startswith("@") and self._timing_key(k):
                    continue   # word not spoken -> component default timing
                out[k] = r
            return out
        if isinstance(obj, list):
            return [self._sync(v, sc, ov_start, key) for v in obj]
        if self._timing_key(key) and isinstance(obj, str) and obj.startswith("@") and len(obj) > 2:
            t = self.word_time(obj, sc)
            if t is None:
                self.notes.append(f"Sincronia: palavra “{obj[1:]}” não encontrada na cena {sc['_i'] + 1}; usando tempo padrão.")
                return None
            return round(max(0.0, t - ov_start), 3)
        return obj

    # ------------------------------------------------------------------ scenes -> overlays
    def scene_overlays(self, sc: dict) -> list[Overlay]:
        s, e = sc["_start"], sc["_end"]
        t = sc["type"]
        L, land, X = self.L, self.land, self.cx
        has_head = bool(sc.get("heading") or sc.get("kicker")) and t not in ("title", "section", "end", "statement")
        Y = (0.56 if land else 0.49) if has_head else (0.5 if land else 0.45)
        out: list[Overlay] = []
        reason = f"Cena {sc['_i'] + 1} · {t}" + (f": {sc.get('heading') or sc.get('title') or ''}" if (sc.get("heading") or sc.get("title")) else "")

        def add(comp, props, start=0.25, end=None, pos=None, layer=30, anim=None, why=None, scale=1.0):
            if isinstance(start, str) and start.startswith("@"):   # appear when the word is spoken
                wt = self.word_time(start, sc)
                start = (wt - s - 0.1) if wt is not None else 0.25
            st = s + float(start)
            props = self._sync({k: v for k, v in props.items() if v is not None}, sc, st)
            props = {k: v for k, v in props.items() if v is not None}
            out.append(Overlay(id=self.oid(), component=comp, start=round(st, 3), end=round(min(e, s + end) if end else e, 3),
                               layer=layer, position=pos or {"x": X, "y": Y}, props=props, animation=anim or {},
                               scale=scale, reason=why or reason))

        if has_head:
            add("scene_heading", {"kicker": sc.get("kicker"), "text": sc.get("heading"), "align": "left" if land else "center"},
                start=0.08, pos={"x": X, "y": 0.15 if land else 0.17}, layer=35, why=f"Título da cena {sc['_i'] + 1}")
        g = sc.get
        if t == "title":
            add("title_card", {"kicker": g("kicker"), "title": g("title", self.deck.title), "subtitle": g("subtitle"),
                               "logo": g("logo"), "watermark": g("watermark")}, start=0.15, pos={"x": X, "y": 0.5 if land else 0.46})
            add("light_rays", {"intensity": 0.25}, start=0.0, layer=4, pos={"x": X, "y": 0.42})
        elif t == "section":
            add("section_title", {"number": g("number", f"{sc['_i']:02d}"), "title": g("title", ""), "subtitle": g("subtitle")},
                start=0.15, pos={"x": X, "y": 0.5 if land else 0.46})
        elif t == "statement":
            hl = {_norm(h) for h in (g("highlight") or [])}
            toks = _words(g("text", ""))
            spoken = [w for w in self.words if s - 0.05 <= w["start"] < e]
            if spoken and [_norm(w["text"]) for w in spoken][:len(toks)] == [_norm(x) for x in toks][:len(spoken)]:
                words = [{"text": tk, "start": w["start"], "end": w["end"], "highlight": _norm(tk) in hl}
                         for tk, w in zip(toks, spoken)]
                if len(words) < len(toks):   # rest of the line appears with the last spoken word
                    last = words[-1]["start"] if words else s + 0.3
                    words += [{"text": tk, "start": last + 0.08 * (k + 1), "end": last + 0.08 * (k + 1) + 0.3,
                               "highlight": _norm(tk) in hl} for k, tk in enumerate(toks[len(words):])]
            else:   # not narrated (or different words): pace the reveal at ~3 words/s
                words = [{"text": tk, "start": s + 0.3 + 0.32 * k, "end": s + 0.6 + 0.32 * k, "highlight": _norm(tk) in hl}
                         for k, tk in enumerate(toks)]
            add("kinetic_headline", {"words": words, "max_width": 0.86, "size": g("size", 96 if land else 88)},
                start=0.15, pos={"x": X, "y": 0.5 if land else 0.45})
            if g("hero"):
                add("hero_word", {"text": g("hero"), "size": 190}, start=g("hero_at", g("hero_t", 1.2)),
                    pos={"x": X, "y": 0.68 if land else 0.62}, anim={"in": "slam"})
        elif t == "media":
            frame = g("frame", g("style", "showcase"))
            if frame == "full":
                pass  # handled as a full-frame segment (see build)
            elif g("callouts"):   # flat image with numbered hotspots (a tilted card would misplace the pins)
                add("callouts", {"items": g("callouts"), "path": g("path"), "start": 0.8, "stagger": g("stagger", 0.55)}, start=0.1)
            elif str(frame).startswith("device"):
                add("device", {"kind": str(frame).split(":")[-1] if ":" in str(frame) else "laptop", "path": g("path"),
                               "src_in": g("src_in", 0)}, start=0.1)
            elif frame == "window":
                add("app_window", {"path": g("path"), "title": g("title", Path(str(g("path"))).name), "app": g("app"),
                                   "zoom": g("zoom", []), "cutouts": g("cutouts", []), "highlight": g("highlight", [])}, start=0.1)
            else:
                add("media_showcase", {"path": g("path"), "src_in": g("src_in", 0), "label": g("label"), "tilt": g("tilt", [4, -9]),
                                       "enter": g("enter", "swing"), "ken_burns": g("ken_burns", 0.07)}, start=0.1)
        elif t == "device":
            add("device", {"kind": g("kind", g("device", "laptop")), "path": g("path"), "src_in": g("src_in", 0),
                           "url": g("url", "seu-projeto.com"), "tilt": g("tilt", [6, -16])}, start=0.1)
        elif t == "window":
            add("app_window", {"path": g("path"), "title": g("title", Path(str(g("path"))).name), "app": g("app"),
                               "zoom": g("zoom", []), "cutouts": g("cutouts", []), "cursor": g("cursor", []),
                               "highlight": g("highlight", []), "chrome": g("chrome", "mac")}, start=0.1)
        elif t == "callouts":
            add("callouts", {"path": g("path"), "items": g("items", []), "start": g("start", 0.7), "stagger": g("stagger", 0.55)}, start=0.1)
        elif t == "compare":
            add("compare_slider", {"before": g("before"), "after": g("after"), "labels": g("labels", ["ANTES", "DEPOIS"]),
                                   "before_filter": g("before_filter")}, start=0.1)
        elif t == "alternatives":
            add("option_cards", {"items": g("items", []), "winner": g("recommend", g("winner")),
                                 "winner_t": g("recommend_at", g("winner_t")), "badge": g("badge", "RECOMENDADA")}, start=0.2)
        elif t == "matrix":
            add("comparison_table", {"options": g("options", []), "criteria": g("criteria", []), "scores": g("scores", []),
                                     "max": g("max", 5), "display": g("display", "bars"), "winner": g("winner"),
                                     "weights": g("weights"), "totals": g("totals", True), "title": g("title")}, start=0.2)
        elif t == "bars":
            add("bar_compare", {"items": g("items", []), "prefix": g("prefix", ""), "suffix": g("suffix", ""),
                                "highlight": g("highlight", "min"), "best_label": g("best_label", "MENOR"), "title": g("title"),
                                "decimals": g("decimals")}, start=0.2)
        elif t == "kpis":
            add("kpi_row", {"items": g("items", [])}, start=0.2)
        elif t == "schedule":
            add("gantt", {"phases": g("phases", []), "unit": g("unit", "mês"), "today": g("today"), "milestones": g("milestones", []),
                          "title": g("title")}, start=0.2)
        elif t == "pros_cons":
            add("pros_cons", {"pros": g("pros", []), "cons": g("cons", []), "labels": g("labels", ["VANTAGENS", "PONTOS DE ATENÇÃO"])}, start=0.2)
        elif t == "map":
            add("map_route", {"kml": g("kml"), "w": 0.62 if land else 0.76, "h": 0.62 if land else 0.4}, start=0.2)
        elif t == "profile":
            add("profile_chart", {**{k: v for k, v in sc.items() if k in ("stations", "terrain", "grade", "unit")},
                                  "w": 0.78 if land else 0.9, "h": 0.42 if land else 0.28}, start=0.2)
        elif t == "layers":
            add("layer_stack", {"layers": g("layers") or g("items") or []}, start=0.2)
        elif t == "drawing":
            add("dxf_plot", {"path": g("path")}, start=0.2)
        elif t == "logos":
            add("app_icons", {"items": g("items", []), "layout": g("layout", "row"), "center": g("center"), "size": g("size", 170),
                              "highlight": g("highlight"), "highlight_t": g("highlight_at", g("highlight_t", 1.2))}, start=0.2)
        elif t == "terminal":
            add("terminal", {"title": g("title", "agente · ~/projeto"), "header": g("header"), "lines": g("lines", [])}, start=0.1)
        elif t == "steps":
            items = g("items", [])
            add("steps", {"items": items, "times": g("times"), "title": g("title")}, start=0.2)
        elif t == "flow":
            add("flow", {"nodes": [{"label": x} if not isinstance(x, dict) else x for x in g("items", g("nodes", []))],
                         "direction": "horizontal" if (land or len(g("items", [])) <= 3) else "vertical"}, start=0.2)
        elif t == "gallery":
            add("carousel", {"items": g("items", []), "labels": g("labels", []),
                             "interval": g("interval", max(1.0, (e - s - 0.6) / max(1, len(g("items", [])))))}, start=0.15)
        elif t == "html":
            variables = {k: (self.deck._p(v) if isinstance(v, str) else v) for k, v in (g("variables") or {}).items()}
            if g("block"):   # catalog block (engine/hf_blocks.py): native render, fitted/cropped/retimed by the engine
                props = {"block": g("block"), "variables": variables, "box": g("box"), "alpha": g("alpha"),
                         "fit": g("fit", "contain"), "scale": g("scale", 0.84 if has_head else 1.0), "crop": g("crop"),
                         "timing": g("timing", "native"), "config": g("config"), "replace": g("replace"), "css": g("css"),
                         "skin": g("skin", "accent"), "card": g("card", True)}
                what = f"bloco {Path(str(g('block'))).name}"
            else:
                props = {"template": g("template"), "html": g("html"), "variables": variables, "alpha": g("alpha", True),
                         "box": g("box")}
                what = g("template") or Path(str(g("html"))).name
            add("hyperframes", props, start=float(g("start", 0.0)), layer=int(g("layer", 34)),
                pos={"x": g("x", X), "y": g("y", Y)}, anim=g("animation"),
                why=f"Cena {sc['_i'] + 1} · peça HyperFrames ({what})")
        elif t == "blender":   # photoreal Cycles shot of a glTF/GLB model (engine/blender.py)
            from .blender import DEFAULTS as BL
            props = {k: g(k) for k in BL if g(k) is not None}
            props["model"] = self.deck._p(g("model"))
            add("blender3d", props, start=float(g("start", 0.0)), layer=int(g("layer", 34)), anim=g("animation"),
                why=f"Cena {sc['_i'] + 1} · 3D fotorrealista (Blender/Cycles): {Path(str(g('model'))).name}")
        elif t == "end":
            brand = self.theme.get("brand") or {}
            add("end_card", {"handle": g("handle", brand.get("handle") or "@seu.perfil"), "subtitle": g("subtitle", brand.get("tagline")),
                             "button": g("button", brand.get("button", "seguir")), "logo": g("logo", brand.get("logo")),
                             "avatar": g("avatar", brand.get("avatar"))}, start=0.15, pos={"x": X, "y": 0.5})
            add("warp_lines", {"alpha": 0.3}, start=0.0, layer=4, pos={"x": X, "y": 0.45})
        for ex in g("extra") or []:   # free overlays, times relative to the scene
            ex = dict(ex)
            add(ex.pop("component"), ex.pop("props", {}), start=float(ex.pop("start", 0.2)),
                end=float(ex["end"]) if ex.get("end") is not None else None, pos=ex.pop("position", None), layer=int(ex.pop("layer", 32)),
                anim=ex.pop("animation", None), why=ex.pop("reason", None))
        # ambience: depth floor + particles + light behind content (subtle; never competes with the data)
        if t not in ("title", "end", "blender") and g("ambient", True):
            add("perspective_grid", {"alpha": 0.18 if t in ("matrix", "bars", "schedule", "kpis") else 0.26}, start=0.0, layer=2,
                anim={"in": "fade", "out": "fade"}, why="Piso em perspectiva (profundidade)")
        if g("ambient", t != "blender"):   # a photoreal render carries its own light: no particles/glow by default
            add("particle_field", {"count": 34, "alpha": 0.42}, start=0.0, layer=3, why="Partículas sutis")
            add("glow_orb", {"intensity": 0.2, "radius": 560}, start=0.0, layer=3, pos={"x": X, "y": Y}, why="Luz de fundo da cena")
        return out

    # ------------------------------------------------------------------ build
    def run(self) -> EditPlan:
        self.build_timing()
        th = self.theme
        mus = th.get("music", {})
        bpm = float(mus.get("bpm", 100))
        music_opt = self.deck.data.get("music", "auto")
        user_music = self.deck._p(music_opt) if music_opt not in (None, "auto", "none", False) else None
        if user_music and Path(user_music).exists():
            try:
                import librosa
                y, sr = librosa.load(user_music, sr=22050, mono=True, duration=60)
                bpm = float(librosa.beat.beat_track(y=y, sr=sr)[0])
            except Exception:
                pass
        self.snap_to_beats(bpm)
        segs: list[Segment] = []
        ovs: list[Overlay] = []
        prev_type = None
        for i, sc in enumerate(self.deck.scenes):
            s, e = round(sc["_start"], 3), round(sc["_end"], 3)
            if e - s < 0.3:
                continue
            full = sc["type"] == "media" and sc.get("frame", sc.get("style")) == "full"
            tr_type = sc.get("transition") or SCENE_TRANSITION.get(sc["type"], "light_sweep")
            if tr_type not in th["transitions"].get("allowed", []):
                tr_type = "cut"
            tr = TransitionSpec(type=tr_type if segs else "cut",
                                duration=float(th["transitions"]["durations"].get(tr_type, 0.4)) if segs and tr_type != "cut" else 0.0,
                                ease="swift", direction="left" if i % 2 else "right",
                                reason=f"{prev_type or '-'} → {sc['type']}: transição por movimento")
            from components import zoom as cam
            seg = Segment(id=f"seg_{len(segs) + 1:03d}", start=s, end=e, source="main", src_in=s, src_out=e,
                          type={"title": "hook", "end": "cta"}.get(sc["type"], "explanation"),
                          visual="broll" if full else "motion", text=str(sc.get("say", ""))[:300],
                          keywords=[str(sc.get("heading") or sc.get("title") or "")][:1] if (sc.get("heading") or sc.get("title")) else [],
                          camera=cam.slow_push(1.0, 1.045, e - s) if not full else cam.ken_burns(1.0, 1.1, 0.012, -0.008, e - s),
                          action="slow_push" if not full else "ken_burns", transition_in=tr,
                          scene={"background": sc.get("background", th["motion"].get("scene_background", "dark_grid")),
                                 "intent": sc["type"], "pip": False},
                          reason=f"Cena {i + 1}: {sc['type']}")
            if full:
                src_id = f"media_{i:02d}"
                seg.broll = {"source": src_id, "src_in": float(sc.get("src_in", 0)), "mode": "full",
                             "reason": "Mídia em tela cheia (pedido no roteiro)"}
                self._extra_sources[src_id] = sc.get("path")
            segs.append(seg)
            ovs += self.scene_overlays(sc)
            prev_type = sc["type"]
        self.segments, self.overlays = segs, ovs
        # captions from the narration words
        cap_cfg = self.deck.data.get("captions", "auto")
        mode = None
        if cap_cfg in (True, "auto"):
            mode = (self.params.caption_mode or ("minimal" if self.land else th["captions"]["mode"])) if (cap_cfg is True or not self.land) else None
        elif isinstance(cap_cfg, str) and cap_cfg not in ("none", "false"):
            mode = cap_cfg
        groups = []
        if mode and self.words:
            from components.captions import group_words
            # `auto`: captions only over light scenes; dense data scenes already carry the text (and a statement IS the text)
            dense = {"terminal", "alternatives", "matrix", "callouts", "schedule", "bars", "kpis", "pros_cons", "window",
                     "statement", "compare", "steps", "flow", "html"}
            skip = [(sc["_start"], sc["_end"]) for sc in self.deck.scenes if cap_cfg == "auto" and sc["type"] in dense]
            ws = [{"text": w["text"], "start": w["start"], "end": w["end"], "highlight": False} for w in self.words
                  if not any(a <= w["start"] < b for a, b in skip)]
            self._mark_highlights(ws)
            cap_y = float(self.L.get("caption_y_motion", 0.86 if self.land else 0.78))
            for gr in group_words(ws, max_words=th["captions"].get("max_words", 6), max_chars=th["captions"].get("max_chars_line", 17) * 2):
                groups.append({"start": round(gr["start"], 3), "end": round(gr["end"], 3), "y": cap_y,
                               "words": [{"text": w["text"], "start": round(w["start"], 3), "end": round(w["end"], 3),
                                          "highlight": w.get("highlight", False)} for w in gr["words"]]})
            ovs.append(Overlay(id=self.oid(), component="captions", start=0.0, end=self.duration, layer=60,
                               props={"groups": groups, "mode": mode}, reason=f"Legendas ({mode}) a partir da narração"))
        audio = self.build_audio(bpm, user_music)
        main = SourceRef(path=str(self.narration_path) if self.narration_path else self._silence(), kind="audio",
                         duration=self.duration, has_audio=bool(self.narration_path))
        sources = {"main": main}
        for k, pth in self._extra_sources.items():
            from .ffmpeg import kind_of, probe
            info = probe(pth) if kind_of(pth) == "video" else {"width": 0, "height": 0, "duration": 0, "fps": 0}
            sources[k] = SourceRef(path=pth, kind=kind_of(pth), duration=info.get("duration") or 0, width=info.get("width") or 0,
                                   height=info.get("height") or 0, fps=info.get("fps") or 0)
        g = th.get("grade", {})
        plan = EditPlan(project=self.project, style=th["style_id"],
                        format=FormatSpec(name=th["format"]["name"], width=self.W, height=self.H, fps=self.fps,
                                          aspect=th["format"].get("aspect", "16:9")),
                        parameters=self.params, theme_overrides=self.theme_overrides, duration=round(self.duration, 3),
                        sources=sources, segments=segs, overlays=ovs,
                        captions=CaptionSpec(enabled=bool(groups), mode=mode or "none", groups=groups),
                        audio=audio, grade=GradeSpec(preset="presentation", vignette=g.get("vignette", 0.3) * 0.8,
                                                     grain=g.get("grain", 0.03) * 0.6),
                        narrative={"mode": "presentation", "deck": str(self.deck.path), "title": self.deck.title,
                                   "structure": [sc["type"] for sc in self.deck.scenes], "layout": "presentation",
                                   "scenes": [{"start": sc["_start"], "end": sc["_end"], "intent": sc["type"],
                                               "text": str(sc.get("say") or sc.get("heading") or sc.get("title") or "")[:90]}
                                              for sc in self.deck.scenes],
                                   "source_duration": round(self.duration, 2), "removed_seconds": 0,
                                   "semantic_reviewed_by": "claude (roteiro)"},
                        notes=self.notes)
        return plan

    def _mark_highlights(self, ws: list[dict]):
        """Deck `highlight_terms: [protensão, "armadura negativa", ...]` -> those words light up in the captions
        (theme primary). Multi-word terms match as a sequence; a term also matches its plural/inflections by prefix
        when it has 5+ letters (tração -> tracionada does NOT match: the prefix is the whole term)."""
        terms = [[_norm(t) for t in _words(term)] for term in (self.deck.data.get("highlight_terms") or [])]
        terms = [t for t in terms if t]
        norm = [_norm(w["text"]) for w in ws]

        def same(a, b):
            return a == b or (len(b) >= 5 and a.startswith(b) and len(a) - len(b) <= 2)
        for t in terms:
            for i in range(len(ws) - len(t) + 1):
                if all(same(norm[i + k], t[k]) for k in range(len(t))):
                    for k in range(len(t)):
                        ws[i + k]["highlight"] = True

    def _silence(self) -> str:
        import numpy as np
        import soundfile as sf
        p = self.pr_dir / "silence.wav"
        sf.write(str(p), np.zeros(int(48000 * (self.duration + 1)), np.float32), 48000)
        return str(p)

    def build_audio(self, bpm: float, user_music: str | None) -> AudioSpec:
        from .sfx_plan import plan_sfx
        th = self.theme
        mus = th.get("music", {})
        narrated = bool(self.narration_path)
        music = MusicSpec(enabled=self.deck.data.get("music", "auto") not in ("none", False) and self.params.music,
                          gain_db=mus.get("gain_db", -10) if narrated else -2, duck_db=mus.get("duck_db", -10),
                          attack=mus.get("attack", 0.06), release=mus.get("release", 0.45), fade_in=0.4, fade_out=1.6,
                          beat_sync=True)
        if music.enabled:
            if user_music and Path(user_music).exists():
                music.track, music.bpm = user_music, bpm
            else:
                music.track, music.bpm = f"generated:{mus.get('style', 'tech_pulse')}", bpm
            period = 60.0 / bpm
            music.beats = [round(k * period, 3) for k in range(int(self.duration / period) + 1)][:400]
        sfx = plan_sfx(self.segments, self.overlays, th, float(self.params.sfx_density or 1.0) * 0.9, self.duration, "normal")
        return AudioSpec(voice={"chain": th["audio"].get("voice_chain") if narrated and not str(self.narration_path).endswith("narration_tts.wav")
                                else "highpass=f=70,acompressor=threshold=-22dB:ratio=2:attack=10:release=150",
                                "crossfade_ms": 12},
                         music=music, sfx=sfx, loudness_target=th["audio"].get("loudness_target", -14),
                         true_peak=th["audio"].get("true_peak", -1.0))


def create_presentation_plan(deck_path: str | Path, project: str, params: Parameters | None = None,
                             theme_overrides: dict | None = None, deck_overrides: dict | None = None) -> EditPlan:
    deck = Deck(deck_path, deck_overrides)
    pl = PresentationPlanner(deck, project, params, theme_overrides)
    plan = pl.run()
    save_json({"deck": str(deck.path), "scenes": [{k: v for k, v in sc.items() if not k.startswith("_") or k in ("_start", "_end")}
                                                  for sc in deck.scenes]}, pl.pr_dir / "analysis" / "deck_resolved.json")
    return plan
