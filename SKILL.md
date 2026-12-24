---
name: video-edit
description: Motion Design Video Editor Agent — edita vídeos brutos em Reels/TikTok/Shorts (9:16) ou vídeos 16:9 (YouTube, apresentações) de alta retenção no estilo Tech Motion (dark UI + verde neon, tipografia cinética, HUD, logos de apps, janelas de software com recortes, mockups, motion graphics, sound design), a 30 ou 60 fps; e cria APRESENTAÇÕES EM VÍDEO de projetos, produtos e alternativas de solução de engenharia a partir de um roteiro (deck.yaml) — com cards 3D, matriz de decisão, custos, cronograma, mapa, KPIs e narração. Use quando o usuário pedir para editar/cortar/legendar um vídeo, criar um Reel/Short/TikTok/vídeo para YouTube, montar uma apresentação/vídeo de projeto ou de alternativas, aplicar um estilo (Tech Motion, Engineering Tech, Road Engineering, Cinematic, Corporate, High Retention), fazer uma versão mais agressiva/clean/institucional/em 16:9/60 fps, ou transformar gravação + projetos (PDF, DXF, KMZ, fotos, prints de software) em vídeo. Também responde a "/video-edit arquivo.mp4 --style tech_motion".
---

# /video-edit — Motion Design Video Editor Agent

Você é o **diretor** desta edição. A engine Python (FFmpeg + OpenCV + Pillow) é a equipe que executa.
Você nunca "gera o vídeo direto": você escreve e revisa um **EDIT PLAN**; a engine renderiza; você
revisa o preview; só então sai o final.

```
CLAUDE ──► semantic.json / deck.yaml ──► edit_plan.json + EDIT_PLAN.md ──► ENGINE ──► preview.mp4 ──► CLAUDE revisa ──► final.mp4
```

Dois modos, mesma engine:
- **Edição** (`video_edit.py`) — há uma gravação (apresentador, tela, obra): cortes, legendas, motion sobre a fala.
- **Apresentação** (`present.py`) — não há gravação: você escreve o roteiro `deck.yaml` a partir do pedido e dos
  arquivos (fotos, renders, prints, PDF, KMZ, planilhas) e a engine monta o vídeo cena a cena (§3).

`SKILL_DIR` = a pasta desta skill: `${CLAUDE_SKILL_DIR}` (o Claude Code também a informa em "Base directory for this skill").
Nela ficam `scripts/`, `engine/`, `components/` e `references/`. Nos arquivos de `references/`, `SKILL_DIR` é essa mesma pasta.
Rode os comandos a partir de qualquer lugar, sempre com o caminho entre aspas.

**Onde saem os arquivos:** `SKILL_DIR/output/<projeto>/`, ou a pasta da variável de ambiente `VIDEO_EDIT_OUTPUT`, se
ela existir. Scripts citados só pelo nome ficam em `SKILL_DIR/scripts/`. Neste documento, `output/<projeto>/` quer dizer essa pasta. **Sempre diga ao usuário o caminho completo do
`final.mp4`** (o script imprime o caminho); quem pediu o vídeo raramente sabe onde fica a pasta da skill.

## 0. Defaults e o que perguntar

| parâmetro | default | quando mudar |
|---|---|---|
| estilo | `tech_motion` | só pergunte se o pedido for ambíguo entre perfis muito diferentes |
| formato | edição: 9:16 1080×1920 · apresentação: 16:9 1920×1080 | "YouTube", "paisagem", "16:9", "apresentação", "tela do PC" → `--format landscape`; "quadrado" → `square`; "feed 4:5" → `portrait` |
| fps | 30 (apresentação de exemplo: 60) | "mais fluido", "60 fps", "suave" → `--fps 60` (o preview sai a 30 fps; o final, a 60) |
| qualidade | `high` (final) / preview 720p | nunca |
| ritmo | o default do perfil | nunca — derive de "mais agressivo", "mais calmo" |
| cor de destaque | verde neon `#5BFF4A` | "em azul", "na cor da empresa #0A6CFF" → `--primary "#0A6CFF"` (ou `--set theme.colors.primary=...`) |
| perfil do criador | nenhum | "meu @ é @fulano" → `--set theme.brand.handle=@fulano` (vira card final no CTA "segue") |
| codificação | CPU (x264) | se houver GPU NVIDIA, use `--gpu` no final (NVENC, render ~1,5× mais rápido) |

