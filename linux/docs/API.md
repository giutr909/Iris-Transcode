# Referência do código (API)

> Gerado por `python scripts/gen_docs.py` a partir das docstrings — não edite à mão.
> Para usar o aplicativo, veja o [Guia do usuário](GUIA_DO_USUARIO.md).

Pacote `iris_transcode`: `core/` não depende de Qt (pode ser usado em scripts e testes); `ui/` é a interface PySide6.

## `iris_transcode`

Iris Transcode — open-source video downloader and converter (Linux edition).

## `iris_transcode.app`

Application entry point.

### `main(argv: list[str] | None = None) -> int`

Start the desktop app (or run ``--self-test``). Returns the process exit code.

### `self_test() -> int`

Headless check used by the build: every module imports and the bundled tools are found.

Exit code 0 = OK. The report goes to $IRIS_TRANSCODE_SELFTEST_OUT (windowed builds have no stdout).

## `iris_transcode.core.builder`

Translate :class:`ConvertSettings` into FFmpeg command lines.

This module is pure (no subprocess calls) so it can be unit-tested without FFmpeg.
Pass a :class:`~iris_transcode.core.ffmpeg.Capabilities` to adapt to the local build; with
``caps=None`` every encoder/filter is assumed to exist.

### class `BuildError`

The requested combination cannot be encoded.


### class `BuildResult`

FFmpeg command line(s) for one conversion plus the output path and any non-blocking warnings.


### class `ScanPlan`

How the scan type is handled in one conversion.


### `build_convert(src: Path, out_dir: Path, s: ConvertSettings, info: MediaInfo | None = None, caps: Capabilities | None = None, ffmpeg: str = ffmpeg, passlog: str | None = None, render: RenderPolicy | None = None) -> BuildResult`

Translate :class:`ConvertSettings` into FFmpeg command(s) for ``src`` → ``out_dir``.

``render`` (GPU / CPU / automatic, from Settings) may send the video to a GPU encoder; ``None`` = CPU.
Raises :class:`BuildError` when the combination cannot be encoded with this FFmpeg.

### `effective_duration(s: ConvertSettings, info: MediaInfo | None) -> float`

Output duration in seconds (for progress), honouring trim settings.

### `gpu_choice(s: ConvertSettings, render: RenderPolicy | None, codec: VideoCodec, mode: str, chroma: str, depth: int, model: str, alpha: bool, interlaced: bool, warnings: list[str]) -> HwChoice | None`

GPU encoder for this encode, or ``None`` for the CPU.

The GPU is used only when it produces exactly what was asked (4:2:0, no alpha, progressive, a bit depth the
GPU really encodes, constant quality or bitrate): it never silently lowers the output. In “GPU” mode the reason
for falling back to the CPU is reported as a warning.

### `output_extension(s: ConvertSettings) -> str`

File extension (without dot) the settings will produce, e.g. ``mp4`` or ``png``.

### `parse_time(text: str) -> float | None`

Parse ``HH:MM:SS(.ms)``, ``MM:SS`` or plain seconds into seconds (``None`` if empty/invalid).

### `pick_encoder(codec: VideoCodec, rate_mode: str, caps: Capabilities | None) -> str`

First encoder of the codec that this FFmpeg has (``None`` if none is available).

### `scan_plan(s: ConvertSettings, info: MediaInfo | None, codec: VideoCodec, opt: Option | None, warnings: list[str]) -> ScanPlan`

Resolve the requested scan type against the source and what the codec / profile can encode.

### `standard_fps(src: float) -> str | None`

Broadcast frame rate (MXF, MPEG-1/2) to use for a source rate; ``None`` when the source already uses one.

Rates close to a standard one (variable frame rate, 29.87…) snap to it; lower rates go to an exact multiple when
there is one (15 → 30, 12.5 → 25, 12 → 24), otherwise to the next standard rate (20 → 24).

### `target_height(s: ConvertSettings, info: MediaInfo | None) -> int`

Output height for the chosen resolution preset (``None`` = keep the source size).

### `unique_path(path: Path) -> Path`

``path`` itself if free, otherwise ``name (2).ext``, ``name (3).ext``... so nothing is overwritten.

### `validate(s: ConvertSettings) -> list[str]`

Return a list of blocking problems with the settings (empty if OK).

## `iris_transcode.core.config`

Persistent application configuration (JSON in the user config directory).

### class `AppConfig`

