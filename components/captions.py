"""Modern captions — designed visually, never 'word word word' breaking at random.

Modes
-----
kinetic_phrase  phrase groups; words enter on their timestamps (blur->sharp); keywords neon + glow; upcoming ghosted
word_pop        1-3 words at a time, big and centered, active word pops in the highlight color (high retention)
karaoke_box     whole phrase visible, uppercase, the active word gets a solid highlight box (explainer style)
minimal         sentence case, clean fade, highlight by color only (corporate/institutional)

Grouping rules (see references/typography.md): break on punctuation, pauses > 0.3 s,
max words/chars per line, and never leave a single orphan word on the last line.
Also exports .srt and styled .ass (karaoke timing + keyword colors) from the same groups.
"""
from __future__ import annotations

from components.base import Component, create, register
from engine.theme import color as theme_color

PUNCT_BREAK = (".", "!", "?", ";", ":")
SOFT_BREAK = (",",)


def group_words(words: list[dict], max_words: int = 6, max_chars: int = 30, pause: float = 0.3,
                max_dur: float = 3.2) -> list[dict]:
    """Group timed words into caption phrases."""
    groups, cur = [], []

    def flush():
        if cur:
            groups.append({"start": cur[0]["start"], "end": cur[-1]["end"], "words": list(cur)})
            cur.clear()

    for i, w in enumerate(words):
        if cur:
            gap = w["start"] - cur[-1]["end"]
            chars = sum(len(x["text"]) + 1 for x in cur) + len(w["text"])
            if (gap > pause or len(cur) >= max_words or chars > max_chars or (w["end"] - cur[0]["start"]) > max_dur):
                flush()
        cur.append(w)
        txt = w["text"].strip()
        if txt.endswith(PUNCT_BREAK):
            flush()
        elif txt.endswith(SOFT_BREAK) and len(cur) >= max(2, max_words // 2):
            flush()
    flush()
    # merge orphan single-word groups into neighbours when close in time
    merged = []
    for g in groups:
        if merged and len(g["words"]) == 1 and g["start"] - merged[-1]["end"] < 0.25 and len(merged[-1]["words"]) < max_words + 1:
            merged[-1]["words"].extend(g["words"])
            merged[-1]["end"] = g["end"]
        else:
            merged.append(g)
    return merged


def chunk_words(words: list[dict], n: int = 3) -> list[dict]:
    out = []
    for i in range(0, len(words), n):
        ch = words[i:i + n]
        out.append({"start": ch[0]["start"], "end": ch[-1]["end"], "words": ch})
    return out


@register("captions", "subtitles")
class Captions(Component):
    """Caption track container: instantiates one styled sub-component per phrase group."""
    is_text = True
    default_in = "none"
    default_out = "none"
    default_anchor = "lower"

    def defaults(self):
        cap = self.theme.get("captions", {})
        return {"groups": [], "mode": cap.get("mode", "kinetic_phrase"), "size": cap.get("size", 70),
                "y": None, "hold": 0.18, "upper": None}

    def prepare(self):
        p, ctx = self.p, self.ctx
        mode = p["mode"]
        self.children = []
        default_y = p["y"] if p["y"] is not None else self.y / ctx.H
        groups = p["groups"]
        if mode == "word_pop":
            flat = [w for g in groups for w in g["words"]]
            groups = chunk_words(flat, 2 if ctx.theme.get("captions", {}).get("max_words", 6) <= 3 else 3)
        for gi, g in enumerate(groups):
            if not g.get("words"):
                continue
            nxt = groups[gi + 1]["start"] if gi + 1 < len(groups) else g["end"] + 1.0
            end = min(nxt - 0.02, g["end"] + p["hold"] + (0.25 if mode != "word_pop" else 0.05))
            start = g["start"] - 0.06
            if end - start < 0.25:
                end = start + 0.25
            y = g.get("y", default_y)
            # centro da área segura do formato: 0,465 no vertical (botões do Reels à direita) e 0,5 no 16:9
            # (antes era 0,5 − 0,035 fixo, o que deixava a legenda do 16:9 69 px à esquerda)
            spec = {"id": f"{self.id}_g{gi:03d}", "start": start, "end": end, "position": {"x": ctx.safe_cx / ctx.W, "y": y},
                    "layer": self.layer}
            size = float(p["size"]) * self.scale
            if mode == "word_pop":
                spec.update({"component": "kinetic_headline", "props": {
                    "words": g["words"], "size": size * 1.3, "font": "display", "upper": True, "ghost": False,
                    "word_dur": 0.16, "keyword_pop": 1.15, "max_lines": 2, "stroke": 0, "lead": 0.02},
                    "animation": {"in": "pop", "out": "scale_down", "out_dur": 0.08}})
            elif mode == "karaoke_box":
                spec.update({"component": "kinetic_headline", "props": {
                    "words": g["words"], "size": size * 0.82, "font": "heading", "upper": True, "ghost": False,
                    "mode": "karaoke", "box": True, "word_dur": 0.12, "keyword_pop": 1.0, "max_lines": 2,
                    "stroke": 3.0, "stroke_color": "#000000", "highlight_color": "text", "box_color": "accent_box"
                    if "accent_box" in self.theme["colors"] else "primary", "box_text_color": "background"},
                    "animation": {"in": "fade", "out": "fade", "in_dur": 0.08, "out_dur": 0.08}})
                for w in spec["props"]["words"]:
                    w.setdefault("highlight", False)
                # in karaoke mode every word gets the box when active
                spec["props"]["words"] = [{**w, "highlight": True} for w in g["words"]]
                spec["props"]["highlight_color"] = "text"
            elif mode == "minimal":
                spec.update({"component": "kinetic_headline", "props": {
                    "words": g["words"], "size": size * 0.78, "font": "body", "upper": False, "ghost": False,
                    "word_dur": 0.25, "keyword_pop": 1.0, "glow": 0.0, "max_lines": 2, "shadow": True},
                    "animation": {"in": "fade", "out": "fade", "in_dur": 0.18, "out_dur": 0.15}})
            else:  # kinetic_phrase
                spec.update({"component": "kinetic_headline", "props": {
                    "words": g["words"], "size": size, "font": "heading", "upper": bool(p["upper"]), "ghost": True,
                    "max_lines": self.theme.get("captions", {}).get("lines", 2) + 1,
                    # estilo opcional vindo do tema/deck (ex.: legenda branca com contorno escuro):
                    # captions: {props: {color: "#FFFFFF", stroke: 7, stroke_color: "#111", highlight_color: "#FFD23F"}}
                    **self.theme.get("captions", {}).get("props", {})},
                    "animation": {"in": "blur_sharp", "out": "blur_out", "out_dur": 0.16}})
            self.children.append(create(spec, ctx))

    def draw(self, canvas, lt, env):
        t = self.start + lt
        for ch in self.children:
            if ch.active(t):
                ch.render(canvas, t)
                canvas.tag = self.id


# =========================================================================== exports
def _ts_srt(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)) % 1000:03d}"


