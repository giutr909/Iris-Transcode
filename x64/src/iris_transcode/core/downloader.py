"""Downloading media with yt-dlp (YouTube, X/Twitter, Instagram, TikTok, Facebook, HLS/DASH, ...)."""

from __future__ import annotations

import os
import re
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..i18n import tr
from .errors import AppError, classify_text
from .jobs import Cancelled, Job
from .paths import data_dir, find_bundled

try:  # yt-dlp is a hard dependency, but keep imports failure-tolerant for tooling
    import yt_dlp
    from yt_dlp.postprocessor.common import PostProcessor
    from yt_dlp.utils import DownloadCancelled, DownloadError, parse_bytes
except ImportError:  # pragma: no cover
    yt_dlp = None  # type: ignore[assignment]
    PostProcessor = object  # type: ignore[assignment,misc]

QUALITIES: tuple[tuple[str, str], ...] = (
    ("best", "Melhor disponível"),
    ("4320", "8K (4320p)"),
    ("2160", "4K (2160p)"),
    ("1440", "1440p"),
    ("1080", "1080p"),
    ("720", "720p"),
    ("480", "480p"),
    ("360", "360p"),
    ("240", "240p"),
    ("144", "144p"),
)

MERGE_CONTAINERS: tuple[tuple[str, str], ...] = (("auto", "Automático"), ("mp4", "MP4"), ("mkv", "MKV"), ("webm", "WebM"))

BROWSERS: tuple[str, ...] = ("", "firefox", "chrome", "edge", "brave", "chromium", "opera", "vivaldi", "safari")

# --------------------------------------------------------------------------- #
# Audio-only downloads: format -> qualities and sample rates (FFmpeg does the encoding)
# --------------------------------------------------------------------------- #

AUDIO_FORMATS: tuple[tuple[str, str], ...] = (
    ("mp3", "MP3"),
    ("wav", "WAV"),
    ("aiff", "AIFF"),
    ("ogg", "OGG (Vorbis)"),
    ("m4a", "M4A (AAC)"),
    ("opus", "Opus"),
    ("flac", "FLAC"),
    ("best", "Original (sem recodificar)"),
)

_MP3_CBR = (320, 256, 224, 192, 160, 128, 112, 96, 80, 64, 56, 48, 40, 32, 24, 16, 8)
_MP3_VBR = ((0, 245), (1, 225), (2, 190), (3, 175), (4, 165), (5, 130), (6, 115), (7, 100), (8, 85), (9, 65))
_VORBIS_Q = ((10, 500), (9, 320), (8, 256), (7, 224), (6, 192), (5, 160), (4, 128), (3, 112), (2, 96), (1, 80),
             (0, 64), (-1, 45))
_VORBIS_ABR = (500, 448, 384, 320, 256, 224, 192, 160, 128, 112, 96, 80, 64, 48, 32)
_AAC = (320, 256, 224, 192, 160, 128, 112, 96, 80, 64, 48, 32)
_OPUS = (510, 320, 256, 192, 160, 128, 96, 80, 64, 48, 32, 24, 16, 12, 8, 6)

