#!/usr/bin/env python
"""Gera um vídeo BRUTO sintético para testar o pipeline de ponta a ponta (sem depender de material real).

- fala pt-BR sintetizada (Windows SAPI 'Maria'; fallback espeak-ng/pyttsx3) com pausas longas,
  um vício de linguagem e um retake propositais;
- vídeo 1920x1080 HORIZONTAL (testa o reframe 9:16): estúdio procedural com avatar cuja boca
  acompanha o áudio, monitor com código rolando, bokeh;
- assets de engenharia: B-roll de drone (procedural) + .txt descritivo, screenshot de software,
  PDF de planta de drenagem, KML do trecho, DXF de projeto e um script Python.

  python scripts/make_test_video.py            -> examples/test_input/
"""
from _common import ROOT, parser, setup_logging  # noqa: E402

import math
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

SCRIPT = [
    ("Você sabia que dá pra projetar a drenagem de uma rodovia em minutos?", 900),
    ("Hoje eu vou te mostrar como.", 1300),
    ("O problema é que esse processo demora horas para ser feito manualmente.", 700),
    ("é...", 600),
    ("São três etapas.", 500),
    ("Primeiro, o levantamento topográfico com drone.", 500),
    ("Segundo, o modelo de terreno no Civil 3D.", 500),
    ("Terceiro, um script em Python que calcula a vazão de cada bueiro.", 900),
    ("Antes, eram oito horas de trabalho. Agora, leva quinze minutos.", 700),
    ("Isso reduziu o tempo em", 500),
    ("Isso reduziu o tempo em noventa por cento.", 900),
    ("Na rodovia BR 000, quilômetro 142, a água escoa pela sarjeta até a descida d'água.", 800),
    ("Comenta DRENAGEM que eu te mando o script.", 400),
]


def tts_windows(out_wav: Path) -> bool:
    ssml_parts = []
    for text, pause in SCRIPT:
        t = text.replace("&", "e").replace("<", "").replace(">", "")
        ssml_parts.append(f"{t}<break time='{pause}ms'/>")
    ssml = ("<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='pt-BR'>"
            + " ".join(ssml_parts) + "</speak>")
    ps = f"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | Where-Object {{ $_.VoiceInfo.Culture.Name -eq 'pt-BR' }} | Select-Object -First 1