Pergunte **apenas** o que bloqueia: o caminho do vídeo/arquivos (se não vieram) e a aprovação do plano (gate).
Se o usuário disser "pode fazer direto / sem me perguntar", pule o gate e siga até o final.
**Downloads** (logos, modelos, fontes, músicas) só com permissão explícita do usuário — pergunte o que, de onde e o tamanho.

Na primeira execução da sessão rode `python "${CLAUDE_SKILL_DIR}/scripts/doctor.py"` (verifica FFmpeg, libs, fontes, SFX, GPU). Se faltar
biblioteca Python, peça permissão e rode `pip install -r "${CLAUDE_SKILL_DIR}/requirements.txt"`.

## 1. Modo EDIÇÃO — pipeline obrigatório (nunca pule para o render)

INPUT → ANÁLISE → TRANSCRIÇÃO → SEMÂNTICA → HOOK → PAUSAS → PALAVRAS-CHAVE → NARRATIVA → CORTES →
TIPOGRAFIA → MOTION → B-ROLL → ZOOMS → TRANSIÇÕES → SFX → MÚSICA → GRADING → COMPOSIÇÃO → PREVIEW → REVISÃO → FINAL

### Passo 1 — ANALYZE (engine)
```bash
python "${CLAUDE_SKILL_DIR}/scripts/video_edit.py" "<video>" --style <estilo> [--assets "<arquivos>"] --stage analyze
```
Gera em `output/<projeto>/analysis/`: `video.json` (rosto via YuNet, enquadramento, exposição, WB, tipo de conteúdo),
`storyboard.jpg`, `audio.json`, `transcript.json` (palavra a palavra; Whisper na GPU quando houver),
`silences.json`, `scenes.json`, `assets_index.json` + `assets_sheet.jpg`, `semantic.json`.
Prints de software (nome com tela/print/screen ou detectados) ganham `screen: true` e `software` (ex.: Civil 3D).

### Passo 2 — DIREÇÃO SEMÂNTICA (você)
1. **Olhe** `analysis/storyboard.jpg` (Read) — enquadramento, gestos, fundo, olhar, o que aparece na gravação.
2. Se houver assets, olhe `analysis/assets_sheet.jpg` e preencha em `assets_index.json` os campos
   `content`, `scene`, `objects`, `tags` de cada asset (é isso que permite escolher B-roll de verdade).
3. Rode `python "${CLAUDE_SKILL_DIR}/scripts/analyze_semantics.py" -p <projeto>` e revise `analysis/semantic.json`:
   - `role` de cada frase: hook | context | problem | explanation | example | proof | result | cta
   - `keywords` e `words[i].highlight` — o que merece destaque visual
   - `intents` — é aqui que a fala vira visual (tabela abaixo). Corrija falsos positivos e adicione o que faltou.
   - `is_retake` / `words[i].filler` / `words[i].retake` para o que deve sair.
   - Defina `"reviewed_by": "claude"` (assim re-análises não sobrescrevem sua revisão).

| a fala diz… | intent | visual que a engine gera |
|---|---|---|
| "São três etapas" | `steps` (n, items) | título "3 ETAPAS" + cards 01/02/03 que acendem quando cada etapa é dita (com o logo da ferramenta citada) |
| "Isso demora muito / horas" | `time` | "TEMPO ↑" (timer só se o número foi falado) |
| "Antes… / Agora…" | `before_after` | card ANTES (vermelho) → seta → DEPOIS (aceso) |
| "Esse é o problema" | `problem` | card PROBLEMA + brackets de foco |
| "sem precisar de X" | `negation` | chip de X riscado em vermelho |
| número + unidade, % | `quantity` / `percent` | contador / anel de progresso |
| Civil 3D, Python, QGIS, Excel, Claude… | `tool` | **logo do app** (tile com o ícone real ou sigla); na cena de motion, revelação do logo com raios e as outras ferramentas orbitando |
| fala que bate com um **print de software** dos assets | (automático) | **janela do programa** entrando em 3D, zoom na área relevante e **recorte** que salta da tela ampliado |
| "processo / fluxo" | `process` | fluxograma com pulsos de luz |
| código, automação | `code` | prompt/bloco de código |
| BR-000, km 142 | `location` | marco de rodovia + km |
| drenagem, pavimento, perfil, projeto | `drainage`… | seção, camadas, perfil, PDF/DXF com zoom no termo falado |
| "comenta X / segue" | `cta` | CTA com palavra-chave; "segue" + `brand.handle` → **card final** com @, tagline e botão |
| palavra de impacto | `impact` | hero word com raios de luz |

