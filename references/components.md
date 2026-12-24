# Catálogo de componentes de motion

Gerado por `scripts/list_components.py`. Cada componente é usado num overlay do `edit_plan.json`:

```json
{"id": "ov_100", "component": "<nome>", "start": 3.2, "end": 5.0, "layer": 30,
 "position": {"anchor": "middle"} | {"x": 0.47, "y": 0.4}, "scale": 1.0,
 "animation": {"in": "blur_sharp", "out": "fade", "in_dur": 0.34, "ease": "smooth"},
 "props": {...}, "reason": "por que este elemento existe"}
```

**Entradas** (`animation.in`): fade, rise, drop, slide_left, slide_right, scale, pop, blur_sharp, zoom_in/scale_blur, slam, wipe, none.  
**Saídas** (`animation.out`): fade, rise_out, fall, blur_out, scale_down, zoom_out, wipe, none.  
**Easings**: smooth (cubic-bezier .16,1,.3,1), swift, snappy, gentle, anticipate, expo_out, back_out, spring, … ou `cubic-bezier(a,b,c,d)`.  
**Camadas** sugeridas: 2–5 atmosfera (grid, partículas, glow) · 20–40 conteúdo · 42–45 acentos · 60 legendas · 80 HUD.

## text

### `hero_word` (aliases: big_text, hero)

Huge emphasis word: gradient, glow, depth extrusion, light streak; entrances scale_blur|slam|wipe|split|tracking|rise.

- entrada/saída padrão: `scale_blur` / `blur_out` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "", "sub": null, "sub_position": "below", "size": null, "font": "display", "upper": true, "gradient": true, "color_top": "text", "color_bottom": "primary", "color": "primary", "glow": null, "extrude": 0.05, "extrude_color": "primary_deep", "streak": true, "drift": 0.035, "max_width": 0.88, "tracking": null, "sub_color": "text", "sub_highlight": false}
```

### `kinetic_headline` (aliases: headline, kinetic_text)

Phrase kinetic typography synced to word timestamps; keywords colored + glowing; upcoming words ghosted.

- entrada/saída padrão: `blur_sharp` / `blur_out` · âncora padrão: `top` · texto (checado na safe zone)

```json
{"words": [], "text": null, "size": null, "font": "heading", "max_width": 0.94, "align": "center", "highlight_color": "primary", "color": "text", "ghost": true, "ghost_alpha": 0.16, "upper": false, "mode": "reveal", "box": false, "box_color": "primary", "box_text_color": "background", "line_height": null, "lead": 0.04, "word_dur": 0.34, "glow": 1.0, "keyword_pop": 1.08, "max_lines": 3, "shadow": true, "stroke": 0.0, "stroke_color": "#000000", "plate": null, "balance": false}
```

### `label` (aliases: hud_label, mono_label)

Small tracked monospace label (HUD typography), typed-on entrance.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `top_left` · texto (checado na safe zone)

```json
{"text": "", "size": null, "font": "mono", "color": "muted", "upper": true, "dot": false, "dot_color": "primary", "align": "center", "type_on": true}
```

### `light_sweep_text` (aliases: flare_reveal, sweep_text)

Text revealed left->right by a traveling flare with a neon light streak (opening move of the reference).

- entrada/saída padrão: `none` / `blur_out` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "", "size": null, "font": "body", "color": "text", "sweep_dur": 0.9, "flare_color": "primary", "upper": false, "line": true}
```

### `split_text` (aliases: letters)

Letters stagger in (rise + blur) — hero_word without depth/gradient by default.

- entrada/saída padrão: `split` / `blur_out` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "", "sub": null, "sub_position": "below", "size": 124.80000000000001, "font": "heading", "upper": true, "gradient": false, "color_top": "text", "color_bottom": "primary", "color": "text", "glow": null, "extrude": 0, "extrude_color": "primary_deep", "streak": false, "drift": 0.035, "max_width": 0.88, "tracking": null, "sub_color": "text", "sub_highlight": false}
```

### `text_pop` (aliases: chip_text, pop_text)

Short label that pops in (back-out), optionally on a chip/box background.

- entrada/saída padrão: `pop` / `scale_down` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "", "size": 58, "font": "heading", "color": "text", "highlight": false, "bg": null, "bg_color": "surface", "border": "primary", "upper": false, "glow": 0.7, "rotate": 0.0}
```

