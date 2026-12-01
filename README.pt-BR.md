# Iris Transcode

**Documentação:** [Guia do usuário](docs/GUIA_DO_USUARIO.md) · [User guide (en)](docs/USER_GUIDE.md) · [Códigos de erro](docs/ERROS.md) · [Referência do código](docs/API.md) · [Arquitetura](docs/ARCHITECTURE.md)

**Baixador e conversor de vídeo de código aberto** — aplicativo desktop leve e moderno, construído sobre [yt-dlp](https://github.com/yt-dlp/yt-dlp) e [FFmpeg](https://ffmpeg.org).

🇬🇧 [Read in English](README.md)

## Recursos

**Baixar**
- YouTube, X/Twitter, Instagram, TikTok, Facebook e [mais de 1000 sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md), links diretos, embeds e playlists.
- **HLS (.m3u8), DASH (.mpd)** e protocolos semelhantes, com download paralelo de fragmentos.
- **Busca no navegador** para players que montam a URL do vídeo dinamicamente via JavaScript: o Iris Transcode abre a página no seu Edge/Chrome (via Playwright), você dá play e todos os fluxos HLS/DASH/MP4 detectados são listados para download (cookies e cabeçalhos são repassados).
- Escolha de qualidade (144p → 8K), apenas áudio (MP3, WAV, AIFF, OGG Vorbis, M4A, Opus, FLAC — todos os bitrates/qualidades, taxa de amostragem e canais), legendas, miniatura, metadados, cookies do navegador, proxy e limite de velocidade.
- **Converter após baixar** com as configurações da aba Converter.

**Converter** (arquivos locais ou baixados)
- Contêineres: MP4/M4V, MOV, MKV, MXF, AVI, WebM, MPEG-TS/PS, FLV/F4V, OGG/OGV, WMV/ASF, GXF, DV, 3GP, WAV, AIFF, FLAC, MP3, AAC/M4A, OPUS.
- Vídeo: ProRes (Proxy → 4444 XQ), DNxHD/DNxHR (LB/SQ/HQ/HQX/444), CineForm, H.264, H.265, H.266/VVC, AV1, VP8/VP9, XDCAM, XAVC, AVC-Intra, HAP, QuickTime Animation, sem compressão YUV/RGB, FFV1, MPEG-1/2, DV/DVCPRO, MJPEG, Xvid/DivX, WMV, Theora.
- Áudio: PCM 16/24/32f, FLAC, ALAC, MP3, AAC-LC, HE-AAC, AC3, E-AC3, TrueHD, Opus, Vorbis.
- Imagens / sequências: JPEG, JPEG XL, PNG, WebP, TIFF, BMP, DPX, OpenEXR, TGA.
- Resoluções de 144p até **8K**, DCI 2K/4K/8K e personalizada.
- Controle de taxa: CRF/CQ, CBR, VBR, **2-pass**, sem perdas.
- Croma **4:2:0 / 4:2:2 / 4:4:4 / 4:4:4:4 (alfa)**, profundidade **8 / 10 / 12 / 16 / 32-bit float**, **canal alfa**.
- Cor: **Rec.709, Rec.2020, DCI-P3, sRGB**, níveis Limited/Full, **tone mapping HDR → SDR**.
- Predefinições rápidas e predefinições próprias, salvas no app e importáveis/exportáveis em XML.

O que o seu FFmpeg não consegue codificar aparece desabilitado. A matriz completa está em [docs/FORMATS.md](docs/FORMATS.md).

## Download (executável pronto)

Baixe em [Releases](https://github.com/OWNER/iris-transcode/releases) — não precisa instalar Python, e o FFmpeg e o Deno já vêm embutidos (Windows/Linux):

| Sistema | Arquivo |
|---|---|
| Windows 10/11 (x64) | `IrisTranscode-<versão>-windows-x64-setup.exe` (instalador, sem admin) ou `…-windows-x64.zip` (portátil: extraia e rode `IrisTranscode.exe`) |
| Ubuntu 22.04+ / Debian 12+ | `iris-transcode_<versão>_amd64.deb` (`sudo apt install ./iris-transcode_*.deb`) ou `…-linux-x64.tar.gz` |
| macOS 11+ (Apple Silicon) | `IrisTranscode-<versão>-macos-arm64.dmg` — requer `brew install ffmpeg`; na primeira vez abra com botão direito → Abrir (app não assinado) |

> No Windows, o SmartScreen pode avisar "editor desconhecido" porque o executável não é assinado digitalmente: clique em **Mais informações → Executar assim mesmo**.

### Gerar o executável

```bash
pip install -e . "pyinstaller>=6" pillow
python scripts/build.py          # resultado em ./release
```

O script baixa FFmpeg (build GPL completo do BtbN) e Deno com verificação SHA-256, roda o PyInstaller ([packaging/iris-transcode.spec](packaging/iris-transcode.spec)), testa o executável (`Iris Transcode --self-test`) e gera os pacotes do sistema atual: instalador Inno Setup + zip no Windows, `.dmg` no macOS, `.deb` + `.tar.gz` no Linux. Cada sistema precisa ser compilado nele mesmo — o workflow [release.yml](.github/workflows/release.yml) faz os três ao publicar uma tag `v*` (ou manualmente em *Actions → Release → Run workflow*).

## Instalação a partir do código

Requisitos: Python ≥ 3.10. Para usar o mesmo FFmpeg completo e o Deno do executável, rode `python scripts/build.py --tools-only` (coloca tudo em `./bin`).

```bash
git clone https://github.com/OWNER/iris-transcode && cd iris-transcode
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
iris-transcode                                             # ou: python -m iris_transcode
```

## Limites e aviso legal

- **DRM não é contornado.** Streams protegidos (Widevine/PlayReady/FairPlay) são informados como não suportados.
- Indisponíveis como saída: **LXF** (o FFmpeg não tem muxer; serve como entrada) e **VC-1/WMV 9** (somente decodificação; WMV 7/8 funciona).
- Baixe apenas conteúdo seu ou que você tenha permissão para baixar, respeitando os termos dos sites e a lei local. O uso é de sua responsabilidade.

## Desenvolvimento

```bash
pip install -e ".[dev]"
ruff check src tests
pytest
```

Veja [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) e [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença

[MIT](LICENSE). O Iris Transcode chama o FFmpeg como programa externo e usa yt-dlp (Unlicense) e PySide6 (LGPL) como bibliotecas.
