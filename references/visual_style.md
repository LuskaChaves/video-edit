# TECH_MOTION — linguagem visual e Design System

Fonte única de tokens: `theme.yaml`. Perfis em `templates/*.yaml` herdam (`extends`) e sobrescrevem só o que
muda. Nenhum script tem cor ou tamanho fixo: tudo vem do tema resolvido (`engine/theme.py`).
Tamanhos em **px @ 1080 de largura** — a engine escala para 720p (preview) automaticamente.

## Identidade
**Tecnológica · cinematográfica · moderna · minimalista · premium · motion graphics · alto contraste.**
Preto profundo com tinta verde, um único acento neon, interface (HUD, cards de vidro, mono labels) e
visualização de dados. Profundidade por luz (glow, névoa radial, piso em perspectiva), não por textura.

## Cores (`colors`)
| token | valor | uso |
|---|---|---|
| `background` | `#050505` | base de cenas de motion |
| `dark` | `#0A0A0A` | gradiente de fundo |
| `surface` (+`surface_alpha` 0.74) | `#0B120E` | preenchimento de cards de vidro |
| `primary` | `#5BFF4A` | **verde neon** (amostrado da referência, hue ≈ 107°) — ênfase, palavra-chave, bordas ativas |
| `primary_deep` | `#1DB33A` | fim de gradiente, extrusão de hero words |
| `secondary` | `#0E3B1C` | verde escuro (barras secundárias, fundos de chips) |
| `text` / `muted` / `dim` | `#FFF` / `#B7C2BB` / `#5D6A62` | hierarquia de texto |
| `negative` | `#FF4B3E` | **somente** negação/problema |
| `warning` / `info` | `#FFB547` / `#7FD8FF` | alerta de obra / água (engenharia) |
| `grid` / `fog` | `#1C3826` / `#0F2A1A` | linhas de grade / névoa de fundo |

**Trocar o verde:** `--primary "#00FFC3"` no `video_edit.py`, `--set theme.colors.primary=#00FFC3` numa variante,
ou `theme_overrides: {colors: {primary: ...}}` no plano/config. Todos os componentes seguem.

## Regras de cor
1. Um acento por tela. Branco é o texto padrão; verde marca **1–2 palavras por frase** e o elemento ativo.
2. Vermelho só para "não / sem / em vez de / problema". Nunca decorativo.
3. Footage recebe grade (LUT) — motion graphics **não** (as cores do design system ficam exatas).
4. Grade `tech_dark`: contraste 1.08, saturação 0.86, sombras puxadas para verde-petróleo, vinheta 0.30, grão 0.032.
   Exposição/WB automáticos e suaves (60 % da correção, máx ±0,5 EV).

## Luz
- **Glow** em 3 camadas (`glow.layers`: 5/16/44 px) calculado em meia resolução (barato). Intensidade por
  papel: palavra-chave 1.0, UI 0.75, hero 0.9. Glow é cor do primário — nunca branco estourado.
- **Névoa radial** verde no fundo das cenas + **piso em perspectiva** rolando (profundidade) + partículas sutis.
- **Flare/streak** só em momentos de revelação (light_sweep_text, hero word).

## Composição (9:16)
- **Safe zone** (fração do quadro): topo 0.11 · base 0.21 · esquerda 0.06 · direita 0.13 (ícones do app à direita).
- **Slots verticais** (`spacing.layout_slots`): `top` 0.13–0.33 · `middle` 0.34–0.62 · `lower` 0.60–0.77.
- Talking head: rosto ocupa o terço superior/médio → legendas `lower` (0.70), acentos `top` (0.20), hero acima da cabeça.
- Motion scene: headline no `top` (0.215), conteúdo principal no `middle` (0.48).
- **Split** (`motion.layout: split`): motion em cima (0–56 %), apresentador embaixo com zoom no rosto, legenda no vinco (0.595).
- Centro óptico horizontal = centro da safe zone (x ≈ 0.465), não do quadro.

## Superfícies
Cards de vidro: preenchimento translúcido, brilho no topo (sheen 6 %), borda 2.4 px no primário (ativo) ou
`dim` (inativo), raio 30 px, glow leve na borda. Chips: pílula, ponto de status, borda primária.

## Movimento (resumo — ver `motion_rules.md`)
Easing padrão `smooth` = cubic-bezier(.16, 1, .3, 1). Entradas 0.34 s, saídas 0.2 s, stagger 0.06 s/palavra,
0.12 s/item. Nada linear exceto scanners/esteiras. Câmera sempre "respira" (slow push 3–4 %).
