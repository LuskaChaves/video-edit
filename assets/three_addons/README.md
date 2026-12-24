# Add-ons do three.js (r184) para as peças 3D

Baixados do jsDelivr (`/npm/three@0.184.0/examples/jsm/...js/+esm`), licença MIT (three.js).
Cada arquivo é um bundle ESM que importa o three de `/npm/three@0.184.0/+esm`; o build da peça troca esse caminho pelo
`./<peça>.three.js` local e salva como `<peça>.<AddOn>.js` (o renderizador leva os arquivos `<peça>.*`).

| arquivo | para quê |
|---|---|
| EffectComposer, RenderPass, OutputPass | cadeia de pós-processamento (o OutputPass aplica tom e cor) |
| GTAOPass | oclusão de ambiente (sombra de contato): dá profundidade à cena 3D |
| UnrealBloomPass | brilho de luzes (cenas de cinema) |
| BokehPass | desfoque de lente (cenas de cinema) |
| HDRLoader | lê HDRI (luz e reflexo reais; ver ../hdri) |

Pegadinhas: o GTAO desenha objeto transparente como se fosse sólido — esconda a água no `_overrideVisibility`;
o método é `_overrideVisibility` (com sublinhado).
