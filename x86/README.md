# Iris Transcode — x86 / legacy edition (in progress)

Edition of Iris Transcode for **older Windows: 8.1 and 10, 32-bit (x86) and 64-bit**.

This folder started as an exact copy of [`x64/`](../x64) (version 0.2.0) and is being ported. The x64 edition is not
changed by this work.

## Planned changes

| Component | x64 edition | x86 / legacy edition |
|---|---|---|
| UI toolkit | PySide6 / Qt 6 (Windows 10+) | PySide2 / Qt 5.15 (Windows 8.1+, 32-bit) |
| Python | ≥ 3.10 | 3.10 – 3.12 (last versions supporting Windows 8.1; 32-bit build) |
| FFmpeg | BtbN full GPL build (win64) | A 32-bit Windows build (source to be defined); some codecs may be missing |
| Deno (YouTube JS runtime) | Bundled | Not available for 32-bit Windows — some YouTube videos may fail |
| Browser sniffer (Playwright) | Available | Disabled (no 32-bit driver) |
| Output files | `…-windows-x64-setup.exe` / `.zip` | `…-windows-x86-setup.exe` / `.zip` |

## Status

- [x] Copy of the x64 edition
- [ ] Port UI from PySide6 to PySide2
- [ ] Build script: 32-bit Python, 32-bit FFmpeg, no Deno/Playwright
- [ ] Installer (Inno Setup) for x86, `MinVersion=6.3` (Windows 8.1)
- [ ] Test on Windows 8.1 and Windows 10 32-bit
