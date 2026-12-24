"""Local text-to-speech for guide narration (presentation mode).

Windows: SAPI voices (pt-BR "Microsoft Maria"), via PowerShell — no download, no cloud.
Other OS: espeak-ng or pyttsx3 when installed. The result is a *guide voice*: good enough to time a
presentation and review it; for publishing, record your own narration reading the same script
(`narration: minha_voz.wav` in the deck) and the scenes re-sync to it automatically.
"""
from __future__ import annotations

import hashlib
import logging
import shutil
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("engine.tts")


def _clean(text: str) -> str:
    return " ".join(str(text).replace("&", " e ").replace("<", " ").replace(">", " ").split())


def available() -> bool:
    return sys.platform.startswith("win") or bool(shutil.which("espeak-ng")) or _has_pyttsx3()


def _has_pyttsx3() -> bool:
    try:
        import pyttsx3  # noqa: F401
        return True
    except ImportError:
        return False


def synth(text: str, out_wav: Path, lang: str = "pt-BR", voice: str | None = None, rate: int = 1) -> Path | None:
    """Speak `text` into `out_wav` (cached by content). Returns the path or None when no TTS engine exists."""
    out_wav = Path(out_wav)
    if out_wav.exists() and out_wav.stat().st_size > 2000:
        return out_wav
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    t = _clean(text)
    if not t:
        return None
    if sys.platform.startswith("win"):
        sel = (f"$s.SelectVoice('{voice}')" if voice else
               f"$v = $s.GetInstalledVoices() | Where-Object {{ $_.VoiceInfo.Culture.Name -eq '{lang}' }} | Select-Object -First 1\n"
               "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }")
        txt_file = out_wav.with_suffix(".txt")
        txt_file.write_text(t, encoding="utf-8")
        ps = f"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
{sel}
$s.Rate = {int(rate)}
$s.SetOutputToWaveFile('{out_wav}')
$s.Speak([System.IO.File]::ReadAllText('{txt_file}', [System.Text.Encoding]::UTF8))
$s.Dispose()
"""
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=300)
        except Exception as e:
            log.warning("SAPI TTS failed: %s", e)
        txt_file.unlink(missing_ok=True)
        if out_wav.exists() and out_wav.stat().st_size > 2000:
            return out_wav
    if shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-v", "pt-br" if lang.lower().startswith("pt") else lang, "-w", str(out_wav), t])
        if out_wav.exists():
            return out_wav
    if _has_pyttsx3():
        import pyttsx3
        e = pyttsx3.init()
        e.save_to_file(t, str(out_wav))
        e.runAndWait()
        if out_wav.exists():
            return out_wav
    return None


def cache_name(text: str, voice: str | None, rate: int) -> str:
    return hashlib.sha1(f"{_clean(text)}|{voice}|{rate}".encode()).hexdigest()[:14] + ".wav"
