#!/usr/bin/env python
"""Limpa uma narração gravada (o usuário lendo o roteiro) antes do modo apresentação: pausas, muletas e regravações.

  python scripts/clean_narration.py gravacao.MOV -o narracao.wav
  python scripts/clean_narration.py gravacao.MOV -o narracao.wav --remove 13.17:14.94 --remove 42.465:44.14:tight \\
         --scene-at 14.97 --scene-at 26.45 --tail 1.9

1. ilhas de fala por energia (RMS 5 ms acima do ruído medido; oclusões < 0,12 s ficam dentro da ilha)
2. --remove INI:FIM[:tight] — trechos cortados (muleta, regravação). Corte DENTRO de uma oclusão ou silêncio (ache com
   a transcrição palavra a palavra + energia). `tight` = emenda no meio da frase, sem pausa.
3. comprime pausas: vírgula 0,17 s · frase 0,27 s · troca de cena 0,38 s (--scene-at = início de cada cena na gravação)
4. cada trecho mantém o decaimento natural da palavra (--pad-out, padrão 0,18 s, com fade de 40 ms antes das pausas);
   emendas justas com crossfade de 10 ms; respiro final --tail (cartela)
5. --tempo (padrão 1.0 = SEM aceleração). Acelerar estica o som e deixa a voz robótica: prefira pausas mais curtas.
   Se precisar, até 1,05× com atempo (WSOLA, o mais natural para fala); acima disso só com --force.

Saída: WAV 48 kHz mono 24 bits, SEM processamento (a cadeia de voz da engine faz EQ/compressão/loudnorm e só aplica
redução de ruído se a gravação precisar) + <saida>_cutlist.json (mapa origem -> saída de cada trecho).
"""
from _common import parser, setup_logging  # noqa: E402

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

HOP, MERGE, PAD_IN, PAD_OUT, XF = 0.005, 0.12, 0.05, 0.18, 0.010
FADE_OUT = 0.04   # fim de trecho antes de pausa: deixa a palavra decair (o usuário pediu: "deixa a palavra terminar")
RELEASE = 0.25   # fechamento máximo antes de uma soltura de oclusiva curta (ver speech_islands)
MAX_SAFE_TEMPO = 1.05


def load_audio(path: Path, tmp: Path) -> tuple[np.ndarray, int]:
    from engine import ffmpeg as ff
    if path.suffix.lower() not in (".wav", ".flac"):
        wav = tmp / (path.stem + "_48k.wav")
        if not wav.exists():
            ff.extract_audio(path, wav, sr=48000, mono=True)
        path = wav
    y, sr = sf.read(str(path), dtype="float32")
    return (y.mean(axis=1) if y.ndim > 1 else y), sr