### Passo 3 — PLAN (engine) + refinamento (você)
```bash
python "${CLAUDE_SKILL_DIR}/scripts/video_edit.py" --project <projeto> --stage plan [--format landscape] [--fps 60] [--pacing fast] [--layout split]
```
Leia `EDIT_PLAN.md`. Ajuste `edit_plan.json` quando a heurística errar:
- Tempos em segundos da **saída**. `segments` são também a lista de cortes de áudio — mantenha `end-start == src_out-src_in`.
- Cada overlay tem `component`, `start`, `end`, `layer`, `position` (`anchor` ou `x`/`y` frações), `props`,
  `animation` e **`reason`**. Sem razão narrativa, não entra.
- **Enriqueça com elementos de software/produto quando a fala pedir** (o planner só insere o óbvio). Exemplo de overlay:
  `{"id": "ov_090", "component": "app_window", "start": 12.4, "end": 16.0, "layer": 30, "position": {"x": 0.47, "y": 0.4},
    "props": {"path": "<print.png>", "app": "Civil 3D", "title": "projeto.dwg", "zoom": [{"t": 0.9, "region": [0.4,0.3,0.9,0.7]}],
    "cutouts": [{"t": 1.8, "region": [0.58,0.45,0.82,0.62], "label": "bueiro", "scale": 1.7}]}, "reason": "fala cita o bueiro no Civil 3D"}`
  Catálogo completo em `references/components.md` (`list_components.py`); visual em `references/component_gallery*.jpg`.
- Para ideias sem componente pronto use `custom` (elementos + keyframes).
- Depois de mexer em overlays/transições: `generate_sfx_plan.py -p <projeto>` e `generate_captions.py -p <projeto>`.

### Passo 4 — GATE (usuário)
Apresente em poucas linhas: formato/fps, duração final (e quanto foi cortado), estrutura narrativa, cenas de motion,
B-roll, elementos de software/logos, transições principais, trilha e SFX. Pergunte:
**"Aprovar o plano antes de renderizar? 1. Sim, renderizar preview · 2. Não, quero ajustar"**.
Ajustes viram edições no plano (ou variantes) — nunca recomece do zero.

### Passo 5 — PREVIEW + REVISÃO (engine + você)
```bash
python "${CLAUDE_SKILL_DIR}/scripts/video_edit.py" --project <projeto> --stage preview
```
Gera `preview.mp4` (720p, 30 fps), `review/contact_sheet_preview.jpg`, `VALIDATION_preview.md`.
**Olhe o contact sheet** (e, se precisar, quadros específicos com `ffmpeg`/`read_frame_at`): texto legível e dentro da
safe zone, nada cobrindo olhos/boca, uma ideia principal por vez, elementos dentro do painel no layout split,
cenas coerentes com a fala, transições com função. Corrija no plano e renderize de novo se necessário.

### Passo 6 — FINAL + VALIDAÇÃO (engine)
```bash
python "${CLAUDE_SKILL_DIR}/scripts/video_edit.py" --project <projeto> --stage final [--gpu]
```
`final.mp4` (resolução cheia, H.264 High yuv420p BT.709, fps do plano, AAC 48 kHz, −14 LUFS / −1 dBTP) + `VALIDATION_high.md`.
A validação corrige sozinha o que puder (SFX, loudness, texto fora da safe zone → re-render). Reporte arquivo, duração e avisos.

### Passo 7 — LEGENDA DO POST E CAPA (ao entregar um vídeo para publicar)
Junto com o `final.mp4`, escreva a legenda do post, salve em `output/<projeto>/legenda_post.txt` e cole o texto na resposta:
- **1ª linha = gancho:** a mesma ideia do gancho do vídeo, em até ~125 caracteres. É o que aparece antes do "mais".
- **Corpo:** 2 a 5 parágrafos curtos com os pontos principais, **só com dados que estão no vídeo**; as fontes numa linha
  "Fontes: …" quando houver.
- **Pergunta para comentar:** a mesma do vídeo, se houver.
- **Créditos:** só quando o usuário indicar.
- **Hashtags:** até 5 no fim, em minúsculas e sem acento: 2 do assunto exato (ex.: `#drenagem #bueiro`), 2 da área
  (`#engenharia #rodovias`) e 1 ampla (`#obras`). Não invente hashtag que ninguém usa.