# (key, label) per format, best first.
AUDIO_QUALITIES: dict[str, tuple[tuple[str, str], ...]] = {
    "mp3": tuple((f"cbr{b}", f"CBR {b} kbps") for b in _MP3_CBR)
    + tuple((f"vbr{q}", f"VBR V{q} (~{b} kbps)") for q, b in _MP3_VBR),
    "ogg": tuple((f"q{q}", f"VBR Q{q} (~{b} kbps)") for q, b in _VORBIS_Q)
    + tuple((f"abr{b}", f"ABR {b} kbps") for b in _VORBIS_ABR),
    "m4a": tuple((f"cbr{b}", f"{b} kbps") for b in _AAC),
    "opus": tuple((f"vbr{b}", f"{b} kbps") for b in _OPUS),
    "wav": (("s16", "PCM 16-bit"), ("s24", "PCM 24-bit"), ("s32", "PCM 32-bit"), ("f32", "PCM 32-bit float"),
            ("f64", "PCM 64-bit float"), ("u8", "PCM 8-bit")),
    "aiff": (("s16", "PCM 16-bit"), ("s24", "PCM 24-bit"), ("s32", "PCM 32-bit"), ("f32", "PCM 32-bit float (AIFF-C)"),
             ("f64", "PCM 64-bit float (AIFF-C)"), ("s8", "PCM 8-bit")),
    "flac": tuple((f"{d}c{c}", f"{d[1:]}-bit · compressão {c}") for d in ("s16", "s24") for c in (5, 8, 0)),
    "best": (),
}
AUDIO_DEFAULT_QUALITY: dict[str, str] = {
    "mp3": "cbr320", "ogg": "q8", "m4a": "cbr256", "opus": "vbr192", "wav": "s16", "aiff": "s16", "flac": "s16c5",
}

_RATES_ALL = (8000, 11025, 16000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000)
AUDIO_SAMPLE_RATES: dict[str, tuple[int, ...]] = {
    "mp3": (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000),
    "opus": (),  # Opus always decodes at 48 kHz: a sample-rate choice would be meaningless
    "m4a": (8000, 11025, 16000, 22050, 32000, 44100, 48000, 88200, 96000),
    "ogg": _RATES_ALL,
    "wav": _RATES_ALL + (384000,),
    "aiff": _RATES_ALL + (384000,),
    "flac": _RATES_ALL + (384000,),
    "best": (),
}
AUDIO_CHANNELS: tuple[tuple[str, str], ...] = (("source", "Original"), ("2", "Estéreo"), ("1", "Mono"))

_PCM = {"s16": "pcm_s16", "s24": "pcm_s24", "s32": "pcm_s32", "f32": "pcm_f32", "f64": "pcm_f64"}

# libvorbis only accepts managed (ABR) bitrates inside these ranges (kbps) — measured with FFmpeg 8.
_VORBIS_ABR_RANGE = {
    2: {8000: (32, 80), 11025: (32, 96), 16000: (32, 192), 22050: (32, 160), 32000: (48, 320), 44100: (48, 500),
        48000: (48, 500)},
    1: {8000: (32, 32), 11025: (32, 48), 16000: (32, 96), 22050: (32, 80), 32000: (32, 160), 44100: (32, 224),
        48000: (32, 224)},
}


def _vorbis_q_for(kbps: int) -> int:
    return min(_VORBIS_Q, key=lambda qb: abs(qb[1] - kbps))[0]


def _vorbis_args(q: str, sample_rate: str, channels: str) -> list[str]:
    if q.startswith("q"):
        return ["-q:a", q[1:]]
    kbps = int(q[3:])
    rate = int(sample_rate) if sample_rate.isdigit() else 48000
    ch = 1 if channels == "1" else 2
    rng = _VORBIS_ABR_RANGE[ch].get(rate)
    if rng is None:  # e.g. 96 kHz: no managed bitrate — use the equivalent quality level
        return ["-q:a", str(_vorbis_q_for(kbps))]
    return ["-b:a", f"{max(rng[0], min(kbps, rng[1]))}k"]


def audio_quality_items(fmt: str) -> list[tuple[str, str]]:
    """``(key, label)`` choices of quality/bitrate for an audio-only format (best first)."""
    word = tr("compressão")
    return [(k, lb.replace("compressão", word)) for k, lb in AUDIO_QUALITIES.get(fmt, ())]


def audio_rate_items(fmt: str) -> list[tuple[str, str]]:
    """``(key, label)`` sample-rate choices for an audio-only format (``source`` first)."""
    return [("source", "Original")] + [(str(r), f"{r / 1000:g} kHz") for r in AUDIO_SAMPLE_RATES.get(fmt, ())]


