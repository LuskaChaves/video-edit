# Especificação do Edit Plan (`edit_plan.json`)

Modelo Pydantic em `engine/schema.py` (`python -c "from engine.schema import json_schema; ..."` gera o JSON
Schema). Todos os objetos aceitam chaves extras — novos componentes e campos não quebram planos antigos.
Tempos em **segundos da saída** (depois dos cortes), salvo `src_in/src_out` (segundos do arquivo-fonte).

```jsonc
{
  "version": "1.0",
  "project": "teste_drenagem",
  "style": "engineering",                         // perfil (templates/*.yaml)
  "format": {"name": "vertical", "width": 1080, "height": 1920, "fps": 30, "aspect": "9:16"},  // landscape 1920x1080 16:9, square, portrait; fps 30|60
  "parameters": {                                 // tudo que uma variante pode mudar
    "pacing": "normal",                           // calm | normal | fast | aggressive
    "cut_intensity": 1.0, "zoom_intensity": 1.0, "text_density": 1.0,
    "sfx_density": 1.0, "motion_density": 1.0, "transition_intensity": 1.0,
    "caption_mode": null,                         // kinetic_phrase | word_pop | karaoke_box | minimal | none
    "layout": "auto",                             // auto | full | split
    "hook_strategy": "keep",                      // keep | cold_open
    "target_duration": null, "remove_fillers": true, "remove_retakes": true,
    "music": true, "language": "pt", "seed": 7,
    "format": null, "fps": null                   // vertical | landscape | square | portrait · 30 | 60 (null = padrão do tema)
  },
  "theme_overrides": {"colors": {"primary": "#00FFC3"}},   // opcional
  "duration": 44.89,
  "sources": {
    "main": {"path": ".../bruto.mp4", "kind": "video", "duration": 63.9, "width": 1920, "height": 1080, "fps": 30,
             "has_audio": true, "reframe": {"mode": "cover", "cx": 0.36, "cy": 0.42, "face_h": 0.29}},
    "asset_01": {"path": ".../drone.mp4", "kind": "video", "tags": ["drone", "rodovia"]}
  },
  "segments": [ /* ver abaixo */ ],
  "overlays": [ /* ver abaixo */ ],
  "captions": {"enabled": true, "mode": "karaoke_box", "position": "auto",
               "groups": [{"start": 0.0, "end": 1.4, "y": 0.70,
                           "words": [{"text": "Você", "start": 0.0, "end": 0.2, "highlight": false}]}]},
  "audio": {
    "voice": {"chain": "highpass=f=75,afftdn=...", "crossfade_ms": 12},
    "music": {"enabled": true, "track": "generated:tech_pulse", "gain_db": -10, "duck_db": -10,
              "attack": 0.06, "release": 0.45, "fade_in": 0.5, "fade_out": 1.2, "beat_sync": true, "bpm": 100},
    "sfx": [{"t": 2.11, "type": "impact", "gain_db": -9, "event": "hero_in", "reason": "Hero word “drenagem”"}],
    "loudness_target": -14.0, "true_peak": -1.0
  },
  "grade": {"preset": "tech_dark", "exposure": 0.3, "wb": [1.01, 1.0, 0.99], "contrast": 1.08, "saturation": 0.86,
            "lift": [0, 0.01, 0.006], "gamma": [1, 0.99, 1], "gain": [0.99, 1, 0.98], "vignette": 0.3, "grain": 0.032},
  "narrative": {"structure": ["hook", "context", "..."], "hook": {...}, "layout": "split", "scenes": [...], "broll": [...]},
  "notes": ["Retake removido: ..."]
}
```