def speech_islands(y: np.ndarray, sr: int, thresh: float | None, pad_in: float = PAD_IN, pad_out: float = PAD_OUT) -> tuple[list[list[float]], float]:
    hop = int(sr * HOP)
    n = len(y) // hop
    db = 20 * np.log10(np.sqrt((y[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12))
    live = db[db > -75]
    if thresh is None:   # 16 dB above the measured noise floor, kept in a sane range
        thresh = float(np.clip(np.percentile(live if len(live) else db, 3) + 16, -45, -30))
    act = db > thresh
    isl, i = [], 0
    while i < n:
        if act[i]:
            j = i
            while j < n and act[j]:
                j += 1
            isl.append([i * HOP, j * HOP])
            i = j
        else:
            i += 1
    merged = []
    for a, b in isl:
        if merged and a - merged[-1][1] < MERGE:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    # soltura de oclusiva no fim da palavra (o "tê" de LGBT, o "ca" de "fica"): ilha curta logo depois de uma longa,
    # separada por um fechamento de até 0,25 s. É fala, não ruído: junta na ilha anterior em vez de descartar.
    kept = []
    for a, b in merged:
        if b - a < 0.05:
            if kept and a - kept[-1][1] < RELEASE:
                kept[-1][1] = b
            continue
        kept.append([a, b])
    dur = len(y) / sr
    return [[max(0.0, a - pad_in), min(dur, b + pad_out)] for a, b in kept], thresh


def main():
    ap = parser(__doc__)
    ap.add_argument("input", help="gravação (vídeo ou áudio)")
    ap.add_argument("-o", "--out", required=True, help="WAV de saída")
    ap.add_argument("--remove", action="append", default=[], help="INI:FIM[:tight] em segundos da gravação")
    ap.add_argument("--scene-at", action="append", type=float, default=[], help="início de cena na gravação (pausa maior)")
    ap.add_argument("--keep", action="append", default=[],
                    help="INI:FIM — trecho mantido inteiro mesmo abaixo do limiar (palavra fraca, ex.: um 'e' baixinho no meio da frase)")
    ap.add_argument("--gaps", default="0.17,0.27,0.38", help="pausas vírgula,frase,cena (s)")
    ap.add_argument("--pause-at", action="append", default=[],
                    help="T:S — pausa de S segundos na emenda que contém T (s da gravação): respiro depois de pergunta ou frase de efeito")
    ap.add_argument("--tail", type=float, default=0.3, help="silêncio no fim (s) — ex.: 1.9 para segurar a cartela")
    ap.add_argument("--thresh", type=float, default=None, help="limiar de fala em dBFS (padrão: ruído medido + 16 dB)")
    ap.add_argument("--pad-out", type=float, default=PAD_OUT, help=f"respiro depois do fim de cada palavra/trecho (padrão {PAD_OUT} s: o decaimento natural da voz)")
    ap.add_argument("--pad-in", type=float, default=PAD_IN, help=f"margem antes do início da fala (padrão {PAD_IN} s)")
    ap.add_argument("--tempo", type=float, default=1.0, help=f"aceleração (padrão 1.0; até {MAX_SAFE_TEMPO} sem --force)")
    ap.add_argument("--method", default="atempo", choices=["atempo", "rubberband"], help="algoritmo da aceleração")
    ap.add_argument("--force", action="store_true", help=f"permite --tempo acima de {MAX_SAFE_TEMPO} (voz pode soar robótica)")
    a = ap.parse_args()
    setup_logging(a.verbose)
    if a.tempo > MAX_SAFE_TEMPO and not a.force:
        sys.exit(f"--tempo {a.tempo} > {MAX_SAFE_TEMPO}: acima disso a voz começa a soar robótica. Encurte pausas/frases "
                 f"ou use --force conscientemente.")
    from engine import ffmpeg as ff
    from engine.paths import TEMP
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = TEMP / "clean_narration"
    tmp.mkdir(parents=True, exist_ok=True)
    y, sr = load_audio(Path(a.input).resolve(), tmp)
    keep, thresh = speech_islands(y, sr, a.thresh, a.pad_in, a.pad_out)
    for r in a.keep:                              # palavra fraca que a energia não pega: fica inteira
        ka, kb = (float(v) for v in r.split(":")[:2])
        keep.append([ka, kb])
    keep.sort()
    removes, tight = [], set()
    for r in a.remove:
        p = r.split(":")
        ra, rb = float(p[0]), float(p[1])
        removes.append((ra, rb))
        if len(p) > 2 and p[2] == "tight":
            tight.add(round(ra, 4))
    for ra, rb in removes:
        nxt = []
        for x0, x1 in keep:
            if x1 <= ra or x0 >= rb:
                nxt.append([x0, x1])
                continue
            if x0 < ra:
                nxt.append([x0, ra])
            if x1 > rb:
                nxt.append([rb, x1])
        keep = nxt
    keep.sort()
    cut_ends = {round(ra, 4) for ra, _ in removes}
    k2 = []
    for x0, x1 in keep:
        if k2 and x0 <= k2[-1][1] + 1e-4 and round(k2[-1][1], 4) not in cut_ends:
            k2[-1][1] = max(k2[-1][1], x1)
        else:
            k2.append([x0, x1])
    keep = k2
    g_comma, g_sent, g_scene = (float(v) for v in a.gaps.split(","))

    pauses = [tuple(float(v) for v in x.split(":")) for x in a.pause_at]

    def target_gap(prev_end, next_start):
        if round(prev_end, 4) in tight:
            return 0.0
        for pt, ps in pauses:                       # pausa escolhida (pergunta, frase de efeito)
            if prev_end - 0.05 <= pt <= next_start + 0.08:
                return ps
        if any(prev_end - 0.05 <= s <= next_start + 0.08 for s in a.scene_at):
            return g_scene
        orig = next_start - prev_end
        return g_sent if orig >= 0.5 else min(orig, g_comma)

    xf, xo = int(sr * XF), int(sr * FADE_OUT)
    buf = np.zeros(len(y) + sr * 4, np.float32)
    pos, segs = 0, []
    gaps = [target_gap(keep[k - 1][1], keep[k][0]) if k else 0.0 for k in range(len(keep))] + [1.0]
    for k, (x0, x1) in enumerate(keep):
        g = gaps[k]
        pos += int(round(g * sr))
        piece = y[int(x0 * sr):int(x1 * sr)].copy()
        fo = xf if gaps[k + 1] == 0.0 else xo     # emenda justa: crossfade curto; antes de pausa: decaimento suave
        if len(piece) > xf + fo:
            piece[:xf] *= np.linspace(0, 1, xf, dtype=np.float32)
            piece[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32) ** 1.5
        if k and g == 0.0:
            pos = max(0, pos - xf)
        buf[pos:pos + len(piece)] += piece
        segs.append({"src_in": round(x0, 3), "src_out": round(x1, 3), "out_in": round(pos / sr / a.tempo, 3),
                     "out_out": round((pos + len(piece)) / sr / a.tempo, 3)})
        pos += len(piece)
    buf = buf[: pos + int(a.tail * sr)]
    if abs(a.tempo - 1.0) < 1e-3:
        sf.write(str(out), buf, sr, subtype="PCM_24")
    else:
        pre = tmp / (out.stem + "_1x.wav")
        sf.write(str(pre), buf, sr, subtype="PCM_24")
        af = (f"atempo={a.tempo}" if a.method == "atempo" else
              f"rubberband=tempo={a.tempo}:pitchq=consistency:formant=preserved:transients=crisp:detector=compound")
        subprocess.run([ff.ffmpeg_bin(), "-v", "error", "-y", "-i", str(pre), "-af", af, "-c:a", "pcm_s24le", str(out)], check=True)
    dur = sf.info(str(out)).duration
    info = {"source": str(a.input), "output": str(out), "source_duration": round(len(y) / sr, 3), "output_duration": round(dur, 3),
            "tempo": a.tempo, "method": a.method if a.tempo != 1.0 else None, "speech_threshold_db": round(thresh, 1),
            "removed": [{"src_in": ra, "src_out": rb, "tight": round(ra, 4) in tight} for ra, rb in removes],
            "scene_at": a.scene_at, "gaps": {"comma": g_comma, "sentence": g_sent, "scene": g_scene}, "segments": segs}
    (out.parent / (out.stem + "_cutlist.json")).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(y) / sr:.2f}s -> {dur:.2f}s · {len(segs)} trechos · {len(removes)} cortes · tempo {a.tempo}x -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