- **Limites:** até 2.200 caracteres e no máximo 3 emojis.

**Capa:** gere `output/<projeto>/capa.png`, 1080×1920, e mostre ao usuário: mesmo estilo do vídeo, título de 2 a 4 palavras
bem grande, o gancho em uma linha e **um** elemento visual que já aparece no vídeo. O que importa fica no centro, dentro do
recorte 3:4 (1080×1440) e 4:5 (1080×1350). Sem dado que não esteja no vídeo, sem foto de terceiros. Use um quadro do
`final.mp4` com o título por cima (Pillow) ou uma peça HyperFrames renderizada num quadro só.

## 2. Variantes (mesma análise, novo plano)
```bash
python "${CLAUDE_SKILL_DIR}/scripts/variant.py" -p <projeto> --preset aggressive --render preview
python "${CLAUDE_SKILL_DIR}/scripts/variant.py" -p <projeto> --preset landscape --set fps=60 --render final     # mesma edição em 16:9 a 60 fps
python "${CLAUDE_SKILL_DIR}/scripts/variant.py" -p <projeto> --name v_rapida --delta cuts=+30% --delta zoom=+20% --delta text=+15% --delta sfx=+10%
python "${CLAUDE_SKILL_DIR}/scripts/variant.py" -p <projeto> --name azul --set theme.colors.primary=#00B4FF
```
Presets: `aggressive`, `clean`, `institutional`, `calm`, `fast`, `high_retention`, `landscape`, `vertical`, `square`, `portrait`, `fps60`.
Saída em `output/<projeto>/variants/<nome>/`. Funciona igual para projetos de apresentação (replaneja do deck).

Linguagem natural → parâmetros: "cortes mais rápidos" → `--delta cuts=+30%`; "menos texto" → `--delta text=-30%`;
"sem música" → `--set music=false`; "legenda karaokê" → `--set caption_mode=karaoke_box`; "motion em cima e eu embaixo"
(ou lado a lado no 16:9) → `--set layout=split`; "começa com a frase forte" → `--set hook_strategy=cold_open`;
"troca o verde por laranja" → `--set theme.colors.primary=#FF8A00`; "versão para YouTube" → `--preset landscape`.

## 3. Modo APRESENTAÇÃO (projetos, alternativas, produtos)
Pedido típico: *"Faz um vídeo apresentando as alternativas de drenagem do km 142 com essas fotos, o print do Civil 3D e a planilha de custos."*
1. Leia/olhe os arquivos (fotos, prints, PDF, KMZ, planilhas) e **extraia só dados reais** (custos, prazos, vazões, critérios).
   Faltou um dado essencial (ex.: custo de uma alternativa)? Pergunte — nunca invente.
2. Escreva `output/<projeto>/deck.yaml` (modelo: `SKILL_DIR/examples/deck.example.yaml`). Cada cena: `type`, dados, `kicker`/`heading`
   opcionais e `say` (a fala). Narrativa recomendada: título → contexto/local → problema (números) → seção → alternativas →
   matriz de decisão → custos → cronograma → projeto (janela do software) → ferramentas → prós/contras da recomendada → frase-síntese → fim.
3. `python "${CLAUDE_SKILL_DIR}/scripts/present.py" <deck.yaml> --project <projeto> [--format vertical] [--fps 60]` → `EDIT_PLAN.md` → **gate** →
   `--stage preview` → revise o contact sheet → `--stage final --gpu`.

