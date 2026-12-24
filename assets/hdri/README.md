# HDRIs (Poly Haven, CC0 — uso livre, sem atribuição obrigatória)

Baixados de https://polyhaven.com (1k, .hdr):
- `studio_small_09_1k.hdr` — estúdio pequeno, luz suave (diagramas, produto);
- `kloofendal_48d_partly_cloudy_puresky_1k.hdr` — céu parcialmente nublado (externas).

Use como `scene.environment` (PMREMGenerator.fromEquirectangular) para reflexo e luz ambiente realistas.
O build copia para `hf/<peça>.<nome>.hdr`; o renderizador (engine/hyperframes.py) agora leva .hdr/.exr/.png/.jpg/.glb junto da peça.
