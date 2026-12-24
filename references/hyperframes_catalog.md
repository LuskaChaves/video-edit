# Catálogo de blocos HyperFrames (snapshot)

Gerado por `python scripts/hf_blocks.py md` a partir de `hyperframes/catalog.json` (208 blocos do registro github.com/heygen-com/hyperframes, Apache-2.0).
Instalar = download (pergunte ao usuário): `python scripts/hf_blocks.py add <nome>`. Variáveis e chaves do CONFIG aparecem em `hf_blocks.py info <nome>` depois de instalado.

Escolha pelo conteúdo FALADO/dos arquivos do usuário — blocos com dados de exemplo (gráficos, mapas dos EUA etc.)
só entram com os dados reais via variables/config/replace ou fork. Nunca deixe o texto de exemplo no vídeo.

## Dados, gráficos e mapas

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `ai-answer-rank` | 1080x1080 | 9 | Is your brand in the AI answer? A question types into a chat card, the assistant answers with a ranked list of three picks, then re-ranks: the promote… |
| `bar-chart-race` | 1920x1080 | 12 | Ranked bars grow and overtake each other as a time series advances, with the axis rescaling as values climb and the accent handing over to whoever lea… |
| `data-chart` | 1920x1080 | 15 | Animated bar + line chart with staggered reveal, NYT-style typography, and value labels |
| `hw-pipeline` | 1920x1080 | 7 | Wobbled boxes with handwritten labels joined by curved connectors, drawing on in sequence from a node list |
| `mk-line-graph` | 1920x1080 | 7 | One or two SVG series draw on with dots popping and value labels riding the draw front; dim baseline axis, x-labels, color-dot legend |
| `mk-progress-stat` | 1920x1080 | 7 | Big-numeral statistic with count-up, label, thin progress track filling to value/max, and caption; light and dark schemes |
| `mk-specs-list` | 1920x1080 | 8 | Left-aligned specs/traits checklist over footage or a board: rows slide in staggered with an accent underline sweep; light and dark schemes |
| `nyc-paris-flight` | 1920x1080 | 6 | Apple-style realistic map animation with a plane flying from New York to Paris, marker circle, landing pop, and sound effects. |
| `oscilloscope-trace` | 1920x1080 | 6 | CRT oscilloscope beam sweeping a waveform across a 10x8 graticule, with closed-form phosphor persistence: the tail decays as exp(-age/tau) and brighte… |
| `spain-map` | 1920x1080 | 12 | Animated Spain choropleth by autonomous community with staggered reveals and gradient legend — D3 conic conformal projection |
| `us-map` | 1920x1080 | 12 | Animated US choropleth map with staggered state reveals, value labels, and gradient legend — pure inline SVG with GSAP |
| `us-map-bubble` | 1920x1080 | 12 | Animated US bubble map with proportional city markers, value callouts, and connection lines — composable with us-map |
| `us-map-flow` | 1920x1080 | 12 | Animated connection arcs between US cities over a base map — composable origin-destination flow visualization |
| `us-map-hex` | 1920x1080 | 10 | Animated hexagonal tile grid map — each state as an equal-weight hex with data fill and abbreviation label |
| `week-in-merges` | 1080x1350 | 16 | Each author's avatar bounces across their row at a speed set by how many pull requests they merged |
| `world-map` | 1920x1080 | 14 | Animated world choropleth with country-by-country reveal, tooltip labels, and rotating globe inset — D3 Natural Earth projection |

## Diagramas e processos

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `exploded-stack` | 1920x1080 | 5 | Isometric layer plates explode apart with a label beside each layer, hold, then collapse back into one stack. Built for architecture and system diagra… |
| `flowchart` | 1920x1080 | 12 | Animated decision tree with SVG connectors, sticky-note nodes, cursor interaction, and typing correction |
| `flowchart-vertical` | 1440x2560 | 12 | Portrait animated decision tree with SVG connectors, sticky-note nodes, cursor interaction, and typing correction |

