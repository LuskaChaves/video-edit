# /video-edit: seu vídeo editado pelo Claude Code

![Quatro vídeos feitos com a skill, rodando lado a lado: um túnel em 3D, uma pessoa falando com animações em volta, uma grua e uma área de escape](docs/img/destaque.webp)

Uma skill para o [Claude Code](https://claude.com/claude-code). Você entrega uma gravação e pede em português. O Claude monta um plano de edição, mostra para você aprovar e devolve o vídeo pronto:

- corta pausas longas, "é..." e frases repetidas;
- coloca legenda palavra a palavra, títulos, cards, números e efeitos sonoros;
- sai em vertical (9:16) ou horizontal (16:9);
- sem gravação, monta uma **apresentação em vídeo** a partir de um roteiro, fotos, prints, PDF, DXF ou KMZ.

## O que já saiu daqui

**Engenharia explicada em 3D.** Como se faz um túnel debaixo d'água, do canal até a pista:

![Cinco cenas do vídeo do túnel: a ponte que não coube, o módulo por dentro, o módulo afundando, a junta entre módulos e a pista pronta](docs/img/tunel.webp)

**Outras obras, no mesmo estilo.** Grua, freio de caminhão, sondagem, câmbio e escada de emergência:

![Cinco cenas em 3D: a grua no poço do elevador, o freio a tambor por dentro, o ensaio SPT, o câmbio engrenado e a escada pressurizada](docs/img/obras.webp)

**Falando para a câmera.** Legenda, telas e animações em volta de quem fala. Num destes vídeos, 13:54 de gravação viraram 5:56:

![Cinco momentos de vídeos com o apresentador e animações em volta](docs/img/camera.webp)

**Projeto na tela.** Gravação do Civil 3D e de outros programas, com zoom e legenda:

![Três telas gravadas: um trevo de quatro folhas em 3D, o corredor de uma rodovia e um modelo do subsolo](docs/img/tela.webp)

> **O visual não vem pronto.** Cada um destes foi pedido ao Claude, vídeo a vídeo, e as cenas 3D foram criadas sob medida. De fábrica, o estilo é escuro com verde neon. A partir daí, você pede o seu.

## Antes de instalar

Testado em **Windows 11**. Não foi testado em macOS nem em Linux.

| O que | Para que serve | Comando no PowerShell |
|---|---|---|
| **Claude Code**, com assinatura paga do Claude ou créditos de API (o plano gratuito não inclui o Claude Code) | é quem dirige a edição | `winget install Anthropic.ClaudeCode` |
| **Git** | baixar e atualizar a skill | `winget install Git.Git` |
| **Python 3.13** (testado) | o motor que corta e desenha o vídeo | `winget install Python.Python.3.13` |
| **Node.js 22 ou mais novo** (opcional) | só para as peças animadas em HTML | `winget install OpenJS.NodeJS.LTS` |
| **FFmpeg completo** (opcional; obrigatório para as peças HTML) | o programa de vídeo; um básico já vem com o Python | `winget install Gyan.FFmpeg` |

Depois de instalar, **feche o PowerShell e abra de novo**.

**Espaço em disco**, medido numa instalação limpa:

| Parte | Espaço |
|---|---|
| A skill | cerca de 20 MB |
| Bibliotecas do Python | 1,1 GB |
| Modelo de transcrição `small` (baixado no primeiro uso) | 460 MB |
| Peças HTML: HyperFrames e navegador de render (opcional) | 400 MB |
| Cada projeto de vídeo (exemplo de 45 segundos) | cerca de 90 MB |

Git, Python, Node, FFmpeg e Claude Code não entram nessa conta. O modelo de transcrição maior (`large-v3-turbo`, recomendado para termos técnicos) ocupa mais cerca de 1,6 GB.

**Placa de vídeo NVIDIA** é opcional. Sem ela tudo funciona pelo processador.

## Instalar

No PowerShell, um comando por vez:

```powershell
git clone https://github.com/LuskaChaves/video-edit "$HOME\.claude\skills\video-edit"
python -m pip install -r "$HOME\.claude\skills\video-edit\requirements.txt"
python "$HOME\.claude\skills\video-edit\scripts\doctor.py"
```

O `doctor.py` confere o ambiente. No fim precisa aparecer **OK**. Linhas com `·` são opcionais que não estão instalados.

**Peças animadas em HTML (opcional).** Com Node e FFmpeg completo instalados:

```powershell
python "$HOME\.claude\skills\video-edit\scripts\setup_hyperframes.py"
```

**Transcrição na placa NVIDIA (opcional, não testado na instalação limpa):**

```powershell
python -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
```

### Pedindo ao próprio Claude Code

Abra o Claude Code e cole:

```
Instale a skill https://github.com/LuskaChaves/video-edit em ~/.claude/skills/video-edit.
Siga o README: confira Git e Python, faça o git clone, instale o requirements.txt e rode o scripts/doctor.py.
Antes de baixar ou instalar qualquer coisa, me diga o que é e o tamanho. No fim, explique o resultado do doctor em linguagem simples.
```

### Como conferir

1. Abra uma conversa nova no Claude Code e digite `/video-edit`. A skill precisa aparecer na lista.
2. Se quiser rodar os testes:

```powershell
python -m pytest "$HOME\.claude\skills\video-edit\tests" -q
```

## Primeiro vídeo em 3 passos

1. Coloque o vídeo numa pasta e abra o Claude Code nela.
2. Escreva: `/video-edit meu_video.mp4`
3. Leia o plano que o Claude mostrar e responda se aprova. Ele gera uma prévia, confere e depois o vídeo final, e informa o **caminho completo do `final.mp4`**.

No primeiro uso, o modelo de transcrição é baixado sozinho, então demora um pouco mais.

**Sem vídeo para testar?** Gere o de exemplo (levou cerca de 2 minutos) e peça a edição dele:

```powershell
python "$HOME\.claude\skills\video-edit\scripts\make_test_video.py"
```

O arquivo sai em `examples\test_input\bruto_drenagem.mp4`, dentro da pasta da skill.

## Exemplos de pedidos

- "Edite este vídeo para vertical, tire as pausas e coloque legenda."
- "Faça a versão horizontal para o YouTube."
- "Deixe mais calmo, com menos texto na tela." · "Troque o verde pelo azul da empresa, #0A6CFF."
- "Faça um vídeo apresentando as 3 alternativas de drenagem com essas fotos e esta planilha de custos."
- "Use o print do Civil 3D e dê zoom no bueiro quando eu falar dele."
- "Escreva a legenda do post e faça a capa."

## Quanto demora

Num computador com 16 processadores lógicos, para o vídeo de exemplo (bruto de 64 segundos, final de 45 segundos, vertical):

| Etapa | Tempo |
|---|---|
| Análise e transcrição (modelo `small`, no processador) | 20 a 35 s |
| Prévia | cerca de 50 s |
| Final em 1080×1920 (renderizou duas vezes por causa de uma correção automática) | cerca de 3 min |

Numa máquina mais simples, demora mais.

## O que ela não faz bem

- **Não substitui a direção.** O plano é uma proposta. Leia, assista e peça ajustes.
- **A transcrição erra**, principalmente nomes, siglas e termos técnicos. No teste, o modelo `small` escreveu "boeiro" e não entendeu o nome da rodovia. Confira a legenda.
- **Gasta uso do Claude.** Cada vídeo consome parte do limite do seu plano.
- **O render demora**, ainda mais em 60 fps.
- **A voz-guia** (usada quando não há gravação) é a voz do Windows e soa robótica. Serve para acertar o tempo. Grave a sua para publicar.
- **Não lê DWG.** Exporte para DXF ou PDF.

## Vídeo de iPhone

O iPhone costuma gravar em HDR, e a cor sairia lavada. A skill converte para o padrão comum automaticamente. Isso foi testado com um clipe HDR gerado por programa, não com um arquivo de iPhone, então **confira a cor** na prévia. A linha `zscale` do `doctor.py` precisa estar com ✔.

## Onde ficam os arquivos

Cada projeto fica em `%USERPROFILE%\.claude\skills\video-edit\output\<projeto>\`. Para guardar em outro lugar, rode uma vez e reabra o Claude Code:

```powershell
[Environment]::SetEnvironmentVariable("VIDEO_EDIT_OUTPUT", "$HOME\Videos\video-edit", "User")
```

## O que sai do seu computador

- **A edição é local:** cortes, transcrição e render rodam na sua máquina.
- **O que o Claude lê vai para a Anthropic**, como em qualquer uso do Claude Code: transcrição, quadros de revisão, plano, nomes e conteúdo dos arquivos que você pedir para ele usar. Não use material sigiloso sem autorização.
- **Downloads:** bibliotecas (pip e npm), modelo de transcrição (Hugging Face) e, se você pedir, ícones, peças e Blender. O Claude deve pedir permissão antes.

## Atualizar e remover

```powershell
git -C "$HOME\.claude\skills\video-edit" pull
```

Para remover, **copie antes os seus vídeos da pasta `output`**. Depois apague:

- `%USERPROFILE%\.claude\skills\video-edit` (a skill);
- `%LOCALAPPDATA%\video-edit`, `%USERPROFILE%\.cache\hyperframes` e `%TEMP%\video-edit-hf` (peças HTML);
- `%USERPROFILE%\.cache\huggingface` (modelos de transcrição; outros programas também podem usar essa pasta).

## Problemas comuns

| O que aparece | O que fazer |
|---|---|
| `python` não é reconhecido | Feche e abra o PowerShell. Se continuar, use `py` no lugar de `python`. |
| `/video-edit` não aparece | Confira se existe `SKILL.md` em `%USERPROFILE%\.claude\skills\video-edit` e abra uma conversa nova. |
| `git clone` diz que a pasta já existe | A skill já está instalada. Use o comando de atualizar. |
| Aviso sobre `cublas64_12.dll` | É normal sem as bibliotecas NVIDIA. A transcrição segue pelo processador. |
| Peças HTML "indisponíveis" | Instale Node e FFmpeg completo e rode o `setup_hyperframes.py` de novo. |
| Falta biblioteca no `doctor.py` | Rode de novo o `pip install -r requirements.txt`. |
| Cor lavada | Vídeo HDR: veja a linha `zscale` do `doctor.py`, ou desligue o HDR na câmera. |

## O que tem nesta pasta

| Caminho | O que é |
|---|---|
| `SKILL.md` | As instruções que o Claude lê. |
| `engine/`, `components/`, `scripts/` | O motor de edição e os elementos animados. |
| `templates/`, `theme.yaml` | Estilos, cores e fontes. |
| `references/` | Guias de edição, texto, movimento e som. |
| `hyperframes/`, `blender/` | Peças em HTML e cena 3D fotorrealista (opcionais; o Blender não foi testado na instalação limpa). |
| `examples/`, `tests/` | Exemplos e testes. |
| `assets/` | Fontes, ícones, sons, modelo de rosto e ambientes 3D. |

A trilha sonora e os efeitos são sintetizados pelo próprio código. Você também pode usar a sua música.

## Créditos e licenças

| Componente | Uso | Licença |
|---|---|---|
| [Inter](https://github.com/rsms/inter) | fonte (incluída) | SIL OFL 1.1 |
| [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) | fonte (incluída) | SIL OFL 1.1 |
| [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | detector de rosto (incluído) | MIT |
| [Simple Icons](https://simpleicons.org) | ícones de programas (incluídos) | CC0. As marcas são dos respectivos donos e alguns ícones podem ter regras próprias |
| [Poly Haven](https://polyhaven.com) | ambientes HDRI (incluídos) | CC0 |
| [three.js](https://threejs.org) | 3D nas peças HTML (incluído) | MIT |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | peças HTML (catálogo incluído; programa baixado à parte) | [Apache 2.0](hyperframes/LICENSE-APACHE-2.0.txt) |
| [GSAP](https://gsap.com) | animação das peças HTML (baixado à parte) | [Standard "no charge" license](https://gsap.com/community/standard-license/) |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | transcrição (baixado pelo pip) | MIT |
| [FFmpeg](https://ffmpeg.org/legal.html) | vídeo e áudio (baixado à parte) | LGPL 2.1+, ou GPL conforme a compilação |
| [PyMuPDF](https://pymupdf.readthedocs.io) | leitura de PDF (baixado pelo pip) | AGPL ou comercial |

As demais bibliotecas do `requirements.txt` têm licenças próprias. O código desta skill é MIT (ver [LICENSE](LICENSE)).