### `tracking_text` (aliases: cinematic_title)

Cinematic title whose letter-spacing collapses into place.

- entrada/saída padrão: `tracking` / `blur_out` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "", "sub": null, "sub_position": "below", "size": 96.0, "font": "heading", "upper": true, "gradient": false, "color_top": "text", "color_bottom": "primary", "color": "text", "glow": null, "extrude": 0, "extrude_color": "primary_deep", "streak": false, "drift": 0.035, "max_width": 0.88, "tracking": 0.08, "sub_color": "text", "sub_highlight": false}
```

### `typewriter` (aliases: type_text, typing)

Monospaced typing with blinking cursor; listed terms are typed in the highlight color.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "", "size": 40, "font": "mono", "color": "text", "highlight": [], "highlight_color": "primary", "cps": 26, "delay": 0.15, "prefix": "", "max_chars": 26, "cursor": true, "align": "left", "glow": 0.6}
```

## captions

### `captions` (aliases: subtitles)

Caption track container: instantiates one styled sub-component per phrase group.

- entrada/saída padrão: `none` / `none` · âncora padrão: `lower` · texto (checado na safe zone)

```json
{"groups": [], "mode": "kinetic_phrase", "size": 70, "y": null, "hold": 0.18, "upper": null}
```

## cards

### `before_after` (aliases: antes_depois, comparison)

ANTES (dim, negative accent) vs DEPOIS (lit, primary) stacked for 9:16, joined by an arrow.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"before": "Processo manual", "after": "Automatizado", "before_label": "ANTES", "after_label": "DEPOIS", "before_value": null, "after_value": null, "after_delay": 0.6, "w": 800, "h": 230}
```

### `card_row` (aliases: card_grid, loading_cards)

Grid of small cards loading one by one, with a 'CARREGADAS · n/N' style counter.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"items": [{"title": "tipografia", "glyph": "type"}, {"title": "grade", "glyph": "grid"}, {"title": "ritmo", "glyph": "bars"}, {"title": "easing", "glyph": "curve"}], "cols": 2, "card_w": 380, "card_h": 300, "gap": 30, "stagger": 0.45, "counter": "CARREGADAS", "accent": "primary", "times": null}
```

### `checklist` (aliases: checks)

Items whose checkboxes tick in sequence (check path drawn with glow).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"items": ["Item 1", "Item 2", "Item 3"], "times": null, "stagger": 0.5, "size": 50, "w": 820}
```

### `chip` (aliases: pill, tag)

Pill tag with optional status dot (tools, concepts, keywords).

- entrada/saída padrão: `pop` / `scale_down` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "", "size": 38, "accent": "primary", "dot": true, "filled": false, "font": "heading"}
```

### `code_block` (aliases: code, editor)

Editor panel: filename tab, line numbers, syntax colors, typed lines, current-line band.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"code": "def vazao(c, i, a):\n    return c * i * a / 360", "filename": "script.py", "w": 900, "size": 30, "cps": 40, "delay": 0.35, "max_lines": 12, "accent": "primary"}
```

### `cta` (aliases: call_to_action)

CTA: 'Comenta' + glowing KEYWORD + comment box typing it (variants: comment|follow|save|share).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"kind": "comment", "keyword": "MOTION", "line1": null, "line2": null, "accent": "primary"}
```

### `data_card` (aliases: kpi, stat)

Big number that counts up + label + optional sparkline and delta chip.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"value": 0, "prefix": "", "suffix": "", "decimals": null, "label": "", "spark": null, "delta": null, "w": 700, "h": 360, "accent": "primary", "count_dur": 1.1, "value_size": 150, "card": true}
```

### `hud_card` (aliases: card, info_card)

Glass card with mono label, title/body, index and glowing border.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"label": "", "title": "", "body": "", "index": null, "w": 760, "h": null, "accent": "primary", "title_size": 58, "body_size": 34, "align": "left", "tilt": 0.0}
```

### `media_card` (aliases: broll_card, image_card, media)

