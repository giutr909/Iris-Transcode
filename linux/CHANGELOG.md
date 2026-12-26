# Changelog — Linux edition

From 1.0.0 on, the Linux and Windows x64 editions share one version number. For the history of the shared
features see the [main changelog](../CHANGELOG.md).

## 1.0.6
- **Security hardening**:
  - Sanitized direct FFmpeg `-headers` against CRLF injection and restricted direct FFmpeg downloads to `http`/`https` with `-protocol_whitelist http,https,tcp,tls,crypto`.
  - Fixed `opts.filename` sanitization and blocked `.` / `..` playlist folder traversal in `UniqueNamePP`.
  - Added `http`/`https` scheme validation, proxy support, and a 10 MB read cap to thumbnail loaders.
  - Redacted URL credentials and sensitive query tokens in error logs (including `job.title`), enforced `0o600` POSIX permissions on `config.json`, error logs, and cookie files, and capped imported XML preset files at 2 MB.
  - Fixed 2-pass `-passlogfile:v` cleanup in `converter.py`.

## 1.0.5
- **Secure update checker**: automatic startup check and manual check under **Settings → Updates** using public **GitHub Releases** (zero tokens or secrets embedded in the app).
- **Cryptographic verification (Ed25519 + SHA-256)**: *fail-closed* verification of `SHA256SUMS.json` + `SHA256SUMS.json.sig` (RFC 8032), strict HTTPS transport (TLS ≥ 1.2 + GitHub host allowlist), anti-downgrade SemVer checks, and streaming SHA-256 + size validation of downloaded `.deb` / `.tar.gz` packages.
- **Offline release signing tool**: added `scripts/sign_release.py` (`init`, `sign`, `verify`) with encrypted private keys stored outside the Git repository.

## 1.0.4
- **Performance & stability**: throttled queue progress updates (~100 ms), single-window Sniffer guard, and 4-worker thumbnail pool.
- **Direct FFmpeg fallback & cookies**: forwards `Cookie:` header in direct FFmpeg fallback; ported safe browser cookie resolution (`DL-117`, `DL-118`, `DL-119`) from Windows x64.
- **Smaller Linux install**: reuses Playwright's Node.js runtime by default (Deno opt-in via `--with-deno`) and trims unused `QtNetwork`, translation, TLS, and Playwright TypeScript files.
- **App icon**: displays the app icon in the main window and sidebar.

## 1.0.3
- **Browser sniffer**: removed invasive EME/DRM script injection and blocking confirmation popups; improved `.m3u8` / `.mpd` detection (including URLs with query parameters), lowered audio capture threshold (`16 KB`), ignored HTTP error probes (`>= 400`), and forwarded `Authorization` / `Referer` headers.
- **HLS & direct streams**: automatic retry with FFmpeg HLS downloader when native HLS fails, plus direct FFmpeg stream fallback for captured streams; removed false-positive generic `<ContentProtection>` DRM detection in DASH manifests.
- **Direct images & UI handoff**: added direct image URL detection/download (`fetch_info` and `download`), removed blocking confirmation popup on image-only links, and forwarded selected quality, container, HLS mode, and metadata options from the Download page to sniffed downloads.

## 1.0.0
First major release. **Windows x64 and Linux now share one version number** (the Linux edition jumps from 0.1.0
to 1.0.0).
- New: **Settings → Rendering** — choose where video is encoded: **Automatic** (default), **GPU** (graphics card)
  or **CPU** (processor). GPU encoding is several times faster (about 3× for 1080p H.264 in our tests).
- The options follow the computer: on first launch each GPU encoder is checked with a short test encode, and only
  the ones that really work are offered (H.264, HEVC and AV1, 8 or 10-bit, depending on the graphics card and
  driver). Settings shows the graphics card and the working encoders; **Detect again** re-tests them after a driver
  update. Computers with more than one GPU can choose which encoder to use. On Linux, VA-API is supported too.
- **Automatic** uses the GPU when it produces exactly the requested format and keeps the CPU for everything else and
  for the *Slow* / *Very slow* speeds. **GPU** uses it whenever possible.
- The GPU never lowers the requested quality: 4:2:2, 4:4:4, alpha, lossless, 2-pass, interlaced output, 10-bit the
  card cannot encode and professional formats stay on the CPU (in GPU mode a warning explains why).
- If the GPU fails during a task, the task is redone on the CPU automatically. The queue shows when the GPU is used.
- Downloads: the conversion to editor-friendly H.264 (MP4) also follows the Rendering choice.
- Only encoding moves to the GPU: decoding and all filters (scaling, colour, tone mapping, deinterlacing) are
  unchanged, so every existing option keeps working the same.
- `--self-test` also reports the graphics card and the working GPU encoders.

## 0.1.0
First Linux release, ported from the Windows x64 0.3.3 code: same features, interface and conversion catalogue.
- Installer **.deb** for Ubuntu 22.04+ and Debian 12+ (amd64) and derivatives: installs to `/opt/iris-transcode`,
  adds the `iris-transcode` command, the applications-menu entry, icons in every size, software-centre metadata
  and a man page. `sudo apt remove iris-transcode` removes everything except your settings.
- Portable **.tar.gz** for any distribution with glibc 2.35 or newer, with `install-portable.sh` to add a menu
  entry for the current user without root.
- FFmpeg / FFprobe (static build) and the Deno JavaScript runtime are bundled: nothing else to install.
- Works on X11 and Wayland sessions; the window is linked to its menu entry (correct icon in the dock and
  task switcher).
- Settings in `~/.config/Iris Transcode` (honours `XDG_CONFIG_HOME`); the default output folder follows
  `xdg-user-dirs`, so localised Downloads folders are found. Settings of an old OpenDL install are copied on
  first launch.
- Queue → **Show in folder** opens the file manager with the file selected (freedesktop D-Bus interface), or the
  folder when the file manager does not support it.
- **Pause / Resume** of conversions freezes and continues FFmpeg with the standard process signals.
- **Find in browser**: choose *Automatic*, Google Chrome, Chromium or Microsoft Edge; Chromium from the
  distribution or as a snap is detected. A clear message appears when no supported browser is installed.
- **Browser cookies**: Chromium-based browsers are unlocked through the desktop keyring (GNOME Keyring or
  KWallet); Firefox works directly.
- Programs started by the app (file manager, browsers, a system FFmpeg) no longer inherit the bundled libraries,
  which could make them crash.
- System tray: used where the desktop provides one (KDE Plasma, Cinnamon, MATE, Xfce, Budgie, GNOME with the
  AppIndicator extension); without a tray, closing the window quits.
- New `--version` option; `--self-test` also reports the system, glibc and Qt versions.
