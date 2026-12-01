# Changelog

## 0.2.0 — unreleased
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