Image or video inside a glass card (B-roll as picture-in-frame, photos, screenshots), optional tilt/label.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle`

```json
{"source": null, "path": null, "src_in": 0.0, "w": 860, "h": null, "radius": 26, "tilt": 0.0, "label": null, "accent": "primary", "ken_burns": 0.06, "fit": "cover"}
```

### `prompt_box` (aliases: chat_input, prompt)

Prompt/chat input: glowing pill, typed text with highlighted terms, send-button pulse at the end.

- entrada/saída padrão: `scale` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "descreva o que você quer", "highlight": [], "w": 900, "size": 36, "cps": 24, "delay": 0.3, "placeholder": "", "accent": "primary"}
```

### `steps` (aliases: enumeration, step_list)

Numbered steps 01/02/03 appearing in sequence; the current step is lit, past steps dimmed.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"items": ["Etapa 1", "Etapa 2", "Etapa 3"], "times": null, "title": null, "w": 820, "row_h": 150, "gap": 26, "accent": "primary", "stagger": 0.45, "size": 52}
```

## counters

### `arc_gauge` (aliases: arc, gauge)

Large glowing semicircle arc sweeping open (frames a statement underneath).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"radius": 0.42, "width": 8, "color": "primary", "sweep_dur": 1.1, "start": 180, "end": 360}
```

### `bar_chart` (aliases: bars, chart)

Bars growing in sequence with values and labels (highlight one bar).

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"values": [30, 55, 80], "labels": ["A", "B", "C"], "highlight": null, "w": 820, "h": 520, "color": "primary", "stagger": 0.18, "suffix": ""}
```

### `circular_progress` (aliases: progress_ring, ring)

Ring that fills with tick marks and a center readout (countdown/count/percent).

- entrada/saída padrão: `scale` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"value": 100, "radius": 170, "width": 14, "color": "primary", "fill_dur": 1.4, "center": "percent", "suffix": "%", "label": null, "max": 100}
```

### `counter` (aliases: count_up, number)

Animated number count-up with prefix/suffix and optional label (pt-BR number formatting).

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"value": 100, "from": 0, "prefix": "", "suffix": "", "decimals": null, "label": null, "size": 180, "color": "primary", "count_dur": 1.0, "ease": "expo_out"}
```

### `progress_bar` (aliases: bar, progress)

Bar filling to `value` (0-100) with % readout and a glowing head.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"value": 100, "label": "", "w": 820, "h": 22, "color": "primary", "fill_dur": 1.2, "show_value": true}
```

### `timer` (aliases: clock, time_meter)

Clock face with a fast sweeping hand and elapsed readout — visualizes 'demora / horas / tempo'.

- entrada/saída padrão: `scale` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"radius": 190, "label": "TEMPO", "from": 0, "to": 8, "unit": "h", "color": "warning", "spin": 4.0, "count_dur": 1.6}
```

## arrows

### `arrow` (aliases: path_arrow)

Arrow drawn as a trim path with a riding head; straight, curved or polyline.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"points": null, "from": [0.3, 0.5], "to": [0.7, 0.5], "bend": 0.0, "color": "primary", "width": 5, "head": 26, "draw_dur": 0.55, "pulse": true, "dashed": false, "glow": 1.0}
```

### `connector` (aliases: link)

Line between points with node dots; elbow routing optional.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"from": [0.3, 0.4], "to": [0.7, 0.6], "elbow": false, "color": "primary", "width": 3, "dots": true, "draw_dur": 0.45}
```

### `flow` (aliases: pipeline, process)

Process diagram: glass-card nodes appear in sequence, linked by lines with traveling pulses.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"nodes": [{"label": "pedido"}, {"label": "código"}, {"label": "render"}], "direction": "auto", "node_w": 300, "node_h": 120, "gap": 70, "stagger": 0.35, "active_times": null, "color": "primary", "size": 40}
```

### `neon_line` (aliases: light_line)

Neon line that draws on, then carries a traveling light pulse.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"from": [0.08, 0.5], "to": [0.92, 0.5], "color": "primary", "width": 3, "draw_dur": 0.6, "pulse_period": 1.2, "alpha": 0.8}
```

### `trend_arrow` (aliases: trend)

Big up/down arrow + label ('TEMPO ↑'); green for gain, red for problem/cost.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"direction": "up", "label": "TEMPO", "value": null, "color": null, "length": 360, "width": 16, "size": 64}
```

## highlights