def audio_encode_args(fmt: str, quality: str = "", sample_rate: str = "source", channels: str = "source") -> tuple[str, list[str]]:
    """Extension and FFmpeg output arguments (codec, quality, sample rate, channels) for an audio format."""
    q = quality if quality in {k for k, _ in AUDIO_QUALITIES.get(fmt, ())} else AUDIO_DEFAULT_QUALITY.get(fmt, "")
    if fmt == "mp3":
        ext = "mp3"
        args = ["-c:a", "libmp3lame"]
        args += ["-q:a", q[3:]] if q.startswith("vbr") else ["-b:a", f"{q[3:]}k"]
        args += ["-id3v2_version", "3"]
    elif fmt == "ogg":
        ext = "ogg"
        args = ["-c:a", "libvorbis", *_vorbis_args(q, sample_rate, channels)]
    elif fmt == "m4a":
        ext = "m4a"
        args = ["-c:a", "aac", "-b:a", f"{q[3:]}k", "-movflags", "+faststart"]
    elif fmt == "opus":
        ext = "opus"
        kbps = min(int(q[3:]), 256) if channels == "1" else int(q[3:])  # libopus: 256 kbps per channel at most
        args = ["-c:a", "libopus", "-b:a", f"{kbps}k", "-vbr", "on"]
    elif fmt == "wav":
        ext = "wav"
        args = ["-c:a", "pcm_u8" if q == "u8" else _PCM[q] + "le", "-rf64", "auto"]  # RF64 past 4 GB (long recordings)
    elif fmt == "aiff":
        ext = "aiff"
        args = ["-c:a", "pcm_s8" if q == "s8" else _PCM[q] + "be"]
    elif fmt == "flac":
        ext = "flac"
        depth, level = q.split("c")
        args = ["-c:a", "flac", "-compression_level", level]
        args += ["-sample_fmt", "s16"] if depth == "s16" else ["-sample_fmt", "s32", "-bits_per_raw_sample", "24"]
    else:
        raise ValueError(f"unknown audio format: {fmt}")
    if sample_rate and sample_rate != "source" and int(sample_rate) in AUDIO_SAMPLE_RATES.get(fmt, ()):
        args += ["-ar", str(sample_rate)]
    if channels and channels != "source":
        args += ["-ac", str(channels)]
    return ext, args


def audio_fallback_args(fmt: str, quality: str, sample_rate: str = "source", channels: str = "source") -> list[str] | None:
    """Safer arguments to retry with when the source turned out to be mono or at an unusual rate."""
    if fmt == "ogg" and quality.startswith("abr"):
        return audio_encode_args(fmt, f"q{_vorbis_q_for(int(quality[3:]))}", sample_rate, channels)[1]
    if fmt == "opus" and channels == "source":
        return audio_encode_args(fmt, quality, sample_rate, "1")[1][:-2]  # mono-safe bitrate, keep source layout
    return None


_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class DownloadFailure(AppError):
    """A download/analysis failure; ``str()`` gives "[code] title / possible cause / technical detail"."""

    origin = "download"


@dataclass
class DownloadOptions:
    """Everything chosen on the Download page for one link (quality, audio format, subtitles...)."""
    url: str
    out_dir: Path
    quality: str = "best"  # "best" | height | "audio"
    container: str = "auto"
    audio_format: str = "mp3"
    audio_quality: str = ""  # key from AUDIO_QUALITIES (empty: format default)
    audio_sample_rate: str = "source"
    audio_channels: str = "source"
    format_id: str = ""  # explicit yt-dlp format selector overrides quality
    subtitles: bool = False
    sub_langs: str = "pt.*,en.*"
    embed_subs: bool = False
    thumbnail: bool = False
    metadata: bool = True
    playlist: bool = False
    cookies_browser: str = ""
    cookies_file: str = ""
    proxy: str = ""
    rate_limit: str = ""
    concurrent_fragments: int = 4
    headers: dict[str, str] = field(default_factory=dict)
    prefer_ffmpeg_hls: bool = False
    is_playlist: bool = False
    filename: str = ""  # optional base name (sniffed pages, direct streams)


