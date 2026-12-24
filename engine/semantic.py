"""Semantic analysis: transcript words -> phrases with narrative roles, keywords and visual intents.

NARRATIVA -> INFORMAÇÃO -> ÊNFASE -> MOVIMENTO
This module produces the *heuristic* first pass (`semantic.json`). The director (Claude) is
expected to review it — fix roles, pick better keywords, add intents with params — before planning.
Everything downstream (planner, SFX, captions highlights) reads only this file.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

ROLES = ["hook", "context", "problem", "explanation", "example", "proof", "result", "cta"]

STOPWORDS = set("""a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela pelos pelas para pra pro
com sem que se e ou mas como quando onde isso isto esse essa este esta aquele aquela aqui ali lá la eu tu você voce vocês
ele ela eles elas nós nos me te lhe seu sua seus suas meu minha meus minhas nosso nossa é e foi era ser ter tem tinha
vai vou estou está esta estão estao tá ta né ne então entao também tambem muito mais menos já ja só so até ate ao à às
the a an of to in on for and or but is are was be it this that you i we they with as at by from não nao sim tipo coisa
""".split())

FILLER_LIKE = {"é", "e", "eh", "ah", "ahn", "hum", "hmm", "né", "ne", "tá", "ta", "então", "entao", "tipo", "ãh", "hã"}
FILLERS = {"é...", "éé", "ééé", "ãh", "ah", "ahn", "eh", "hum", "hmm", "uhm", "uh", "um...", "hã", "aham", "humm"}

NUM_WORDS = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6,
             "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14,
             "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30,
             "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100,
             "cento": 100, "duzentos": 200, "trezentos": 300, "quatrocentos": 400, "quinhentos": 500, "mil": 1000,
             "milhão": 1_000_000, "milhões": 1_000_000, "bilhão": 1_000_000_000}

UNITS = {"km": "km", "quilômetros": "km", "quilometros": "km", "metros": "m", "metro": "m", "m": "m", "cm": "cm",
         "mm": "mm", "m³": "m³", "m3": "m³", "m²": "m²", "m2": "m²", "toneladas": "t", "t": "t", "horas": "h", "hora": "h",
         "minutos": "min", "minuto": "min", "segundos": "s", "segundo": "s", "dias": "dias", "dia": "dia",
         "semanas": "semanas", "meses": "meses", "anos": "anos", "reais": "R$", "r$": "R$", "%": "%", "porcento": "%",
         "litros": "L", "l/s": "L/s", "mpa": "MPa", "vezes": "x", "x": "x", "projetos": "projetos", "pessoas": "pessoas"}

IMPACT = set("""absurdo absurda incrível incrivel insano insana nunca sempre segredo ninguém ninguem nada
erro errado errada grátis gratis rápido rapido rapidamente instantâneo melhor pior único unica única maior menor
revolução revolucionário problema solução solucao horas manualmente manual perigo perigoso crítico critico impossível
fácil facil simples poderoso real verdade mentira chocante bizarro gigante enorme dobro triplo metade economia
""".split())

EMOTIONAL = set("""amo odeio medo raiva feliz triste frustrante frustração alívio orgulho incrível chato cansativo
cansado preocupado surpreso apaixonado lindo feio sensacional maravilhoso horrível terrível""".split())

TECH_BASE = set("""python código codigo script automação automacao api dados dashboard algoritmo ia inteligência
artificial claude whisper ffmpeg render pipeline json yaml modelo machine learning""".split())

TOOLS = ["AutoCAD", "Civil 3D", "Revit", "Excel", "Python", "QGIS", "BIM", "Navisworks", "Power BI", "Dynamo", "MATLAB",
         "SAP2000", "TQS", "Eberick", "Infraworks", "Recap", "Global Mapper", "Google Earth", "Agisoft", "Pix4D",
         "Metashape", "ArcGIS", "Claude Code", "Claude", "ChatGPT", "Gemini", "After Effects", "Premiere", "CapCut",
         "Remotion", "HyperFrames", "Whisper", "FFmpeg", "GitHub", "Google Sheets", "Jupyter", "Blender", "SketchUp",
         "Notion", "Figma", "VS Code", "YouTube", "Instagram", "TikTok", "WhatsApp"]

DOMAINS = {
    "drainage": "drenagem sarjeta sarjetas bueiro bueiros galeria galerias dreno drenos água agua chuva chuvas escoamento vazão vazao "
                "valeta valetas meio-fio boca-de-lobo dissipador descida bacia hidrologia hidráulica hidraulica alagamento erosão erosao",
    "pavement": "pavimento pavimentação pavimentacao asfalto cbuq revestimento base sub-base subleito camada camadas cbr "
                "compactação compactacao trincas buraco buracos recapeamento fresagem",
    "profile": "perfil greide cota cotas rampa aclive declive curva vertical longitudinal estaca estacas",
    "geotech": "talude taludes solo solos geotecnia geotécnico geotecnico contenção contencao sondagem aterro corte estabilidade "
               "ruptura muro gabião gabiao",
    "survey": "topografia topográfico topografico levantamento drone gnss rtk nuvem pontos ortofoto curvas nível nivel "
              "georreferenciamento",
    "design": "projeto projetos planta plantas desenho prancha pranchas autocad civil 3d bim modelo detalhamento",
    "road": "rodovia rodovias estrada estradas pista pistas trecho faixa acostamento br sentido duplicação duplicacao "
            "interseção intersecao trevo viaduto ponte",
    "data": "dados planilha planilhas dashboard gráfico grafico indicadores relatório relatorio métricas metricas",
    "code": "python código codigo script scripts automação automacao automatizar programar programação api rotina macro",
}

ROLE_CUES = {
    "hook": ["e se", "você sabia", "voce sabia", "pare de", "o segredo", "ninguém te conta", "ninguem te conta", "olha isso",
             "isso aqui", "imagina", "?"],
    "context": ["hoje", "isso aqui é", "isso é", "quando", "normalmente", "geralmente", "na engenharia", "no dia a dia"],
    "problem": ["problema", "erro", "falha", "difícil", "dificil", "demora", "demorava", "caro", "risco", "só que", "porém",
                "porem", "mas", "ninguém", "retrabalho", "gargalo", "prejuízo", "prejuizo", "perde", "perdia"],
    "explanation": ["porque", "funciona", "ou seja", "significa", "primeiro", "segundo", "depois", "basicamente", "a ideia",
                    "o que acontece", "então", "entao", "aí", "ai "],
    "example": ["por exemplo", "imagina", "tipo", "como se", "no caso", "nesse caso", "olha esse"],
    "proof": ["resultado", "testei", "testamos", "dados", "comprovado", "medimos", "na prática", "na pratica", "%"],
    "result": ["agora", "resultado", "economia", "reduz", "reduziu", "aumenta", "ganho", "fica", "consegue", "vezes mais",
               "em segundos", "em minutos", "pronto"],
    "cta": ["comenta", "comente", "segue", "siga", "salva", "salve", "compartilha", "compartilhe", "manda pra", "link na bio",
            "inscreva", "me diz", "deixa nos comentários", "deixa nos comentarios"],
}

# terms too generic to trigger a domain on their own (need a 2nd domain term in the phrase)
WEAK_TERMS = set("base camada camadas modelo nível nivel corte água agua pista faixa projeto projetos planta desenho "
                 "dados estrada trecho solo chuva cota cotas rampa curva vertical longitudinal perfil".split())

ORDINALS = ["primeiro", "primeira", "segundo", "segunda", "terceiro", "terceira", "quarto", "quarta", "quinto", "depois",
            "em seguida", "por último", "por ultimo", "por fim", "finalmente"]
ENUM_NOUNS = ("etapas|passos|pontos|dicas|fases|motivos|erros|formas|maneiras|coisas|tipos|camadas|regras|ferramentas|"
              "partes|níveis|niveis|elementos|itens|segredos|estratégias|estrategias|soluções|solucoes|métodos|metodos")


def norm(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"[\"'“”‘’()\[\]{}…]", "", s)
    return s.strip(".,;:!?¿¡ ")


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def parse_number(tokens: list[str], i: int) -> tuple[float | None, int]:
    """Parse a number starting at tokens[i] (digits or PT words, 'vinte e cinco', '2,5'). Returns (value, n_tokens)."""
    t = norm(tokens[i]).replace("r$", "")
    m = re.fullmatch(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?%?", t)
    if m:
        v = float(m.group(1).replace(".", "") + ("." + m.group(2) if m.group(2) else ""))
        n = 1
        if i + 1 < len(tokens) and norm(tokens[i + 1]) in ("mil", "milhões", "milhoes", "milhão"):
            v *= NUM_WORDS.get(norm(tokens[i + 1]), 1000)
            n = 2
        return v, n
    if t in NUM_WORDS and t not in ("um", "uma"):
        total, cur, j = 0, 0, i
        while j < len(tokens):
            w = norm(tokens[j])
            if w in NUM_WORDS:
                val = NUM_WORDS[w]
                if val >= 1000:
                    cur = max(cur, 1) * val
                    total += cur
                    cur = 0
                else:
                    cur += val
                j += 1
                if j < len(tokens) and norm(tokens[j]) == "e" and j + 1 < len(tokens) and norm(tokens[j + 1]) in NUM_WORDS:
                    j += 1
                continue
            break
        return float(total + cur), j - i
    return None, 0


def _role_scores(text: str, idx: int, n: int, t0: float, total: float) -> dict:
    low = " " + text.lower() + " "
    sc = {r: 0.0 for r in ROLES}
    for role, cues in ROLE_CUES.items():
        for c in cues:
            if c in low:
                sc[role] += 1.0 if len(c) > 3 else 0.5
    pos = t0 / max(1e-6, total)
    if idx == 0 or t0 < 3.5:
        sc["hook"] += 1.6
    if pos > 0.82:
        sc["result"] += 0.3
    if 0.08 < pos < 0.3:
        sc["context"] += 0.5
    if 0.25 < pos < 0.95:
        sc["explanation"] += 0.45
    if text.strip().endswith("?"):
        sc["hook" if pos < 0.25 else "problem"] += 0.6
    return sc


class Lexicon:
    def __init__(self, extra_terms: list[str] | None = None, domains: dict | None = None):
        self.domains = {k: set(v.split()) for k, v in DOMAINS.items()}
        for k, v in (domains or {}).items():
            self.domains.setdefault(k, set()).update(v.split() if isinstance(v, str) else v)
        self.tech = set(TECH_BASE)
        for v in self.domains.values():
            self.tech |= v
        self.extra = {norm(t) for t in (extra_terms or [])}
        self.tech |= self.extra

    def domain_of(self, w: str) -> str | None:
        for k, v in self.domains.items():
            if w in v:
                return k
        return None


def segment_sentences(words: list[dict], pause: float = 0.65, max_words: int = 24) -> list[list[int]]:
    sents, cur = [], []
    for i, w in enumerate(words):
        if cur:
            gap = w["start"] - words[cur[-1]]["end"]
            if gap > pause or len(cur) >= max_words:
                sents.append(cur)
                cur = []
        cur.append(i)
        if w["text"].strip().endswith((".", "?", "!")):
            sents.append(cur)
            cur = []
    if cur:
        sents.append(cur)
    return sents


def analyze(transcript: dict, lexicon: Lexicon | None = None, word_energy: list[float] | None = None,
            text_density: float = 1.0) -> dict:
    lex = lexicon or Lexicon()
    words = [dict(w) for w in transcript.get("words", [])]
    for w in words:
        w["text"] = w.get("text", w.get("word", "")).strip()
    total = transcript.get("duration") or (words[-1]["end"] if words else 0.0)
    if not words:
        return {"version": 1, "reviewed_by": "heuristic", "language": transcript.get("language"), "duration": total,
                "words": [], "phrases": [], "hook": None, "topics": [], "structure": []}

    toks = [w["text"] for w in words]
    n_words = len(words)
    # ---------------------------------------------------------------- word features
    for i, w in enumerate(words):
        nw = norm(w["text"])
        w["norm"] = nw
        w["filler"] = nw in FILLERS or (nw in {"é", "eh", "ah"} and (w["end"] - w["start"]) > 0.45)
        val, k = parse_number(toks, i)
        w["number"] = val
        tags = []
        if val is not None:
            tags.append("number")
        if nw in IMPACT:
            tags.append("impact")
        if nw in EMOTIONAL:
            tags.append("emotional")
        if nw in lex.tech or re.search(r"\d", nw) and re.search(r"[a-z]", nw) or re.fullmatch(r"[A-Z]{2,}[\w-]*", w["text"].strip(".,!?")):
            tags.append("technical")
        if w["text"][:1].isupper() and i > 0 and not words[i - 1]["text"].endswith((".", "?", "!")) and nw not in STOPWORDS:
            tags.append("name")
        dom = lex.domain_of(nw) if nw not in WEAK_TERMS else None
        if dom:
            tags.append(f"domain:{dom}")
        w["tags"] = tags
        score = 0.0
        score += 0.9 if "number" in tags else 0
        score += 0.75 if "impact" in tags else 0
        score += 0.7 if "technical" in tags else 0
        score += 0.55 if "emotional" in tags else 0
        score += 0.45 if "name" in tags else 0
        if nw not in STOPWORDS and len(nw) >= 7:
            score += 0.3
        if nw in STOPWORDS or w["filler"]:
            score = 0.0
        if word_energy and i < len(word_energy):
            score += 0.15 * max(-1.0, min(2.0, word_energy[i]))
        w["emphasis"] = round(min(1.5, score), 3)

    # ---------------------------------------------------------------- multi-word tools
    joined = " ".join(norm(t) for t in toks)
    tools_found = []
    for tool in sorted(TOOLS, key=len, reverse=True):   # "Claude Code" before "Claude"
        if norm(tool) in joined and not any(norm(tool) in norm(f) for f in tools_found):
            tools_found.append(tool)

    # ---------------------------------------------------------------- sentences / phrases
    sents = segment_sentences(words)
    phrases = []
    for si, idxs in enumerate(sents):
        ws = [words[i] for i in idxs]
        text = " ".join(w["text"] for w in ws).strip()
        t0, t1 = ws[0]["start"], ws[-1]["end"]
        rs = _role_scores(text, si, len(sents), t0, total)
        role = max(rs, key=rs.get)
        low = text.lower()
        intents = detect_intents(text, ws, lex, tools_found)
        k = 1 if len(ws) < 9 else 2
        k = max(0, int(round(k * text_density)))
        ranked = sorted([i for i in idxs if words[i]["emphasis"] >= 0.45], key=lambda i: -words[i]["emphasis"])
        kw_idx = sorted(ranked[:k])
        for i in kw_idx:
            words[i]["highlight"] = True
        if any(it["type"] == "cta" for it in intents):
            role = "cta"
        phrases.append({
            "id": f"p{si:03d}", "start": round(t0, 3), "end": round(t1, 3), "text": text, "word_idx": [idxs[0], idxs[-1]],
            "role": role, "role_scores": {r: round(v, 2) for r, v in rs.items() if v > 0},
            "keywords": [words[i]["text"].strip(".,!?;:") for i in kw_idx],
            "numbers": [{"value": words[i]["number"], "text": words[i]["text"]} for i in idxs if words[i]["number"] is not None],
            "intents": intents, "emphasis": round(max([words[i]["emphasis"] for i in idxs] + [0]), 3),
            "is_retake": False, "fillers": [i for i in idxs if words[i]["filler"]],
        })
    # ---------------------------------------------------------------- standalone filler phrases ("É.", "Hum.")
    for ph in phrases:
        a, b = ph["word_idx"]
        if all(words[i]["norm"] in FILLER_LIKE for i in range(a, b + 1)):
            for i in range(a, b + 1):
                words[i]["filler"] = True
            ph["fillers"] = list(range(a, b + 1))
            ph["is_filler"] = True
    # ---------------------------------------------------------------- in-phrase restarts ("isso reduziu o tempo em, isso reduziu o tempo em 90%")
    n_w = len(words)
    i = 0
    while i < n_w:
        found = 0
        for k in range(8, 2, -1):
            if i + 2 * k <= n_w and [words[j]["norm"] for j in range(i, i + k)] == [words[j]["norm"] for j in range(i + k, i + 2 * k)]:
                found = k
                break
        if found:
            for j in range(i, i + found):
                words[j]["retake"] = True
            i += found
        else:
            i += 1
    # ---------------------------------------------------------------- retakes (earlier near-duplicate of the next)
    for a, b in zip(phrases, phrases[1:]):
        wa, wb = norm(a["text"]).split(), norm(b["text"]).split()
        if len(wa) >= 3 and len(wb) >= 3:
            n = min(len(wa), len(wb), 8)
            r = SequenceMatcher(None, wa[:n], wb[:n]).ratio()
            if r > 0.78 and (b["start"] - a["end"]) < 2.5:
                a["is_retake"] = True
    # antes -> agora/depois across consecutive phrases becomes one before/after comparison
    for a, b in zip(phrases, phrases[1:]):
        tb = b["text"].lower()
        starts_after = re.match(r"^\W*(agora|depois|hoje|com isso|e agora)\b", tb)
        if any(it["type"] == "before" for it in a["intents"]) and starts_after and b["start"] - a["end"] < 3.0:
            a["intents"].insert(0, {"type": "before_after", "before": a["text"], "after": b["text"], "until": b["end"],
                                    "pair": b["id"]})
    # enumerations: attach following ordinal phrases as items
    for i, ph in enumerate(phrases):
        for it in ph["intents"]:
            if it["type"] == "steps" and not it.get("items"):
                items = []
                for nxt in phrases[i + 1:i + 1 + 12]:
                    low = nxt["text"].lower()
                    if any(low.startswith(o) or f" {o} " in f" {low[:30]} " for o in ORDINALS):
                        items.append({"label": short_label(nxt), "phrase": nxt["id"], "t": nxt["start"]})
                    if len(items) >= it["n"]:
                        break
                it["items"] = items
    # ---------------------------------------------------------------- hook
    hook_cands = []
    for ph in phrases[: max(2, int(len(phrases) * 0.45))]:
        dur = ph["end"] - ph["start"]
        s = 0.0
        s += 0.35 if ph["text"].strip().endswith("?") else 0
        s += 0.3 if any("impact" in words[i]["tags"] for i in range(ph["word_idx"][0], ph["word_idx"][1] + 1)) else 0
        s += 0.25 if ph["numbers"] else 0
        s += 0.1 if re.search(r"\bvoc[eê]\b", ph["text"].lower()) else 0
        s += 0.2 if 1.2 < dur < 4.0 else (-0.2 if dur > 6 else 0)
        s += 0.25 if ph["start"] < 3.0 else 0
        hook_cands.append({"phrase": ph["id"], "score": round(s, 3), "text": ph["text"]})
    hook_cands.sort(key=lambda c: -c["score"])
    first = phrases[0]
    hook = {"phrase": first["id"], "text": first["text"], "candidates": hook_cands[:3],
            "cold_open_suggestion": hook_cands[0]["phrase"] if hook_cands and hook_cands[0]["phrase"] != first["id"]
            and hook_cands[0]["score"] > 0.6 else None}
    # ---------------------------------------------------------------- topics
    freq = {}
    for w in words:
        if "technical" in w["tags"] or any(t.startswith("domain:") for t in w["tags"]):
            freq[w["norm"]] = freq.get(w["norm"], 0) + 1
    topics = [k for k, _ in sorted(freq.items(), key=lambda kv: -kv[1])[:10]]
    domains = {}
    for w in words:
        for t in w["tags"]:
            if t.startswith("domain:"):
                domains[t[7:]] = domains.get(t[7:], 0) + 1
    out_words = [{"i": i, "text": w["text"], "start": round(w["start"], 3), "end": round(w["end"], 3),
                  "emphasis": w["emphasis"], "tags": w["tags"], "highlight": bool(w.get("highlight")),
                  "filler": bool(w["filler"]), "retake": bool(w.get("retake"))} for i, w in enumerate(words)]
    return {"version": 1, "reviewed_by": "heuristic", "language": transcript.get("language"), "duration": total,
            "words": out_words, "phrases": phrases, "hook": hook, "topics": topics, "tools": tools_found,
            "domains": dict(sorted(domains.items(), key=lambda kv: -kv[1])),
            "structure": [p["role"] for p in phrases]}


def short_label(ph: dict, max_words: int = 3) -> str:
    toks = [t for t in re.findall(r"[\wÀ-ÿ\-]+", ph["text"]) if norm(t) not in STOPWORDS and norm(t) not in ORDINALS]
    return " ".join(toks[:max_words]).capitalize() if toks else ph["text"][:24]


def detect_intents(text: str, ws: list[dict], lex: Lexicon, tools_found: list[str]) -> list[dict]:
    low = text.lower()
    lown = strip_accents(low)
    toks = [w["text"] for w in ws]
    out = []
    # enumeration "três etapas"
    m = re.search(rf"\b(\d+|dois|duas|tr[eê]s|quatro|cinco|seis|sete)\s+(?:\w+\s+)?({ENUM_NOUNS})\b", low)
    if m:
        g = m.group(1)
        n = int(g) if g.isdigit() else NUM_WORDS.get(g, 3)
        out.append({"type": "steps", "n": int(n), "noun": m.group(2), "items": []})
    # time
    has_dur = re.search(r"\b(\d+|um|uma|dois|duas|tr[eê]s|quatro|cinco|seis|sete|oito|nove|dez|quinze|vinte|trinta|"
                        r"quarenta|cinquenta|sessenta|noventa|cem|mil)\s+(horas?|minutos?|dias?|semanas?|meses|segundos?)\b", low)
    slow = re.search(r"\b(demora|demorava|demoram|demorado|lento|lenta|manualmente|leva horas|levava horas|horas e horas)\b", low)
    if has_dur or slow:
        val, unit = None, None
        for w in ws:
            if w.get("number") is not None:
                val = w["number"]
        mu = re.search(r"\b(horas?|minutos?|dias?|semanas?|meses|segundos?)\b", low)
        if mu:
            unit = UNITS.get(mu.group(1), mu.group(1))
        fast = bool(re.search(r"\b(segundos|rápido|rapido|instant)", low))
        out.append({"type": "time", "value": val, "unit": unit, "direction": "down" if fast else "up"})
    # quantities & percent
    for i, w in enumerate(ws):
        if w.get("number") is None:
            continue
        nxt = norm(toks[i + 1]) if i + 1 < len(toks) else ""
        nxt2 = norm(toks[i + 2]) if i + 2 < len(toks) else ""
        prev = norm(toks[i - 1]) if i > 0 else ""
        if prev in ("br", "sp", "mg", "rj", "pr", "sc", "rs", "ba", "go", "km", "estaca") or prev.endswith("-"):
            continue  # road ids / stations are identifiers, not quantities
        if norm(w["text"]).endswith("%") or nxt in ("%", "porcento") or (nxt == "por" and nxt2 == "cento"):
            out.append({"type": "percent", "value": w["number"], "t": w["start"]})
        elif nxt in UNITS:
            out.append({"type": "quantity", "value": w["number"], "unit": UNITS[nxt], "t": w["start"]})
        elif norm(toks[i - 1]) in ("r$",) if i > 0 else False:
            out.append({"type": "quantity", "value": w["number"], "unit": "R$", "prefix": "R$ ", "t": w["start"]})
    # comparison before/after
    if re.search(r"\bantes\b", low) and re.search(r"\b(depois|agora|hoje)\b", low):
        out.append({"type": "before_after"})
    elif re.search(r"\b(antigamente|antes)\b", low):
        out.append({"type": "before"})
    elif re.search(r"\b(depois|agora)\b", low) and re.search(r"\b(fica|ficou|consegue|em segundos|pronto|automático|automatico)\b", low):
        out.append({"type": "after"})
    # negation
    m = re.search(r"\b(sem (?:nem )?(?:precisar(?: de)?|usar|abrir|tocar(?: em| numa)?|nenhum[a]?)?|não precisa(?: de)?|nunca mais|em vez de)\s+([\wÀ-ÿ\-]+(?:\s+[\wÀ-ÿ\-]+)?)", low)
    if m:
        obj = m.group(2)
        obj = " ".join(t for t in obj.split() if t not in STOPWORDS) or obj
        out.append({"type": "negation", "object": obj})
    # problem
    if re.search(r"\b(problema|erro|falha|risco|dificuldade|gargalo|retrabalho|preju[ií]zo|caro|perigo)\b", low):
        out.append({"type": "problem"})
    # process / flow
    if re.search(r"\b(processo|fluxo|pipeline|sequ[eê]ncia|passo a passo|etapa)\b", low):
        out.append({"type": "process"})
    # question
    if text.strip().endswith("?") or re.match(r"^(e se|voc[eê] sabia|por que|porque|como)\b", low):
        out.append({"type": "question"})
    # code / data / tools
    if re.search(r"\b(python|c[oó]digo|script|automa[cç][aã]o|automatizar|programar|api|rotina|macro)\b", low):
        out.append({"type": "code"})
    if re.search(r"\b(dados|planilha|dashboard|gr[aá]fico|indicadores|relat[oó]rio|m[eé]tricas)\b", low):
        out.append({"type": "data"})
    for tool in tools_found:
        if norm(tool) in " ".join(norm(t) for t in toks):
            out.append({"type": "tool", "name": tool})
    # location (road / km)
    mr = re.search(r"\b(br|sp|mg|rj|pr|sc|rs|ba|go|ms|mt|pe|ce)[\s-]?(\d{2,3})\b", lown)
    mk = re.search(r"\bkm\s*(\d+(?:[.,+]\d+)?)", lown)
    if mr or mk:
        out.append({"type": "location", "road": f"{mr.group(1).upper()}-{mr.group(2)}" if mr else None,
                    "km": mk.group(1).replace(".", "+") if mk else None})
    # engineering domains
    words_n = {norm(t) for t in toks}
    for dom in ("drainage", "pavement", "profile", "geotech", "survey", "design", "road"):
        hits = words_n & lex.domains.get(dom, set())
        strong = hits - WEAK_TERMS
        if strong or len(hits) >= 2:
            out.append({"type": dom, "terms": sorted(hits)})
    # result
    if re.search(r"\b(resultado|economia|reduz|reduziu|aumenta|aumentou|ganho|efici[eê]ncia|vezes mais|mais r[aá]pido)\b", low):
        out.append({"type": "result"})
    # CTA
    mc = re.search(r"\b(comenta|comente|segue|siga|salva|salve|compartilha|compartilhe|manda pra|link na bio|inscreva)\b", low)
    if mc:
        verb = mc.group(1)
        kind = "comment" if verb.startswith("coment") else "follow" if verb.startswith(("seg", "sig", "inscr")) else \
            "save" if verb.startswith("salv") else "share"
        kw = None
        mq = re.search(r"comen\w+\s+(?:a\s+palavra\s+|o\s+|a\s+)?[\"“']?([\wÀ-ÿ]+)", text, re.I)
        if mq and kind == "comment":
            kw = mq.group(1)
        out.append({"type": "cta", "kind": kind, "keyword": kw})
    # impact
    for w in ws:
        if norm(w["text"]) in {"absurdo", "absurda", "incrível", "incrivel", "insano", "segredo", "nunca", "ninguém", "ninguem"}:
            out.append({"type": "impact", "word": w["text"].strip(".,!?"), "t": w["start"]})
            break
    return out
