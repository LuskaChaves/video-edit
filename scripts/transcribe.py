#!/usr/bin/env python
"""Transcreve com faster-whisper (timestamps por palavra, VAD). Cache por hash do áudio. CUDA se disponível, senão CPU int8."""
from _common import add_project, parser, setup_logging  # noqa: E402

from pathlib import Path

if __name__ == "__main__":
    ap = parser(__doc__)
    ap.add_argument("input")
    add_project(ap, required=False)
    ap.add_argument("--language", default="pt")
    ap.add_argument("--model", default="auto", help="auto (melhor já baixado) | small | medium | large-v3-turbo | large-v3")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--prompt", default=None, help="vocabulário de domínio para melhorar o reconhecimento")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    setup_logging(a.verbose)
    from engine import ffmpeg as ff
    from engine.analysis import transcribe
    from engine.pipeline import Project, slug
    pr = Project(a.project or slug(Path(a.input).stem))
    wav = pr.tmp / "audio_16k.wav"
    if not wav.exists():
        ff.extract_audio(a.input, wav, sr=16000, mono=True)
    r = transcribe(wav, pr.analysis, a.language, a.model, a.device, a.prompt, a.force)
    print(f"{len(r['words'])} palavras · {r.get('engine')} {r.get('device', '')}\n")
    for s in r["segments"]:
        print(f"[{s['start']:7.2f} - {s['end']:7.2f}] {s['text']}")