### `box_highlight` (aliases: box, highlight_box)

Rounded rectangle traced as a trim path around a region; optional tint and corner nodes.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"rect": null, "color": "primary", "width": 4, "radius": 18, "pad": 14, "fill": 0.08, "nodes": true, "draw_dur": 0.5, "dashed": false}
```

### `bracket_focus` (aliases: brackets, focus_brackets)

Corner brackets that converge onto a region (camera-focus feel).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"rect": null, "color": "text", "width": 4, "arm": 0.22, "converge": 0.45, "pulse": true}
```

### `circle_highlight` (aliases: ellipse_highlight)

Hand-drawn ellipse around the region (trim path overshooting its start).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"rect": null, "color": "primary", "width": 5, "draw_dur": 0.6, "tilt": -6.0}
```

### `marker` (aliases: marker_highlight, text_highlight)

Translucent marker bar sweeping behind the region (sits under text).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"rect": null, "color": "primary", "alpha": 0.28, "draw_dur": 0.32, "skew": 0.0}
```

### `strike` (aliases: cross_out, strikethrough)

Negation mark: red X (style='x') or strike-through ('line'), with a glitch jolt on impact.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"rect": null, "style": "x", "color": "negative", "width": 6, "draw_dur": 0.28}
```

### `underline` (aliases: underline_highlight)

Neon underline drawn left to right under a region.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"rect": null, "color": "primary", "width": 6, "offset": 10, "draw_dur": 0.35}
```

## hud

### `chapter_bar` (aliases: chapters)

Chapter progress strip: segmented bar + 'NN / TT · NAME' (explainer structure).

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `top` · texto (checado na safe zone)

```json
{"chapters": [], "width": 0.86, "color": "primary"}
```

### `data_readout` (aliases: readout)

Stacked monospace 'KEY · value' lines; numeric values tick up to their target.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"lines": [["MODELO", "tech-motion"], ["FPS", 30], ["FRAMES", 1800]], "size": 24, "align": "left", "key_color": "muted", "value_color": "primary", "stagger": 0.12}
```

### `hud_frame` (aliases: hud)

Corner marks + scene id + REC timecode + context/metric labels; re-labels per scene.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"scene": null, "context": "", "metric": "", "chapter": null, "scenes": [], "label": "MOTION", "timecode": true, "corners": true, "opacity": 0.72, "inset": 0.0, "color": "muted", "accent": "primary", "timecode_offset": 0.0}
```

### `radar` (aliases: radar_sweep)

Radar sweep with fading wedge and blips.

- entrada/saída padrão: `scale` / `fade` · âncora padrão: `middle`

```json
{"radius": 240, "speed": 120.0, "blips": 5, "color": "primary"}
```

### `sine_wave` (aliases: signal, wave)

Flowing sine/signal lines (frequency, flow, water level) — layered, phase-shifted, glowing.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"w": 0.9, "amp": 0.03, "cycles": 2.5, "lines": 3, "speed": 1.2, "color": "primary"}
```

### `target` (aliases: crosshair, reticle)

Concentric rings + rotating dashed ring + ticks + focus brackets + coordinates (reference 'detalhe' scene).

- entrada/saída padrão: `scale` / `fade` · âncora padrão: `middle`

```json
{"radius": 260, "label": "1 PX", "coords": true, "rings": 3, "color": "primary", "rotate": 18.0, "ticks": 24, "brackets": true, "core": true}
```

### `waveform` (aliases: audio_wave, voice_wave)

Audio-style waveform bars (voice / signal), with a playhead and optional live 'speaking' energy.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"bars": 56, "w": 0.86, "h": 0.09, "color": "primary", "playhead": true, "label": null, "speed": 1.0}
```

## grid

### `dot_grid` (aliases: dots)

Dot lattice with a radial brightness ripple traveling outward.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"step": 54, "radius": 2.2, "color": "primary", "alpha": 0.5, "region": [0.05, 0.3, 0.95, 0.7], "ripple_speed": 600.0}
```

### `grid` (aliases: blueprint_grid, tech_grid)

Flat technical grid with major/minor lines, radial fade and center-out reveal.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"step": 90, "major_every": 4, "color": "grid", "alpha": 0.55, "region": null, "drift": 8.0, "fade_radius": 0.75}
```