def clean(text: str) -> str:
    """Strip terminal colour codes from a yt-dlp message."""
    return _ANSI.sub("", text).strip()


def friendly_error(raw: str) -> str:
    """Turn a yt-dlp error into the user-facing text: [code] title, possible cause and technical detail."""
    return classify_text(raw, "download").format()


def has_playlist_param(url: str) -> bool:
    """True for links like youtube.com/watch?v=X&list=Y (a video opened inside a playlist or Mix)."""
    from urllib.parse import parse_qs, urlparse

    try:
        return "list" in parse_qs(urlparse(url).query)
    except ValueError:
        return False


def format_selector(opts: DownloadOptions) -> str:
    """yt-dlp ``format`` expression for the chosen quality (or the explicit format id)."""
    if opts.format_id:
        return opts.format_id
    if opts.quality == "audio":
        return "ba/b"
    if opts.quality == "best":
        return "bv*+ba/b"
    h = opts.quality
    return f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b"


# --------------------------------------------------------------------------- #
# Browser cookies: decrypting the browser database takes seconds — do it once and reuse a cookies.txt
# --------------------------------------------------------------------------- #
_COOKIE_TTL = 15 * 60
_cookie_lock = threading.Lock()


def _browser_cookie_file(browser: str) -> Path | None:
    path = data_dir() / f"cookies-{re.sub(r'[^a-z0-9]+', '', browser.lower())}.txt"
    with _cookie_lock:
        try:
            if path.is_file() and time.time() - path.stat().st_mtime < _COOKIE_TTL:
                return path
            from yt_dlp.cookies import extract_cookies_from_browser

            jar = extract_cookies_from_browser(browser)
            jar.save(str(path), ignore_discard=True, ignore_expires=True)
            return path
        except Exception:  # noqa: BLE001 - let yt-dlp read the browser itself (and report the error)
            return None


def ydl_options(opts: DownloadOptions, ffmpeg: Path | None) -> dict[str, Any]:
    """Full yt-dlp options dict for a download (output template, cookies, proxy, post-processors)."""
    outtmpl = f"%(title).150B{SUFFIX_FIELD}.%(ext)s"
    if opts.filename:
        outtmpl = re.sub(r"[\/:*?\"<>|%]+", "_", opts.filename).strip()[:150] + f"{SUFFIX_FIELD}.%(ext)s"
    if opts.is_playlist and opts.playlist:
        outtmpl = f"%(playlist_title|)s/%(playlist_index|)s - %(title).150B{SUFFIX_FIELD}.%(ext)s"
    o: dict[str, Any] = {
        "format": format_selector(opts),
        "outtmpl": str(opts.out_dir / outtmpl),
        "noplaylist": not opts.playlist,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "windowsfilenames": True,
        "socket_timeout": 30,
        "retries": 10,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": max(1, opts.concurrent_fragments),
        "hls_prefer_native": not opts.prefer_ffmpeg_hls,
        "http_headers": dict(opts.headers),
        "postprocessors": [],
    }
    if ffmpeg:
        o["ffmpeg_location"] = str(ffmpeg)
    runtimes = js_runtimes()
    if runtimes:
        o["js_runtimes"] = runtimes
    if opts.proxy:
        o["proxy"] = opts.proxy
    if opts.rate_limit:
        try:
            o["ratelimit"] = parse_bytes(opts.rate_limit)
        except Exception:  # noqa: BLE001
            pass
    if opts.cookies_file:
        o["cookiefile"] = opts.cookies_file
    elif opts.cookies_browser:
        cached = _browser_cookie_file(opts.cookies_browser)
        if cached:
            o["cookiefile"] = str(cached)
        else:
            o["cookiesfrombrowser"] = (opts.cookies_browser,)
    pps: list[dict[str, Any]] = o["postprocessors"]
    audio = opts.quality == "audio"
    if audio:
        if opts.audio_format in ("", "best"):
            pps.append({"key": "FFmpegExtractAudio", "preferredcodec": "best", "preferredquality": "0"})
        else:
            pps.append({"key": AUDIO_PP_KEY, "fmt": opts.audio_format, "quality": opts.audio_quality,
                        "sample_rate": opts.audio_sample_rate, "channels": opts.audio_channels})
    elif opts.container != "auto":
        o["merge_output_format"] = opts.container
    if opts.subtitles:
        o.update(writesubtitles=True, writeautomaticsub=True, subtitleslangs=[s.strip() for s in opts.sub_langs.split(",") if s.strip()])
        if opts.embed_subs and not audio:
            pps.append({"key": "FFmpegEmbedSubtitle"})
    if opts.metadata:
        pps.append({"key": "FFmpegMetadata", "add_chapters": True})
    if opts.thumbnail:
        o["writethumbnail"] = True
        pps.append({"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"})
        if not (audio and opts.audio_format in ("wav", "aiff")):  # PCM files carry no cover art
            pps.append({"key": "EmbedThumbnail"})
    return o


