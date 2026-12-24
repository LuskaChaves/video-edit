# Tipografia cinética e legendas

## Famílias (`typography.fonts`, com cadeia de fallback)
| papel | preferida | fallback local | uso |
|---|---|---|---|
| `display` | Inter Black / Space Grotesk Bold | Segoe UI Black, Arial Black | hero words, números grandes, CTA |
| `heading` | Inter Bold | SF Pro Display Bold, Segoe UI Bold | headline cinética, legendas, títulos de card |
| `body` | Inter Medium | SF Pro Display Medium, Segoe UI | textos corridos, light sweep |
| `mono` | JetBrains Mono | Cascadia Mono, Consolas | HUD, código, prompts, rótulos técnicos |
| `condensed` | Bahnschrift SemiCondensed | Arial Narrow | rótulos de engenharia |

Coloque fontes OFL em `assets/fonts/` (Inter, Space Grotesk, JetBrains Mono) — são resolvidas antes das do sistema.
Variable fonts: `"bahnschrift:Bold SemiCondensed"`.

## Escala (px @1080)
hero 200 · h1 96 · h2 72 · headline 76 · caption 68 · body 40 · label 22 · micro 18.
Tracking: hero −0.035 em · headline −0.025 · caption −0.015 · label +0.16 (mono caixa-alta) · line-height 1.06.

## Comportamentos (componente → quando usar)
| comportamento | componente / animação | função narrativa |
|---|---|---|
| palavra-a-palavra blur→nítido | `kinetic_headline` (`blur_sharp`) | acompanhar a fala; padrão do TECH_MOTION |
| fantasma das próximas palavras | `ghost: true` | antecipação, leitura fluida |
| destaque de palavra-chave | `highlight` (cor + glow + pop 1.08) | ênfase semântica |
| word pop | captions `word_pop` | retenção máxima, 1–3 palavras |
| karaokê com caixa | captions `karaoke_box` | explicador / split |
| fade/minimal | captions `minimal` | institucional |
| scale / slam | `hero_word` (`scale_blur`, `slam`) | impacto, gancho, clímax |
| split letters | `split_text` (`split`) | título de seção |
| tracking | `tracking_text` (`tracking`) | abertura cinematográfica |
| masked reveal / wipe | `hero_word` (`wipe`), `reveal()` | revelação |
| light sweep | `light_sweep_text` | abertura, "e se…" |
| typewriter | `typewriter`, `prompt_box`, `code_block` | código, prompts, digitação |
| highlight / underline / marker | `underline`, `marker`, `box_highlight` | apontar em tela/PDF |
| glow | tokens `glow.*` | sempre controlado, nunca em tudo |

Todas as animações usam easing natural (`smooth`, `back_out` só em pops); nada de "PowerPoint" (sem bounce
gratuito, sem rotação 360°, sem typewriter em texto que não é código/prompt).

## Legendas — regras de agrupamento (`components/captions.py::group_words`)
1. Quebra em pontuação final (`. ? ! ; :`), em vírgula quando o grupo já tem ≥ metade do máximo,
   em pausas > 0,3 s, e ao atingir `max_words` (6) / `max_chars` (≈34) / 3,2 s.
2. Sem órfãs: grupo de uma palavra colado (< 0,25 s) ao anterior é fundido.
3. Linhas balanceadas (`layout_words` + `_wrap`): no máximo 2–3 linhas, última linha nunca com 1 palavra só.
4. Palavras removidas na edição (vícios/retakes) não aparecem; tempos já mapeados para a saída.
5. Posição por segmento: `lower` (0.70) sobre footage com rosto no alto; `top` (0.215) em motion scenes;
   0.595 no vinco do split. Tudo é recortado para dentro da safe zone (`clamp_box_to_safe`).
6. Durante o CTA as legendas somem (o componente CTA já escreve a frase).

## Exportações
- `captions.srt` — frases, 2 linhas, 32 caracteres.
- `captions.ass` — estilo do tema (fonte heading, branco, contorno), karaokê `\kf` por palavra,
  palavras-chave na cor primária com leve blur, posicionado na safe zone. Útil para CapCut/Premiere/YouTube.