## Títulos e tipografia

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `canopy-part-title` | 1920x1080 | 12 | Leaves sweep through the frame and part to reveal the headline. |
| `carousel-text-circle-1` | 1920x1080 | 5 | A headline mask-reveals word by word while a circle carousel converges from off-frame and threads the line, collapses to centre, hard-cuts to a second… |
| `carousel-text-circle-2` | 1920x1080 | 5 | A headline mask-reveals word by word while a circle carousel converges from off-frame and threads the line, collapses to centre, hard-cuts to a second… |
| `carousel-text-circle-3` | 1920x1080 | 5 | A headline mask-reveals word by word while a circle carousel converges from off-frame and threads the line, collapses to centre, hard-cuts to a second… |
| `carousel-text-circle-4` | 1920x1080 | 5 | A headline mask-reveals word by word while a circle carousel converges from off-frame and threads the line, collapses to centre, hard-cuts to a second… |
| `carousel-text-circle-5` | 1920x1080 | 5 | A headline mask-reveals word by word while a circle carousel converges from off-frame and threads the line, collapses to centre, hard-cuts to a second… |
| `code-slice-hero` | 1920x1080 | 8 | A tiled headline surface flips cell by cell under a sweeping depth field to reveal the rear headline. |
| `extruded-logo` | 1920x1080 | 5 | Beveled 3D letters flip up one by one, the word swings so light runs across the bevels, then settles for a readable hold. Chrome, gold or matte. |
| `glass-hero` | 1920x1080 | 5 | A solid glass object rises in front of a giant headline and keeps turning, so the type bends and splits into colour through it. |
| `glass-shard-title` | 1920x1080 | 12.16 | Glass shards fly in through fog and tile themselves into the headline. |
| `hw-frame` | 1920x1080 | 8 | Media in a hand-drawn border with corner doodles and a handwritten caption; the unit tilts slightly and boils (images inside the block; keep live foot… |
| `hw-path-text` | 1920x1080 | 6 | Handwriting flowing along any SVG path with a per-character reveal; the path is the only geometry input |
| `hw-scribble-transition` | 1920x1080 | 2.2 | Overlay transition: scribble bands accumulate to cover the frame with a solid backstop, the host cuts beneath, and the scribble clears |
| `hw-text-cloud` | 1920x1080 | 6 | Hand-drawn speech bubble with a positionable tail: outline draws on, paper fill fades in, handwritten text types per character; boils |
| `hw-title` | 1920x1080 | 6 | Handwritten display text with a scalar-driven word-by-word highlight sweep and a seeded squiggle underline sized to the text; boils |
| `hw-write-title` | 1920x1080 | 6 | True glyph write-on: filled Caveat letterforms revealed by baked per-glyph centerline strokes traced in real stroke order with a curvature-adaptive pe… |
| `mk-callout-highlight` | 1920x1080 | 8 | A sentence whose word-by-word emphasis is driven by a single scalar — tween it to sync the highlight with a voiceover |
| `mk-clone-wall-transition` | 1920x1080 | 2.4 | Overlay transition: a tiled word wall covers the frame, inverts via difference blending, and clears — hard-cut the content beneath while covered |
| `split-flap-board` | 1920x1080 | 3.5 | Solari-style departure board: every cell walks its drum forward through the intervening characters of a fixed alphabet until it lands on its target, s… |
| `vfx-text-cursor` | 1920x1080 | 8 | Dramatic text reveal with cursor glow, chromatic shadow rays, and directional lighting on a black stage. Canvas-based shader post-processing with spec… |
| `weight-wave` | 1920x1080 | 6 | A crest of thickness travels along a headline: each character swells from light to black and leans forward as the wave passes, driven by the wght and … |
| `wireframe-portal-title` | 1920x1080 | 8 | A wireframe portal bursts open, the title comes through, then its letters swap into a second phrase. |
| `yt-prism-title` | 1920x1080 | 6 | Display title on a transparent root: blur-focus entrance, red/blue fringe that settles then breathes, perspective bow, slow scale drift |

## Lower thirds, overlays e social

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `camcorder-hud` | 1920x1080 | 4 | Responsive REC, battery, editable date placeholder, and timeline-driven counter overlay for creator-camera and camcorder treatments |
| `freeze-frame-dressing` | 1920x1080 | 4 | Timeline-driven paper, tape, and flash dressing for a freeze-frame or background-removed subject |
| `instagram-follow` | 1080x1920 | 4.5 | Animated Instagram follow overlay with profile card and follow button |
| `lower-third-bild` | 1920x1080 | 8 | News-style lower third with tight-fit text boxes: white headline bar with red drop-shadow, red sub-line with white drop-shadow. |
| `lt-accent-underline` | 1920x1080 | 4.8 | Cardless lower third for footage overlay: name rises, an accent rule draws left-to-right, role fades in; text-shadowed for legibility |
| `lt-bold-block` | 1920x1080 | 4.8 | High-energy podcast lower third: solid dark block wipes in, uppercase name slams up, accent tag pops |
| `lt-clean-bar` | 1920x1080 | 4.8 | Minimal white-card lower third for podcasts/interviews: accent tab, name + role, clip-wipe entrance |
| `lt-color-block` | 1920x1080 | 4.8 | High-energy lower third: bold accent-color block slides in with overshoot, condensed name + mono role |
| `lt-dark-card` | 1920x1080 | 4.8 | Charcoal card lower third for bright footage: name, drawn accent underline, role; slide-up entrance |
| `lt-kicker-name` | 1920x1080 | 4.8 | Cardless lower third with an accent eyebrow/kicker tag, heavy name, and a drawn baseline; for footage |
| `lt-mask-reveal` | 1920x1080 | 4.8 | Cardless lower third: an accent sweep crosses and clip-path-reveals a heavy name, role fades up; for footage |
| `lt-neon-border` | 1920x1080 | 4.8 | Two arcs of light travel the edge of a rounded panel and snap corner to corner, trailing a soft three-layer bloom. A lower third for a name and role. |
| `lt-side-rule` | 1920x1080 | 4.8 | Cardless lower third with a vertical accent bar; condensed display name + mono role, text-shadowed for footage |
| `lt-soft-pill` | 1920x1080 | 4.8 | Rounded white pill lower third for podcasts/interviews: status dot, name + role, scale-pop entrance |
| `lt-stack-bars` | 1920x1080 | 4.8 | Two stacked bars: a dark name bar wipes from the left, an accent role bar wipes from the right |
| `macos-notification` | 1920x1080 | 5 | Animated macOS-style notification banner with app icon and message |
| `news-ticker` | 1920x1080 | 7 | Premium broadcast-style lower-third ticker with live label, headline ribbon, and scrolling news crawl. |
| `notification-cascade` | 1080x1920 | 14 | Phone notifications land one after another and stack up the screen, each banner pushing the pile down as it arrives, before the whole stack lifts away… |
| `organic-light-leak-overlay` | 1920x1080 | 4 | Finite CSS light-leak overlay for memory beats and motivated transitions |
| `reddit-post` | 1920x1080 | 5 | Animated Reddit post card overlay with upvotes and comments |
| `slack-notification-ad` | 1080x1920 | 12 | A portrait lock screen fills with escalating Slack video requests before HeyGen delivers the payoff |
| `snow` | 1920x1080 | 6 | Seek-safe falling-snow overlay: sparse or dense flakes drift down with size, speed and opacity correlated per flake for depth, radial-masked so the fr… |
| `spotify-card` | 1080x1920 | 5 | Animated Spotify now-playing card with album art and progress bar |
| `starfield` | 1920x1080 | 6 | Seek-safe night-sky overlay: sparse or dense stars in three size tiers that twinkle and drift in two parallax layers, radial-masked to keep the frame … |
| `thread-message-stack` | 1920x1080 | 8 | A source-owned editable conversation stack with arbitrary incoming and outgoing messages |
| `tiktok-follow` | 1080x1920 | 4.5 | Animated TikTok follow overlay with profile card and follow button |
| `x-post` | 1920x1080 | 5 | Animated X/Twitter post card overlay with engagement metrics |
| `yt-comment-card` | 1920x1080 | 8 | Social comments typing on over footage: avatar pop, username and time, per-character typewriter, likes row; image avatars or initials chips |
| `yt-lower-third` | 1920x1080 | 4.5 | Animated YouTube subscribe lower third with avatar and channel info |

## Código e software

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `ai-chat-reveal` | 1080x1920 | 19.3333 | A question is typed on a rising keyboard, sent, and answered by an AI that streams its reply word by word on a measured token rhythm - thinking dot, u… |
| `app-showcase` | 1920x1080 | 5.5 | Fitness app product showcase with three floating smartphone screens |
| `chatgpt-exchange` | 1080x1920 | 14.9 | A portrait ChatGPT-style exchange types and sends a prompt, streams an answer, assembles a comparison table, and scrolls back through the result |
| `claude-exchange` | 1080x1920 | 21.4 | A portrait Claude-style exchange types a prompt, works through search and reasoning steps, then streams a detailed answer with citations and actions |
| `code-3d-extrude` | 1920x1080 | 8 | Syntax-highlighted code on a lit, beveled 3D slab that rotates through real space and settles to a readable rest — true WebGL depth and lighting, not … |
| `code-diff` | 1920x1080 | 6 | An edit shown as a colored diff — removed lines collapse in red, added lines expand in green. |
| `code-highlight` | 1920x1080 | 5 | A highlight band sweeps across a target line while the surrounding context dims — draws the eye to one line. |
| `code-morph` | 1920x1080 | 7 | One snippet transforms into another — tokens glide between positions, leavers fade out, enterers fade in. Shiki Magic Move re-driven as a paused GSAP … |
| `code-particle-assemble` | 1920x1080 | 8 | Thousands of GPU points scatter through space and fly to the exact glyph pixels of the code, resolving into readable syntax-highlighted text — a parti… |
| `code-scroll` | 1920x1080 | 6 | The camera scrolls a long file to bring a target line to center and spotlights it — for walking through real modules. |
| `code-shader-dissolve` | 1920x1080 | 7 | The code compiles into existence: a GPU fragment shader resolves it out of seeded noise with a chromatic dissolve front and edge glow, then holds cris… |
| `code-snippet-apple-terminal-pro` | 1920x1080 | 12 | Apple Terminal Pro profile: black background with grey text and lime green cursor, per-character typing animation of a shell session. |
| `code-snippet-dark-2026` | 1920x1080 | 11 | VS Code workbench with per-character typing animation in the Dark 2026 theme. Full editor chrome with activity bar, sidebar, tabs, terminal, and statu… |
| `code-snippet-dark-modern` | 1920x1080 | 11 | VS Code workbench with per-character typing animation in the Dark Modern theme. Full editor chrome with activity bar, sidebar, tabs, terminal, and sta… |
| `code-typing` | 1920x1080 | 5 | Token-streamed typing reveal with a caret that tracks the frontier — deterministic, no CSS animation. |
| `message-thread-reveal` | 1080x1920 | 25.7667 | A full text conversation plays out on a phone - bubbles popping in, typing indicators, a shared link card, emoji, delivered receipts - with the whole … |
| `notes-reveal` | 1080x1920 | 24.85 | A personal note is typed character by character in a notes app - caret riding every letter, the page scrolling up on measured settle curves as each li… |
| `share-sheet-carousel` | 1080x1920 | 7.2333 | A share sheet springs up from the bottom of the phone and cycles previews inside its card on a fast cut rhythm while the blurred ground swaps behind i… |
| `vpn-youtube-spot` | 1920x1080 | 7 | Snappy Apple-style YouTube insert showing a phone finding and installing a friendly VPN app with sound effects. |

## 3D, objetos e produto

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `camera-dolly-zoom` | 1920x1080 | 4 | Camera tracks toward or away from the subject while the field of view changes the opposite way, so the subject holds its frame size while the backgrou… |
| `carousel-orbit-1` | 1920x1080 | 6 | Image cards on a spinning 3D Fibonacci sphere, billboarded to the camera, sized by camera distance (Orbit style 1); 24 image slots. |
| `carousel-orbit-2` | 1920x1080 | 6 | Image cards on a spinning 3D Fibonacci sphere, billboarded to the camera, sized by camera distance (Orbit style 2); 24 image slots. |
| `carousel-orbit-3` | 1920x1080 | 6 | Image cards on a spinning 3D Fibonacci sphere, billboarded to the camera, sized by camera distance (Orbit style 3); 24 image slots. |
| `carousel-orbit-4` | 1920x1080 | 6 | Image cards on a spinning 3D Fibonacci sphere, billboarded to the camera, sized by camera distance (Orbit style 4); 24 image slots. |
| `carousel-orbit-5` | 1920x1080 | 6 | Image cards on a spinning 3D Fibonacci sphere, billboarded to the camera, sized by camera distance (Orbit style 5); 24 image slots. |
| `carousel-vision-1` | 1920x1080 | 6 | A ring of large image cards tilted into a row under a 3D camera, each card turning toward the centre (Vision style 1); 12 image slots. |
| `carousel-vision-2` | 1920x1080 | 6 | A ring of large image cards tilted into a row under a 3D camera, each card turning toward the centre (Vision style 2); 12 image slots. |
| `carousel-vision-3` | 1920x1080 | 6 | A ring of large image cards tilted into a row under a 3D camera, each card turning toward the centre (Vision style 3); 12 image slots. |
| `carousel-vision-4` | 1920x1080 | 6 | A ring of large image cards tilted into a row under a 3D camera, each card turning toward the centre (Vision style 4); 12 image slots. |
| `carousel-vision-5` | 1920x1080 | 6 | A ring of large image cards tilted into a row under a 3D camera, each card turning toward the centre (Vision style 5); 12 image slots. |
| `cosmic-orb` | 1920x1080 | 10 | An iridescent soap-bubble planet: a slowly spinning sphere of nebula bands, dust lanes and twinkling stars wrapped in a refracting glass limb with chr… |
| `cuboid-carousel` | 1920x1080 | 6.67 | A chain of bevelled cuboids rides a travelling wave as a content carousel. |
| `frost-sequence-camera-orbit` | 1920x1080 | 22.5 | An orbiting camera follows an ice logo as it breaks apart, reforms into two text moments, and fades. |
| `gallery-tunnel` | 1920x1080 | 12 | An infinite corridor of panels: a square tunnel receding to a vanishing point, its floor, ceiling and walls tiled with saturated colour slabs and call… |
| `goo` | 1920x1080 | 2 | A glossy green liquid ball whose surface bulges and ripples like wet goo, centred on black. A WebGPU shader from the Shaders library (shaders.com, MIT… |
| `gooey-split` | 1920x1080 | 4.7 | A dot splits into a three-dot menu with a gooey metaball neck, spins into a swirl mark under directional shutter motion blur, then breaks back into th… |
| `halftone-field` | 1920x1080 | 10 | A full-bleed halftone light field: a grid of dots whose size and colour track a slow flowing simplex-noise field, so broad bands of light sweep across… |
| `ios26-liquid-glass` | 1920x1080 | 15 | 3D iPhone with a normal iOS 26 home screen, liquid glass app icons, shader wallpaper, dock, and fluid glass notifications that drop from the status ar… |
| `logo-outro` | 1920x1080 | 6 | Cinematic logo reveal with piece-by-piece assembly, glow bloom, tagline fade-in, and URL pill |
| `macos-tahoe-liquid-glass` | 1920x1080 | 15 | 3D MacBook with a macOS Tahoe-style desktop, glass menu bar, Finder window, dock, and cinematic device camera move. |
| `orbit-card` | 1920x1080 | 10 | A single feature card orbits a dot sphere on approved Blender camera motion. |
| `product-turntable` | 1920x1080 | 6 | A product turns a full revolution on a studio plinth in a seamless loop. Drop in a GLB or glTF model, or keep the built-in drink can with your own lab… |
| `rack-focus` | 1920x1080 | 6 | A focus pull with real aperture bokeh: the focal plane travels from a near subject to a far one, so one resolves as the other blows into hard-edged po… |
| `spiral-galaxy` | 1920x1080 | 10 | A spiral galaxy seen from outside, turning with real differential rotation: inner stars orbit faster than outer ones, so the arms wind up over the sho… |
| `ui-3d-reveal` | 1920x1080 | 13 | Perspective 3D reveal animation for UI elements |
| `vfx-iphone-device` | 1920x1080 | 15 | Real GLTF iPhone 15 Pro Max and MacBook Pro models with live HTML-in-Canvas screen content, morphing glass lens, product review camera choreography, a… |
| `vfx-liquid-background` | 1920x1080 | 12 | Organic liquid simulation with vertex displacement on a subdivided plane. HTML content floats above rippling fluid surface with real-time wave dynamic… |
| `vfx-liquid-glass` | 1920x1080 | 20 | VFX composition block |
| `vfx-magnetic` | 1920x1080 | 15 | VFX composition block |
| `vfx-portal` | 1920x1080 | 10 | VFX composition block |
| `vfx-shatter` | 1920x1080 | 12 | VFX composition block |
| `yt-logo-intro` | 1920x1080 | 6 | Logo stamp pops on a lined board, a kicker line gives way to the title with an accent arrow chip; seeded line distortion |

## Galerias e carrosséis

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `carousel-circle-1` | 1920x1080 | 6 | Image cards ride a circle with a size gradient by depth angle, sweeping in fast-slow-fast swings (Circle style 1); 12 image slots. |
| `carousel-circle-2` | 1920x1080 | 6 | Image cards ride a circle with a size gradient by depth angle, sweeping in fast-slow-fast swings (Circle style 2); 12 image slots. |
| `carousel-circle-3` | 1920x1080 | 6 | Image cards ride a circle with a size gradient by depth angle, sweeping in fast-slow-fast swings (Circle style 3); 12 image slots. |
| `carousel-circle-4` | 1920x1080 | 6 | Image cards ride a circle with a size gradient by depth angle, sweeping in fast-slow-fast swings (Circle style 4); 12 image slots. |
| `carousel-circle-5` | 1920x1080 | 6 | Image cards ride a circle with a size gradient by depth angle, sweeping in fast-slow-fast swings (Circle style 5); 12 image slots. |
| `carousel-path-1` | 1920x1080 | 6 | Image cards ride an open bezier path (arc, V, diagonal, wave, S-curve) with depth scaling and tangent rotation (Path style 1); 24 image slots. |
| `carousel-path-2` | 1920x1080 | 6 | Image cards ride an open bezier path (arc, V, diagonal, wave, S-curve) with depth scaling and tangent rotation (Path style 2); 12 image slots. |
| `carousel-path-3` | 1920x1080 | 6 | Image cards ride an open bezier path (arc, V, diagonal, wave, S-curve) with depth scaling and tangent rotation (Path style 3); 12 image slots. |
| `carousel-path-4` | 1920x1080 | 6 | Image cards ride an open bezier path (arc, V, diagonal, wave, S-curve) with depth scaling and tangent rotation (Path style 4); 24 image slots. |
| `carousel-path-5` | 1920x1080 | 6 | Image cards ride an open bezier path (arc, V, diagonal, wave, S-curve) with depth scaling and tangent rotation (Path style 5); 24 image slots. |

## Transições

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `beat-freeze-cut` | 1920x1080 | 6 | A beat-driven speed ramp, freeze-frame hit, and hard-cut sequence for music-led promos and montages. |
| `chromatic-radial-split` | 1920x1080 | 4 | Shader transition with chromatic aberration radial split |
| `cinematic-zoom` | 1920x1080 | 4 | Shader transition with dramatic zoom blur |
| `cross-warp-morph` | 1920x1080 | 4 | Shader transition with cross-warped morphing |
| `domain-warp-dissolve` | 1920x1080 | 4 | Shader transition with fractal noise domain warping |
| `flash-through-white` | 1920x1080 | 4 | Shader transition with white flash crossfade |
| `glitch` | 1920x1080 | 4 | Shader transition with digital glitch artifacts |
| `gravitational-lens` | 1920x1080 | 4 | Shader transition with gravitational lensing distortion |
| `light-leak` | 1920x1080 | 4 | Shader transition with cinematic light leak overlay |
| `ridged-burn` | 1920x1080 | 4 | Shader transition with ridged turbulence burn effect |
| `ripple-waves` | 1920x1080 | 4 | Shader transition with concentric ripple wave distortion |
| `sdf-iris` | 1920x1080 | 4 | Shader transition with signed distance field iris reveal |
| `swirl-vortex` | 1920x1080 | 4 | Shader transition with swirling vortex distortion |
| `thermal-distortion` | 1920x1080 | 4 | Shader transition with heat haze thermal distortion |
| `transitions-3d` | 1920x1080 | 11 | Showcase of 3D perspective flip and rotate transitions |
| `transitions-blur` | 1920x1080 | 20 | Showcase of blur-based transitions between scenes |
| `transitions-cover` | 1920x1080 | 21 | Showcase of cover/uncover slide transitions |
| `transitions-destruction` | 1920x1080 | 14 | Showcase of destructive break-apart transitions |
| `transitions-dissolve` | 1920x1080 | 24 | Showcase of dissolve and fade transitions |
| `transitions-distortion` | 1920x1080 | 21 | Showcase of warp and distortion transitions |
| `transitions-grid` | 1920x1080 | 11 | Showcase of grid-based tile transitions |
| `transitions-light` | 1920x1080 | 21 | Showcase of light-based glow and flash transitions |
| `transitions-mechanical` | 1920x1080 | 15 | Showcase of mechanical shutter and iris transitions |
| `transitions-other` | 1920x1080 | 20 | Showcase of miscellaneous creative transitions |
| `transitions-push` | 1920x1080 | 24 | Showcase of push and slide transitions |
| `transitions-radial` | 1920x1080 | 20 | Showcase of radial wipe and reveal transitions |
| `transitions-scale` | 1920x1080 | 15 | Showcase of scale and zoom transitions |
| `whip-pan` | 1920x1080 | 4 | Shader transition simulating a fast camera whip pan |

## Fundos, shaders e texturas

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `aurora` | 1920x1080 | 2 | Green and violet aurora curtains ripple across a night sky. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `blob` | 1920x1080 | 2 | A soft coral and pink blob with a warm highlight slowly changes shape on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `chrome-orb` | 1920x1080 | 2 | A mirror-chrome orb reflects a bright studio light, on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `color-wheel` | 1920x1080 | 2 | A wide gradient slides slowly through the colours of the rainbow. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `falling-lines` | 1920x1080 | 2 | White lines fall down the frame at varied speeds, each fading into a trail. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `flowing-gradient` | 1920x1080 | 2 | Bands of orange and violet flow across the frame in a smooth gradient. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `fractal-noise` | 1920x1080 | 2 | Soft grey fractal noise drifts across the frame like slow clouds. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `frost` | 1920x1080 | 2 | A frozen blue orb with frost creeping in from its edge, on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `gabor-noise` | 1920x1080 | 2 | Grey streaky noise drifts across the frame like a moving fingerprint. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `godrays` | 1920x1080 | 2 | Rays of light fan out from a corner and drift across a deep blue field. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `heatmap` | 1920x1080 | 2 | Thermal colours flow through a glowing orb, on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `hologram` | 1920x1080 | 2 | A pale blue holographic orb with scan rings and flicker, on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `holographic` | 1920x1080 | 2 | An iridescent foil orb with a shifting rainbow sheen, centred on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `lens-flare` | 1920x1080 | 2 | A camera lens flare: a bright star burst and a faint rainbow halo that slowly shimmer on black. A WebGPU shader from the Shaders library (shaders.com,… |
| `light-edge` | 1920x1080 | 2 | Purple and cyan light races around the edge of an orb on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `liquid-glass-notification` | 1920x1080 | 8 | Frosted glass notification cards floating over an aurora shader background |
| `liquid-glass-widgets` | 1920x1080 | 8 | Frosted glass stat cards, showcase panel and pill chips over an aurora shader background |
| `liquid-metal` | 1920x1080 | 2 | A chrome sphere ripples and flows like molten metal on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `marble` | 1920x1080 | 2 | Ink-dark veins wind through white in a marbled pattern that slowly shifts. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `mesh-gradient` | 1920x1080 | 2 | Soft coral, orange and violet fields blend and drift in a mesh gradient. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `mk-background` | 1920x1080 | 10 | Procedural soft-blob gradient backdrop in a minimalist presentation style: two radial blobs drifting over a base color, with an animatable rounded-car… |
| `nebula` | 1920x1080 | 2 | A small world of pink and blue gas swirls inside a sphere on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `obsidian` | 1920x1080 | 2 | A dark glass orb catches pink and cyan iridescent light on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `plasma` | 1920x1080 | 2 | Deep violet plasma folds and churns across the whole frame. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `plastic` | 1920x1080 | 2 | A glossy white plastic orb with soft studio reflections, on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `prism` | 1920x1080 | 2 | A white beam of light splits into a slowly turning rainbow. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `ripples` | 1920x1080 | 2 | Concentric rings ripple outward from the centre, white on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `sine-wave` | 1920x1080 | 2 | A glowing white sine wave travels across a black frame. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `spiral` | 1920x1080 | 2 | A bold black and white spiral turns in the frame. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `strands` | 1920x1080 | 2 | Thin ribbons of pink and blue light weave across a black field. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `stripes` | 1920x1080 | 2 | Bold black and white diagonal stripes slide across the frame. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `sun-burst` | 1920x1080 | 2 | Cream and black rays fan out from the centre and slowly turn. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `swirl` | 1920x1080 | 2 | Orange and blue color fields swirl and flow into each other across the whole frame. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `thin-film` | 1920x1080 | 2 | An orb's rim shimmers with soap-bubble iridescence on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `vfx-anamorphic-flare` | 1920x1080 | 10 | A drifting field of bright points, each one throwing the long horizontal blue-violet streak a real anamorphic cinema lens produces. Built from the mea… |
| `voronoi` | 1920x1080 | 2 | Magenta cells with glowing blue centres shift and reshape across the frame. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `water` | 1920x1080 | 2 | A sphere of wind-rippled water reflecting a blue sky, on black. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `waveform` | 1920x1080 | 2 | Equalizer bars in a blue to pink gradient pulse across the middle of the frame, like an audio visualizer. A WebGPU shader from the Shaders library (sh… |
| `worley-noise` | 1920x1080 | 2 | A field of drifting cells, light at their centres and dark at their edges. A WebGPU shader from the Shaders library (shaders.com, MIT). |
| `yt-lcd-background` | 1920x1080 | 10 | Textured paper board: scanlines with slow drift, optional pixel grid, static grain, and display text with a blur-focus entrance and chromatic-fringe t… |

## Outros

| bloco | tamanho | s | o que faz |
|---|---|---|---|
| `apple-money-count` | 1920x1080 | 5 | Apple-style finance counter that counts from $0 to $10,000, flashes green, and bursts money icons with sound. |
| `blue-sweater-intro-video` | 1920x1080 | 12 | Warm AI creator intro sequence that resolves into an X follow card for @_blue_sweater_. |
| `cinemagraph` | 1920x1080 | 10 | A still photograph with one living region: the frame is frozen while a single feathered window keeps moving - here, steam rising over a cup - drawn fr |
| `heygen-avatar-promo-card` | 1080x1920 | 10 | A portrait HeyGen offer card pairs a moving avatar mosaic with bold promotional typography and a branded callout |
| `lottie-character-walk` | 1920x1080 | 7.5 | A jointed flat character walks in on planted feet, stops and points at a card; the body acting is a Lottie file and the stage is GSAP. |
| `mk-placeholder-grid` | 1920x1080 | 8 | N-up rounded-corner media grid (2-up, 3-up, 4-up, 3x2, hero plus two): per-cell inside-scale framing, staggered box-in entrance, slow settle |
| `yt-vertical-fill` | 1920x1080 | 8 | Portrait media filling a widescreen frame via blurred-scale, mirror, or copy side fills; grid texture and foreground contrast lift (images inside the  |