def analysis_options(opts: DownloadOptions, ffmpeg: Path | None) -> dict[str, Any]:
    """Lean yt-dlp options for the metadata pass: nothing is written and costly extras are skipped.

    Long videos/streams are the slow case: their HLS/DASH manifests can be huge, and YouTube also lists ~150
    translated caption tracks. The download pass re-extracts with everything enabled, so skipping them here
    only drops a few duplicate rows from the format list.
    """
    o = ydl_options(opts, ffmpeg)
    for k in ("writesubtitles", "writeautomaticsub", "subtitleslangs", "writethumbnail", "merge_output_format"):
        o.pop(k, None)
    o.update(
        simulate=True, skip_download=True, extract_flat="in_playlist", lazy_playlist=True,
        noplaylist=not opts.playlist, ignore_no_formats_error=True, check_formats=False,
        postprocessors=[], retries=2, extractor_retries=1, socket_timeout=15,
        extractor_args={"youtube": {"skip": ["hls", "dash", "translated_subs"]}},
    )
    o["format"] = "bv*+ba/b/all"
    return o


def fetch_info(opts: DownloadOptions, ffmpeg: Path | None = None) -> dict[str, Any]:
    """Resolve metadata for a URL without downloading. Returns a compact dict for the UI."""
    if yt_dlp is None:
        raise DownloadFailure(tr("yt-dlp não está instalado."))
    # A video opened from a playlist/Mix (watch?v=X&list=Y) is analysed as that single video unless the
    # user asked for the playlist; pure playlist links still return the playlist.
    o = analysis_options(opts, ffmpeg)
    try:
        with yt_dlp.YoutubeDL(o) as ydl:
            info = ydl.extract_info(opts.url, download=False)
        if info and not info.get("formats") and info.get("_type", "video") == "video":
            # live streams only offer HLS/DASH (skipped above) and unavailable videos land here too:
            # run the full extraction so the formats — or the real error message — come back
            o.pop("extractor_args", None)
            o["ignore_no_formats_error"] = False
            with yt_dlp.YoutubeDL(o) as ydl:
                info = ydl.extract_info(opts.url, download=False)
    except DownloadError as exc:
        raise DownloadFailure(str(exc)) from exc
    if not info:
        raise DownloadFailure(tr("Nenhuma informação retornada."))
    is_playlist = info.get("_type") in ("playlist", "multi_video")
    formats = info.get("formats") or []
    heights = sorted({f["height"] for f in formats if f.get("height") and f.get("vcodec") not in (None, "none")}, reverse=True)
    drm = bool(formats) and all(f.get("has_drm") for f in formats)
    thumb = info.get("thumbnail") or ""
    if not thumb and info.get("thumbnails"):
        thumb = (info["thumbnails"][-1] or {}).get("url") or ""
    count = 1
    if is_playlist:
        try:
            count = len(info.get("entries") or [])
        except TypeError:  # lazy playlist
            count = info.get("playlist_count") or 0
    return {
        "title": info.get("title") or opts.url,
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": info.get("duration") or 0,
        "thumbnail": thumb,
        "extractor": info.get("extractor_key") or "",
        "is_playlist": is_playlist,
        "count": count,
        "heights": heights,
        "formats": [
            {
                "id": f.get("format_id"), "ext": f.get("ext"), "height": f.get("height"), "fps": f.get("fps"),
                "vcodec": f.get("vcodec"), "acodec": f.get("acodec"), "size": f.get("filesize") or f.get("filesize_approx"),
                "tbr": f.get("tbr"), "note": f.get("format_note") or "", "protocol": f.get("protocol") or "",
            }
            for f in formats
        ],
        "drm": drm,
        "playlist_available": is_playlist or has_playlist_param(opts.url),
    }