## `segments[]` — cortes, câmera, transições, layout
| campo | tipo | descrição |
|---|---|---|
| `id` | str | `seg_001`… |
| `start`, `end` | s | posição na saída |
| `source` | id | fonte do **áudio** (e do visual, salvo override) — normalmente `main` |
| `src_in`, `src_out` | s | trecho do arquivo-fonte (`src_out − src_in == end − start`) |
| `type` | str | papel narrativo: hook · context · problem · explanation · example · proof · result · cta |
| `action` | str | preset de câmera: static · punch_in · slow_push · punch_out · pan · tilt · ken_burns |
| `visual` | str | `source` (footage) · `broll` · `motion` (cena de motion em tela cheia) · `split` (motion + apresentador) · `image` |
| `broll` | obj | `{source, src_in, mode: full\|card\|split, speed, reason}` |
| `camera[]` | keys | `{t (relativo ao segmento), zoom, x, y (pan em fração do quadro), rot, ease}` — ease é o da chegada |
| `transition_in` | obj | `{type, duration, ease, direction, reason}` — tipos em `components/transitions.py` |
| `scene` | obj | motion: `{background: dark_grid\|blueprint\|gradient, intent, pip, split_ratio}` |
| `text`, `keywords`, `intensity`, `reason` | | documentação/heurística |

## `overlays[]` — motion graphics e textos
| campo | descrição |
|---|---|
| `id`, `component` | componente registrado (catálogo em `components.md`) |
| `start`, `end` | janela de vida (entrada/saída acontecem dentro dela) |
| `layer` | z-order: atmosfera 2–5 · conteúdo 20–40 · acentos 42–45 · legendas 60 · HUD 80 |
| `position` | `{anchor: top\|middle\|lower\|center\|top_left\|…}` ou `{x, y}` em frações; textos são presos à safe zone |
| `scale`, `opacity` | multiplicadores |
| `props` | parâmetros do componente |
| `animation` | `{in, out, in_dur, out_dur, ease, ease_out}` |
| `space` | `screen` (padrão) — `world` reservado para overlays presos à câmera |
| `keyword`, `intensity` | palavra que motivou o elemento |
| `reason` | **obrigatório na prática**: a função narrativa do elemento |

## Arquivos que acompanham o plano
`EDIT_PLAN.md` (leitura humana + gate) · `timeline.json` (resolvido pelo compose: frames, tema expandido, ordem
de camadas) · `captions.srt` / `captions.ass` · `preview.mp4` · `final.mp4` · `review/contact_sheet_*.jpg` ·
`VALIDATION_*.md` / `validation_*.json` · `render_log_*.json` (fps, workers, bboxes de texto).

## Fluxo de edição manual segura
1. Edite `edit_plan.json` (ou `analysis/semantic.json` e rode o PLAN de novo).
2. `generate_sfx_plan.py` (se mudou overlays/transições) · `generate_captions.py` (se mudou legendas).
3. `generate_motion.py` para conferir quadros · `render.py --quality preview` · `review.py`.
4. Erros de schema aparecem ao carregar (`load_plan`) com o campo exato.

## Peças HyperFrames
Overlay `component: "hyperframes"` (aliases `html`, `hf`) com `props.template` (hyperframes/templates), `props.html` (composição
própria) ou `props.block` (bloco do catálogo instalado / pasta de fork), `props.variables`, `props.alpha` e `props.box` ([w, h] px@1080).
Só para blocos: `fit`, `scale`, `crop` [x0, y0, x1, y1], `timing` native|stretch|fit, `config`, `replace`, `css`, `skin`, `card`. No render, a engine grava
`props._file` (MOV com alfa no cache), `props._size`, `_full`, `_rate`, `_crop`, `_card` na timeline — não edite esses campos à mão. Ver `references/hyperframes.md`.

## Modo apresentação
`present.py` gera o mesmo `edit_plan.json` a partir de `deck.yaml`: `sources.main` é a narração (voz-guia TTS, gravação
do usuário ou silêncio), cada cena vira um segmento `visual: "motion"` (ou `broll` para `frame: full`) com
`scene.intent = <tipo da cena>`, e os overlays são os componentes da cena (com `reason: "Cena N · tipo"`).
`narrative.mode = "presentation"` e `narrative.deck` apontam o roteiro; variantes replanejam a partir dele.
Tempos `"@palavra"` no roteiro já chegam resolvidos em segundos no plano.