| type | mostra | campos principais |
|---|---|---|
| `title` | kicker digitado, título revelado por máscara, linha, subtítulo, palavra-marca d'água | kicker, title, subtitle, watermark, logo |
| `section` | número grande + barra + título do capítulo | number, title, subtitle |
| `media` | foto/render/vídeo em card 3D com reflexo (ou `frame: device:laptop`, `window`, `full`) | path, label, callouts |
| `device` | mockup de celular/notebook/monitor/tablet/navegador com a imagem ou vídeo na tela | kind, path, url |
| `window` | janela do programa com zoom, cursor, destaque e **recortes** | path, app, title, zoom, cutouts, cursor |
| `callouts` | imagem com pinos numerados e linhas até rótulos | path, items[{x, y, label, sub, t}] |
| `compare` | antes/depois com divisor animado | before, after, labels |
| `alternatives` | 2–4 cards virando em 3D; a recomendada acende com selo | items[{name, tag, bullets, metric, image}], recommend, recommend_at |
| `matrix` | matriz critérios × alternativas com barras, coluna vencedora e totais | options, criteria, scores, weights |
| `bars` | barras horizontais com valores contando (custos, prazos) | items[{label, value}], prefix, suffix, highlight |
| `kpis` | 2–4 números grandes contando | items[{value, suffix, label, color}] |
| `schedule` | cronograma (Gantt) com marcos | phases[{name, start, end}], unit, milestones, today |
| `pros_cons` | vantagens ✓ e pontos de atenção ✗ | pros, cons |
| `map` / `profile` / `layers` / `drawing` | traçado do KML/KMZ, perfil, camadas de pavimento, DXF | kml / stations / layers / path |
| `logos` | logos das ferramentas (linha, grade ou órbita) | items, layout, center |
| `terminal` | sessão de agente/terminal: prompt digitado, chamadas, tabela com tags, resultado | lines[{t, kind, text, cols, tags, chips}] |
| `steps` / `flow` | etapas numeradas / fluxograma | items |
| `statement` | frase cinética palavra a palavra sincronizada à fala | text, highlight, hero |
| `gallery` | carrossel 3D de fotos | items, labels |
| `end` | card final: @perfil, tagline, botão seguir | handle, subtitle, logo/avatar |
| `html` | peça HyperFrames (HTML + GSAP) como cena: template pronto, bloco do catálogo ou composição sua (§3b) | template / block / html, variables, config, crop |

- **Narração**: `narration: tts` (voz-guia local do Windows, para cronometrar e revisar) · `narration: minha_voz.wav`
  (o usuário grava lendo as falas `say`; roteiro e transcrição são alinhados globalmente e cada cena começa na sua primeira
  palavra) · `narration: none` (só música; duração pelo texto e cortes no beat).
  - **Gravação com tropeços** (vídeo do usuário lendo o roteiro): limpe a voz ANTES com
    `python "${CLAUDE_SKILL_DIR}/scripts/clean_narration.py" gravacao.MOV -o narracao.wav --remove INI:FIM[:tight] --scene-at T --tail 1.9`
    (pausas comprimidas, muletas e regravações cortadas em oclusões/silêncio) e escreva em `say` **o que foi realmente dito** — legendas e
    `"@palavra"` usam esse texto com o tempo da gravação (`align_script: true`, padrão), então palavras mal ouvidas pelo Whisper
    ("proteção" por "protensão") nunca chegam à tela.
  - **Não acelere a voz por padrão** — esticar o áudio deixa a voz robótica. Para encurtar, comprima pausas e corte frases. Se precisar mesmo: `--tempo 1.05` no máximo (atempo).
  - A cadeia de voz só reduz ruído se a gravação precisar (SNR medido < 30 dB, `afftdn` calibrado pelo ruído real); redução de
    ruído em gravação limpa "come" consoantes e também soa metálico. `audio.voice.denoise: auto | on | off` no plano.
  - Palavras que o Whisper começa dentro de uma pausa são encaixadas no início real da fala (medido no áudio). Se ainda assim
    um corte cair errado, fixe o início da cena com `at: 56.45`.
- **Sincronia com a fala**: qualquer tempo pode ser `"@palavra"` — ex.: `recommend_at: "@recomendada"`, `t: "@bueiro"` num recorte;
  `"@palavra#2"` = a 2ª vez que ela é dita na cena (mínimo 2 caracteres após o @: para "7,5%" use `"@75"`).
  A cena começa ~0,4 s antes da 1ª palavra e corta o fim da anterior: fixe `at:` = 1ª palavra − 0,2 s quando a cena anterior
  termina com um elemento importante.
- **Legendas**: `captions: true` (todas as cenas; `auto` pula cenas densas e `html`) · `highlight_terms: [protensão, "armadura negativa"]`
  acende esses termos na cor primária.
- Cenas `html` encadeadas: `start: -0.3` + `animation: {in: fade, in_dur: 0.3}` sobrepõem a peça nova à anterior (dissolve);
  para *match cut*, termine uma peça exatamente no enquadramento em que a próxima começa.