def human_bytes(n: float | None) -> str:
    """Readable size, e.g. ``12.3 MB`` (empty for unknown)."""
    if not n:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return ""


def human_eta(sec: float | None) -> str:
    """Readable remaining time, e.g. ``4:05`` or ``1:02:03``."""
    if sec is None:
        return ""
    sec = int(sec)
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# --------------------------------------------------------------------------- #
# Audio encoding step (runs inside yt-dlp, before the metadata / cover-art post-processors)
# --------------------------------------------------------------------------- #
AUDIO_PP_KEY = "IrisAudio"


class AudioConvertPP(PostProcessor):  # type: ignore[misc,valid-type]
    """yt-dlp post-processor that re-encodes the downloaded audio with FFmpeg (audio-only mode)."""
    def __init__(self, downloader, ffmpeg: Path, job: Job | None, fmt: str, quality: str = "",  # noqa: ANN001
                 sample_rate: str = "source", channels: str = "source", scale: tuple[float, float] = (0.0, 1.0)) -> None:
        super().__init__(downloader)
        self.ffmpeg, self.job, self.scale = ffmpeg, job, scale
        self.fmt, self.quality, self.sample_rate, self.channels = fmt, quality, sample_rate, channels

    def run(self, info: dict[str, Any]):  # noqa: ANN201
        from .builder import BuildResult
        from .converter import ConvertError, run_commands

        src = Path(info["filepath"])
        ext, args = audio_encode_args(self.fmt, self.quality, self.sample_rate, self.channels)
        out = src.with_suffix(f".{ext}")
        tmp = out.with_name(f"{out.stem}.iris-transcode-tmp.{ext}") if out == src else out
        def command(a: list[str]) -> list[str]:
            return [str(self.ffmpeg), "-hide_banner", "-nostdin", "-y", "-i", str(src), "-map", "0:a:0", "-vn",
                    "-map_metadata", "0", *a, "-progress", "pipe:1", "-nostats", str(tmp)]

        job, (lo, hi) = self.job, self.scale
        if job:
            job.update(message=tr("Convertendo áudio ({f})", f=ext.upper()), speed="", eta="")

        def on_progress(frac: float, speed: str) -> None:
            if job:
                job.update(progress=lo + (hi - lo) * frac, speed=speed)

        cancel = job.cancel_event if job else threading.Event()
        duration = float(info.get("duration") or 0)
        paused = job.is_paused if job else None
        try:
            run_commands(BuildResult([command(args)], tmp), duration, on_progress, cancel, paused)
        except ConvertError as exc:
            fallback = audio_fallback_args(self.fmt, self.quality, self.sample_rate, self.channels)
            try:
                if fallback is None:
                    raise
                run_commands(BuildResult([command(fallback)], tmp), duration, on_progress, cancel, paused)
            except ConvertError:
                last = str(exc).splitlines()[-1] if str(exc) else ""
                raise DownloadError(tr("Falha ao converter o áudio: {e}", e=last)) from exc
        if tmp != out:
            os.replace(tmp, out)
        info["filepath"] = str(out)
        info["ext"] = ext
        return ([str(src)] if out != src else []), info


