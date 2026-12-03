# Iris Transcode — x86 / legacy edition

Edition of Iris Transcode for **older Windows: 8.1 and 10, 32-bit (x86) and 64-bit**.

> **This edition is no longer updated.** Version **0.3.2** is its final and most stable release. New features and
> fixes go only into the [x64 edition](../x64).

This folder started as a copy of [`x64/`](../x64) (version 0.2.0) and was ported to Qt 5. The x64 edition is not
changed by this work.

## Differences from the x64 edition

| Component | x64 edition | x86 / legacy edition |
|---|---|---|
| UI toolkit | PySide6 / Qt 6 (Windows 10+) | **PyQt5 / Qt 5.15** (Windows 8.1+, 32-bit) |
| Python | ≥ 3.10, 64-bit | **3.11** (last Python officially supporting Windows 8.1; current yt-dlp needs ≥ 3.11) |
| yt-dlp | Latest | Latest (same) |
| FFmpeg | [BtbN](https://github.com/BtbN/FFmpeg-Builds) win64 GPL | [defisym/FFmpeg-Builds-Win32](https://github.com/defisym/FFmpeg-Builds-Win32) 9.0 win32 GPL (same build scripts, SHA-256 verified) |
| Deno (JS runtime for some video sites) | Bundled | Not bundled in 32-bit builds (no official build); yt-dlp falls back to Node.js if installed |
| Browser sniffer (Playwright) | Available | Hidden in 32-bit builds (no 32-bit `greenlet` wheel); optional extra `.[sniffer]` on 64-bit |
| Licence of the packaged app | MIT code + LGPL Qt | MIT code, but the **binary is GPL v3** (PyQt5 is GPL) |
| Output files | `…-windows-x64-setup.exe` / `.zip` | `…-windows-legacy-x86-setup.exe` / `.zip` (or `legacy-x64` when built with 64-bit Python) |
| Installer | `Iris Transcode`, Windows 10+ | `Iris Transcode Legacy`, Windows 8.1+, installs side by side with the x64 edition |

Code changes in `src/` compared with x64: `PySide6` → `PyQt5` imports (`pyqtSignal`, `QAction` in `QtWidgets`),
high-DPI scaling enabled explicitly (`app.py`), a `FormLayout` with `setRowVisible` for Qt 5 (`ui/common.py`),
no semibold font on checked/selected states (Qt 5 clips the text), and the browser sniffer hidden when Playwright is
missing.

## Requirements on the target PC

Windows 8.1 or 10 (32 or 64-bit) with the **Universal C Runtime** (KB2999226 — installed by Windows Update; already
part of Windows 10). No browser is needed (no browser sniffer in 32-bit builds).

## Building

Needs a **32-bit Python 3.11** (e.g. the official
[python-3.11.9.exe](https://www.python.org/downloads/release/python-3119/) — the x86 installer, not amd64):

```bash
cd x86
py -3.11-32 -m venv .venv            # or: <path to 32-bit python.exe> -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]" pillow
python scripts/build.py              # -> release/IrisTranscode-<ver>-windows-legacy-x86(.zip | -setup.exe)
```

## Status

- [x] Copy of the x64 edition
- [x] Port UI from PySide6 to PyQt5 (Qt 5.15)
- [x] Build script: 32-bit Python, 32-bit FFmpeg, no Deno/Playwright
- [x] Installer (Inno Setup) for x86, `MinVersion=6.3` (Windows 8.1)
- [x] Released (since 0.2.1; final version 0.3.2 — no further updates)
- [ ] Test on a real Windows 8.1 and Windows 10 32-bit machine
