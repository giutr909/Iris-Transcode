# Changelog

## 1.0.6
- **Security hardening (Windows x64 & Linux)**:
  - Sanitized direct FFmpeg `-headers` against CRLF injection and restricted direct FFmpeg downloads to `http`/`https` with `-protocol_whitelist http,https,tcp,tls,crypto`.
  - Fixed Windows backslash (`\`), `$`, and `~` sanitization in `opts.filename` and blocked `.` / `..` playlist folder traversal in `UniqueNamePP`.
  - Added `http`/`https` scheme validation, proxy support, and a 10 MB read cap to thumbnail loaders (`_fetch_thumb_bytes`).
  - Redacted URL credentials and sensitive query tokens in error logs (including `job.title`), enforced `0o600` POSIX permissions on `config.json`, error logs, and cookie files (`sniffed-cookies.txt`, `cookies-*.txt`), and capped imported XML preset files at 2 MB.
  - Fixed 2-pass `-passlogfile:v` cleanup in `converter.py` and guarded legacy `OldUninstaller()` HKCU lookup with `IsAdminInstallMode` in the Windows Inno Setup installer.
  - Removed IDE metadata (`.vs/`) from Git tracking and added Dependabot monitoring (`.github/dependabot.yml`).

## 1.0.5
- **Secure update checker (Windows x64 & Linux)**: automatic startup check and manual check under **Settings → Updates** using public **GitHub Releases** (zero tokens or secrets embedded in the app).
- **Cryptographic verification (Ed25519 + SHA-256)**: *fail-closed* verification of `SHA256SUMS.json` signed with Ed25519 (RFC 8032, `SHA256SUMS.json.sig`), strict HTTPS transport (TLS ≥ 1.2 + GitHub host allowlist), anti-downgrade SemVer checks, and streaming SHA-256 + exact size validation of the downloaded installer before opening it.
- **Offline release signing tool**: added `scripts/sign_release.py` (`init`, `sign`, `verify`) storing the encrypted private key outside the Git repository.

## 1.0.4
- **Performance & stability**: throttled queue progress updates (~100 ms) for smoother UI during simultaneous jobs; prevented duplicate Sniffer browser windows (focuses the open one instead); bounded carousel thumbnail downloads with a 4-worker thread pool.
- **Direct FFmpeg fallback**: session cookies from `cookies.txt` or browser extraction are now forwarded in the `Cookie:` header when streaming directly via FFmpeg.
- **Linux edition**: smaller package size (reuses Playwright's Node.js runtime by default with Deno opt-in via `--with-deno`, and trims unused `QtNetwork`/translation/TLS/Playwright type files) plus resilient browser cookie handling (`DL-117`, `DL-118`, `DL-119`).
- **App icon**: multi-resolution Windows `.ico` (`16`–`256` px) and app icon displayed in the main window and sidebar.

## 1.0.3
- **Browser sniffer**: removed invasive EME/DRM script injection and blocking confirmation popups; improved `.m3u8` / `.mpd` detection (including URLs with query parameters), lowered audio capture threshold (`16 KB`), ignored HTTP error probes (`>= 400`), forwarded `Authorization` / `Referer` headers, and added automatic browser channel fallback (`msedge` / `chrome` / Chromium).
- **HLS & direct streams**: automatic retry with FFmpeg HLS downloader when native HLS fails, plus direct FFmpeg stream fallback for captured streams; removed false-positive generic `<ContentProtection>` DRM detection in DASH manifests.
- **Direct images & UI handoff**: added direct image URL detection/download (`fetch_info` and `download`), removed blocking confirmation popup on image-only links, and forwarded selected quality, container, HLS mode, and metadata options from the Download page to sniffed downloads.

## 1.0.2
- Updated `yt-dlp` to `2026.12.12` (with `yt-dlp-ejs` `0.9.0`) for up-to-date site extractors.
- Fixed browser cookie extraction on Windows for **Opera GX** and **Opera Air** (auto-detects the newest
  Opera profile under `%APPDATA%\Opera Software` instead of failing on `Opera Stable` only).
- Public downloads no longer fail across all sites when the configured browser's cookie database is locked,
  encrypted with DPAPI, or missing; cached cookies are reused when available, and login-protected failures
  now show clear error codes (`DL-117`, `DL-118`, `DL-119`).

## 1.0.1
- Windows x64: **smaller install — about 385 MB instead of 518 MB** (installer about 117 MB instead of 156 MB).
  Nothing changes in features: YouTube now uses the JavaScript runtime that already comes with the browser
  sniffer instead of a second, separate one, and unused interface libraries (software OpenGL, network/TLS modules
  and translations of the interface toolkit) are no longer shipped. Updating over an older version removes the
  files that are no longer needed.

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

## 0.3.3
- Download → container **MP4**: videos no longer fail in video editors (*"Error decoding full resolution media"*
  when rendering). The best streams of many sites are VP9 / AV1 video with Opus audio, which were copied into the
  .mp4 unchanged and could not be decoded at full resolution by editing software. Now, at the same resolution,
  H.264 + AAC streams are preferred; when only VP9 / AV1 / Opus exist (e.g. above 1080p), the file is converted
  to H.264 + AAC at a constant frame rate right after the download. *Automatic*, MKV and WebM keep the original
  codecs.

## 0.3.2
- Download → *Find in browser*: streams found in the browser failed in the queue when the manifest was served
  from the site's own video server (e.g. news sites): the HLS / DASH stream was handed to the site's page
  reader instead of being downloaded directly. Detection and conversion were fine; the stream is now always
  downloaded directly.
- *Find in browser*: when the page's player uses **DRM protection** (encrypted playback) a warning appears at
  once, the streams are tagged, and sending one to the queue asks for confirmation. DRM-protected
  HLS streams now fail with the clear code **DL-103** instead of an unexplained FFmpeg error.
- *Find in browser*: ad clips (pre-roll) are no longer listed as the page's video.

## 0.3.1
- Converter: **still images can no longer be converted to video**. Images (JPEG, PNG, TIFF, WebP…) with output
  *Video / Audio* are refused with a clear message; in a mixed list you can convert only the other files. For
  images, choose *Image* or *Image sequence*.
- Converter: the **Delete** key removes the selected files from the list.
- Converter: **right-click menu** on the file list (and on the empty drop area): **Add… | Remove | Clear**.
- Converter: **long file names** no longer break the look of the file list: they are shortened in the middle
  (the extension stays visible, the full path is in the tooltip) and the list never scrolls sideways.
- Window buttons: the **× − +** symbols are now drawn exactly in the centre of the circles.

## 0.3.0
- New look (**Aurora**), light and dark: soft colourful gradient background, translucent glass panels and one accent
  colour used sparingly. **Light is the default on first run**. The switch at the bottom of the sidebar saves the
  choice at once, and Settings → Theme has **Restore default**.
- New fonts (SIL Open Font License, bundled): Plus Jakarta Sans for all text and Unbounded for the app name
  (**IRIS / TRANSCODE**).
- Frameless window with macOS-style close / minimise / maximise buttons. Drag the window by the sidebar,
  double-click to maximise, resize by the edges.
- Smooth animations: windows, menus and dialogs fade in and out, pages cross-fade, status and error messages
  appear softly, progress bars glide, and the sidebar highlight follows the mouse.
- Nothing is hidden or cut off any more at the minimum window size (980×640):
  - Converter: presets move to a second line, form labels go above their fields when space is short, and the
    file buttons fit.
  - Queue: the Title column no longer disappears.
- Queue: columns always fill the table in fixed proportions; headers and contents are centred, with soft
  separators. Rows grow so long text wraps instead of being cut, and the progress bars are rounded.
  **Failed or cancelled** items are shown in red (text and bar).
- Queue: the right-click menu groups its actions (open | pause / restart | cancel | clear) and clearly highlights
  the item under the mouse.
- Download: smaller media preview (176×99), to save space.

## 0.2.2
- Download: social-media links with **images only** no longer fail with “no video”: a box says the link
  has only images and **OK** downloads them in their original format and resolution (Cancel gives up). Downloading
  without analysis falls back to the images automatically.
- Download: **carousels / posts with several media** (videos and images) list their media with thumbnails after
  *Analyze* — download all of them or only the ones ticked. Photos inside posts and embedded cards are included.
- Settings → Download: **Create a folder named after the playlist** (on by default) — also applies to playlist links
  downloaded without analysis.
- Queue: the *Remaining* column became **Encoder** (what each task produces, e.g. `H.264 + AAC-LC 192 kbps · MP4`,
  `MP3 · CBR 320 kbps`); *Speed* shows **fps** for video conversions and **MB/s** for downloads and audio
  instead of FFmpeg's `0.0x`.

## 0.2.1
- New **32-bit / legacy edition** for Windows 8.1 and 10 (x86 and x64), in `x86/` (PyQt5 / Qt 5.15, Python 3.11,
  32-bit FFmpeg); installs as *Iris Transcode Legacy* next to the main edition. The main edition moved to `x64/`.
- Converter: new **Scan type** option — Automatic (keep the source's), Progressive, Interlaced TFF / BFF. Interlaced
  encoding for H.264, ProRes, XDCAM, XAVC, AVC-Intra, MPEG-2 and DV (fields kept losslessly in FFV1 / uncompressed /
  QuickTime Animation / PNG / TIFF); interlaced sources are deinterlaced (bwdif) for progressive output, field order
  is converted when needed, 50p/59.94p sources are woven into 25i/29.97i, and resizing keeps the fields apart.
  The source's scan type is detected from its frames. Unsupported choices are greyed out with the reason.
- Fixed: the *DVCPRO HD 1080i50* profile produced progressive video; it is now interlaced (TFF).
- Fixed: converting to **MXF** (any codec) or **MPEG-1/2/XDCAM** failed when the source had a non-broadcast frame
  rate (e.g. 15 fps); the rate is now converted automatically to the nearest standard one, with a notice.

## 0.2.0
- Renamed the project to **Iris Transcode** (package `iris_transcode`, executable `IrisTranscode`, installers
  `IrisTranscode-<ver>-…`). The Windows installer removes an old OpenDL install; settings are copied on first run.
- Queue: **Pause / Resume** in the right-click menu (one entry that follows the item's state); paused queued tasks
  wait, downloads hold their transfer, conversions suspend FFmpeg.
- Simultaneous tasks: **0 = no limit** (default 4).
- Errors now show a **code and a possible cause** (`[DL-108] …`, table in docs/ERROS.md); the queue shows the code.
- Optional **TXT error log** (title, link, timecode, start/error date-time, code, possible cause) — Settings.
- Converter: **save presets and import/export them as XML**; the “Advanced” tab (trim / extra args) was removed.
- Downloads of the same video are numbered instead of overwritten: `Title.mp4`, `Title(2).mp4`, …
- Documentation: user guide (pt-BR/en), generated code reference and error-code table (`scripts/gen_docs.py`).

## 0.1.0
- Download: "Audio only" mode with MP3 (CBR 8–320 kbps, VBR V0–V9), WAV and AIFF (8/16/24/32-bit int, 32/64-bit
  float), OGG Vorbis (Q-1–Q10, ABR 32–500 kbps), M4A/AAC, Opus, FLAC; sample rate and channels selectable.
- Download: leaner, faster analysis (writes nothing, skips YouTube HLS/DASH manifests and translated captions,
  caches browser cookies for 15 min); "Download" works without analysing (also cancels a running analysis) and the
  queue picks up the real title.
- Queue: "Clear errors" button and right-click menu (Play, Show in Explorer, Restart, Cancel, Clear); multi-select.
- UI in English, Spanish and Portuguese (Brazil) — Settings → Language.
- Closing the window can minimise Iris Transcode to the system tray and keep downloading (Settings → When closing).
- Defaults: output folder = the user's Downloads folder, 4 simultaneous tasks (old configs are migrated).
- Spin boxes show up/down arrows; combo boxes show a "…" button.
- Initial release: yt-dlp downloader (HLS/DASH, playlists, cookies), browser sniffer, FFmpeg converter with the full
  container/codec/colour/alpha option matrix, image sequences, job queue, dark/light UI.
- Standalone builds (`scripts/build.py`): Windows installer + portable zip with FFmpeg and Deno (YouTube JS
  runtime) bundled; `--self-test` flag; app icon. Linux .deb/.tar.gz and macOS .dmg targets exist in the script but
  are experimental — not released or tested yet.
