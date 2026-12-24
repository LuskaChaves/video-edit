# HyperFrames na skill — motor HTML + GSAP acoplado

**O que é:** [HyperFrames](https://github.com/heygen-com/hyperframes) (HeyGen, Apache 2.0) renderiza páginas HTML
animadas com GSAP quadro a quadro num Chrome headless (determinístico). Na skill ele **não substitui** a engine
Python: produz *peças* (títulos, números, cards 3D, código, gráficos, logos, cenas inteiras) que a engine compõe
como camadas — cortes, áudio, legendas, transições, safe zone e validação continuam num só lugar.

```
edit_plan.json  overlay {"component": "hyperframes", "props": {"template" | "html" | "block", "variables": {...}}}
   └─ stage_render → engine/hyperframes.prerender_overlays()  (1 render por peça, cache por hash)
        └─ HyperFrames CLI → piece.mov (ProRes 4444 com alfa) → components/hyperframes_clip.py (camada RGBA)
```

## Quando usar HyperFrames (e quando não)
| use HyperFrames | use os componentes Python |
|---|---|
| tipografia de nível web (letras em 3D, sheen, máscaras, variable fonts), CSS 3D real com perspectiva | legendas, HUD, câmera virtual, transições, tudo que reage aos cortes |
| SVG/canvas/WebGL/Three.js, partículas que formam uma marca, morphs | elementos simples e muito repetidos (chips, contadores comuns) — renderizam mais rápido |
| blocos do catálogo HyperFrames (camadas 3D, ficha técnica, gráficos, fluxograma, modelo GLB…) — ver seção abaixo | peças que precisam do vídeo-fonte por baixo em tempo real (screen_focus, PiP) |
| uma cena de apresentação inteira desenhada como página | |

Custo: cada peça abre um Chrome; 3–6 s de peça a 1080p/30 levam ~10–40 s (cache depois). O preview usa `--quality draft`.

## Templates prontos (`hyperframes/templates/`)
| template | o que faz | variáveis principais |
|---|---|---|
| `title_reveal` | kicker digitado, título letra a letra em 3D saindo de máscara, sheen verde, linha, subtítulo | kicker, title (`\|` quebra linha), subtitle, align, y |
| `kpi_odometer` | card de vidro com dígitos rolando como odômetro + selo de variação | value, decimals, prefix, suffix, label, delta, delta_negative |
| `lower_third` | nome + função + etiqueta, barra de destaque e wipe (apresentador) | name, role, tag, x, y |
| `logo_sting` | partículas determinísticas (semente) montam a palavra/marca; logo e tagline | wordmark, tagline, logo (imagem), seed |
| `cards_3d` | 2–4 cards em CSS 3D real, câmera orbitando, card recomendado sobe com selo | items (`título;valor;nota\|…`), highlight, badge, kicker |
| `code_typing` | editor com syntax highlight digitando, cursor, linha em destaque, saída no terminal | filename, code (`\n`), cps, highlight_line, output |
| `bar_chart` | barras SVG crescendo com valores contando, barra em destaque com glow | title, labels, values (`\|`), prefix, suffix, highlight |
| `model_3d` | modelo .glb/.gltf externo em Three.js (PBR + IBL + sombras ou visual de desenho técnico), órbita, foco, destaque, rótulos, plano de corte, clipe de animação | model, look, focus, highlight(_at), labels, section(_at/_dur), animation, env_image, az0/az1, el0/el1, zoom0/zoom1 |

Pré-visualizar uma peça isolada (render rápido em meia resolução + folha de quadros):
```bash
python SKILL_DIR/scripts/hyperframes_preview.py title_reveal --var title="Drenagem do km 142" --var kicker="BR-000"
python SKILL_DIR/scripts/hyperframes_preview.py --list
```

## No plano / no roteiro
```jsonc
// edição (edit_plan.json): peça transparente sobre o vídeo
{"id": "ov_120", "component": "hyperframes", "start": 2.0, "end": 5.5, "layer": 34,
 "props": {"template": "kpi_odometer", "variables": {"value": 90, "decimals": 0, "suffix": "%", "label": "MENOS TEMPO"},
           "box": [760, 420]},                 // opcional: canvas menor, posicionado por `position`
 "position": {"x": 0.47, "y": 0.22}, "reason": "número falado vira odômetro"}
```
```yaml
# apresentação (deck.yaml): cena inteira ou extra de uma cena
- type: html
  template: cards_3d
  variables: {items: "Bueiro simples;R$ 1,2 mi;Ø 1,50 m|Bueiro duplo;R$ 1,8 mi;2 × Ø 1,20 m", highlight: 1}
  say: As três alternativas lado a lado.
```

## Blocos do catálogo HyperFrames (208 blocos prontos)
O registro do HyperFrames (github.com/heygen-com/hyperframes/registry, Apache-2.0) tem 208 **blocos** — composições prontas
de 2–25 s: gráficos (data-chart, mk-line-graph, bar-chart-race), fluxogramas, camadas explodidas em 3D, ficha técnica,
painel split-flap, modelo 3D girando (GLB), logo 3D, lower thirds, notificações, posts, transições, fundos em shader…
Catálogo local (offline): `references/hyperframes_catalog.md` e `python SKILL_DIR/scripts/hf_blocks.py catalog <palavras> [--tag data]`.

```
hf_blocks.py add NOME  → %LOCALAPPDATA%/video-edit/hyperframes/blocks/NOME/   (DOWNLOAD — peça permissão ao usuário)
   arquivos do registro + vendor/ (módulos de CDN, ex.: three.js, com imports reescritos p/ caminhos locais) + block.json
plano {"component": "hyperframes", "props": {"block": "NOME", ...}}
   └─ prepare_overlay → render_block(): cópia adaptada no cache — GSAP local, fontes remotas → Inter/JetBrains do tema
      (mesmo nome de família), variáveis/CSS "accent" → cor primária, config/replace/css aplicados — render OFFLINE no
      tamanho nativo do bloco → a engine encaixa (fit/box/scale), recorta (crop), posiciona e retemporiza (timing)
```

**Regras:**
- **Download só com permissão.** Instalar é baixar código do GitHub da HeyGen (e módulos do jsDelivr). Diga quais blocos, de onde
  e o tamanho (`hf_blocks.py catalog` mostra; ~3–30 KB de HTML, +~0,7 MB por bloco 3D que usa three.js) e espere o "sim".
  Instalados no momento: `hf_blocks.py list`. Plano com bloco não instalado → a validação acusa `bloco X (hf_blocks.py add)`.
- **Nunca deixe dado de exemplo no vídeo.** Muitos blocos vêm com conteúdo fictício (receita mensal, mapas dos EUA, nomes).
  Só use com os dados reais do usuário via `variables`, `config` ou `replace` — ou faça um fork e edite. Se não der, não use.
- Sempre rode `hf_blocks.py info NOME` (variáveis, chaves do CONFIG, tamanho, duração, transparente/opaco) e
  `hf_blocks.py preview NOME --format <formato> ...` (folha de quadros já composta no formato) antes de pôr no plano.

**Props de um bloco** (plano e roteiro):
| prop | o que faz |
|---|---|
| `block` | nome instalado, ou pasta de um fork (`hf_blocks.py fork NOME output/<proj>/blocos/x`) |
| `variables` | variáveis declaradas pelo bloco (`hf_blocks.py info`). Arquivos (imagem, `.glb`) são copiados sozinhos. Cores "accent" que você não definir viram a primária do tema |
| `config` | objeto mesclado no `CONFIG` do bloco (família `mk-*` e outros): ex. `{rows: [...], animationOut: false}` |
| `replace` | `{texto exato: novo}` no HTML do bloco — para conteúdo fixo. Trecho não encontrado = erro (nunca falha calado) |
| `css` | CSS extra (ex.: `#es-title{display:none}`, cores de texto para fundo escuro) |
| `skin` | `accent` (padrão: só o destaque vira a cor do tema; na família `mk-*` liga o esquema escuro) · `full` (também fundo/texto dos tokens) · `off` |
| `fit` / `box` / `scale` | encaixe no quadro: `contain` (padrão) · `cover` · `width` · `height`; `box: [w, h]` px@1080; `scale` multiplica |
| `crop` | `[x0, y0, x1, y1]` em frações do bloco: mostra só aquela área — use no 9:16 para blocos 16:9 (fica bem maior). Deixe folga além do conteúdo e confira a folha/quadro: recorte apertado corta letras (a validação de safe zone só vê o retângulo da peça) |
| `timing` | `native` (padrão: 1×; se a cena for mais longa, segura o último quadro — e desliga `animationOut` quando o bloco tem) · `stretch` (acelera/desacelera para caber na cena) · `fit` (reescreve a duração do bloco; para blocos que leem `data-duration`, ex.: exploded-stack) |
| `alpha` | padrão automático (transparente se o bloco não pinta o fundo). Opacos menores que o quadro ganham cartão arredondado com borda do tema (`card: false` desliga) |

```yaml
# roteiro: ficha técnica com dados do estudo (bloco mk-specs-list) + recorte no 9:16
- type: html
  block: mk-specs-list
  kicker: alternativa B
  heading: Ficha da solução recomendada
  config:
    rows: [{label: Seção, value: "2 × Ø 1,20 m"}, {label: Custo estimado, value: "R$ 1,8 mi"}]
  vertical: {crop: [0.04, 0.2, 0.56, 0.8]}     # chaves por formato: vertical/landscape/square/portrait
  say: ...
```
```jsonc
// edição: camadas do pavimento em 3D (exploded-stack) sobre a fala, recortado para o 9:16
{"component": "hyperframes", "start": 12.0, "end": 17.0, "layer": 40, "position": {"x": 0.5, "y": 0.5},
 "props": {"block": "exploded-stack", "variables": {"title": "", "layer_1": "Revestimento", "layer_2": "Base",
           "layer_3": "Sub-base", "layer_4": "Subleito"}, "crop": [0.22, 0.17, 0.74, 0.95], "css": "#es-title{display:none}"},
 "reason": "camadas citadas na fala, na ordem"}
```

Blocos úteis na engenharia (instale antes com `hf_blocks.py add <nome>`, com permissão):
| bloco | uso | personalização |
|---|---|---|
| `exploded-stack` | camadas (pavimento, sistema, etapas) separando em 3D | variables title, layer_1..4, accent |
| `mk-specs-list` | ficha técnica (seção, custo, prazo…) | config rows, lineWidth, x, rowGap |
| `mk-progress-stat` | percentual com barra (folga, avanço, déficit) | config value, suffix, label, caption, max |
| `mk-line-graph` | série temporal minimalista | config series, xLabels, showValues, area |
| `bar-chart-race` | ranking que muda ao longo do tempo | variables periods, series, valuePrefix/Suffix |
| `data-chart` | barras + linha | dados fixos → fork/replace |
| `flowchart` · `flowchart-vertical` | processo/decisão (16:9 e 9:16 nativo) | conteúdo fixo → fork/replace |
| `split-flap-board` | painel de aeroporto (capítulo, "BR-000 KM 142") | variables boardText (sem acentos), cellCount |
| `product-turntable` | modelo 3D `.glb` girando (export do Revit/Civil 3D/Blender) | variables model_url, product_name, caption |
| `extruded-logo` | palavra/logo extrudado em 3D | variables text, tagline, finish |
| `macos-notification` · `lt-kicker-name` · `logo-outro` · `code-diff` | notificação, lower third, encerramento, diff de script | conteúdo fixo → replace/fork |

## Escrever uma composição nova (quando nenhum template nem bloco serve)
1. Copie um template como base (`hyperframes/templates/title_reveal.html`) para `output/<projeto>/hf/<nome>.html`.
2. Mantenha o **contrato**:
   - `<html data-composition-variables='[...]'>` declara as variáveis (`string|number|color|boolean|enum|font|image`);
   - `#root` com `data-composition-id="main" data-start="0" data-duration="{{DURATION}}" data-width="{{W}}" data-height="{{H}}"`;
   - tudo dentro de `#stage` desenhado no **tamanho-base** `{{BW}}×{{BH}}` (lado menor = 1080 px), escalado por `scale({{S}})`
     — a mesma página renderiza o preview 720p e o final 1080p;
   - `<script src="gsap.min.js">` e `<link rel="stylesheet" href="theme.css">` (cópias locais; nada de CDN/rede no render);
   - uma timeline `gsap.timeline({paused: true})` registrada em `window.__timelines.main`, depois de `document.fonts.ready`;
   - fundo **sem pintar** para peças sobre vídeo (alfa). Para cena opaca, pinte o fundo e use `"alpha": false`.
3. **Determinismo** (o render busca quadros fora de ordem): nada de `Date.now()`, `requestAnimationFrame`, timers,
   `Math.random()` sem semente (use mulberry32), transições/animações CSS, estado que dependa do quadro anterior.
   Desenho em canvas = função pura do tempo (`tl.to(clock, {t: D, ease: "none", onUpdate: draw})`).
4. **Todo estado inicial em t=0** (`tl.set(...)` no início) e estados derivados de `t` (classes ligadas por `t >= x`, não por `call`).
5. Tokens do tema: `var(--primary)`, `var(--text)`, `var(--muted)`, `var(--negative)`, `rgba(var(--primary-rgb), .5)`,
   `var(--font-display)`, classes `.glow`, `.glass`, `.mono-label`. Nunca cores soltas fora do tema (exceto conteúdo real, ex.: logos).
6. Valide e revise antes de pôr no vídeo: `hyperframes_preview.py <arquivo.html>` (olhe a folha) — e, se quiser,
   `hyperframes lint` / `hyperframes check` dentro da pasta da peça no cache.

### Composição própria com Three.js (3D real, offline)
- Arquivos com o mesmo nome-base do HTML são copiados junto (`cena.html` + `cena.three.js`): copie o bundle já baixado
  (`%LOCALAPPDATA%/video-edit/hyperframes/blocks/product-turntable/vendor/cdn.jsdelivr.net/npm/three@0.184.0/_esm.js`) e importe
  com `import * as THREE from "./cena.three.js"` num `<script type="module">`.
- Relógio no script clássico (`tl.to(clock, {t: D, ease: "none", onUpdate: () => host.render(clock.t)})`), cena no módulo;
  registre `window.__hf.buildReady.main` (Promise) e resolva depois de montar a cena e `document.fonts.ready` — o runtime espera.
- `WebGLRenderer({preserveDrawingBuffer: true, alpha: true})`, `setPixelRatio(1)`, `setSize({{W}}, {{H}})`; papel/grade num SVG
  atrás do canvas; rótulos em DOM/SVG acima, posicionados por projeção (`v.project(camera)`) a cada quadro.
- Look de desenho técnico que respeita a paleta: `MeshBasicMaterial` com sombreamento chapado por face (fator por normal) + `EdgesGeometry`
  em grafite; `MeshLambertMaterial` só em cilindros. Faces coplanares: afaste ≥ 3 cm (z-fighting cintila no plano aberto).
- *Match cut* 2D ↔ 3D: use as mesmas unidades (ex.: 1 unidade = 100 px) e `OrthographicCamera` com o alvo no mesmo pixel; para sair
  de perspectiva para ortográfica, faça dolly-zoom (fov ↓, distância ↑ mantendo a altura visível).

## Como pedir uma boa peça de motion
- **Ordem que funciona:** o que o usuário entrega · a estética (e o que é proibido) · a sequência de batidas · como construir e
  verificar · as armadilhas · mostrar o plano antes do código. É o mesmo gate da skill: plano → aprovação → código → render.
- **Estilo antes de animar:** todas as peças parecem do mesmo programa → `theme.yaml` (tokens) + templates + componentes.
- **Conteúdo:** texto fiel ao que é dito, nunca inventar números, clientes ou resultados; cada batida da animação sincronizada
  às palavras; uma peça por trecho contínuo de fala, com respiros de rosto entre elas.
- **Ritmo:** uma ideia nova a cada 1,5–2 s; "nada para totalmente" (leve respiração/drift); uma ação principal por transição.
- **Ofício:** springs como função do tempo; motion blur por subquadros a 60 fps; nunca `will-change` em algo que a câmera escala
  (texto borrado); texto que troca dentro de um container que se transforma precisa de entrada e saída próprias.
- **Verificação:** renderizar primeiro o trecho mais difícil (2–4 s); um quadro por batida; conferir quadros vizinhos (oclusão,
  velocidade, emendas); refazer só o que estiver claramente ruim.
- **Entrega:** MP4 + projeto editável + comando de render + lista de assets e de afirmações não verificadas.

Documentação do HyperFrames: [hyperframes.heygen.com](https://hyperframes.heygen.com/llms.txt)

### Tokens com prefixo `--vs-*`
O runtime do HyperFrames injeta tokens próprios de UI (ex.: `--background: white`) que vencem os do tema com o mesmo nome. Para
fundo/superfície use as cópias com prefixo: `var(--vs-background)`, `var(--vs-surface)` (todas as cores do tema têm `--vs-<nome>`).
Fundo de peça opaca: ponha-o em `html, body` **e** no `#stage` (a captura por screenshot usa o `#stage`).
