# Iris Transcode

**Documentação:** [Guia do usuário](x64/docs/GUIA_DO_USUARIO.md) · [User guide (en)](x64/docs/USER_GUIDE.md) · [Códigos de erro](x64/docs/ERROS.md) · [Referência do código](x64/docs/API.md) · [Arquitetura](x64/docs/ARCHITECTURE.md)

**Baixador e conversor de vídeo de código aberto** — aplicativo desktop leve e moderno, construído sobre [yt-dlp](https://github.com/yt-dlp/yt-dlp) e [FFmpeg](https://ffmpeg.org).

🇬🇧 [Read in English](README.md)

> **Novo visual a partir da versão 0.3.0.** A interface foi redesenhada nas duas edições: temas claro e escuro com
> fundo em degradê suave e painéis translúcidos, fontes novas, janela sem moldura, animações suaves e telas que
> nunca escondem nem cortam nada, até o tamanho mínimo da janela. **O tema claro é o padrão na primeira abertura**.
> Dá para trocar pela barra lateral, e Configurações → Tema → *Restaurar padrão* volta a ele. Veja o
> [CHANGELOG](CHANGELOG.md).

> **O Iris Transcode não é capaz de quebrar nem burlar DRM.** Ele não tem nenhum código de descriptografia. Quando
> um vídeo é protegido por DRM (reprodução criptografada), o app avisa e não faz o download.

> **Versão 1.0.0: codificação por GPU.** Configurações → *Renderização* escolhe onde o vídeo é codificado:
> **Automático**, **GPU** (placa de vídeo, várias vezes mais rápida) ou **CPU**. Só aparecem os codificadores de GPU
> que realmente funcionam no seu computador, a GPU nunca reduz a qualidade pedida e, se ela falhar, a tarefa é refeita
> na CPU. Windows x64 e Linux agora têm uma única numeração de versão. Veja o [CHANGELOG](CHANGELOG.md).

> **Também no Linux** — **Ubuntu 22.04+ e Debian 12+** (64 bits) e derivados: instalador `.deb` e `.tar.gz` portátil,
> com os mesmos recursos e a mesma interface da edição Windows x64. Veja [Edição Linux](#edição-linux) abaixo.

## Capturas de tela

| Modo claro (padrão) | Modo escuro |
|---|---|
| ![Tela Baixar, modo claro](docs/screenshots/download-light.png) | ![Tela Baixar, modo escuro](docs/screenshots/download-dark.png) |
| ![Tela Converter, modo claro](docs/screenshots/convert-light.png) | ![Tela Converter, modo escuro](docs/screenshots/convert-dark.png) |
| ![Tela Fila, modo claro](docs/screenshots/queue-light.png) | ![Tela Fila, modo escuro](docs/screenshots/queue-dark.png) |

## Recursos

**Baixar**
- Plataformas de vídeo, redes sociais e mais de 1000 sites, links diretos de vídeo/áudio/imagem, embeds e playlists.
- **HLS (.m3u8), DASH (.mpd)** e protocolos semelhantes, com download paralelo de fragmentos e fallback automático via FFmpeg quando o HLS nativo falha.
- **Busca no navegador** para players que montam a URL do vídeo dinamicamente via JavaScript: o Iris Transcode abre a página no navegador baseado em Chromium instalado (via Playwright, com fallback automático entre Edge, Chrome e Chromium no Windows), você dá play e todos os fluxos HLS/DASH/MP4/áudio detectados são listados para download (cookies, cabeçalhos `Authorization`/`Referer` e suas opções da aba Baixar são repassados).
- Escolha de qualidade (144p → 8K), apenas áudio (MP3, WAV, AIFF, OGG Vorbis, M4A, Opus, FLAC — todos os bitrates/qualidades, taxa de amostragem e canais), imagens diretas e carrosséis de redes sociais (formato e resolução originais), legendas, miniatura, metadados, cookies do navegador, proxy e limite de velocidade.
- **Converter após baixar** com as configurações da aba Converter.

**Converter** (arquivos locais ou baixados)
- Contêineres: MP4/M4V, MOV, MKV, MXF, AVI, WebM, MPEG-TS/PS, FLV/F4V, OGG/OGV, WMV/ASF, GXF, DV, 3GP, WAV, AIFF, FLAC, MP3, AAC/M4A, OPUS.
- Vídeo: ProRes (Proxy → 4444 XQ), DNxHD/DNxHR (LB/SQ/HQ/HQX/444), CineForm, H.264, H.265, H.266/VVC, AV1, VP8/VP9, XDCAM, XAVC, AVC-Intra, HAP, QuickTime Animation, sem compressão YUV/RGB, FFV1, MPEG-1/2, DV/DVCPRO, MJPEG, Xvid/DivX, WMV, Theora.
- Áudio: PCM 16/24/32f, FLAC, ALAC, MP3, AAC-LC, HE-AAC, AC3, E-AC3, TrueHD, Opus, Vorbis.
- Imagens / sequências: JPEG, JPEG XL, PNG, WebP, TIFF, BMP, DPX, OpenEXR, TGA.
- Resoluções de 144p até **8K**, DCI 2K/4K/8K e personalizada.
- Controle de taxa: CRF/CQ, CBR, VBR, **2-pass**, sem perdas.
- **Codificação por GPU** (H.264, HEVC, AV1) nos modos Automático / GPU / CPU, detectada em cada computador, com volta automática para a CPU.
- Croma **4:2:0 / 4:2:2 / 4:4:4 / 4:4:4:4 (alfa)**, profundidade **8 / 10 / 12 / 16 / 32-bit float**, **canal alfa**.
- Varredura: **progressiva** ou **entrelaçada (TFF / BFF)** — ex.: 1080i50 em H.264, ProRes, XDCAM, XAVC, AVC-Intra, MPEG-2 e DV; origens entrelaçadas são **desentrelaçadas** automaticamente (bwdif) quando a saída é progressiva. Codecs sem suporte a entrelaçado (HEVC, AV1, VP9, DNxHR…) mostram a opção desabilitada.
- Cor: **Rec.709, Rec.2020, DCI-P3, sRGB**, níveis Limited/Full, **tone mapping HDR → SDR**.
- Predefinições rápidas e predefinições próprias, salvas no app e importáveis/exportáveis em XML.
- **Atualizações seguras**: verifica automaticamente (ou em Configurações → Atualizações) novos releases no GitHub usando manifesto assinado com **Ed25519** e checagem **SHA-256** do instalador antes de abri-lo, sem nenhum token ou segredo embutido no app.

O que o seu FFmpeg não consegue codificar aparece desabilitado. A matriz completa está em [docs/FORMATS.md](x64/docs/FORMATS.md).

## Organização do projeto

| Pasta | Edição | Situação |
|---|---|---|
| [`x64/`](x64) | Windows 10/11 64 bits (PySide6 / Qt 6) | ✅ Versão atual |
| [`x86/`](x86) | Windows 8.1+ 32 e 64 bits (PyQt5 / Qt 5.15) | Versão final **0.3.2** — não é mais atualizada |
| [`linux/`](linux) | Ubuntu 22.04+ / Debian 12+ 64 bits (PySide6 / Qt 6) | ✅ Versão atual |

As edições são cópias independentes: o trabalho em uma nunca altera as outras. A edição Linux foi portada do código
Windows x64; desde a **1.0.0** as edições x64 e Linux têm uma única numeração de versão ([changelog do Linux](linux/CHANGELOG.md)).

> **A edição 32 bits / legacy não será mais atualizada.** A versão **0.3.2** é a última e a mais estável dela e
> continua disponível em [Releases](https://github.com/giutr909/Iris-Transcode/releases). Novidades e correções
> entram só na edição x64.

## Requisitos mínimos

| | Instalador (`…-setup.exe`) | Portátil (`…-windows-x64.zip`) | Rodar pelo código / compilar |
|---|---|---|---|
| **Sistema** | Windows 10 ou 11, 64 bits (x64) | Windows 10 ou 11, 64 bits (x64) | Windows 10/11 x64 (testado); macOS experimental (no Linux, use a [edição Linux](#edição-linux)) |
| **Administrador** | Não precisa (instala por usuário) | Não precisa | Não precisa |
| **Espaço em disco** | 4 GB livres | 4 GB livres | 4 GB livres |
| **Processador** | 64 bits, 4 núcleos / 8 threads (ex.: AMD Ryzen 5 3400G ou Intel Core i3-10100) | Idem | Idem |
| **Memória RAM** | 8 GB | 8 GB | 8 GB |
| **GPU (opcional)** | Placa de vídeo com codificador de vídeo por hardware e driver atualizado, para codificar mais rápido (Configurações → Renderização) | Igual | Igual |
| **Python** | Não precisa (embutido) | Não precisa (embutido) | Python ≥ 3.10, 64 bits, com `pip` |
| **FFmpeg / runtime JavaScript** | Embutidos (o runtime JS é o Node.js do Playwright) | Embutidos | FFmpeg baixado pelo `scripts/build.py` (ou no `PATH` / em `./bin` só para rodar); o Node.js vem com o pacote `playwright` |
| **Ferramentas extras** | — | — | `pip install -e . "pyinstaller>=6" pillow`; [Inno Setup 6](https://jrsoftware.org/isinfo.php) só para gerar o `setup.exe` (sem ele sai apenas o zip) |
| **Internet** | Para baixar vídeos (converter arquivos locais funciona offline) | Idem | Também durante a compilação (pip e download do FFmpeg) |

Opcional, em todos os casos: um **navegador baseado em Chromium** instalado (os compatíveis aparecem em Configurações), para usar a *busca no navegador*; um navegador com sessão iniciada se quiser repassar os cookies dele aos downloads.

**Edição 32 bits / legacy (`…-windows-legacy-x86`):**

| | Instalador / portátil |
|---|---|
| **Sistema** | Windows 8.1 ou 10, 32 bits (x86) ou 64 bits, com o Universal C Runtime (KB2999226, instalado pelo Windows Update; já vem no Windows 10) |
| **Administrador** | Não precisa |
| **Espaço em disco** | 4 GB livres |
| **Processador** | 32 ou 64 bits, 2 núcleos com SSE2 (ex.: Intel Core 2 Duo E8400 ou AMD Athlon II X2 250) |
| **Memória RAM** | 4 GB (o máximo que um Windows 32 bits usa; com 2 GB funciona para downloads e conversões leves) |
| **Python / FFmpeg** | Embutidos (o Deno não; veja [Compatibilidade](#compatibilidade)) |
| **Compilar** | Python 3.11 32 bits — veja [x86/README.md](x86/README.md) |

**Edição Linux (`iris-transcode_<versão>_amd64.deb` / `…-linux-x64.tar.gz`):**

| | Instalador `.deb` | `.tar.gz` portátil |
|---|---|---|
| **Sistema** | Ubuntu 22.04+, Debian 12+ e derivados, 64 bits (amd64) | Qualquer distribuição 64 bits com glibc 2.35 ou mais nova |
| **Desktop** | Sessão X11 ou Wayland | Idem |
| **Administrador** | Precisa para instalar (`sudo apt install`) | Não precisa |
| **Disco / processador / RAM** | Iguais aos da edição x64 | Idem |
| **Python / FFmpeg / Deno** | Embutidos | Embutidos |
| **Compilar** | Python ≥ 3.11, ou Docker em qualquer sistema — veja [linux/README.md](linux/README.md) | Idem |

## Compatibilidade

Existem duas edições para Windows. A **edição x64** é a principal; a **edição 32 bits / legacy** existe para PCs mais
antigos e tem estas limitações em relação a ela:

| | Edição x64 | Edição 32 bits / legacy |
|---|---|---|
| Windows | 10 e 11, 64 bits | 8.1 e 10, 32 bits (também roda em 64 bits) |
| Interface | Qt 6 (PySide6) | Qt 5.15 (PyQt5) — mesmas telas e opções |
| Encoders SVT-AV1 e VVC/H.266 | ✅ | ❌ Não existem em 32 bits; o app os desabilita. O AV1 continua disponível pelo libaom, mas bem mais lento (104 s contra 1,6 s no mesmo vídeo de teste) |
| Busca no navegador | ✅ | ❌ Escondida — o Playwright não tem versão 32 bits |
| Runtime JavaScript exigido por alguns sites de vídeo | ✅ Embutido (Node.js, compartilhado com a busca no navegador) | ❌ Não existe para Windows 32 bits. O yt-dlp usa o Node.js se estiver instalado; sem ele, alguns vídeos podem falhar ou aparecer com menos formatos |
| Licença do app empacotado | Código MIT + Qt LGPL | Código MIT, mas o executável é distribuído sob **GPL v3** (o PyQt5 é GPL) |
| Requisito extra | — | No Windows 8.1, é preciso o Universal C Runtime (KB2999226) |
| Testado em | Windows 10/11 64 bits | Só Windows 11 64 bits — **ainda não testado num Windows 8.1 ou Windows 10 32 bits de verdade** |

A edição legacy fica na versão **0.3.2** e não vai receber novidades nem correções; as limitações acima são definitivas.

A **edição Linux** tem os mesmos recursos da edição x64, incluindo a busca no navegador, SVT-AV1, VVC e Deno. A
integração com o sistema está descrita em [Edição Linux](#edição-linux).

## Download (executável pronto)

Baixe em [Releases](https://github.com/giutr909/Iris-Transcode/releases) — não precisa instalar Python; o FFmpeg e um runtime JavaScript já vêm embutidos.

| Sistema | Situação | Arquivo |
|---|---|---|
| Windows 10/11 (x64) | ✅ Disponível e testado | `IrisTranscode-<versão>-windows-x64-setup.exe` (instalador, sem admin) ou `…-windows-x64.zip` (portátil: extraia e rode `IrisTranscode.exe`) |
| Windows 8.1/10 (32 bits, x86) | ✅ Disponível — versão final 0.3.2, não é mais atualizada; [tem limitações](#compatibilidade) | `IrisTranscode-0.3.2-windows-legacy-x86-setup.exe` (instala como *Iris Transcode Legacy*, ao lado da edição x64) ou `…-windows-legacy-x86.zip` |
| Linux (x64) | ✅ Disponível — versão 1.0.4, testada em Ubuntu 22.04 / 24.04 e Debian 12 / 13 | `iris-transcode_1.0.4_amd64.deb` (instalador) ou `IrisTranscode-1.0.4-linux-x64.tar.gz` (portátil) — veja [Edição Linux](#edição-linux) |
| macOS (ARM) | 🚧 Ainda não lançado | — |

> No Windows, o SmartScreen pode avisar "editor desconhecido" porque o executável não é assinado digitalmente: clique em **Mais informações → Executar assim mesmo**.

**macOS:** o código é multiplataforma (a CI roda os testes em Ubuntu, Windows e macOS) e o script de build já tem o
alvo `.dmg`, mas nenhum executável para macOS foi publicado nem testado ainda. Por enquanto, rode a partir do código
(abaixo). Ajuda com testes é bem-vinda — veja [CONTRIBUTING.md](CONTRIBUTING.md).

### Edição Linux

```bash
sudo apt install ./iris-transcode_1.0.4_amd64.deb   # Ubuntu / Debian (ou dois cliques no arquivo)
iris-transcode                                      # ou abra "Iris Transcode" no menu de aplicativos
sudo apt remove iris-transcode                      # desinstalar (as configurações em ~/.config/Iris Transcode são mantidas)
```

- **Portátil:** extraia o `.tar.gz`, execute `IrisTranscode/IrisTranscode` e, se quiser, rode
  `IrisTranscode/install-portable.sh` para criar uma entrada no menu do seu usuário (sem root).
- FFmpeg, FFprobe e um runtime JavaScript (Node.js, compartilhado com a busca no navegador) vêm embutidos. A *busca no navegador* usa um navegador baseado em Chromium já instalado
  (pacote da distribuição ou snap).
- Funciona em X11 e Wayland. A bandeja do sistema é usada quando o desktop oferece uma. Os cookies do navegador são
  lidos pelo chaveiro do desktop.
- As configurações ficam em `~/.config/Iris Transcode`. As configurações de uma instalação antiga do OpenDL são
  copiadas na primeira abertura.
- Confira o download com `sha256sum -c SHA256SUMS-1.0.4-linux-x64.txt`.

Como compilar, testar em distribuições limpas e o que muda em relação ao código Windows estão em
[linux/README.md](linux/README.md) e [linux/docs/ARCHITECTURE.md](linux/docs/ARCHITECTURE.md).

### Gerar o executável

```bash
cd x64
pip install -e . "pyinstaller>=6" pillow
python scripts/build.py          # resultado em ./release
```

O script baixa FFmpeg (build GPL completo do BtbN) com verificação SHA-256 (o Deno só com `--with-deno`; por padrão o yt-dlp usa o Node.js do Playwright), roda o PyInstaller ([x64/packaging/iris-transcode.spec](x64/packaging/iris-transcode.spec)), testa o executável (`IrisTranscode --self-test`) e empacota para o sistema atual: instalador Inno Setup + zip no Windows (o único alvo testado até agora). Os alvos `.deb` + `.tar.gz` (Linux) e `.dmg` (macOS) deste script existem, mas são **experimentais e não testados**; os pacotes Linux publicados são gerados a partir de [`linux/`](linux) (`python linux/scripts/docker_build.py`); no macOS o FFmpeg não é baixado — use `--ffmpeg-dir` ou o app usará o `ffmpeg` do Homebrew. Cada sistema precisa ser compilado nele mesmo — o workflow [release.yml](.github/workflows/release.yml) roda o build nos três ao publicar uma tag `v*` (ou manualmente em *Actions → Release → Run workflow*).

## Instalação a partir do código

Por enquanto, esta é a forma de usar o Iris Transcode no macOS. No Linux, instale a [edição Linux](#edição-linux) ou
rode pelo código dentro de [`linux/`](linux) (veja [linux/README.md](linux/README.md)).

Requisitos: Python ≥ 3.10 e FFmpeg (no `PATH` ou em `x64/bin`). Linux: `sudo apt install ffmpeg` (ou o pacote da sua distro); macOS: `brew install ffmpeg`.

```bash
git clone https://github.com/giutr909/Iris-Transcode && cd Iris-Transcode/x64
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
python scripts/build.py --tools-only                       # Windows: baixa o FFmpeg em x64/bin
iris-transcode                                             # ou: python -m iris_transcode
```

> **Windows — FFmpeg para rodar pelo código:** rode `python scripts/build.py --tools-only` **dentro de `x64/`**. Ele
> baixa o mesmo FFmpeg completo que vem no executável (com verificação SHA-256) para `x64/bin`, onde o app
> os encontra. A pasta `x64/bin` não fica no Git (os arquivos são grandes demais), então rode o comando de novo depois
> de clonar o repositório, de trocar para uma branch em que a pasta não exista ou para atualizar o FFmpeg
> (`--refresh-tools`). Sem ela, o app usa um FFmpeg do `PATH`, se houver. O executável compilado não precisa disso —
> o FFmpeg já vem dentro dele. Na edição 32 bits, o mesmo comando funciona dentro de `x86/` (sem Deno).

### Builds do FFmpeg
Recomenda-se um build completo (x264, x265, SVT-AV1, VP9, zimg, …): [BtbN](https://github.com/BtbN/FFmpeg-Builds) (Windows/Linux), [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) ou o gerenciador de pacotes. Tone mapping e conversão de cor exigem o filtro `zscale` (libzimg). HAP, VVC, HE-AAC e JPEG XL exigem FFmpeg compilado com `snappy`, `libvvenc`, `libfdk_aac` e `libjxl`, respectivamente.

## Limites e aviso legal

- **DRM não pode ser quebrado nem burlado.** O app não tem código de descriptografia e nunca tenta remover ou contornar proteções contra cópia. Fluxos criptografados com DRM não podem ser descriptografados e param com o código `DL-103`.
- **MXF e MPEG-1/2 só aceitam taxas de quadros de broadcast (23,976–120 fps).** Com a *Taxa de quadros* em *Original*, outras taxas da origem (ex.: gravações de tela a 15 fps, vídeos da internet a 12,5 fps ou com taxa variável) são convertidas automaticamente para a taxa padrão mais próxima (15 → 30, 12,5 → 25, 29,87 → 29,97), com um aviso.
- Indisponíveis como saída: **LXF** (o FFmpeg não tem muxer; serve como entrada) e **VC-1/WMV 9** (somente decodificação; WMV 7/8 funciona).
- Baixe apenas conteúdo seu ou que você tenha permissão para baixar, respeitando os termos dos sites e a lei local. O uso é de sua responsabilidade.

## Desenvolvimento

```bash
pip install -e ".[dev]"
ruff check src tests
pytest                              # testes de integração com FFmpeg são pulados se ele não estiver instalado
python scripts/gen_formats_doc.py   # regenera docs/FORMATS.md
python scripts/gen_docs.py          # regenera docs/API.md e docs/ERROS.md
```

Veja [docs/ARCHITECTURE.md](x64/docs/ARCHITECTURE.md) e [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença

O código do Iris Transcode está sob a [licença MIT](LICENSE). Ele chama o FFmpeg como programa externo e usa yt-dlp (Unlicense), PySide6/Qt (LGPL v3) e Playwright (Apache 2.0) como bibliotecas. Os executáveis prontos também incluem um build **GPL** do FFmpeg e outros componentes de terceiros, cada um com sua licença — veja [THIRD_PARTY_NOTICES.txt](x64/packaging/THIRD_PARTY_NOTICES.txt).