# --------------------------------------------------------------------------- #
# Duplicate downloads: "Title.mp4", then "Title(2).mp4", "Title(3).mp4"...
# --------------------------------------------------------------------------- #
SUFFIX_FIELD = "%(iris_suffix|)s"  # output-template field filled by UniqueNamePP
_reserved_names: set[str] = set()  # names claimed by downloads still running (two jobs, same video)
_names_lock = threading.Lock()


def unique_suffix(stem_path: Path, ext: str, taken: set[str] | None = None) -> str:
    """"" if ``stem_path.ext`` is free, else "(N)" with the smallest N >= 2 that is free."""
    taken = _reserved_names if taken is None else taken

    def used(p: Path) -> bool:
        return p.exists() or str(p).lower() in taken

    if not used(stem_path.with_name(f"{stem_path.name}.{ext}")):
        return ""
    n = 2
    while used(stem_path.with_name(f"{stem_path.name}({n}).{ext}")):
        n += 1
    return f"({n})"


def release_names(names: list[str]) -> None:
    """Forget file names reserved by a finished download."""
    with _names_lock:
        for n in names:
            _reserved_names.discard(n)
    names.clear()


class UniqueNamePP(PostProcessor):  # type: ignore[misc,valid-type]
    """Right before each download is named, pick a file name that does not overwrite an earlier download of the same video."""

    def __init__(self, downloader, final_ext: str | None, reserved: list[str]) -> None:  # noqa: ANN001
        super().__init__(downloader)
        self.final_ext, self.reserved = final_ext, reserved

    def run(self, info: dict[str, Any]):  # noqa: ANN201
        info["iris_suffix"] = ""
        planned = Path(self._downloader.prepare_filename(info))
        ext = self.final_ext or info.get("ext") or planned.suffix.lstrip(".")
        stem = planned.with_suffix("")
        with _names_lock:
            suffix = unique_suffix(stem, ext)
            final = str(stem.with_name(f"{stem.name}{suffix}.{ext}")).lower()
            _reserved_names.add(final)
            self.reserved.append(final)
        info["iris_suffix"] = suffix
        return [], info


