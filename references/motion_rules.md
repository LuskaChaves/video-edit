# Regras de motion design

**NARRATIVA → INFORMAÇÃO → ÊNFASE → MOVIMENTO.** O planner só cria um elemento quando há uma razão na fala;
a razão fica gravada em `overlay.reason`. Se você (diretor) adicionar algo, escreva a razão também.

## Intenção → componente (o que o planner faz, e o que você pode sobrescrever)
| intenção (semantic) | motion scene (principal) | acento leve no footage (se não virou cena) |
|---|---|---|
| `steps` n=3 | `steps` 01/02/03 com `times` = início de cada "primeiro/segundo/terceiro" | — |
| `time` | `timer` (de 0 até o valor falado) ou `trend_arrow` ↓ se ficou rápido | chip "TEMPO ↑" |
| `before_after` | `before_after` (ANTES apaga quando DEPOIS entra, `after_delay` = início da 2ª frase) | — |
| `problem` | `hud_card` PROBLEMA (accent negative) + `bracket_focus` vermelho | rótulo PROBLEMA |
| `negation` | `chip` do objeto + `strike` X vermelho | chip riscado |
| `quantity` / `percent` | `counter` / `circular_progress` | `counter` no topo |
| `process` | `flow` (nós = palavras-chave) | — |
| `code` | `code_block` (se há `.py`) senão `prompt_box` com a frase | — |
| `location` | `km_marker` | chip "BR-000 · KM 142" |
| `drainage` | `road_section` (bueiro se citado) com água animada | — |
| `pavement` | `layer_stack` | — |
| `profile` | `profile_chart` (esquemático sem dados) | — |
| `geotech` | `road_section` com talude | — |
| `survey` | `target` + `scan_line` | — |
| `design` | `dxf_plot` (DXF) · `screen_focus` (PDF) · `hud_card` + `grid` | — |
| `road` | `map_route` (KMZ) · `flow_arrows` "SENTIDO" | — |
| `result` | `data_card` (com número) · `hero_word` + `light_rays` | — |
| `impact` | `hero_word` `slam` + `light_rays` | `hero_word` (limite `hero_max_per_30s`) |
| `question` | `hero_word` com "?" | — |
| `tool` | `chip` + `glow_orb` | chip no topo |
| `cta` | `cta` + `warp_lines` (legendas ocultas) | — |
| — (gancho) | — | `hero_word` da palavra de maior ênfase, acima do rosto, entrada `slam` |

Prioridade quando duas intenções disputam: cta > steps > before_after > location > drainage > percent >
quantity > time > pavement > profile > process > negation > problem > code > … (`INTENT_PRIORITY`).

## Densidade
- Fração do vídeo em motion scenes = `pacing.motion_density` × `parameters.motion_density`
  (calm 0.28 · normal 0.45 · fast 0.55 · aggressive 0.62). Intenções de prioridade ≥ 80 podem estourar 30 %.
- Cena: 1,6–4,8 s (etapas e antes/depois até ~10 s, pois acompanham várias frases). ≥ 1 s de footage entre cenas.
- Talking head: o primeiro 1,4 s é sempre rosto (conexão humana).
- Uma ideia principal por vez; atmosfera (grid, partículas, glow) em camadas ≤ 5 e opacidade baixa.

## Tempo
- Elementos entram **no tempo da palavra** que os justifica (−0,04 s de antecipação), não no início da cena.
- Itens em sequência: stagger 0,12 s; cards de etapas acendem quando a etapa é falada.
- Saídas curtas (0,2 s) e discretas; o próximo elemento já está entrando.
- Easing: `smooth` para entradas, `cubic_in` para saídas, `swift` para deslocamentos e câmera, `back_out` só em pops.

## Câmera virtual (`components/zoom.py`)
- Níveis de enquadramento 1.00 / 1.09 / 1.17 alternados a cada corte (mascara jump cuts).
- `punch_in` (+6–8 % em 0,16 s, `expo_out`) na palavra-chave; `slow_push` (+3,5 %) em planos > 2,6 s;
  `add_bumps` (+3,5 % e volta) na palavra de ênfase; `step_zoom` p/ 100→108→115→100 %.
- `follow_face`: se o apresentador se move > 3,5 % da largura num plano ≥ 2,5 s, a câmera acompanha o rosto
  (track suavizado do Haar cascade). `focus(px, py, zoom)`: câmera viaja até enquadrar um ponto — use para
  "câmera seguindo texto/objeto" (keys no segmento). `props.parallax` (0–1) num overlay faz a camada seguir
  o pan da câmera por essa fração (profundidade entre fundo, conteúdo e HUD).
- Beat sync: entradas de acentos livres (chips, contadores, raios, warp…) são puxadas para o beat mais próximo
  (tolerância `music.beat_tolerance`); a fala nunca é deslocada.
- Motion blur automático quando a câmera acelera (3 amostras). Nunca zoom linear.
- Reframe 9:16 centrado no rosto (Haar cascade) com crop no próprio FFmpeg (decodifica só a região útil).
- Split: zoom automático para o rosto ocupar ~48 % do painel inferior (máx 2,4×).

## Telas, PDFs e plantas (`screen_focus`)
`invert: true` converte plantas em papel para o visual blueprint (fundo escuro, traço no primário).
Script de ações com tempos locais: `zoom` → `highlight` → `spotlight` (escurece/desfoca o resto) →
`cursor` → `click` (ripple) → `type` → `scroll` → `reset`. Para PDFs, `engine.ingest.pdf_find_terms`
devolve a região do termo falado ("BUEIRO") para o zoom/destaque automático.

## Animação sob medida (`custom`)
Quando nenhum componente expressa a ideia, descreva elementos + keyframes no plano (ver `components.md`):
cards, círculos, linhas/setas com `progress`, textos, imagens; props animáveis x, y, scale, rotation,
opacity, progress — cada keyframe com seu easing.

## Nunca
Efeito sem motivo · mais de um hero word simultâneo · texto sobre olhos/boca · vermelho decorativo ·
gráfico com números inventados · B-roll que não combina · transição chamativa em continuidade.
