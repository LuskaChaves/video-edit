# Regras de edição (cortes, ritmo, gancho, narrativa, transições, B-roll)

## Cortes guiados pela fala (nunca "a cada X segundos")
1. **Unidade = palavra** com timestamp (Whisper). Palavras consecutivas formam *chunks* enquanto o intervalo
   ≤ `max_gap` do nível de ritmo; padding de entrada `pad`, de saída `pad × 1.4` (evita cortar consoantes finais).
2. Saem automaticamente: **vícios** (é…, ãh, hum; frases que são só vício), **retakes** (frase quase idêntica
   repetida em < 2,5 s, ou recomeço dentro da frase: "isso reduziu o tempo em, isso reduziu o tempo em 90 %"),
   pausas acima de `max_gap`.
3. `--target 60`: remove frases de menor ênfase (explicação/exemplo/contexto) até caber.
4. Sem transcrição: cortes por VAD (energia) — o vídeo ainda é editado.
5. Áudio: crossfade de 12 ms somente nas descontinuidades (jump cuts).

## Shots e jump cuts
- Fronteiras de shot = jump cuts reais + inícios de frase + bordas de cenas/B-roll (encaixadas no jump cut
  mais próximo, ±0,6 s, para não sobrar fatia de 0,1 s).
- Shot mínimo/máximo por nível (`min_shot`/`max_shot`); shots longos são divididos **na palavra de ênfase**.
- Todo jump cut muda o nível de enquadramento (1.00 ↔ 1.09 ↔ 1.17): o corte vira "punch cut".

## Níveis de ritmo (`pacing.levels`)
| nível | max_gap | shot | punch | motion | texto | SFX | transições | zoom |
|---|---|---|---|---|---|---|---|---|
| calm | 0.50 s | 1.8–6.0 s | 25 % | 28 % | ×0.70 | ×0.55 | ×0.40 | ×0.7 |
| normal | 0.28 s | 1.1–3.6 s | 50 % | 45 % | ×1.00 | ×1.00 | ×0.60 | ×1.0 |
| fast | 0.17 s | 0.8–2.4 s | 70 % | 55 % | ×1.15 | ×1.20 | ×0.80 | ×1.15 |
| aggressive | 0.10 s | 0.6–1.6 s | 90 % | 62 % | ×1.30 | ×1.40 | ×1.00 | ×1.3 |
Multiplicadores do usuário (`cut_intensity`, `zoom_intensity`, `text_density`, `sfx_density`,
`motion_density`, `transition_intensity`) aplicam-se por cima.

## Gancho (0–3 s)
- Abrir no rosto + punch-in na palavra-chave + hero word da palavra de maior ênfase (acima da cabeça).
- Candidatos a gancho são pontuados (pergunta, palavra de impacto, número, "você", 1,2–4 s, posição).
  Se o melhor não for a 1ª frase, o plano sugere **cold open** (`--hook cold_open` move a frase para o início).
- Nada de B-roll nos primeiros 2 s de talking head.

## Estrutura narrativa
Papéis por frase: HOOK → CONTEXT → PROBLEM → EXPLANATION → EXAMPLE → PROOF → RESULT → CTA.
Mudança de papel é o lugar natural de uma transição; dentro do mesmo papel, corte seco.

## Transições — função antes de forma
| de → para | transição | por quê |
|---|---|---|
| gancho → corpo | `zoom_blur` | "entrando" no assunto |
| contexto → problema | `whip` | virada lateral |
| problema → explicação | `light_sweep` | revelação |
| explicação → exemplo | `whip` | próximo item |
| exemplo → prova | `mask_wipe` | comparação |
| prova → resultado | `light_sweep` | revelação do ganho |
| → motion scene | `light_sweep` | troca de plano de realidade |
| motion → footage | `zoom_blur` | volta ao apresentador |
| → B-roll | `directional_blur` | corte de cobertura com energia |
| → CTA | `iris` | foco |
| separador de capítulo | `tape_wipe` (fita diagonal com palavra-chave) | quebra forte |
| impacto (agressivo) | `flash`, `glitch` | acento |
Limites: `max_per_10s` (2,5) e espaçamento mínimo (calm 4 s · normal 2,2 s · fast 1,4 s · aggressive 0,9 s).
Duração ≤ 80 % do shot mais curto. Transições usam *handles* (frames além do corte) — sem frame congelado.

## B-roll
1. `assets_index.json` indexa cada arquivo (duração, resolução, FPS, qualidade = resolução+nitidez+exposição,
   tags do nome/pasta, `.txt` lateral, `content`/`scene`/`objects` preenchidos pelo Claude ao ver `assets_sheet.jpg`).
2. Match = interseção de termos da frase (keywords + palavras de ênfase) com tags/conteúdo, ponderado pela qualidade.
   **Score < 1 → não usa** (motion graphics no lugar). Nunca inventar cobertura.
3. Duração 1,6–4 s, a partir de ~20 % do clipe; Ken Burns em fotos; slow push em vídeo.
4. Telas/PDF/plantas viram `screen_focus` numa motion scene (zoom + destaque), não B-roll cheio.

## Duração e formato de entrega
9:16 1080×1920, 30 fps, H.264 High (CRF 17–18, maxrate 12–14 Mb/s, GOP 2 s), yuv420p BT.709, AAC 48 kHz
256–320 kb/s, `+faststart`. Preview 720×1280 (CRF 24). 15–90 s é a faixa ideal para Reels.