- Extras por cena: `extra: [{component, props, start, end, position}]` (tempos relativos à cena), `transition`, `background`, `ambient: false`.
- Dentro de `{ }` no YAML, ponha entre aspas textos com vírgula (`tag: "A · Ø 1,50 m"`).
- Ajuste por formato: chaves `vertical:` / `landscape:` / `square:` / `portrait:` dentro da cena valem só naquele formato
  (ex.: `vertical: {crop: [0.04, 0.2, 0.56, 0.8]}` num bloco 16:9 quando o mesmo roteiro sai em 9:16).

## 3b. HyperFrames — peças HTML + GSAP dentro do vídeo
A engine tem um segundo "pincel": o **HyperFrames** renderiza páginas HTML animadas (tipografia web, CSS 3D real, SVG, canvas,
WebGL/Three.js, blocos do catálogo dele) com fundo transparente, e a engine compõe essas peças como camadas. Use quando o
componente Python ficar aquém: abertura premium, logo montado por partículas, cards 3D de alternativas, código digitando,
gráfico, odômetro, lower third — ou uma cena inteira desenhada como página. Guia completo: `references/hyperframes.md`.
- Templates prontos (com as cores/fontes do tema): `title_reveal`, `kpi_odometer`, `lower_third`, `logo_sting`, `cards_3d`,
  `code_typing`, `bar_chart` (`python "${CLAUDE_SKILL_DIR}/scripts/hyperframes_preview.py" --list` mostra as variáveis).
- No plano: overlay `{"component": "hyperframes", "props": {"template": "...", "variables": {...}, "box": [w, h]?}}`.
  No roteiro: cena `type: html` (`template`/`html` + `variables`) ou `extra` com `component: hyperframes`.
- Composição nova: copie um template para `output/<projeto>/hf/<nome>.html`, mantenha o contrato (timeline GSAP pausada em
  `window.__timelines.main`, `#stage` no tamanho-base escalado por `{{S}}`, fundo sem pintar, **nada aleatório sem semente nem relógio**),
  revise com `hyperframes_preview.py <arquivo.html>` (olhe a folha) e só então coloque no plano com `"html": "<caminho>"`.
- **Blocos do catálogo** (208 prontos: camadas 3D, ficha técnica, gráficos, fluxograma, split-flap, modelo GLB girando, logo 3D,
  lower thirds…): `python "${CLAUDE_SKILL_DIR}/scripts/hf_blocks.py" catalog <palavras>` (offline; lista em `references/hyperframes_catalog.md`),
  `info <nome>` (variáveis e CONFIG), `preview <nome> --format <f> --var k=v` (folha). No plano: `"props": {"block": "<nome>",
  "variables"|"config"|"replace"|"css", "crop", "timing"}`; no roteiro: `type: html` + `block:`. **Instalar um bloco é download**
  (`hf_blocks.py add <nome>`: GitHub da HeyGen + módulos do jsDelivr) — peça permissão dizendo o quê/de onde/tamanho.
  Nunca deixe o conteúdo de exemplo do bloco no vídeo: só dados reais do usuário. Detalhes: seção "Blocos" de `references/hyperframes.md`.
- O render das peças acontece no `--stage preview/final` (cache por hash; o preview usa qualidade draft). Se o HyperFrames não estiver
  instalado, a engine avisa e pula as peças: `python "${CLAUDE_SKILL_DIR}/scripts/setup_hyperframes.py" --check` (instalar numa máquina nova
  envolve downloads — peça permissão ao usuário).
- Como pedir e revisar uma boa peça de motion: seção "Como pedir uma boa peça" de `references/hyperframes.md`.

## 3c. 3D externo e realista (modelos .glb/.gltf)
Quando a explicação pede o objeto real (um projeto do Revit/SketchUp/Blender/Civil 3D, uma peça, um equipamento), use o template
**`model_3d`** em vez de geometria desenhada à mão:
```yaml
- type: html
  template: model_3d
  alpha: false                    # cena cheia opaca (fundo do tema); true = sobre outra camada
  variables: {model: modelos/varanda.glb, look: realista, focus: "laje_balanco", highlight: "cabo_1,cabo_2",
              highlight_at: "@protensão", labels: "cabo_1|Cordoalha|2.0;ancoragem_1|Ancoragem ativa|2.8",
              section: "z:1:0.5", section_at: 1.0, az0: -35, az1: 20, el0: 24, el1: 16}
  say: ...
```
- `look: realista` — materiais PBR do arquivo, iluminação de estúdio (IBL) ou `env_image` (HDRI equiretangular JPG/PNG), sombras,
  ACES · `look: desenho` — mesma geometria na paleta do tema com arestas (combina com os desenhos 2D).