def download(job: Job, opts: DownloadOptions, ffmpeg: Path | None, scale: tuple[float, float] = (0.0, 1.0)) -> list[Path]:
    """Download inside a job. Returns the produced file paths."""
    if yt_dlp is None:
        raise DownloadFailure(tr("yt-dlp não está instalado."))
    opts.out_dir.mkdir(parents=True, exist_ok=True)
    lo, hi = scale
    o = ydl_options(opts, ffmpeg)
    pp_defs = o.pop("postprocessors")
    converting = any(p["key"] == AUDIO_PP_KEY for p in pp_defs)
    dl_hi = lo + (hi - lo) * (0.85 if converting else 1.0)  # leave room for the audio encoding step
    state = {"done": 0, "titled": False}

    def hook(d: dict[str, Any]) -> None:
        if job.paused:  # "Pause": hold the download thread(s) here until resumed or cancelled
            job.wait_if_paused()
        if job.cancel_event.is_set():
            raise DownloadCancelled()
        info = d.get("info_dict") or {}
        if info.get("duration") and not job.media_duration:
            job.media_duration = float(info["duration"])
        if not state["titled"] and info.get("title") and job.title in (opts.url, ""):
            state["titled"] = True  # downloaded without analysis: show the real title in the queue
            job.update(title=info["title"])
        stages = max(1, len(info.get("requested_formats") or []))
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                frac = (d.get("downloaded_bytes") or 0) / total
            elif d.get("fragment_count"):
                frac = (d.get("fragment_index") or 0) / d["fragment_count"]
            else:
                frac = 0.0
            overall = min((state["done"] + min(frac, 1.0)) / stages, 1.0)
            speed = d.get("speed")
            job.update(
                progress=lo + (dl_hi - lo) * overall, message=tr("Baixando"),
                speed=f"{human_bytes(speed)}/s" if speed else "", eta=human_eta(d.get("eta")),
            )
        elif d["status"] == "finished":
            state["done"] += 1

    def pp_hook(d: dict[str, Any]) -> None:
        if d["status"] == "started" and d.get("postprocessor") != AudioConvertPP.pp_key():
            job.update(message=tr("Processando ({p})", p=d.get("postprocessor", "")), speed="", eta="")

    o["progress_hooks"] = [hook]
    o["postprocessor_hooks"] = [pp_hook]
    reserved: list[str] = []
    final_ext = None
    if opts.quality == "audio" and opts.audio_format not in ("", "best"):
        final_ext = audio_encode_args(opts.audio_format, opts.audio_quality)[0]
    elif opts.quality != "audio" and opts.container != "auto":
        final_ext = opts.container
    try:
        from yt_dlp.postprocessor import get_postprocessor

        with yt_dlp.YoutubeDL(o) as ydl:
            ydl.add_post_processor(UniqueNamePP(ydl, final_ext, reserved), when="video")  # runs right before the file name is computed
            for raw in pp_defs:
                pp_def = dict(raw)
                when = pp_def.pop("when", "post_process")
                key = pp_def.pop("key")
                if key == AUDIO_PP_KEY:
                    if not ffmpeg:
                        raise DownloadFailure(tr("FFmpeg não encontrado — necessário para converter o áudio."))
                    pp = AudioConvertPP(ydl, ffmpeg, job, scale=(dl_hi, hi), **pp_def)
                else:
                    pp = get_postprocessor(key)(ydl, **pp_def)
                ydl.add_post_processor(pp, when=when)
            info = ydl.extract_info(opts.url, download=True)
    except DownloadCancelled as exc:
        raise Cancelled() from exc
    except (DownloadError, Cancelled) as exc:
        if job.cancel_event.is_set():
            raise Cancelled() from exc
        raise DownloadFailure(str(exc)) from exc
    finally:
        release_names(reserved)

    paths: list[Path] = []

    def collect(item: dict[str, Any] | None) -> None:
        if not item:
            return
        for e in item.get("entries") or []:
            collect(e)
        for rd in item.get("requested_downloads") or []:
            fp = rd.get("filepath")
            if fp and Path(fp).exists():
                paths.append(Path(fp))

    collect(info)
    return paths


def js_runtimes() -> dict[str, dict[str, str]]:
    """JavaScript runtimes for yt-dlp (needed by YouTube): the bundled Deno first, then any on PATH."""
    out: dict[str, dict[str, str]] = {}
    deno = find_bundled("deno")
    if deno:
        out["deno"] = {"path": str(deno)}
    elif shutil.which("deno"):
        out["deno"] = {}
    for name in ("deno", "node", "bun"):
        if name in out:
            continue
        if shutil.which(name):
            out[name] = {}
        elif (p := find_bundled(name, include_system=True)) is not None:
            out[name] = {"path": str(p)}
    return out


def diagnostics() -> list[str]:
    """Environment hints shown in Settings (JS runtime for YouTube, yt-dlp version...)."""
    notes: list[str] = []
    if yt_dlp is None:
        return [tr("yt-dlp não encontrado — instale com: pip install yt-dlp")]
    notes.append(f"yt-dlp {yt_dlp.version.__version__}")
    rts = js_runtimes()
    if rts:
        notes.append(tr("Runtime JavaScript (YouTube): ") + ", ".join(rts))
    elif not shutil.which("qjs"):
        notes.append(tr("Dica: para YouTube instale um runtime JavaScript (ex.: Deno) — exigido pelo yt-dlp recente."))
    return notes