if ($v) {{ $s.SelectVoice($v.VoiceInfo.Name) }}
$s.Rate = 1
$s.SetOutputToWaveFile('{out_wav}')
$s.SpeakSsml(@'
{ssml}
'@)
$s.Dispose()
"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=180)
        return out_wav.exists() and out_wav.stat().st_size > 10000
    except Exception:
        return False


def tts_fallback(out_wav: Path) -> bool:
    text = " ... ".join(t for t, _ in SCRIPT)
    if shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-v", "pt-br", "-w", str(out_wav), text])
        return out_wav.exists()
    try:
        import pyttsx3
        e = pyttsx3.init()
        e.save_to_file(text, str(out_wav))
        e.runAndWait()
        return out_wav.exists()
    except Exception:
        return False


def C(r, g, b):
    return (int(r * 255), int(g * 255), int(b * 255))


def studio_video(wav: Path, out: Path, W=1920, H=1080, fps=30):
    import soundfile as sf
    from engine import ffmpeg as ff
    y, sr = sf.read(str(wav), dtype="float32", always_2d=True)
    y = y.mean(1)
    dur = len(y) / sr
    hop = int(sr / fps)
    env = np.array([np.sqrt(np.mean(y[i * hop:(i + 1) * hop] ** 2) + 1e-9) for i in range(int(dur * fps) + 1)])
    env = np.clip(env / (np.percentile(env, 95) + 1e-6), 0, 1)
    rng = np.random.default_rng(3)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    base = np.zeros((H, W, 3), np.float32)
    base[..., 0] = 0.10 + 0.06 * (1 - yy / H)
    base[..., 1] = 0.12 + 0.05 * (1 - yy / H)
    base[..., 2] = 0.16 + 0.07 * (1 - yy / H)
    bok = [(rng.uniform(0, W), rng.uniform(0, H * 0.6), rng.uniform(20, 70), rng.uniform(0.3, 1), rng.uniform(-8, 8))
           for _ in range(26)]
    code = ["def vazao(c, i, a):", "    return c * i * a / 360", "", "for bueiro in trecho:", "    q = vazao(0.7, 120, area)",
            "    dimensiona(bueiro, q)", "", "# BR-000 km 142", "export('drenagem.dxf')"] * 4
    with ff.FrameWriter(out, W, H, fps, "high", audio_path=wav) as w:
        for n in range(int(dur * fps)):
            t = n / fps
            img = base.copy()
            for (bx, by, r, a, vx) in bok:
                cx = (bx + vx * t * 10) % W
                cv2.circle(img, (int(cx), int(by)), int(r), (0.25 * a, 0.35 * a, 0.45 * a), -1, cv2.LINE_AA)
            img = np.clip(cv2.GaussianBlur(img, (0, 0), 9) * 255, 0, 255).astype(np.uint8)
            # desk + monitor
            cv2.rectangle(img, (0, int(H * 0.78)), (W, H), C(0.16, 0.12, 0.09), -1)
            mx0, my0, mx1, my1 = int(W * 0.60), int(H * 0.22), int(W * 0.93), int(H * 0.66)
            cv2.rectangle(img, (mx0 - 8, my0 - 8), (mx1 + 8, my1 + 8), C(0.05, 0.05, 0.05), -1)
            cv2.rectangle(img, (mx0, my0), (mx1, my1), C(0.06, 0.09, 0.08), -1)
            off = int(t * 18) % 9
            for k in range(11):
                line = code[(k + off) % len(code)]
                cv2.putText(img, line, (mx0 + 20, my0 + 40 + k * 34), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                            C(0.35, 0.95, 0.4) if line.startswith(("def", "for", "#")) else C(0.85, 0.88, 0.86), 1, cv2.LINE_AA)
            # avatar (stylized presenter)
            cx, cy = int(W * 0.36 + 6 * math.sin(t * 0.7)), int(H * 0.42)
            cv2.ellipse(img, (cx, int(H * 0.98)), (300, 230), 0, 180, 360, C(0.12, 0.16, 0.22), -1, cv2.LINE_AA)
            cv2.rectangle(img, (cx - 45, cy + 120), (cx + 45, cy + 190), C(0.62, 0.48, 0.40), -1)
            cv2.ellipse(img, (cx, cy), (115, 145), 0, 0, 360, C(0.70, 0.55, 0.46), -1, cv2.LINE_AA)
            cv2.ellipse(img, (cx, cy - 95), (122, 70), 0, 180, 360, C(0.12, 0.09, 0.07), -1, cv2.LINE_AA)
            blink = (t % 3.7) < 0.12
            for ex in (-42, 42):
                if blink:
                    cv2.line(img, (cx + ex - 16, cy - 15), (cx + ex + 16, cy - 15), C(0.15, 0.1, 0.1), 3, cv2.LINE_AA)
                else:
                    cv2.ellipse(img, (cx + ex, cy - 15), (17, 10), 0, 0, 360, C(0.97, 0.97, 0.97), -1, cv2.LINE_AA)
                    cv2.circle(img, (cx + ex, cy - 15), 7, C(0.2, 0.13, 0.08), -1, cv2.LINE_AA)
                cv2.line(img, (cx + ex - 22, cy - 42), (cx + ex + 22, cy - 46), C(0.15, 0.1, 0.08), 6, cv2.LINE_AA)
            mo = int(4 + 34 * env[min(n, len(env) - 1)])
            cv2.ellipse(img, (cx, cy + 62), (36, mo // 2 + 2), 0, 0, 360, C(0.35, 0.12, 0.12), -1, cv2.LINE_AA)
            cv2.line(img, (cx, cy + 5), (cx - 8, cy + 35), C(0.55, 0.40, 0.34), 3, cv2.LINE_AA)
            frame = img
            w.write(frame)  # drawn directly in RGB
    return dur


def drone_broll(out: Path, W=1280, H=720, fps=30, dur=6.0):
    from engine import ffmpeg as ff
    rng = np.random.default_rng(5)
    tex = rng.normal(0.32, 0.05, (H * 3, W)).astype(np.float32)
    tex = cv2.GaussianBlur(tex, (0, 0), 3)
    with ff.FrameWriter(out, W, H, fps, "high") as w:
        for n in range(int(dur * fps)):
            off = int(n * 6) % (H * 2)
            g = tex[off:off + H]
            img = np.stack([g * 0.55, g * 0.75, g * 0.45], 2)
            x0, x1 = int(W * 0.34), int(W * 0.66)
            img[:, x0:x1] = 0.18
            img[:, x0 - 30:x0] = 0.42
            img[:, x1:x1 + 30] = 0.42
            for k in range(-1, 8):
                y = (k * 120 + n * 6) % (H + 120) - 60
                cv2.rectangle(img, (W // 2 - 6, y), (W // 2 + 6, y + 60), (0.95, 0.95, 0.95), -1)
            cv2.line(img, (x0 + 10, 0), (x0 + 10, H), (0.9, 0.9, 0.9), 4)
            cv2.line(img, (x1 - 10, 0), (x1 - 10, H), (0.9, 0.9, 0.9), 4)
            cv2.rectangle(img, (x0 - 34, 0), (x0 - 26, H), (0.35, 0.45, 0.55), -1)
            w.write(np.clip(img * 255, 0, 255).astype(np.uint8))


def screenshot(out: Path):
    W, H = 1600, 1000
    img = np.full((H, W, 3), (30, 30, 34), np.uint8)
    cv2.rectangle(img, (0, 0), (W, 50), (50, 52, 60), -1)
    cv2.putText(img, "Projeto de Drenagem - BR-000 - km 142+300", (20, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (230, 230, 230), 2, cv2.LINE_AA)
    cv2.rectangle(img, (0, 50), (300, H), (40, 42, 48), -1)
    for k, t in enumerate(["Superficie", "Alinhamento", "Perfil", "Secoes", "Bueiros", "Sarjetas", "Relatorios"]):
        cv2.putText(img, t, (24, 110 + k * 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 200), 1, cv2.LINE_AA)
    cv2.rectangle(img, (330, 90), (1560, 960), (18, 20, 22), -1)
    pts = np.array([[380, 900], [700, 640], [1000, 560], [1300, 380], [1520, 160]], np.int32)
    cv2.polylines(img, [pts], False, (90, 220, 120), 6, cv2.LINE_AA)
    cv2.polylines(img, [pts + [40, 30]], False, (220, 220, 220), 2, cv2.LINE_AA)
    cv2.circle(img, (1000, 560), 26, (255, 180, 60), 3, cv2.LINE_AA)
    cv2.putText(img, "BUEIRO BSTC 1,00m", (1040, 560), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 200, 90), 2, cv2.LINE_AA)
    cv2.imencode('.png', img)[1].tofile(str(out))  # unicode-safe path


def planta_pdf(out: Path):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    doc = fitz.open()
    pg = doc.new_page(width=842, height=595)
    pg.draw_rect(fitz.Rect(20, 20, 822, 575), color=(0, 0, 0), width=1.5)
    pg.insert_text((40, 50), "PLANTA DE DRENAGEM - BR-000 - KM 142+300", fontsize=16)
    for k in range(6):
        pg.draw_line(fitz.Point(60, 300 + k * 6), fitz.Point(780, 260 + k * 6), color=(0.2, 0.2, 0.2), width=1)
    pg.draw_circle(fitz.Point(420, 290), 14, color=(0, 0, 0.8), width=2)
    pg.insert_text((440, 285), "BUEIRO BSTC Ø1,00m", fontsize=11)
    pg.insert_text((150, 340), "SARJETA DE CONCRETO", fontsize=11)
    pg.insert_text((600, 330), "DESCIDA D'AGUA", fontsize=11)
    pg.insert_text((60, 540), "Escala 1:1000  -  Folha 01/03", fontsize=9)
    doc.save(str(out))


def trecho_kml(out: Path):
    lon0, lat0 = -50.00, -20.00  # trecho fictício
    coords = []
    for i in range(40):
        t = i / 39
        coords.append(f"{lon0 + t * 0.045 + 0.004 * math.sin(t * 6):.6f},{lat0 + t * 0.02 + 0.003 * math.cos(t * 5):.6f},0")
    kml = f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document>
<Placemark><name>BR-000 trecho km 140-146</name><LineString><coordinates>{' '.join(coords)}</coordinates></LineString></Placemark>
<Placemark><name>Bueiro km 142+300</name><Point><coordinates>{coords[14]}</coordinates></Point></Placemark>
</Document></kml>"""
    out.write_text(kml, encoding="utf-8")


def projeto_dxf(out: Path):
    import ezdxf
    doc = ezdxf.new()
    msp = doc.modelspace()
    for off in (-7, -3.5, 0, 3.5, 7):
        msp.add_lwpolyline([(x, off + 2 * math.sin(x / 40)) for x in range(0, 200, 5)], dxfattribs={"layer": "PISTA"})
    msp.add_circle((100, 0), 1.0, dxfattribs={"layer": "BUEIRO"})
    msp.add_line((100, -20), (100, 20), dxfattribs={"layer": "BUEIRO"})
    for x in range(0, 200, 20):
        msp.add_line((x, -9), (x, -11), dxfattribs={"layer": "ESTACAS"})
    doc.saveas(str(out))


def main():
    ap = parser(__doc__)
    ap.add_argument("--out", default=str(ROOT / "examples" / "test_input"))
    a = ap.parse_args()
    setup_logging(a.verbose)
    out = Path(a.out)
    (out / "assets").mkdir(parents=True, exist_ok=True)
    wav = out / "fala.wav"
    ok = tts_windows(wav) if sys.platform.startswith("win") else False
    if not ok:
        ok = tts_fallback(wav)
    if not ok:
        raise SystemExit("Sem engine de TTS disponível (Windows SAPI / espeak-ng / pyttsx3).")
    dur = studio_video(wav, out / "bruto_drenagem.mp4")
    print(f"vídeo bruto: {out / 'bruto_drenagem.mp4'} ({dur:.1f}s)")
    drone_broll(out / "assets" / "drone_rodovia_br000.mp4")
    (out / "assets" / "drone_rodovia_br000.txt").write_text(
        "vista aérea de drone de uma rodovia, pista com faixas, acostamento e sarjeta; trecho da BR-000", encoding="utf-8")
    screenshot(out / "assets" / "tela_projeto_civil3d_bueiro.png")
    planta_pdf(out / "assets" / "planta_drenagem.pdf")
    trecho_kml(out / "assets" / "trecho_br000.kml")
    projeto_dxf(out / "assets" / "projeto_drenagem.dxf")
    (out / "assets" / "calcula_vazao.py").write_text(
        "# Método racional: Q = C·i·A / 360\n"
        "def vazao(c, i, a_ha):\n    return c * i * a_ha / 360  # m³/s\n\n"
        "for bueiro in trecho.bueiros:\n    q = vazao(0.7, 120, bueiro.area)\n    bueiro.dimensionar(q)\n", encoding="utf-8")
    print(f"assets: {sorted(p.name for p in (out / 'assets').iterdir())}")


if __name__ == "__main__":
    main()