- `focus` enquadra nós pelo nome (vazio = modelo todo, cabe no 9:16) · `highlight` acende nós na cor primária · `labels` presos a
  nós · `section` = plano de corte animado (`eixo:de:até` em frações da caixa) · `animation` toca um clipe do arquivo, determinístico.
- Use **.glb** (tudo embutido). Nomeie peças no programa de origem (vira `focus`/`highlight`/`labels`). Unidades em metros.
- Modelo simples feito por código (laje, parede, cabos com perfil real): `engine/gltf_min.py` (`Scene().box/.tube/.save`) — exemplo
  em `examples/models/laje_balanco_protendida.glb`.
- Modelos de terceiros (Sketchfab, Poly Haven, fabricantes): só com licença compatível e **download com permissão do usuário**.
- O WebGL do `model_3d` dá qualidade de "render de produto" e renderiza rápido. Para **fotorrealismo de verdade** use a cena
  **`type: blender`** (Blender 4.5 LTS + Cycles na GPU/OptiX, instalado em `%LOCALAPPDATA%/Programs/video-edit/blender`):
```yaml
- type: blender
  model: modelos/varanda.glb
  look: fotoreal            # fotoreal (PBR + concreto/vidro/aço refinados) | clay (maquete branca)
  env: studio               # studio (luz de estúdio, papel do tema + sombra, com alfa) | sky (céu físico + sol, opaco)
  focus: laje_balanco
  highlight: "cabo_1,cabo_2"
  highlight_at: "@protensão"
  labels: "cabo_1|Cordoalha|2.0;ancoragem_1|Ancoragem ativa|2.8"   # rótulos seguem as peças (posições exportadas do Blender)
  section: "z:1:0.5"        # corte booleano animado; faces cortadas na cor de seção
  az0: -35
  az1: 20
  say: ...
```
  Custo de render (placa NVIDIA de desktop, referência): preview 16 amostras ~0,4 s/quadro em 720p; final 96 amostras ~2–4 s/quadro em 1080×1920
  (6 s de cena ≈ 6–12 min, em cache depois). Use em 1–2 planos-chave, não no vídeo inteiro. Componente no plano: `blender3d`.
  Instalação numa máquina nova (download com permissão): `python "${CLAUDE_SKILL_DIR}/scripts/setup_blender.py" --download 4.5.14`.

## 3d. Versão pixel art
Pedido tipo *"faz uma versão em 8 bits"*: mesma narração, dados e sincronia; composição **nativa em baixa resolução** e
ampliação sem suavização. No deck: `theme: {format: {width: 270, height: 480}}`; no render, variável de ambiente
`VIDEO_SKILL_PIXEL_UPSCALE=4` (compõe em 270×480 e codifica 1080×1920 em blocos 4×4). As cenas pixel art são peças HTML
em `<canvas>` escritas para o projeto (contrato em `references/hyperframes.md`).

## 4. Logos e marcas
- Ícones reais vêm do Simple Icons (CC0) em `SKILL_DIR/assets/logos/` — já baixados: Python, QGIS, AutoCAD, Autodesk, Excel, Power BI,
  Google Earth, ArcGIS, MATLAB, SketchUp, Blender, Jupyter, NumPy, GitHub, FFmpeg, After Effects, Claude, OpenAI, YouTube, Instagram.
- Ferramenta sem ícone público (Civil 3D, Revit, TQS…) vira **tile com sigla** na cor da marca ("C3D"), sem download.
- Para baixar outro ícone, **peça permissão ao usuário** e rode `python "${CLAUDE_SKILL_DIR}/scripts/fetch_logos.py" <nome> [...]`.
- Logo da empresa/cliente: o usuário coloca PNG/SVG em `assets/logos/<nome>.png` e você usa `<nome>` em `logos`, `app`, `logo`.