### `perspective_grid` (aliases: floor_grid, grid_floor)

3D floor plane receding to a horizon; horizontal lines scroll toward the camera.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"horizon": 0.62, "lines": 22, "rows": 16, "speed": 0.35, "color": "primary", "alpha": 0.35, "spread": 2.6}
```

### `scan_line` (aliases: scan, scanner)

Horizontal scanner sweeping a region with glowing edge and fading trail.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"region": [0.0, 0.15, 1.0, 0.85], "duration": 1.4, "color": "primary", "loops": 1, "trail": 0.12, "direction": "down"}
```

## glow

### `glow_orb` (aliases: glow, orb)

Soft breathing radial glow; additive light behind content.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"radius": 420, "color": "primary", "intensity": 0.35, "breathe": 0.08, "speed": 1.2}
```

### `lens_flare` (aliases: flare)

Flare core + anamorphic streak with a quick bloom-in and slow decay.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"size": 46, "color": "primary", "peak": 0.25, "intensity": 1.0, "streak": 7.0}
```

### `light_rays` (aliases: god_rays, rays)

Rotating radial light rays behind a point.

- entrada/saída padrão: `scale` / `fade` · âncora padrão: `middle`

```json
{"radius": 620, "rays": 18, "color": "primary", "intensity": 0.5, "speed": 6.0, "width": 0.35}
```

### `light_sweep` (aliases: sheen)

Diagonal light band crossing a region once (premium sheen over cards/titles).

- entrada/saída padrão: `none` / `none` · âncora padrão: `middle`

```json
{"region": [0.0, 0.0, 1.0, 1.0], "angle": 20.0, "width": 0.16, "color": "text", "intensity": 0.35, "duration": 0.9}
```

### `spotlight` (aliases: focus)

Darken (and optionally blur) everything outside a soft focus area that can move.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"shape": "circle", "rect": null, "radius": 0.22, "darkness": 0.72, "feather": 0.08, "blur": 0.0, "keys": null}
```

## particles

### `data_rain`

Very subtle falling monospace glyph columns (texture for 'dados / código' scenes).

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"columns": 16, "alpha": 0.18, "speed": 260.0, "chars": "01<>{}=+*#/", "size": 26}
```

### `diamond_field` (aliases: keyframe_field)

Hundreds of keyframe diamonds popping in progressively, optional live counter.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"count": 220, "region": [0.08, 0.36, 0.92, 0.66], "color": "primary", "size": 11, "fill_dur": 1.8, "rows": 12, "counter": "keyframes na tela"}
```

### `particle_field` (aliases: dust, particles)

Drifting glowing dots with parallax depth; subtle atmosphere for motion scenes.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"count": 70, "color": "primary", "speed": 18.0, "size": 3.0, "alpha": 0.6, "region": [0, 0, 1, 1], "direction": -90.0}
```

### `sparks` (aliases: burst)

One-shot spark burst from a point (decays in ~0.6 s).

- entrada/saída padrão: `none` / `none` · âncora padrão: `middle`

```json
{"count": 26, "color": "primary", "spread": 360.0, "power": 420.0, "life": 0.7}
```

### `warp_lines` (aliases: hyperspace, speed_lines)

Radial speed lines streaming outward from a center (impact / CTA energy).

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"count": 90, "color": "primary", "speed": 1.6, "alpha": 0.55, "inner": 0.08, "region": null}
```

## screen

### `cursor` (aliases: pointer)

Standalone pointer gliding through waypoints (frame fractions) with click ripples.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"points": [[0.3, 0.6], [0.6, 0.45]], "times": null, "clicks": [], "accent": "primary"}
```

### `screen_focus` (aliases: screen, screenshot, ui_focus)

Screenshot/recording/PDF page panel with scripted zoom, highlight, spotlight, cursor, click, typing, scroll.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle`

```json
{"source": null, "path": null, "actions": [], "w": 0.9, "h": 0.5, "radius": 24, "accent": "primary", "frame": true, "bg_dim": 0.0, "fill": "fit", "invert": false, "page": 0}
```

## ui

### `app_icons` (aliases: app_icon, logo_grid, logo_orbit, logo_row, logos, tool_icons)

App/company logos as icon tiles (row | grid | orbit) popping in with labels; one can be highlighted.

- entrada/saída padrão: `pop` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"items": [], "name": null, "size": 150, "gap": 42, "layout": "row", "labels": true, "style": "glass", "stagger": 0.11, "highlight": null, "highlight_t": 0.9, "cols": null, "title": null, "label_size": 26, "orbit_radius": 330, "center": null, "float": true, "connectors": true}
```