def _ts_ass(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _wrap(words: list[str], max_chars: int) -> list[str]:
    lines, cur = [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur:
        lines.append(cur)
    if len(lines) >= 2 and len(lines[-1].split()) == 1 and len(lines[-2].split()) > 2:
        prev = lines[-2].split()
        lines[-2] = " ".join(prev[:-1])
        lines[-1] = prev[-1] + " " + lines[-1]
    return lines


def to_srt(groups: list[dict], max_chars: int = 32) -> str:
    out = []
    for i, g in enumerate(groups, 1):
        lines = _wrap([w["text"].strip() for w in g["words"]], max_chars)
        out.append(f"{i}\n{_ts_srt(g['start'])} --> {_ts_srt(g['end'] + 0.15)}\n" + "\n".join(lines[:2]) + "\n")
    return "\n".join(out)


def _ass_color(rgb, alpha: int = 0) -> str:
    r, g, b = (int(round(c * 255)) for c in rgb)
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def to_ass(groups: list[dict], theme: dict, W: int = 1080, H: int = 1920, y_frac: float = 0.68,
           font_name: str | None = None) -> str:
    from engine import fonts as F
    path, _ = F.resolve(theme["typography"]["fonts"]["heading"])
    fname = font_name or (path.stem if str(path) else "Arial")
    size = int(theme.get("captions", {}).get("size", 70) * W / 1080 * 0.9)
    prim = _ass_color(theme_color(theme, "text"))
    sec = _ass_color(theme_color(theme, "muted"), 0x60)
    hl = _ass_color(theme_color(theme, "primary"))
    sz = theme["spacing"]["safe_zone"]
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Kinetic,{fname},{size},{prim},{sec},&H00000000,&H90000000,-1,0,0,0,100,100,-1,0,1,2.5,2,5,{int(W * sz['left'])},{int(W * sz['right'])},0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    cx = int(W * (sz["left"] + (1 - sz["right"])) / 2)
    for g in groups:
        y = int(H * float(g.get("y", y_frac)))
        parts = []
        prev_end = g["start"]
        chars = 0
        for w in g["words"]:
            gap = max(0.0, w["start"] - prev_end)
            k_gap = int(round(gap * 100))
            k = max(1, int(round((w["end"] - w["start"]) * 100)))
            if k_gap:
                parts.append(f"{{\\k{k_gap}}}")
            txt = w["text"].strip().replace("{", "(").replace("}", ")")
            if chars and chars + len(txt) > 18:
                parts.append("\\N")
                chars = 0
            chars += len(txt) + 1
            if w.get("highlight"):
                parts.append(f"{{\\kf{k}\\1c{hl}\\blur1.5}}{txt}{{\\1c{prim}\\blur0}} ")
            else:
                parts.append(f"{{\\kf{k}}}{txt} ")
            prev_end = w["end"]
        text = "".join(parts).strip()
        lines.append(f"Dialogue: 0,{_ts_ass(g['start'] - 0.05)},{_ts_ass(g['end'] + 0.2)},Kinetic,,0,0,0,,"
                     f"{{\\pos({cx},{y})\\fad(90,120)}}{text}")
    return head + "\n".join(lines) + "\n"
