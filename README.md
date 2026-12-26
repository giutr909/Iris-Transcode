# Iris Transcode

**Documentation:** [User guide (pt-BR)](x64/docs/GUIA_DO_USUARIO.md) · [User guide (en)](x64/docs/USER_GUIDE.md) · [Error codes](x64/docs/ERROS.md) · [Code reference](x64/docs/API.md) · [Architecture](x64/docs/ARCHITECTURE.md)

**Open-source video downloader and converter** — a light, modern desktop app built on [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [FFmpeg](https://ffmpeg.org).

🇧🇷 [Leia em Português](README.pt-BR.md)

> **New look from version 0.3.0.** The interface was redesigned in both editions: light and dark themes with a soft
> colourful background and translucent panels, new fonts, a frameless window, smooth animations and layouts that
> never hide or cut anything, down to the minimum window size. **The light theme is the default on first run**. You
> can switch it from the sidebar, and Settings → Theme → *Restore default* brings it back. See the
> [CHANGELOG](CHANGELOG.md).

> **Iris Transcode cannot break or bypass DRM.** It has no decryption code of any kind. When a video is protected
> by DRM (encrypted playback), the app tells you so and does not download it.

> **Version 1.0.0: GPU encoding.** Settings → *Rendering* chooses where video is encoded: **Automatic**, **GPU**
> (graphics card, several times faster) or **CPU**. Only the GPU encoders that really work on your computer are
> offered, the GPU never lowers the requested quality, and a task is redone on the CPU if the GPU fails. Windows x64
> and Linux now share one version number. See the [CHANGELOG](CHANGELOG.md).

> **Also on Linux** — **Ubuntu 22.04+ and Debian 12+** (64-bit) and their derivatives: a `.deb` installer plus a
> portable `.tar.gz`, with the same features and interface as Windows x64. See [Linux edition](#linux-edition) below.

## Screenshots

Version 0.3.0, interface in Portuguese (English and Spanish are also available in Settings → Language).

| Light mode (default) | Dark mode |
|---|---|
| ![Download page, light mode](docs/screenshots/download-light.png) | ![Download page, dark mode](docs/screenshots/download-dark.png) |
| ![Converter page, light mode](docs/screenshots/convert-light.png) | ![Converter page, dark mode](docs/screenshots/convert-dark.png) |
| ![Queue page, light mode](docs/screenshots/queue-light.png) | ![Queue page, dark mode](docs/screenshots/queue-dark.png) |

## Features

**Download**
- Video platforms, social networks and 1000+ other sites, plus direct file/image links, embeds, playlists.
- **HLS (.m3u8), DASH (.mpd)** and similar protocols, with parallel fragment download and automatic FFmpeg fallback when native HLS fails.
- **Browser sniffer** for players that build their stream URL dynamically with JavaScript: Iris Transcode opens the page in your installed Chromium-based browser (via Playwright, with automatic fallback between Edge, Chrome, and Chromium on Windows), you press play, and every HLS/DASH/MP4/audio request is listed so you can download it (cookies, `Authorization`/`Referer` headers, and your Download page options are forwarded).
- Quality picker (144p → 8K), audio-only (MP3, WAV, AIFF, OGG Vorbis, M4A, Opus, FLAC — every bitrate/quality, sample rate and channels), direct images and social-media image carousels (original format/resolution), subtitles, thumbnail, metadata, cookies from your browser, proxy, rate limit.
- Optional **convert after download** using the Converter settings.

**Convert** (local files or downloads)
- Containers: MP4/M4V, MOV, MKV, MXF, AVI, WebM, MPEG-TS/PS (.ts .mts .m2ts .mpg .vob), FLV/F4V, OGG/OGV, WMV/ASF, GXF, DV, 3GP, WAV, AIFF, FLAC, MP3, AAC/M4A, OPUS.
- Video: ProRes (Proxy → 4444 XQ), DNxHD/DNxHR (LB/SQ/HQ/HQX/444), CineForm, H.264, H.265, H.266/VVC, AV1, VP8/VP9, XDCAM HD422/HD35, XAVC (Intra / Long GOP), AVC-Intra, HAP/HAP Q/HAP Alpha, QuickTime Animation, uncompressed YUV/RGB, FFV1, MPEG-1/2, DV/DVCPRO, MJPEG, Xvid/DivX, WMV, Theora, PNG/TIFF video.
- Audio: PCM 16/24/32f, FLAC, ALAC, MP3, AAC-LC, HE-AAC, AC3, E-AC3, TrueHD, Opus, Vorbis (+ WMA, MP2).
- Images / sequences: JPEG, JPEG XL, PNG, WebP, TIFF, BMP, DPX, OpenEXR, TGA — single frame or full sequence.
- Resolutions: 144p … 4K UHD … **8K UHD**, DCI 2K/4K/8K, custom; fit/crop/stretch.
- Rate control: CRF/CQ, CBR, VBR, **2-pass**, lossless; speed presets; bitrate with automatic suggestion.
- **GPU encoding** (H.264, HEVC, AV1) with Automatic / GPU / CPU modes, detected per computer, with automatic CPU fallback.
- Chroma **4:2:0 / 4:2:2 / 4:4:4 / 4:4:4:4 (alpha)**, bit depth **8 / 10 / 12 / 16 / 32-bit float**, **alpha channel**.
- Scan type: **progressive** or **interlaced (TFF / BFF)** — e.g. 1080i50 in H.264, ProRes, XDCAM, XAVC, AVC-Intra, MPEG-2 and DV; interlaced sources are **deinterlaced** automatically (bwdif) for progressive output. Codecs without interlaced support (HEVC, AV1, VP9, DNxHR…) show the option greyed out.
- Colour: **Rec.709, Rec.2020, DCI-P3, sRGB**, Limited/Full range, **HDR → SDR tone mapping** (Hable, Mobius, Reinhard…).
- Quick presets plus your own presets, saved in the app and importable/exportable as XML.
- **Secure updates**: checks GitHub Releases automatically (or via Settings → Updates) using **Ed25519** signed manifests and **SHA-256** verification before opening any downloaded installer, with no secrets or tokens in the app.

Options your FFmpeg build can't encode are greyed out automatically. The full matrix is in [docs/FORMATS.md](x64/docs/FORMATS.md).

## Project layout

| Folder | Edition | Status |
|---|---|---|
| [`x64/`](x64) | Windows 10/11 64-bit (PySide6 / Qt 6) | ✅ Current release |
| [`x86/`](x86) | Windows 8.1+ 32-bit and 64-bit (PyQt5 / Qt 5.15) | Final version **0.3.2** — no longer updated |
| [`linux/`](linux) | Ubuntu 22.04+ / Debian 12+ 64-bit (PySide6 / Qt 6) | ✅ Current release |

The editions are independent copies, so work on one never changes the others. The Linux edition was ported from the
Windows x64 code; since **1.0.0** the x64 and Linux editions share one version number ([Linux changelog](linux/CHANGELOG.md)).

> **The 32-bit / legacy edition is no longer updated.** Version **0.3.2** is its final and most stable release and
> stays available in [Releases](https://github.com/giutr909/Iris-Transcode/releases). New features and fixes go only
> into the x64 edition.

## Minimum requirements

| | Installer (`…-setup.exe`) | Portable (`…-windows-x64.zip`) | Run from source / build |
|---|---|---|---|
| **OS** | Windows 10 or 11, 64-bit (x64) | Windows 10 or 11, 64-bit (x64) | Windows 10/11 x64 (tested); macOS experimental (for Linux use the [Linux edition](#linux-edition)) |
| **Admin rights** | Not needed (per-user install) | Not needed | Not needed |
| **Disk space** | 4 GB free | 4 GB free | 4 GB free |
| **CPU** | 64-bit, 4 cores / 8 threads (e.g. AMD Ryzen 5 3400G or Intel Core i3-10100) | Same | Same |
| **RAM** | 8 GB | 8 GB | 8 GB |
| **GPU (optional)** | A graphics card with a hardware video encoder and an up-to-date driver, for faster encoding (Settings → Rendering) | Same | Same |
| **Python** | Not needed (bundled) | Not needed (bundled) | Python ≥ 3.10, 64-bit, with `pip` |
| **FFmpeg / JavaScript runtime** | Bundled (the JS runtime is the Node.js inside Playwright) | Bundled | FFmpeg downloaded by `scripts/build.py` (or on `PATH` / in `./bin` to just run); Node.js comes with the `playwright` package |
| **Extra tools** | — | — | `pip install -e . "pyinstaller>=6" pillow`; [Inno Setup 6](https://jrsoftware.org/isinfo.php) only to generate the `setup.exe` (without it you get just the zip) |
| **Internet** | For downloading videos (converting local files works offline) | Same | Also needed during the build (pip and FFmpeg downloads) |

Optional, in every case: a **Chromium-based browser** installed (the supported ones are listed in Settings), to use the *browser sniffer*; a browser with a logged-in session if you want to pass its cookies to downloads.

**32-bit / legacy edition (`…-windows-legacy-x86`):**

| | Installer / portable |
|---|---|
| **OS** | Windows 8.1 or 10, 32-bit (x86) or 64-bit, with the Universal C Runtime (KB2999226, installed by Windows Update; already part of Windows 10) |
| **Admin rights** | Not needed |
| **Disk space** | 4 GB free |
| **CPU** | 32 or 64-bit, 2 cores with SSE2 (e.g. Intel Core 2 Duo E8400 or AMD Athlon II X2 250) |
| **RAM** | 4 GB (the most a 32-bit Windows can use; 2 GB works for downloads and light conversions) |
| **Python / FFmpeg** | Bundled (Deno is not; see [Compatibility](#compatibility)) |
| **Build from source** | 32-bit Python 3.11 — see [x86/README.md](x86/README.md) |

**Linux edition (`iris-transcode_<ver>_amd64.deb` / `…-linux-x64.tar.gz`):**

| | `.deb` installer | Portable `.tar.gz` |
|---|---|---|
| **OS** | Ubuntu 22.04+, Debian 12+ and derivatives, 64-bit (amd64) | Any 64-bit distribution with glibc 2.35 or newer |
| **Desktop** | X11 or Wayland session | Same |
| **Admin rights** | Needed to install (`sudo apt install`) | Not needed |
| **Disk space / CPU / RAM** | Same as the x64 edition | Same |
| **Python / FFmpeg / Deno** | Bundled | Bundled |
| **Build from source** | Python ≥ 3.11, or Docker from any OS — see [linux/README.md](linux/README.md) | Same |

## Compatibility

There are two Windows editions. The **x64 edition** is the main one; the **32-bit / legacy edition** exists for older
PCs and has these limitations compared with it:

| | x64 edition | 32-bit / legacy edition |
|---|---|---|
| Windows | 10 and 11, 64-bit | 8.1 and 10, 32-bit (also runs on 64-bit) |
| Interface | Qt 6 (PySide6) | Qt 5.15 (PyQt5) — same screens and options |
| SVT-AV1 and VVC/H.266 encoders | ✅ | ❌ No 32-bit builds; the app greys them out. AV1 is still available through libaom, but much slower (104 s vs 1.6 s for the same test video) |
| Browser sniffer (*Search in browser*) | ✅ | ❌ Hidden — Playwright has no 32-bit version |
| JavaScript runtime some video sites need | ✅ Bundled (Node.js, shared with the browser sniffer) | ❌ Not available for 32-bit Windows. yt-dlp uses Node.js if it is installed; without it some videos may fail or show fewer formats |
| License of the packaged app | MIT code + LGPL Qt | MIT code, but the executable is distributed under **GPL v3** (PyQt5 is GPL) |
| Extra requirement | — | Windows 8.1 needs the Universal C Runtime (KB2999226) |
| Tested on | Windows 10/11 64-bit | Windows 11 64-bit only — **not yet tested on a real Windows 8.1 or Windows 10 32-bit PC** |

The legacy edition stays at version **0.3.2** and will not receive new features or fixes; the limitations above are final.

The **Linux edition** has the same features as the x64 edition, including the browser sniffer, SVT-AV1, VVC and Deno.
Its system integration is described in [Linux edition](#linux-edition).

## Download (ready-to-run app)

Grab a build from [Releases](https://github.com/giutr909/Iris-Transcode/releases) — no Python needed; FFmpeg and a JavaScript runtime are bundled.

| OS | Status | File |
|---|---|---|
| Windows 10/11 (x64) | ✅ Available, tested | `IrisTranscode-<ver>-windows-x64-setup.exe` (installer, no admin) or `…-windows-x64.zip` (portable: extract and run `IrisTranscode.exe`) |
| Windows 8.1/10 (32-bit, x86) | ✅ Available — final version 0.3.2, no longer updated; [has limitations](#compatibility) | `IrisTranscode-0.3.2-windows-legacy-x86-setup.exe` (installs as *Iris Transcode Legacy*, next to the x64 edition) or `…-windows-legacy-x86.zip` |
| Linux (x64) | ✅ Available — version 1.0.4, tested on Ubuntu 22.04 / 24.04 and Debian 12 / 13 | `iris-transcode_1.0.4_amd64.deb` (installer) or `IrisTranscode-1.0.4-linux-x64.tar.gz` (portable) — see [Linux edition](#linux-edition) |
| macOS (ARM) | 🚧 Not released yet | — |

> Windows SmartScreen may warn about an "unknown publisher" because the executable isn't code-signed: click **More info → Run anyway**.

**macOS:** the code is cross-platform (CI runs the test suite on Ubuntu, Windows and macOS) and the build script
already has a `.dmg` target, but no executable for macOS has been published or tested yet. Until then, run from
source (below). Help testing is welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

### Linux edition

```bash
sudo apt install ./iris-transcode_1.0.4_amd64.deb   # Ubuntu / Debian (or double-click the file)
iris-transcode                                      # or open "Iris Transcode" from the applications menu
sudo apt remove iris-transcode                      # uninstall (settings in ~/.config/Iris Transcode are kept)
```

- **Portable:** extract the `.tar.gz`, run `IrisTranscode/IrisTranscode`, and optionally
  `IrisTranscode/install-portable.sh` to add a menu entry for your user (no root needed).
- FFmpeg, FFprobe and a JavaScript runtime (Node.js, shared with the browser sniffer) are bundled. *Find in browser* uses a Chromium-based browser already installed (distribution
  or snap package).
- Works on X11 and Wayland. The system tray is used where the desktop provides one. Browser cookies are read through
  the desktop keyring.
- Settings live in `~/.config/Iris Transcode`. Settings from an old OpenDL install are copied on first launch.
- Verify the download with `sha256sum -c SHA256SUMS-1.0.4-linux-x64.txt`.

Building, testing on clean distributions and the differences from the Windows code are covered in
[linux/README.md](linux/README.md) and [linux/docs/ARCHITECTURE.md](linux/docs/ARCHITECTURE.md).

### Building the executable

```bash
cd x64
pip install -e . "pyinstaller>=6" pillow
python scripts/build.py          # output in ./release
```

The script downloads FFmpeg (BtbN full GPL build) with SHA-256 verification (Deno only with `--with-deno`; by default yt-dlp uses the Node.js inside Playwright), runs PyInstaller ([x64/packaging/iris-transcode.spec](x64/packaging/iris-transcode.spec)), smoke-tests the result (`IrisTranscode --self-test`) and packages it for the current OS: Inno Setup installer + zip on Windows (the only target tested so far). The `.deb` + `.tar.gz` (Linux) and `.dmg` (macOS) targets of this script exist but are **experimental and untested**; the published Linux packages are built from [`linux/`](linux) instead (`python linux/scripts/docker_build.py`); on macOS FFmpeg is not downloaded — pass `--ffmpeg-dir` or the app falls back to Homebrew's `ffmpeg`. Each OS must be built on itself — [release.yml](.github/workflows/release.yml) runs the build on all three when a `v*` tag is pushed (or via *Actions → Release → Run workflow*).

## Install from source

This is currently the way to run Iris Transcode on macOS. On Linux, install the [Linux edition](#linux-edition), or
run it from source inside [`linux/`](linux) (see [linux/README.md](linux/README.md)).

Requirements: Python ≥ 3.10 and FFmpeg (on `PATH` or in `x64/bin`). Linux: `sudo apt install ffmpeg` (or your distro's package); macOS: `brew install ffmpeg`.

```bash
git clone https://github.com/giutr909/Iris-Transcode && cd Iris-Transcode/x64
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
python scripts/build.py --tools-only                       # Windows: downloads FFmpeg into x64/bin
iris-transcode                                             # or: python -m iris_transcode
```

> **Windows — FFmpeg for running from source:** run `python scripts/build.py --tools-only` **inside `x64/`**. It
> downloads the same full FFmpeg build that the executable bundles (SHA-256 verified) into `x64/bin`, where
> the app finds them. `x64/bin` is not stored in Git (the files are too large), so run this again after cloning the
> repository, after switching to a branch where the folder is missing, or to update FFmpeg (`--refresh-tools`).
> Without it the app falls back to an FFmpeg on your `PATH`, if any. The compiled executable does not need it —
> FFmpeg is already inside. For the 32-bit edition the same command works inside `x86/` (no Deno there).

### FFmpeg builds
Full-featured builds (x264, x265, SVT-AV1, VP9, zimg, …) are recommended: [BtbN](https://github.com/BtbN/FFmpeg-Builds) (Windows/Linux), [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), or your package manager. Tone mapping and colour conversion need the `zscale` filter (libzimg). HAP, VVC, HE-AAC and JPEG XL need FFmpeg compiled with `snappy`, `libvvenc`, `libfdk_aac` and `libjxl` respectively.

## Limits & legal

- **DRM cannot be broken or bypassed.** The app has no decryption code and never tries to remove or get around copy protection. Encrypted DRM-protected streams cannot be decrypted and stop with code `DL-103`.
- **MXF and MPEG-1/2 only accept broadcast frame rates (23.976–120 fps).** With *Frame rate* on *Original*, other source rates (e.g. 15 fps screen recordings, 12.5 fps or variable-rate web videos) are converted automatically to the nearest standard rate (15 → 30, 12.5 → 25, 29.87 → 29.97) and a notice is shown.
- Not available as output: **LXF** (FFmpeg has no muxer; it can be used as input) and **VC-1/WMV 9** (decode only; WMV 7/8 supported).
- Download only content you own or have permission to download, and respect each site's terms and your local laws. You are responsible for how you use this tool.

## Development

```bash
pip install -e ".[dev]"
ruff check src tests
pytest                       # FFmpeg integration tests are skipped if FFmpeg is missing
python scripts/gen_formats_doc.py   # regenerate docs/FORMATS.md
python scripts/gen_docs.py          # regenerate docs/API.md and docs/ERROS.md
```

See [docs/ARCHITECTURE.md](x64/docs/ARCHITECTURE.md) and [CONTRIBUTING.md](CONTRIBUTING.md). To build the executable, use `scripts/build.py` (see above).

## License

Iris Transcode's own code is under the [MIT License](LICENSE). It calls FFmpeg as an external program and uses yt-dlp (Unlicense), PySide6/Qt (LGPL v3) and Playwright (Apache 2.0) as libraries. The ready-made builds also ship a **GPL** build of FFmpeg and other third-party components under their own licenses — see [THIRD_PARTY_NOTICES.txt](x64/packaging/THIRD_PARTY_NOTICES.txt).