### `app_window` (aliases: program, screen_window, software, ui_window, window)

Desktop app window with a screenshot/video/PDF: 3D swing-in, zoom-to-region, cursor/click, highlights, cutouts.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"path": null, "source": null, "src_in": 0.0, "page": 0, "title": "", "app": null, "chrome": "mac", "w": null, "aspect": null, "tilt": [5, -12], "tilt_in": true, "float": true, "zoom": [], "cutouts": [], "cursor": [], "highlight": [], "accent": "primary", "dim_on_cutout": 0.45, "reflection": false, "content_fit": "cover"}
```

### `chat_poll` (aliases: chat_bubble, comment_bubble, comments, poll, question_bubble)

Chat bubble with typed question + answer pills (one gets picked), or a stack of comment bubbles.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"question": "você sabia dessa?", "options": [], "select": null, "select_t": 1.8, "light": true, "comments": [], "w": 760, "cps": 30, "stagger": 0.16}
```

### `device` (aliases: browser, laptop, mockup, monitor, phone, tablet)

Phone / tablet / laptop / monitor / browser mockup with an image or video on screen; 3D tilt-in and float.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"kind": null, "path": null, "source": null, "src_in": 0.0, "page": 0, "w": null, "tilt": [6, -16], "tilt_in": true, "float": true, "reflection": true, "url": "seu-projeto.com", "color": "dark", "content_x": 0.5, "content_y": 0.5}
```

### `end_card` (aliases: follow_card, outro, profile_card)

Closing card: logo/avatar, @handle, tagline and a pulsing follow button (with a click).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"handle": "@seu.perfil", "subtitle": "ENGENHARIA · DADOS · IA", "button": "seguir", "logo": null, "avatar": null, "handle_size": 84, "click_t": 1.6}
```

### `file_chip` (aliases: drag_drop, file, file_drop, upload)

A file pill (name + meta, colored extension badge) flies into a dashed drop zone that flashes and confirms.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"name": "video.mp4", "meta": null, "from": null, "to": null, "drop_box": true, "label": "SOLTE AQUI", "t_drop": 0.9, "box_w": 620, "box_h": 260}
```

### `keyframe_track` (aliases: graph_editor, keyframes, timeline_tracks)

Timeline tracks with diamond keyframes popping in and a playhead that lights them as it passes.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"tracks": [{"label": "aparece", "keys": [0.2, 0.55]}, {"label": "move", "keys": [0.35, 0.7]}, {"label": "duração", "keys": [0.5, 0.9]}], "w": null, "row_h": 92, "play_t": 0.5, "play_dur": null}
```

### `logo_reveal` (aliases: brand_reveal, intro_logo, logo_hero)

Converging burst -> logo scales in with glow and rotating rays -> name + tagline; optional orbiting tiles.

- entrada/saída padrão: `none` / `blur_out` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"name": "claude", "path": null, "title": null, "subtitle": null, "size": 300, "style": "bare", "burst": true, "rays": true, "orbit": [], "title_size": 96, "logo_t": 0.45}
```

### `stamp` (aliases: rubber_stamp, seal)

Rubber stamp slammed onto the scene ("APROVADO", "ANONIMIZADO") with ink texture and a small shake.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"text": "APROVADO", "color": "primary", "angle": -11, "size": 64}
```

### `terminal` (aliases: agent_terminal, claude_code, cli, console)

Agent/terminal session panel: typed prompts, tool calls, tree output, tag tables, chips, question, progress.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"title": "agente · ~/projeto", "header": null, "lines": [], "w": null, "h": null, "font_size": 25, "cps": 38, "input": true, "accent": "primary", "radius": 26, "chrome": "mac"}
```

### `thumb_strip` (aliases: filmstrip, frame_strip, frames)

Row of frames from a video (or a list of images) with labels; a highlight scans across them.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"source": "main", "path": null, "times": null, "n": 6, "images": [], "labels": [], "w": null, "title": null, "scan": true, "stagger": 0.09, "aspect": null}
```