## 5. Perfis
- **TECH_MOTION** (default) — preto + verde neon, headline cinética, HUD, cards, dados.
- **ENGINEERING_TECH** (`engineering`) — blueprint, legendas karaokê, layout split (motion + engenheiro), vocabulário de engenharia.
- **ROAD_ENGINEERING** (`road_engineering`) — rodovias: KMZ → traçado, PDF/DXF → planta com zoom no termo falado, km, drenagem, talude, camadas.
- **CINEMATIC** · **CORPORATE** (institucional, azul, minimalista) · **HIGH_RETENTION** (word-pop, punch-ins, mais SFX).
Qualquer perfil × qualquer formato × 30/60 fps. Cores, fontes, tamanhos e tempos são tokens em `theme.yaml` / `templates/*.yaml`.

## 6. Princípios de direção (obrigatórios)
1. **NARRATIVA → INFORMAÇÃO → ÊNFASE → MOVIMENTO.** Toda animação reforça o que está sendo dito. Se não reforça, sai.
2. Hook nos primeiros 1–3 s: rosto + hero word/punch-in (ou cold open); na apresentação, título forte + dado-chave cedo.
3. Uma ideia principal por vez na tela; glow, grid e partículas são atmosfera, não conteúdo.
4. Ritmo vem da fala: cortes em pausas e mudanças de frase; jump cuts mascarados por mudança de enquadramento.
5. Transição tem função. Corte seco é o padrão na edição; na apresentação, transições por movimento entre cenas.
6. Vermelho só para negação/problema/déficit. Verde (primária) = ênfase/sucesso/recomendada.
7. SFX acompanham eventos que se movem; nunca em cada palavra.
8. **Nunca invente dados**, logos de clientes ou B-roll: números só se foram falados ou estão nos documentos/arquivos do usuário.
9. Safe zone: 9:16 (topo 11 %, base 21 %, direita 13 %, esquerda 6 %); 16:9 title-safe (5–9 %). Nada sobre olhos/boca.
10. Software real na tela (print, janela, recorte, logo) vale mais que ilustração genérica — use quando existir.

## 6b. Regras de quem já usou
1. **Avise antes de tirar conteúdo falado.** Tirar pausa e "é…" é limpeza; tirar uma frase é corte, e o usuário decide.
2. **Frase repetida: vale a última tomada completa.**
3. **Confira cada emenda transcrevendo o trecho isolado.** Com o contexto em volta, o Whisper completa a palavra cortada e
   esconde o defeito.
4. **Antes de entregar, transcreva o áudio do `final.mp4`** e compare com a legenda.
5. **Nada cobre o rosto e nenhum texto fica cortado na borda.**
6. **Vídeo de iPhone costuma ser HDR: confira a cor.** A engine converte HLG/PQ para SDR na leitura (precisa do filtro
   `zscale`, ver `doctor.py`); compare um quadro do preview com o original e olhe pele e céu.

## 7. Referências
- `references/visual_style.md` · `typography.md` · `motion_rules.md` · `editing_rules.md` · `sound_design.md`
- `references/edit_plan_spec.md` — schema do plano · `references/components.md` — catálogo e props
- `references/hyperframes.md` — peças HTML/GSAP: contrato, determinismo, templates, blocos do catálogo, como pedir uma boa peça
- `references/hyperframes_catalog.md` — os 208 blocos do catálogo HyperFrames por categoria (snapshot)
- `references/component_gallery.jpg` (9:16) e `component_gallery_landscape.jpg` (16:9) — `generate_motion.py --gallery [--format landscape]`

## 8. Solução de problemas
- Whisper: usa a GPU NVIDIA automaticamente (cuBLAS/cuDNN via pip); sem GPU cai para CPU int8. Modelo `auto` (padrão) = o melhor
  já baixado (large-v3-turbo > large-v3 > medium > small) — nunca baixa sozinho. Lista/tamanhos: `python "${CLAUDE_SKILL_DIR}/scripts/fetch_whisper.py" --list`;
  baixar (com permissão): `python "${CLAUDE_SKILL_DIR}/scripts/fetch_whisper.py" large-v3-turbo` (~1,6 GB, grátis, roda local; recomendado para PT-BR técnico).
- Vídeo de celular com cor lavada → é HDR; veja a linha `zscale` no `doctor.py`.
- Render lento → `--gpu` (NVENC), `--workers N`; o preview já é 720p/30 fps. 60 fps dobra o tempo do final.
- Símbolo virando quadrado → a engine usa fonte reserva automaticamente; confira em `doctor.py` se Inter/JetBrains Mono estão em `assets/fonts/`.
- Sem rosto detectado → layout split cai para full; ajuste `sources.main.reframe` (cx, cy) no plano.
