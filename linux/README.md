# Iris Transcode — Linux edition

Iris Transcode for **Ubuntu 22.04+ and Debian 12+ (64-bit)** and their derivatives, ported from the Windows x64
code. Same features and interface: download from social media, video sites, HLS/DASH streams and direct links
(yt-dlp), and convert to editing and delivery formats (FFmpeg). PySide6 / Qt 6, Python ≥ 3.11. Works on X11 and
Wayland.

Since **1.0.0** the Linux and Windows x64 editions share one version number. The source is an independent copy:
changes here never touch the Windows editions in `../x64` and `../x86`.

See the [main README](../README.md) for the feature overview, and the user guides in [docs/](docs/USER_GUIDE.md)
([pt-BR](docs/GUIA_DO_USUARIO.md)).

## Install

```bash
sudo apt install ./iris-transcode_1.0.0_amd64.deb      # Ubuntu / Debian (or double-click the file)
iris-transcode                                         # or open "Iris Transcode" from the applications menu
sudo apt remove iris-transcode                         # uninstall (settings in ~/.config/Iris Transcode are kept)
```

Portable, any glibc ≥ 2.35 distribution: extract `IrisTranscode-1.0.0-linux-x64.tar.gz`, run
`IrisTranscode/IrisTranscode`, and optionally `IrisTranscode/install-portable.sh` to add a menu entry for your user.

FFmpeg, FFprobe and Deno (JavaScript runtime needed by some sites) are bundled in `/opt/iris-transcode/bin`.
“Find in browser” uses a Chrome, Chromium or Edge already installed on the system.

## Build

The binaries must be built on the oldest supported distribution (Ubuntu 22.04, glibc 2.35). The easiest way, from
Linux, Windows or macOS, is Docker:

```bash
python scripts/docker_build.py            # → release/iris-transcode_<ver>_amd64.deb, .tar.gz, SHA256SUMS
python scripts/test_deb.py --gui          # install and run it on clean Ubuntu 22.04/24.04 and Debian 12/13
```

Directly on an Ubuntu 22.04 machine:

```bash
sudo apt install python3.11-venv python3.11-dev binutils dpkg-dev libxcb-cursor0
python3.11 -m venv .venv && . .venv/bin/activate
pip install -e . "pyinstaller>=6"
python scripts/build.py                   # app + .tar.gz + .deb in ./release
```

Run from source: `pip install -e .`, then `python scripts/build.py --tools-only` (FFmpeg + Deno into `./bin`, or
install `ffmpeg` with apt) and `iris-transcode`. `bin/`, `build/`, `dist/` and `release/` are never committed.

What changed compared with the Windows code: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#linux-edition-differences-from-the-windows-x64-033-code).

---

## Edição Linux (pt-BR)

Iris Transcode para **Ubuntu 22.04+ e Debian 12+ (64 bits)** e derivados, portado do código Windows x64, com os
mesmos recursos e a mesma interface. Funciona em X11 e Wayland. Desde a **1.0.0** as edições Linux e Windows x64 têm a
mesma numeração de versão; o código é uma cópia independente: nada aqui altera as edições Windows.

**Instalar:** `sudo apt install ./iris-transcode_1.0.0_amd64.deb` (ou dois cliques no arquivo) e abra
**Iris Transcode** no menu. **Desinstalar:** `sudo apt remove iris-transcode`.

**Compilar:** `python scripts/docker_build.py` (Docker, funciona também no Windows) gera o `.deb` e o `.tar.gz` em
`release/`; `python scripts/test_deb.py --gui` instala e testa o pacote em Ubuntu 22.04/24.04 e Debian 12/13 limpos.
Guia completo: [docs/GUIA_DO_USUARIO.md](docs/GUIA_DO_USUARIO.md).