## showcase

### `bar_compare` (aliases: cost_bars, hbars, horizontal_bars, ranking)

Horizontal bars growing with counting values (cost, time, volume); the highlighted/best one is lit.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"items": [], "prefix": "", "suffix": "", "decimals": null, "highlight": "min", "max": null, "title": null, "stagger": 0.2, "w": null, "accent": "primary", "best_label": "MENOR"}
```

### `callouts` (aliases: annotations, feature_callouts, hotspots, pins)

Image with numbered hotspots; leader lines draw out to labelled cards on the sides (feature callouts).

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"path": null, "source": null, "page": 0, "items": [], "w": null, "aspect": null, "stagger": 0.45, "start": 0.5, "accent": "primary", "label_w": 330, "radius": 22, "box": null}
```

### `carousel` (aliases: coverflow, gallery, slideshow_3d)

Coverflow gallery: the center image faces the camera, neighbours turn away in 3D; advances every `interval`.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"items": [], "labels": [], "interval": 1.6, "w": null, "aspect": 1.3333333333333333, "radius": 22, "accent": "primary"}
```

### `compare_slider` (aliases: before_after_slider, slider_compare, wipe_compare)

Before/after images in one card with an animated divider handle sweeping across.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"before": null, "after": null, "labels": ["ANTES", "DEPOIS"], "w": null, "aspect": null, "keys": [[0.0, 0.92], [0.7, 0.12], [1.6, 0.78], [2.4, 0.5]], "radius": 24, "accent": "primary", "before_filter": null}
```

### `comparison_table` (aliases: criteria_table, decision_matrix, matrix, scorecard)

Criteria x alternatives matrix: header drops, rows reveal, bars/dots fill, the winner column glows, totals count.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"options": [], "criteria": [], "scores": [], "max": 5, "display": "bars", "winner": null, "totals": true, "title": null, "row_stagger": 0.32, "w": null, "accent": "primary", "weights": null}
```

### `gantt` (aliases: cronograma, roadmap, schedule, timeline_bars)

Schedule: phases as bars growing on a time axis; milestones as diamonds; optional 'today' marker.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"phases": [], "unit": "mês", "total": null, "title": null, "today": null, "milestones": [], "w": null, "stagger": 0.22, "accent": "primary", "tick_every": null}
```

### `kpi_row` (aliases: kpis, metrics, stats_row)

2-4 KPI cards counting up (value, prefix/suffix, label).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"items": [], "stagger": 0.15, "count_dur": 1.2, "accent": "primary", "card": true, "cols": null}
```

### `media_showcase` (aliases: hero_media, product_shot, render_card, showcase)

Image/video as a floating 3D card: swing-in, idle drift, ken burns, glow behind and a floor reflection.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle`

```json
{"path": null, "source": null, "src_in": 0.0, "page": 0, "w": null, "aspect": null, "tilt": [4, -9], "enter": "swing", "float": true, "reflection": true, "radius": 26, "accent": "primary", "border": true, "ken_burns": 0.07, "label": null, "glow": 0.5, "focus": [0.5, 0.5]}
```

### `option_cards` (aliases: alternatives, options, plans, solutions)

2-4 alternatives as cards (image, name, bullets, metric) flipping in; the recommended one lights up.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"items": [], "winner": null, "winner_t": null, "badge": "RECOMENDADA", "layout": "auto", "stagger": 0.18, "accent": "primary", "card_w": null}
```

### `pros_cons` (aliases: advantages, pros_and_cons, vantagens)

Advantages / disadvantages columns; items pop in with check / cross icons.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"title": null, "pros": [], "cons": [], "labels": ["VANTAGENS", "PONTOS DE ATENÇÃO"], "stagger": 0.22, "w": null}
```

### `scene_heading` (aliases: heading, slide_title)

Small slide header: mono kicker (typed) + heading revealed from a mask + short accent line.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"kicker": null, "text": null, "align": "left", "size": 62, "accent": "primary"}
```

### `section_title` (aliases: chapter, chapter_title, section)

Chapter opener: large number, accent bar growing, title + subtitle sliding out of a mask.

- entrada/saída padrão: `none` / `blur_out` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"number": "01", "title": "", "subtitle": null, "accent": "primary", "size": null}
```