Everything the app remembers between runs (saved as JSON in the user's config folder).

- **`convert_settings() -> ConvertSettings`** (método) — Last conversion settings used on the Converter page (trim/extra args always cleared).
- **`error_log_folder`** (propriedade) — Folder where ``IrisTranscode-erros.txt`` is written.

### `load_config() -> AppConfig`

Read the saved configuration (migrating older versions); defaults if missing or unreadable.

### `save_config(cfg: AppConfig) -> None`

Write the configuration to disk.

## `iris_transcode.core.converter`

Run FFmpeg conversions with progress reporting and cancellation.

### class `ConvertError`

FFmpeg exited with an error; the message holds the last lines FFmpeg printed.


### `convert_file(job: Job, src: Path, out_dir: Path, settings: ConvertSettings, ffmpeg: Path, caps: Capabilities | None, progress_scale: tuple[float, float] = (0.0, 1.0), info: MediaInfo | None = None, render: RenderPolicy | None = None) -> Path`

Convert one file inside a job; ``progress_scale`` maps progress into a sub-range of the job.

``render`` (Settings → Renderização) may encode the video on the GPU; if the GPU encode fails (driver error, no
free encoder session...) the same conversion runs again on the CPU.

### `run_commands(result: BuildResult, duration: float, on_progress: Callable[[float, str], None], cancel: threading.Event, paused: Callable[[], bool] | None = None) -> None`

Execute the commands of a :class:`BuildResult` sequentially (2-pass aware).

``on_progress(fraction, speed)`` is called as FFmpeg reports progress; setting ``cancel`` stops FFmpeg and
removes the partial output; while ``paused()`` returns True the FFmpeg process is suspended.

### `speed_text(fps: float, written: int, elapsed: float, frames: int = 0) -> str`

Readable processing speed for the queue: frames per second for video, else KB/MB per second written (audio).

## `iris_transcode.core.downloader`

Downloading media with yt-dlp (YouTube, X/Twitter, Instagram, TikTok, Facebook, HLS/DASH, ...).

### class `AudioConvertPP`

yt-dlp post-processor that re-encodes the downloaded audio with FFmpeg (audio-only mode).

- **`run(info: dict[str, Any])`** (método) — Run the PostProcessor.

### class `DownloadFailure`

A download/analysis failure; ``str()`` gives "[code] title / possible cause / technical detail".


### class `DownloadOptions`

Everything chosen on the Download page for one link (quality, audio format, subtitles...).


### class `Mp4CompatPP`

yt-dlp post-processor: converts the codecs a video editor cannot decode (VP9/AV1, Opus...) in an MP4.

- **`run(info: dict[str, Any])`** (método) — Run the PostProcessor.

### class `UniqueNamePP`

Right before each download is named, pick a file name that does not overwrite an earlier download of the same video.

- **`run(info: dict[str, Any])`** (método) — Run the PostProcessor.

### `analysis_options(opts: DownloadOptions, ffmpeg: Path | None) -> dict[str, Any]`

Lean yt-dlp options for the metadata pass: nothing is written and costly extras are skipped.

Long videos/streams are the slow case: their HLS/DASH manifests can be huge, and YouTube also lists ~150
translated caption tracks. The download pass re-extracts with everything enabled, so skipping them here
only drops a few duplicate rows from the format list.

### `audio_encode_args(fmt: str, quality: str = , sample_rate: str = source, channels: str = source) -> tuple[str, list[str]]`

Extension and FFmpeg output arguments (codec, quality, sample rate, channels) for an audio format.

### `audio_fallback_args(fmt: str, quality: str, sample_rate: str = source, channels: str = source) -> list[str] | None`

Safer arguments to retry with when the source turned out to be mono or at an unusual rate.

### `audio_quality_items(fmt: str) -> list[tuple[str, str]]`

``(key, label)`` choices of quality/bitrate for an audio-only format (best first).

### `audio_rate_items(fmt: str) -> list[tuple[str, str]]`

``(key, label)`` sample-rate choices for an audio-only format (``source`` first).

### `clean(text: str) -> str`

Strip terminal colour codes from a yt-dlp message.

### `diagnostics() -> list[str]`

Environment hints shown in Settings (JS runtime for YouTube, yt-dlp version...).

### `download(job: Job, opts: DownloadOptions, ffmpeg: Path | None, scale: tuple[float, float] = (0.0, 1.0)) -> list[Path]`

Download inside a job. Returns the produced file paths.

A post whose media were chosen on the Download page (``opts.media_items``) downloads just those; a link
downloaded without analysis that turns out to hold only images (no video) downloads its images.

### `download_summary(opts: DownloadOptions) -> str`

What a download produces, for the queue's "Encoder" column (e.g. ``Vídeo 1080p · MP4``, ``MP3 · CBR 320 kbps``).

### `fetch_info(opts: DownloadOptions, ffmpeg: Path | None = None) -> dict[str, Any]`

Resolve metadata for a URL without downloading. Returns a compact dict for the UI.

### `format_selector(opts: DownloadOptions) -> str`

yt-dlp ``format`` expression for the chosen quality (or the explicit format id).

### `friendly_error(raw: str) -> str`

Turn a yt-dlp error into the user-facing text: [code] title, possible cause and technical detail.

### `has_playlist_param(url: str) -> bool`

True for links like youtube.com/watch?v=X&list=Y (a video opened inside a playlist or Mix).

### `human_bytes(n: float | None) -> str`

Readable size, e.g. ``12.3 MB`` (empty for unknown).

### `human_eta(sec: float | None) -> str`

Readable remaining time, e.g. ``4:05`` or ``1:02:03``.

### `image_ext(url: str, content_type: str | None = None) -> str`

Extension of a downloaded image: from its Content-Type, else the link (``?format=png``, ``.webp``...).

### `js_runtimes() -> dict[str, dict[str, str]]`

JavaScript runtimes for yt-dlp (needed by YouTube): bundled Deno or Playwright's Node.js, then PATH.

### `list_post_media(opts: DownloadOptions, ffmpeg: Path | None = None) -> tuple[list[dict[str, Any]], str]`

Media of a post (see :func:`_post_media`) — used when "Download" is clicked without analysing first.

### `looks_like_playlist(url: str) -> bool`

True when a link points to a playlist / album / set (or carries a ``list=`` parameter).

### `manifest_drm(text: str) -> str`

DRM system named by an HLS / DASH manifest (``Widevine``, ``PlayReady``, ``FairPlay``, ``DRM``) or ``""``.

### `mp4_compat_args(video_codec: str, audio_codec: str, has_audio: bool, fps: float, remux: bool = False, gpu: hwaccel.HwChoice | None = None) -> list[str] | None`

FFmpeg arguments that make an editor-friendly MP4; ``None`` when nothing needs doing.

``remux``: the input is not an MP4 yet (a single-file download yt-dlp did not merge), so it is rewritten even
when its codecs are already fine. ``gpu``: encode the H.264 on this GPU encoder instead of libx264 (its
global options, see :func:`hwaccel.pre_input_args`, go before ``-i``).

### `playwright_node() -> Path | None`

The Node.js runtime shipped inside Playwright's driver (always present: Playwright is a core dependency).

Reusing it for yt-dlp avoids bundling a second JavaScript runtime (~100 MB).

### `release_names(names: list[str]) -> None`

Forget file names reserved by a finished download.

### `standard_fps(fps: float) -> str`

FFmpeg ``-r`` value: the broadcast rate closest to ``fps`` (within 1 %), else ``fps`` rounded.

### `stream_drm(url: str, ydl_opts: dict[str, Any] | None = None) -> str`

Fetch a stream's manifest (and the first variant of an HLS master) and report its DRM system, if any.

### `unique_suffix(stem_path: Path, ext: str, taken: set[str] | None = None) -> str`

"" if ``stem_path.ext`` is free, else "(N)" with the smallest N >= 2 that is free.

### `ydl_options(opts: DownloadOptions, ffmpeg: Path | None) -> dict[str, Any]`

Full yt-dlp options dict for a download (output template, cookies, proxy, post-processors).

## `iris_transcode.core.errorlog`

Optional plain-text error log (Settings → "Salvar log de erros em TXT").

Each failed job appends one block to ``<folder>/IrisTranscode-erros.txt``::

    ===== 2026-12-01 14:03:22 =====
    Título: Meu vídeo
    Link: https://...
    Tipo: Download
    Minutagem: duração 01:23:45 · erro em ~00:35:10 (42%)
    Início: 2026-12-01 14:01:00
    Erro: 2026-12-01 14:03:22
    Código: DL-108
    Mensagem: Acesso negado pelo site (403).
    Possível causa: ...
    Detalhe técnico: ...

### `append(job: Job, folder: Path) -> Path`

Append the job's error to the log file in ``folder``; returns the log path.

### `format_entry(job: Job) -> str`

Text block describing a failed job (title, link, timecode, times, code, cause, detail).

## `iris_transcode.core.errors`

Error codes: turn any failure (yt-dlp, FFmpeg, disk, network...) into a code, a short title and a likely cause.

Every error shown to the user looks like::

    [DL-108] Acesso negado pelo site (403).
    Possível causa: o site bloqueia downloads sem login ou de fora do navegador. ...

    Detalhe técnico: <last line of the original message>

Code families: ``DL`` download/site, ``NET`` network, ``FF`` FFmpeg/conversion, ``CV`` conversion settings,
``IO`` disk/files, ``GEN`` anything else. The full table is in docs/ERROS.md (generated from ``CATALOG``).

### class `AppError`

An error that already knows its code. ``str(err)`` is the full user-facing text.


### class `ErrorInfo`

A classified error: code (e.g. ``DL-108``), title, likely cause and technical detail.

- **`format() -> str`** (método) — Full user-facing text: ``[code] title``, possible cause and technical detail.
- **`short`** (propriedade) — ``code · title`` — used in the queue's status column.

### `classify(exc: BaseException, origin: str = other) -> ErrorInfo`

ErrorInfo for any exception raised while running a job.

### `classify_text(raw: str, origin: str = other) -> ErrorInfo`

Classify a raw error message; ``origin`` (download/convert/settings/other) picks the fallback code.

## `iris_transcode.core.ffmpeg`

Locating FFmpeg, detecting its capabilities and probing media files.

### class `Capabilities`

Encoders, muxers, filters and pixel formats supported by an FFmpeg binary.

- **`detect(cls, ffmpeg: Path) -> Capabilities`** (método) — Query an FFmpeg binary for its capabilities (runs ``ffmpeg -encoders`` etc.).
- **`has_encoder(name: str) -> bool`** (método) — True if this FFmpeg can encode with the given encoder name (e.g. ``libx264``).
- **`has_filter(name: str) -> bool`** (método) — True if this FFmpeg has the given filter (e.g. ``zscale``).
- **`pix_fmts(encoder: str) -> set[str] | None`** (método) — Pixel formats an encoder accepts (``None`` if unknown).

### class `MediaInfo`

What ffprobe found in a file: streams, size, frame rate, colour, duration...

- **`interlaced`** (propriedade) — True for interlaced video (two fields per frame).
- **`is_hdr`** (propriedade) — True for PQ/HLG (HDR) video.
- **`is_portrait`** (propriedade) — True when the video is taller than wide.
- **`summary() -> str`** (método) — One-line human description shown under the file list on the Converter page.
- **`top_field_first`** (propriedade) — Field dominance of interlaced video (True: top field first).

### `ffprobe_for(ffmpeg: Path) -> Path | None`

The ffprobe that sits next to the given ffmpeg (``None`` if missing).

### `find_ffmpeg() -> Path | None`

Return the ffmpeg executable: bundled with the app first, then PATH / package-manager folders.

### `format_duration(seconds: float) -> str`

Seconds → ``H:MM:SS`` (or ``M:SS``).

### `parse_probe(data: dict, path: str = ) -> MediaInfo`

Build a :class:`MediaInfo` from ffprobe's JSON output.

### `popen_hidden(cmd: list[str], **kwargs) -> subprocess.Popen`

Start a process (with the system's library path, see :func:`child_env`).

### `probe(path: str | Path, ffmpeg: Path) -> MediaInfo | None`

Run ffprobe on a file; ``None`` if it is not a readable media file.

### `resume_process(proc: subprocess.Popen) -> None`

Continue a process frozen by :func:`suspend_process`.

### `run_hidden(cmd: list[str], timeout: float | None = 60, **kwargs) -> subprocess.CompletedProcess`

Run a command capturing text output (with the system's library path, see :func:`child_env`).

### `suspend_process(proc: subprocess.Popen) -> None`

Freeze a running process (used to pause FFmpeg).

## `iris_transcode.core.hwaccel`

GPU (hardware) video encoding: which encoders really work on this computer, and how to drive them.

FFmpeg builds list every vendor's GPU encoders whether or not that hardware / driver is present, so a listed
encoder proves nothing. :func:`detect` runs a tiny real test encode per encoder and bit depth and keeps only what
works; the result is cached per FFmpeg version + GPU/driver fingerprint, so it only runs again when one changes.

Only *encoding* moves to the GPU: decoding and every filter (scaling, colour, tone mapping, deinterlacing) stay on
the CPU, so all the existing options keep working exactly as before.

### class `HwChoice`

The GPU encoder picked for one encode.

- **`label`** (propriedade) — Short text for the queue, e.g. ``GPU · AMD AMF``.

### class `HwFamily`

One GPU encoding API (a vendor SDK or an OS framework) and its encoder per codec.


### class `HwProbe`

What works on this computer: GPU encoders with their bit depths, plus the GPUs found.

- **`codecs_of(family: HwFamily) -> list[str]`** (método) — Codec keys this family can encode here (e.g. ``["h264", "hevc"]``).
- **`families() -> list[HwFamily]`** (método) — Families with at least one working encoder, in priority order.
- **`summary() -> str`** (método) — ``H.264, HEVC (AMD AMF) · H.264 (Media Foundation)`` — empty when nothing works.

### class `RenderPolicy`

``mode``: auto | gpu | cpu; ``family``: preferred GPU family key or ``"auto"``; ``probe``: detection result.

- **`choose(codec: str, depth: int, speed: str = medium) -> tuple[HwChoice | None, str]`** (método) — GPU encoder for ``codec`` at ``depth`` bits, or ``(None, reason)`` to encode on the CPU.

### `detect(caps: Capabilities, force: bool = False) -> HwProbe`

Find the GPU encoders that really work (cached; ``force`` runs the tests again).

### `encoder_args(choice: HwChoice, mode: str, quality: int, kbps: int, speed: str) -> list[str]`

``-c:v <encoder>`` plus rate control and speed preset.

### `family_of(encoder: str) -> HwFamily | None`

The GPU family of an FFmpeg encoder name (``None`` for CPU encoders).

### `filter_tail(choice: HwChoice) -> list[str]`

Filters appended after ``format=nv12|p010le`` (VA-API: move the frames to the GPU).

### `gpu_fingerprint() -> tuple[list[str], str]`

(readable GPU names, fingerprint of adapters + drivers) — a driver update changes the fingerprint.

### `linux_render_nodes() -> list[tuple[str, str, str]]`

(``/dev/dri/renderD*``, readable name, kernel driver) of every GPU render node.

### `pix_fmt(depth: int) -> str`

Pixel format the GPU encoders take from system memory.

### `pre_input_args(choice: HwChoice) -> list[str]`

Global options placed before ``-i`` (VA-API needs a device to upload frames to).

### `rate_args(choice: HwChoice, mode: str, quality: int, kbps: int) -> list[str]`

Rate control: ``crf`` (constant quality, CRF-like ``quality``), ``vbr`` or ``cbr`` (``kbps``).

### `speed_args(choice: HwChoice, level: str) -> list[str]`

The common 5-step speed scale (fastest … slowest) as the encoder's own preset.

## `iris_transcode.core.jobs`

Thread-based job queue shared by downloads and conversions (no Qt dependency).

* ``Job``      — one unit of work (a download or a conversion) with live progress, pause/resume and cancel.
* ``JobQueue`` — runs jobs in background threads, at most ``limit`` at a time (0 = no limit).

Pausing: a job's runner calls :meth:`Job.wait_if_paused` at safe points (the yt-dlp progress hook) and FFmpeg
processes are suspended by :func:`converter.run_commands`; a paused job that has not started stays in the queue.

### class `Cancelled`

Raised inside a runner when the user cancels the job.


### class `Job`

One download or conversion: progress, status, pause/resume/cancel and the error (with code) if it fails.

- **`can_pause`** (propriedade) — True when “Pause” makes sense (not finished and not already paused).
- **`can_resume`** (propriedade) — True when “Resume” makes sense (paused and not finished).
- **`cancel() -> None`** (método) — Ask the job to stop (immediately if it has not started yet).
- **`check_cancel() -> None`** (método) — Raise :class:`Cancelled` if the user cancelled — call it at safe points of a runner.
- **`finished`** (propriedade) — True once the job is done, failed or cancelled.
- **`fresh_copy() -> Job`** (método) — A new, queued job doing the same work (used by "Restart").
- **`is_paused() -> bool`** (método) — True while paused (and not cancelled) — polled by FFmpeg runs to suspend the process.
- **`pause() -> None`** (método) — Pause: a queued job will not start; a running one holds its download / suspends FFmpeg.
- **`resume() -> None`** (método) — Resume a paused job (a queued one becomes eligible to start again).
- **`update(**changes) -> None`** (método) — Change fields and notify the UI (thread-safe through the Qt signal).
- **`wait_if_paused() -> None`** (método) — Block the calling (worker) thread while the job is paused; returns at once when cancelled.

### class `JobQueue`

Runs jobs in background threads, at most ``limit`` at a time (0 = no limit).

- **`cancel_all() -> None`** (método) — Cancel every job that has not finished.
- **`clear_failed() -> None`** (método) — Forget every failed job.
- **`clear_finished() -> None`** (método) — Forget every finished job.
- **`limit`** (propriedade) — Maximum simultaneous jobs; 0 means no limit.
- **`remove(job: Job) -> None`** (método) — Forget a finished job (unfinished jobs must be cancelled first).
- **`set_limit(n: int) -> None`** (método) — Change the number of simultaneous jobs (0 = no limit); applies immediately.
- **`set_workers(n: int) -> None`** (método) — Change the number of simultaneous jobs (0 = no limit); applies immediately.
- **`submit(job: Job) -> Job`** (método) — Add a job to the queue; it starts as soon as there is a free slot.

## `iris_transcode.core.paths`

Per-user config/data locations (Linux: XDG Base Directory / xdg-user-dirs).

### `bundled_bin_dirs() -> list[Path]`

Folders that may hold tools shipped with the app (ffmpeg, ffprobe, deno), in priority order.

### `child_env(base: dict[str, str] | None = None) -> dict[str, str]`

Environment for external programs (file manager, browsers, a system FFmpeg...).

In the frozen app the bundled Qt/OpenSSL libraries would otherwise leak into every child process through
``LD_LIBRARY_PATH`` (and the Qt plugin variables), making system programs crash or misbehave.

### `data_dir() -> Path`

### `default_output_dir() -> Path`

Default output folder: the user's Downloads folder.

### `downloads_dir() -> Path`

The user's Downloads folder (honours a localised/relocated folder, e.g. ~/Transferências).

### `find_bundled(tool: str, include_system: bool = False) -> Path | None`

Return a tool shipped with the app (optionally also from the system folders).

### `is_frozen() -> bool`

True when running from a PyInstaller bundle (the standalone executable).

### `legacy_output_dir() -> Path`

Default output folder of the old OpenDL releases (kept to migrate old configs).

### `restore_system_env() -> None`

Give this process the user's ``LD_LIBRARY_PATH`` back, so every library that spawns programs (yt-dlp,
Playwright, Qt's URL opener) starts them with the system's libraries. The dynamic loader of the running
process read the variable at start-up, so the app keeps finding its own bundled libraries.

### `system_bin_dirs() -> list[Path]`

Common folders that a GUI app launched from the desktop menu may not get on PATH.

## `iris_transcode.core.pixfmt`

Pixel-format helpers: map (colour model, chroma, bit depth, alpha) to FFmpeg names.

The preferred name is returned when the encoder supports it; otherwise the
closest pixel format among the ones the encoder reports is picked.

### `describe(pix_fmt: str) -> Spec | None`

Human description of a pixel format (chroma, bit depth, alpha).

### `resolve_pix_fmt(model: str, chroma: str, depth: int, alpha: bool, supported: set[str] | None = None) -> str`

Best pixel format name for the wanted properties.

## `iris_transcode.core.presetio`

Save / load conversion presets as XML files (Converter → "…" next to the presets list).

File format (UTF-8)::

    <?xml version="1.0" encoding="utf-8"?>
    <IrisTranscodePresets version="1">
      <Preset name="YouTube 1080p" description="H.264 + AAC">
        <Setting name="container" type="str">mp4</Setting>
        <Setting name="quality" type="int">21</Setting>
        <Setting name="alpha" type="bool">false</Setting>
        ...
      </Preset>
    </IrisTranscodePresets>

Only fields of :class:`ConvertSettings` are read; unknown names are ignored, missing ones keep their defaults,
so files stay compatible across versions. Trim/extra-argument fields are never written or read.

### class `PresetFileError`

The file is not a valid Iris Transcode preset file.


### class `UserPreset`

A conversion preset saved by the user (name, description and settings).

- **`from_dict(cls, d: dict) -> UserPreset`** (método) — Rebuild a preset from :meth:`to_dict` output.
- **`to_dict() -> dict`** (método) — JSON-friendly form stored in the app configuration.

### `clean_settings(s: ConvertSettings) -> dict`

Settings as a dict without the fields the UI does not offer (trim / extra args).

### `export_presets(path: Path | str, presets: list[UserPreset]) -> None`

Write presets to an XML file (see the module docstring for the format).

### `import_presets(path: Path | str) -> list[UserPreset]`

Read presets from an XML file; raises :class:`PresetFileError` if it is not a preset file.

## `iris_transcode.core.presets`

Static catalogue of containers, codecs and options Iris Transcode can target.

Everything here is plain data (no FFmpeg calls). Whether a given encoder is
actually usable depends on the FFmpeg build; see :mod:`iris_transcode.core.ffmpeg`.

### class `AudioCodec`

An audio codec the app can target: encoders, bitrates and whether it is lossless.


### class `Container`

An output format (MP4, MOV, MKV...): extensions and which codecs it accepts.

- **`muxer_for(ext: str) -> str | None`** (método) — FFmpeg muxer name for a file extension of this container.

### class `ImageFormat`

A still-image / image-sequence format (PNG, TIFF, EXR, JPEG...).


### class `Option`

A selectable value. ``args`` / ``pix_fmt`` / ``size`` are applied when chosen.


### class `Quality`

A quality scale (CRF/CQ/qscale...) of a codec: range, default and whether lower is better.


### class `VideoCodec`

A video codec the app can target: encoders, profiles, chroma/bit depths, rate modes.


### `audio_codecs_for_container(container_key: str) -> list[AudioCodec]`

Audio codecs allowed in a container.

### `codecs_for_container(container_key: str) -> list[VideoCodec]`

Video codecs allowed in a container.

### `find_option(options: tuple[Option, ...], value: str) -> Option | None`

The option with the given value in a list of options (``None`` if absent).

### `scan_choices(codec: VideoCodec | None, opt: Option | None = None) -> tuple[str, ...]`

Scan types ("progressive", "tff", "bff") that a codec / profile can produce.

### `settings_summary(s) -> str`

What a conversion produces, e.g. ``ProRes 422 HQ + PCM 24-bit · MOV`` (queue's "Encoder" column).

### `suggest_bitrate_kbps(codec_key: str, height: int, fps: float = 30.0) -> int`

Reasonable default video bitrate for a given codec and output height.

## `iris_transcode.core.settings`

User-facing conversion settings (serialisable, UI independent).

### class `ConvertSettings`

Every option of the Converter page as plain data (what the builder turns into FFmpeg args).

- **`copy(**changes: Any) -> ConvertSettings`** (método) — A copy with some fields changed.
- **`from_dict(cls, data: dict[str, Any]) -> ConvertSettings`** (método) — Settings from a dict, ignoring unknown keys (old/new versions stay compatible).
- **`to_dict() -> dict[str, Any]`** (método) — Settings as a plain dict (for JSON / XML).

### class `QuickPreset`

A built-in preset listed under “Presets…” on the Converter page.


### `quick_presets() -> list[QuickPreset]`

The built-in presets (web, editing, archiving, audio, image sequence).

## `iris_transcode.core.sniffer`

Browser-based media sniffer.

Opens the page in a real (Chromium-based) browser through Playwright and records the
media requests the player makes (HLS/DASH manifests, direct files). This works for
players that build their stream URLs dynamically with JavaScript and therefore can't
be resolved from the page URL alone.

It does **not** bypass DRM (Widevine/PlayReady/FairPlay): encrypted streams can't be
decrypted and are reported as unsupported by the downloader.

Playwright drives a browser already installed on the system (Google Chrome, Chromium or Microsoft Edge),
so no extra browser download is needed. ``auto`` picks the first one found.

### class `SniffedMedia`

A media request captured by “Find in browser” (URL, kind, size, headers).

- **`label`** (propriedade) — Readable kind, e.g. ``HLS (.m3u8)``.

### `classify(url: str, content_type: str = ) -> str | None`

Kind of media for a captured request (``hls``, ``dash``, ``video``, ``audio``) or ``None``.

### `drm_name(key_system: str) -> str`

Readable DRM name for an EME key system (``com.widevine.alpha`` → ``Widevine``).

### `is_ad(url: str) -> bool`

True for requests to known ad servers (pre-roll clips are not the page's video).

### `playwright_available() -> bool`

True if the browser-automation component is installed.

### `resolve_browser(choice: str) -> tuple[str, dict, Path]`

Translate the Settings choice into (name, Playwright launch kwargs, profile folder).

Raises ``RuntimeError`` when the requested browser (or, for ``auto``, any supported one) is not installed.

### `sniff(page_url: str, stop: threading.Event, on_found: Callable[[SniffedMedia], None], browser: str = auto, headless: bool = False, on_status: Callable[[str], None] | None = None, max_seconds: float = 900, on_drm: Callable[[str], None] | None = None) -> Path | None`

Open ``page_url`` and report media requests until ``stop`` is set or the window is closed.

``on_drm`` is called once with the DRM name (Widevine, PlayReady...) when the page's player plays encrypted
media. Returns the path of a cookies.txt exported from the browser session (or ``None``).

### `write_cookie_file(cookies: list[dict], path: Path) -> Path`

Write Playwright cookies as a Netscape cookies.txt that yt-dlp can read.

## `iris_transcode.core.updater`

Secure GitHub Releases updater with Ed25519 manifest verification and SHA-256 asset checking.

### class `UpdateCancelled`

Raised when a download is cancelled by the user.


### class `UpdateError`

Base error for update checks and downloads.


### class `UpdateInfo`

Verified metadata about an available update.


### class `UpdateSecurityError`

Raised when cryptographic verification, URL allowlist, or integrity checks fail.


### `check_for_update(current_version: str = 1.0.5, *, public_key_pem: str = \n-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEAoCmvdW4USq810BlTnYbzMlNL+EQjSmT9HUqnKIdttKk=\n-----END PUBLIC KEY-----\n, timeout: float = 10.0) -> UpdateInfo | None`

Query GitHub latest release, verify Ed25519 signature, and return UpdateInfo if newer.

### `download_and_verify(info: UpdateInfo, dest_dir: Path | None = None, *, on_progress: Callable[[int, int], None] | None = None, cancel: threading.Event | None = None, timeout: float = 30.0) -> Path`

Download ``info.asset_url`` into ``dest_dir``, verify size and SHA-256, and atomically rename.

### `is_newer(remote: str, current: str) -> bool`

Return True only when ``remote`` is strictly greater than ``current``.

### `parse_version(tag: str) -> tuple[int, int, int]`

Parse strict SemVer ``MAJOR.MINOR.PATCH`` (optional leading ``v``).

### `select_asset(files: dict, assets: list[dict], *, plat: str | None = None, arch: str | None = None) -> tuple[str, str, str, int] | None`

Choose the best signed installer/archive for this OS/architecture.

### `validate_url(url: str, *, require_release_page: bool = False) -> str`

Ensure ``url`` uses HTTPS and targets an allowlisted GitHub host.

### `verify_manifest_signature(manifest_bytes: bytes, sig_bytes: bytes, public_key_pem: str = \n-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEAoCmvdW4USq810BlTnYbzMlNL+EQjSmT9HUqnKIdttKk=\n-----END PUBLIC KEY-----\n) -> dict`

Verify Ed25519 signature over ``manifest_bytes`` and validate manifest schema/repo.

## `iris_transcode.i18n`

Minimal translation layer: Portuguese source strings are the keys, English/Spanish tables translate them.

``tr("Baixar")`` returns the text in the active language (falls back to the Portuguese original).
``tr("{n} itens", n=3)`` formats after translating.

### `detect_system_language() -> str`

Best guess of the user's language among the supported ones (default: English).

### `language() -> str`

Code of the active language (``pt``, ``en`` or ``es``).

### `set_language(code: str) -> str`

Activate a language ('' = system). Returns the code actually used.

### `tr(text: str, **kwargs: object) -> str`

Translate a Portuguese source string into the active language and fill ``{placeholders}``.

## `iris_transcode.ui.chrome`

Window chrome of the Aurora look: painted background, frameless window with macOS-style buttons,
animated sidebar highlight, soft shadows and the app-wide animations (windows, menus, dialogs, pages,
status texts, progress bars).

### class `AppPolish`

App-wide event filter: rounded glass menus that fade in, dialogs that fade in, smooth progress bars.

- **`eventFilter(obj, ev) -> bool`** (método) — eventFilter(self, watched: PySide6.QtCore.QObject, event: PySide6.QtCore.QEvent, /) -> bool

### class `AuroraBackground`

Paints the base colour plus the soft light blobs behind every other widget of the window.

- **`eventFilter(obj, ev) -> bool`** (método) — eventFilter(self, watched: PySide6.QtCore.QObject, event: PySide6.QtCore.QEvent, /) -> bool
- **`paintEvent(_e) -> None`** (método) — paintEvent(self, event: PySide6.QtGui.QPaintEvent, /) -> None

### class `FadeLabel`

QLabel whose new text appears smoothly (status lines, warnings, errors, completions).

- **`setText(text: str) -> None`** (método) — setText(self, arg__1: str, /) -> None

### class `FramelessHelper`

Move (drag areas; double-click maximises) and resize (window edges) a frameless window.

- **`eventFilter(obj, ev) -> bool`** (método) — eventFilter(self, watched: PySide6.QtCore.QObject, event: PySide6.QtCore.QEvent, /) -> bool

### class `NavPills`

Two rounded “pills” behind the sidebar buttons: one follows the mouse (fades), one marks the page.

- **`eventFilter(obj, ev) -> bool`** (método) — eventFilter(self, watched: PySide6.QtCore.QObject, event: PySide6.QtCore.QEvent, /) -> bool

### class `TrafficLights`

macOS-style window buttons (close / minimise / maximise): glyphs on hover, grey when inactive.

- **`enterEvent(_e) -> None`** (método) — enterEvent(self, event: PySide6.QtGui.QEnterEvent, /) -> None
- **`eventFilter(obj, ev) -> bool`** (método) — eventFilter(self, watched: PySide6.QtCore.QObject, event: PySide6.QtCore.QEvent, /) -> bool
- **`leaveEvent(_e) -> None`** (método) — leaveEvent(self, event: PySide6.QtCore.QEvent, /) -> None

### `add_shadow(w: QWidget, color: str) -> QGraphicsDropShadowEffect`

Soft neutral shadow under a card (no coloured glow).

### `align_form_labels(root: QWidget) -> None`

Form labels vertically centred on their field (keeps each form's horizontal alignment).

### `animate(target: QObject, prop: bytes, start, end, ms: int, done=None) -> QPropertyAnimation`

Run a one-shot property animation (deleted when it stops).

### `fade_in(w: QWidget, ms: int, start: float = 0.0) -> None`

Fade a child widget in through a temporary opacity effect (skipped if it already has another effect).

### `fade_window(w: QWidget, end: float, ms: int, done=None) -> None`

Animate the opacity of a top-level window.

### `install_app_polish(app: QApplication) -> None`

Install :class:`AppPolish` once on the application.

### `rgba(text: str) -> QColor`

QColor from ``rgba(r, g, b, a)`` (a in 0–255 or 0–1) or ``#rrggbb``.

### `round_corners(win: QWidget) -> None`

Rounded corners come from the compositor on Linux (GNOME/KDE): nothing to do for the frameless window.

### `smooth_progress(pb: QProgressBar) -> None`

Make the bar glide to each new value instead of jumping (going back or hidden = immediate).

### `wrap_long_checkboxes(root: QWidget, max_width: int = 340) -> None`

Break a check box text that is wider than ``max_width`` into two lines (near the middle).

## `iris_transcode.ui.common`

Small reusable widgets and helpers.

### class `FolderPicker`

Line edit + browse button for choosing a directory.


### class `Segmented`

Exclusive segmented control (looks like tabs of buttons).


### `card(layout: QVBoxLayout | QHBoxLayout | None = None) -> QFrame`

A rounded panel (``QFrame#card``) holding ``layout``.

### `fill_combo(combo: QComboBox, items: Iterable[tuple[object, str]], current: object | None = None) -> None`

Replace the combo content with ``(data, label)`` pairs, keeping ``current`` if still present.

### `label(text: str, name: str = , wrap: bool = False, fade: bool = False) -> QLabel`

A translated QLabel with an optional style name (title, subtitle, muted, warn...).

``fade=True``: new texts appear smoothly (status lines, warnings, errors, completions).

### `select_data(combo: QComboBox, data: object) -> bool`

Select the combo entry whose data equals ``data`` without emitting signals.

### `set_item_enabled(combo: QComboBox, data: object, enabled: bool, reason: str = ) -> None`

Enable/disable one entry of a combo box (with a tooltip explaining why).

## `iris_transcode.ui.context`

Shared application state for the UI (config, FFmpeg, job queue).

### class `AppContext`

State shared by all pages: configuration, FFmpeg location/capabilities and the job queue.

- **`check_updates(manual: bool = False) -> None`** (método) — Check GitHub Releases in a background thread (signed Ed25519 manifest).
- **`output_dir`** (propriedade) — Default output folder.
- **`redetect_gpu() -> None`** (método) — Run the GPU encoder tests again (Settings → “Detectar novamente”, e.g. after a driver update).
- **`refresh_ffmpeg() -> None`** (método) — Locate FFmpeg again and detect its capabilities in the background.
- **`render_policy() -> RenderPolicy`** (método) — Where to encode video, from Settings → Renderização plus what was detected (CPU until detection ends).
- **`save() -> None`** (método) — Save the configuration and apply it (queue limit...).
- **`set_theme(theme: str) -> None`** (método) — Switch light/dark, save it right away and tell the window (stylesheet + painted parts).
- **`submit(job: Job) -> Job`** (método) — Queue a job.

## `iris_transcode.ui.convert_options`

Conversion options panel: container, codecs, quality, colour, audio, images.

### class `ConvertOptions`

The Converter options panel (format, video, audio, image, colour) and its presets menu.

- **`delete_preset() -> None`** (método) — Ask which saved preset to delete.
- **`export_xml() -> None`** (método) — Export the saved presets (or the current settings) to an XML file.
- **`get_settings() -> ConvertSettings`** (método) — Current panel state as :class:`ConvertSettings`.
- **`import_xml() -> None`** (método) — Import presets from an XML file (same names are replaced).
- **`output_extension() -> str`** (método) — Extension the current settings will produce.
- **`refresh_availability() -> None`** (método) — Grey out codecs this FFmpeg cannot encode.
- **`save_current_preset() -> None`** (método) — Ask for a name and save the current settings as a preset.
- **`set_settings(s: ConvertSettings) -> None`** (método) — Show the given settings in the panel.
- **`user_presets() -> list[UserPreset]`** (método) — Presets saved by the user.
- **`validation_errors() -> list[str]`** (método) — Blocking problems with the current settings (empty if OK).

### class `SliderSpin`

Slider + spin box kept in sync.


## `iris_transcode.ui.convert_page`

Converter page: queue local files and convert them with the options panel.

### class `ConvertPage`

Converter page: file list (drag & drop), options panel and output folder.

- **`add_files(paths: list[str]) -> None`** (método) — Add files/folders to the list.

### class `FileList`

List that accepts dropped files/folders. Long names are shortened in the middle (the extension stays
visible, the full path is in the tooltip) so the panel never scrolls sideways. Delete removes the selection.

- **`add_paths(paths: list[str]) -> None`** (método) — Add files (and media files inside folders), skipping duplicates.
- **`dragEnterEvent(e) -> None`** (método) — dragEnterEvent(self, event: PySide6.QtGui.QDragEnterEvent, /) -> None
- **`dragMoveEvent(e) -> None`** (método) — dragMoveEvent(self, e: PySide6.QtGui.QDragMoveEvent, /) -> None
- **`dropEvent(e) -> None`** (método) — dropEvent(self, event: PySide6.QtGui.QDropEvent, /) -> None
- **`keyPressEvent(e) -> None`** (método) — keyPressEvent(self, event: PySide6.QtGui.QKeyEvent, /) -> None
- **`paths() -> list[Path]`** (método) — Files currently in the list.

### `is_still_image(path: Path) -> bool`

True for a single still picture (by extension).

### `make_convert_job(ctx: AppContext, src: Path, out_dir: Path, settings: ConvertSettings) -> Job`

Job that converts ``src`` into ``out_dir`` with ``settings``.

## `iris_transcode.ui.download_page`

Download page: paste a URL, pick video quality or audio-only format, optionally convert afterwards.

### class `DownloadPage`

Download page: paste a link, optionally analyse it, choose video quality or audio-only format.

- **`analyzing`** (propriedade) — True while an analysis is running.
- **`audio_mode`** (propriedade) — True when “Audio only” is selected.
- **`set_url(url: str) -> None`** (método) — Put a link in the URL box.
- **`showEvent(e) -> None`** (método) — showEvent(self, event: PySide6.QtGui.QShowEvent, /) -> None
- **`submit_download(opts: DownloadOptions, title: str) -> None`** (método) — Queue a download (and the optional conversion afterwards).

## `iris_transcode.ui.main_window`

Main window: frameless Aurora window with sidebar navigation + pages, system-tray icon and close-to-background.

### class `MainWindow`

Main window: sidebar, pages, tray icon and the minimise-to-background behaviour.

- **`apply_theme(theme: str) -> None`** (método) — Restyle the app for ``theme`` (stylesheet, painted background, shadows, switch label).
- **`closeEvent(e) -> None`** (método) — closeEvent(self, event: PySide6.QtGui.QCloseEvent, /) -> None
- **`dispose() -> None`** (método) — Close silently (used when the window is rebuilt, e.g. after a language change).
- **`dragEnterEvent(e: QDragEnterEvent) -> None`** (método) — dragEnterEvent(self, event: PySide6.QtGui.QDragEnterEvent, /) -> None
- **`dropEvent(e: QDropEvent) -> None`** (método) — dropEvent(self, event: PySide6.QtGui.QDropEvent, /) -> None
- **`quit_app() -> None`** (método) — Really quit (cancels running jobs after confirmation).
- **`restore() -> None`** (método) — Show the window again (from the tray).
- **`showEvent(e) -> None`** (método) — showEvent(self, event: PySide6.QtGui.QShowEvent, /) -> None
- **`show_page(idx: int) -> None`** (método) — Switch page: 0 Download, 1 Convert, 2 Queue, 3 Settings.

## `iris_transcode.ui.queue_page`

Queue page: live progress of downloads and conversions, with a right-click menu per item.

### class `QueuePage`

Queue page: progress table, right-click menu (Play, Show, Pause/Resume, Restart, Cancel, Clear).

- **`on_job(job: Job) -> None`** (método) — Add or refresh the row of a job (connected to ``AppContext.jobChanged``).

### `open_in_folder(path: Path) -> None`

Show the file selected in the file manager (or just open its folder).

### `play_file(path: Path) -> None`

Open the file with the system's default player.

## `iris_transcode.ui.settings_page`

Settings page: folders, language, theme, closing behaviour, download options (cookies/proxy/limits).

### class `SettingsPage`

Settings page: folders, language, theme, simultaneous tasks, closing behaviour, download and error log.


## `iris_transcode.ui.sniffer_dialog`

Dialog that drives the browser sniffer and lists the media streams it finds.

### class `SnifferDialog`

Opens a real browser; the user plays the video; detected streams appear in the table.

- **`closeEvent(e) -> None`** (método) — closeEvent(self, arg__1: PySide6.QtGui.QCloseEvent, /) -> None
- **`reject() -> None`** (método) — reject(self, /) -> None

### class `SniffThread`

QThread(self, /, parent: PySide6.QtCore.QObject | None = None) -> None

- **`run() -> None`** (método) — run(self, /) -> None

## `iris_transcode.ui.theme`

Application stylesheet — the “Aurora” look (light and dark) — and the bundled fonts.

Colour rule 60-30-10: 60% background (base colour + soft light blobs painted by ``chrome.AuroraBackground``),
30% glass surfaces (sidebar, cards, fields, buttons), 10% accent (primary button, active page, selection, progress).
Fonts (SIL Open Font License, in ``assets/fonts``): Unbounded for the app name, Plus Jakarta Sans for everything else.

### `load_fonts() -> None`

Register the bundled fonts and make Plus Jakarta Sans the application font (needs a QApplication).

### `stylesheet(theme: str = light) -> str`

Qt stylesheet for the ``light`` or ``dark`` theme (also draws the arrow / “…” glyphs).

## `iris_transcode.ui.update_dialog`

Update notification & verified download dialog.

### class `UpdateDialog`

Shows release notes, downloads the installer, and verifies SHA-256 before opening.

- **`closeEvent(e) -> None`** (método) — closeEvent(self, arg__1: PySide6.QtGui.QCloseEvent, /) -> None
