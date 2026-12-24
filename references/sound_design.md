# Sound design, música e loudness

## Biblioteca (procedural, sem licença — `engine/sfx_synth.py`)
`whoosh` (ruído com banda varrendo 350→3800 Hz + pan) · `swish` (curto, agudo) · `reverse` (whoosh invertido,
crescendo) · `riser` (1,3 s, sobe até o pico) · `impact` (sub 45–100 Hz + corpo + transiente + reverb) ·
`bass_hit` · `hit` · `click` · `pop` · `beep` (UI digital 1,3 kHz) · `ui_tick` · `typing` · `glitch` · `chime`.
Para usar sons próprios: coloque `assets/sfx/<nome>.wav` com o mesmo nome (substitui o procedural), ou
aponte `file` num cue do plano.

## Eventos → SFX (`sfx.events` no tema)
| evento visual | SFX | ganho (pico) |
|---|---|---|
| transição whip / zoom_blur / tape | whoosh (antecipado 0,12 s) | −15 dB |
| light_sweep / mask_wipe / directional | swish | −17 dB |
| iris | reverse | −16 dB |
| flash / punch-in forte (fast+) | hit | −12/−16 dB |
| hero word | impact (+ riser 0,75 s antes no fast/aggressive) | −9 dB |
| entrada de motion scene (corte seco) | swish | −17 dB |
| card/etapa/nó aparece | click / pop | −21/−18 dB |
| contador termina | beep | −22 dB |
| digitação (prompt, código) | typing | −25 dB |
| negação (strike) | glitch | −19 dB |
| CTA | chime + bass_hit | −16/−14 dB |
| palavra-chave (só densidade ≥ 1,25) | pop | −22 dB |

## Regras de intensidade
1. **Não usar SFX em tudo.** Prioridade resolve conflitos: impact 10 > bass_hit 9 > riser 8 > whoosh/chime 7 >
   swish/hit 6 > glitch 5 > pop 4 > beep/click 3 > typing 2 > tick 1.
2. Espaçamento mínimo `min_gap` (0,30 s ÷ √densidade) e teto `max_per_10s` (9 × densidade).
3. Densidade = nível de ritmo × `sfx_density` do usuário (clean 0,5 · institucional 0,4 · agressivo 1,1+).
4. SFX nunca mascaram a palavra-chave: impactos entram na hero word, não sobre a sílaba tônica seguinte.

## Música
- Trilha do usuário (qualquer áudio em `--assets`, ou `--music arquivo`) tem prioridade; senão a engine gera
  `tech_pulse` (A menor, kick suave, hats, sub, pad, arpejo, sidechain) no BPM do perfil.
- Normalizada a −18 LUFS antes da mixagem. `gain_db` = nível nas pausas relativo à voz (−10 dB);
  `duck_db` = redução extra durante a fala (−10 dB → música ~20 dB abaixo da voz).
- **Ducking automático** por envelope de atividade da voz (RMS 10 ms, hold de 250 ms entre palavras,
  attack 0,06 s, release 0,45 s): fala → música desce; pausa → música sobe.
- Loop com crossfade de 1 s se a trilha for curta; fade in 0,5 s / fade out 1,2 s.
- Beats detectados (librosa) ficam disponíveis no plano (`audio.music.beats`) para sincronizar entradas
  de overlays/cortes de cena; cortes de fala nunca são deslocados (a fala manda).

## Voz
Cadeia FFmpeg (`audio.voice_chain`): high-pass 75 Hz → denoise (afftdn) → compressor 2,5:1 → presença
+2,5 dB em 3,2 kHz → −1,5 dB em 230 Hz (lama). Normalizada a −18 LUFS.

## Master
Soma voz + SFX + música → limitador de segurança → **loudnorm two-pass linear: −14 LUFS integrado,
−1 dBTP** (padrão Instagram/TikTok/YouTube Shorts). A validação mede de novo no arquivo final e re-mixa se
sair de ±1 LU.