### `title_card` (aliases: headline_card, opener, title)

Kicker label, title lines revealed from a mask, accent line, subtitle; optional logo and watermark word.

- entrada/saída padrão: `none` / `blur_out` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"kicker": null, "title": "", "subtitle": null, "logo": null, "align": "center", "size": null, "line": true, "watermark": null, "accent": "primary", "max_lines": 3}
```

## hyperframes_clip

### `hyperframes` (aliases: hf, html, html_clip, hyperframes_clip)

HTML/GSAP composition rendered by HyperFrames (transparent MOV) composited as a layer.

- entrada/saída padrão: `none` / `none` · âncora padrão: `middle`

```json
{"template": null, "html": null, "block": null, "variables": {}, "alpha": null, "box": null, "_file": null, "_size": null, "_skip": false}
```

## engineering

### `callout` (aliases: annotation, leader)

Pulsing point + elbow leader line + label chip (annotate photos, drawings, sections).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"point": [0.5, 0.5], "label_at": null, "text": "SARJETA", "accent": "primary", "size": 34}
```

### `dxf_plot` (aliases: cad_plot, drawing)

DXF linework drawn progressively as neon strokes, fitted into a panel.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"path": null, "layers": null, "w": 0.9, "h": 0.42, "draw_dur": 2.2, "accent": "primary", "width": 1.6, "max_polylines": 4000}
```

### `flow_arrows` (aliases: direction_arrows, flow_path)

Marching dashes with arrowheads along a polyline (water flow, traffic direction).

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle`

```json
{"points": [[0.2, 0.5], [0.8, 0.5]], "color": "info", "width": 6, "speed": 0.5, "dash": 0.06, "heads": 3, "label": null}
```

### `km_marker` (aliases: highway_marker, km)

Highway shield (e.g. BR-000) + KM readout + direction arrow, dropped in like a map pin.

- entrada/saída padrão: `drop` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"road": "BR-000", "km": "142+300", "direction": null, "label": null, "accent": "primary"}
```

### `layer_stack` (aliases: camadas, pavement_layers)

Pavement/soil layers as stacked slabs dropping in, with names and thicknesses.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"layers": [{"name": "Revestimento"}, {"name": "Base"}, {"name": "Sub-base"}, {"name": "Subleito"}], "w": 560, "slab_h": 70, "depth": 120, "stagger": 0.2, "accent": "primary"}
```

### `map_route` (aliases: route, traçado)

Route drawn from a KML/KMZ (or coordinates) with traveling head, km ticks and placemark pins.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"kml": null, "coords": null, "points": null, "w": 0.9, "h": 0.42, "draw_dur": 2.0, "km_ticks": true, "accent": "primary", "start_label": null, "end_label": null}
```

### `profile_chart` (aliases: longitudinal_profile, perfil)

Longitudinal profile: terreno vs greide with cut/fill shading, revealed by a scan line.

- entrada/saída padrão: `fade` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"stations": null, "terrain": null, "grade": null, "w": 0.9, "h": 0.28, "reveal": 1.6, "labels": true, "accent": "primary", "unit": "m"}
```

### `road_section` (aliases: cross_section, secao_transversal)

Road cross-section with pavement layers, sarjeta, talude, optional bueiro and animated water flow.

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"w": 0.9, "h": 0.3, "layers": [{"name": "revestimento"}, {"name": "base"}, {"name": "sub-base"}], "crossfall": "2%", "drainage": true, "bueiro": false, "labels": true, "talude": "1:1,5", "water": "info", "accent": "primary", "build": 1.2}
```

### `spec_table` (aliases: ficha_tecnica, tech_table)

Technical spec rows (key | value) inside a glass card, rows typed in sequence.

- entrada/saída padrão: `rise` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"title": null, "rows": [["Dispositivo", "Sarjeta"], ["Declividade", "2%"]], "w": 860, "stagger": 0.18, "highlight": null, "accent": "primary"}
```

## scene

### `custom` (aliases: scene_dsl)

Declarative elements + keyframes authored in the edit plan (bespoke animations).

- entrada/saída padrão: `none` / `fade` · âncora padrão: `middle` · texto (checado na safe zone)

```json
{"elements": []}
```
