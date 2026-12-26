"""Downloading media with yt-dlp (YouTube, X/Twitter, Instagram, TikTok, Facebook, HLS/DASH, ...)."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ..i18n import tr
from . import hwaccel
from .errors import AppError, classify_text
from .jobs import Cancelled, Job
from .paths import data_dir, find_bundled

try:  # yt-dlp is a hard dependency, but keep imports failure-tolerant for tooling
    import yt_dlp
    from yt_dlp.postprocessor.common import PostProcessor
    from yt_dlp.utils import DownloadCancelled, DownloadError, parse_bytes, traverse_obj, update_url_query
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
    playlist_folder: bool = True  # playlists go into a folder named after the playlist
    playlist_items: str = ""  # yt-dlp "playlist_items" (e.g. "2,4"): only these entries of a post / playlist
    media_items: list[dict[str, Any]] = field(default_factory=list)  # chosen media of a post (images / carousel)
    direct: bool = False  # the URL is the stream itself (HLS/DASH manifest or media file found in the browser)
    render: hwaccel.RenderPolicy | None = None  # Settings → Renderização: GPU for the editor-friendly H.264 step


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


def _browser_profile_dir(browser: str) -> str | None:
    """Custom profile directory for browsers whose Windows variant yt-dlp misses (Opera GX / Opera Air)."""
    if os.name != "nt" or browser.lower() != "opera":
        return None
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return None
    root = Path(appdata) / "Opera Software"
    if not root.is_dir():
        return None
    preferred = ("Opera Stable", "Opera GX Stable", "Opera Air Stable")
    seen: set[Path] = set()
    dirs: list[Path] = []
    for name in preferred:
        d = root / name
        if d.is_dir():
            seen.add(d)
            dirs.append(d)
    for d in sorted(root.iterdir()):
        if d.is_dir() and d.name.lower().startswith("opera") and d not in seen:
            dirs.append(d)
    best_dir: Path | None = None
    best_mtime = -1.0
    for d in dirs:
        for rel in (Path("Network") / "Cookies", Path("Cookies")):
            db = d / rel
            if db.is_file():
                try:
                    mtime = db.stat().st_mtime
                except OSError:
                    continue
                if mtime > best_mtime:
                    best_mtime = mtime
                    best_dir = d
    return str(best_dir) if best_dir else None


def _browser_cookie_file(browser: str) -> tuple[Path | None, str]:
    path = data_dir() / f"cookies-{re.sub(r'[^a-z0-9]+', '', browser.lower())}.txt"
    with _cookie_lock:
        try:
            if path.is_file() and time.time() - path.stat().st_mtime < _COOKIE_TTL:
                return path, ""
            from yt_dlp.cookies import extract_cookies_from_browser

            jar = extract_cookies_from_browser(browser, profile=_browser_profile_dir(browser))
            jar.save(str(path), ignore_discard=True, ignore_expires=True)
            if os.name != "nt":
                try:
                    os.chmod(path, 0o600)
                except OSError:
                    pass
            return path, ""
        except Exception as exc:  # noqa: BLE001
            if path.is_file():
                return path, ""
            return None, clean(str(exc)) or type(exc).__name__


def _resolve_cookies(opts: DownloadOptions) -> tuple[str | None, str]:
    """Return ``(cookiefile_path, cookie_error)`` without passing a broken ``cookiesfrombrowser`` to yt-dlp."""
    if opts.cookies_file:
        return opts.cookies_file, ""
    if opts.cookies_browser:
        cached, err = _browser_cookie_file(opts.cookies_browser)
        return (str(cached) if cached else None), err
    return None, ""


def _maybe_cookie_failure(exc: BaseException, cookie_err: str) -> DownloadFailure:
    """Prefer the browser-cookie extraction error when a download fails due to missing auth."""
    msg = str(exc)
    info = classify_text(msg, "download")
    if cookie_err and (info.code in ("DL-101", "DL-102", "DL-108", "DL-111", "DL-100") or "instagram" in msg.lower()):
        return DownloadFailure(cookie_err)
    return DownloadFailure(msg)


def looks_like_playlist(url: str) -> bool:
    """True when a link points to a playlist / album / set (or carries a ``list=`` parameter)."""
    return has_playlist_param(url) or bool(re.search(r"/(?:playlists?|sets|albums?)(?:[/?#]|$)", url, re.I))


def _ydl_options_and_cookie_err(opts: DownloadOptions, ffmpeg: Path | None) -> tuple[dict[str, Any], str]:
    outtmpl = f"%(title).150B{SUFFIX_FIELD}.%(ext)s"
    if opts.filename:
        safe_fn = re.sub(r'[\\/:*?"<>|%$~\x00-\x1f]+', "_", opts.filename).strip(" .")[:150] or "video"
        outtmpl = safe_fn + f"{SUFFIX_FIELD}.%(ext)s"
    elif not opts.playlist_items and (opts.playlist or looks_like_playlist(opts.url)):
        # playlist entries are numbered; with "playlist folder" on they go into "<playlist name>/"
        # (both fields are empty for a single video, so the template collapses to the plain title)
        outtmpl = "%(playlist_index&{} - |)s" + outtmpl
        if opts.playlist_folder:
            outtmpl = "%(playlist_title,playlist_id|)s/" + outtmpl
    o: dict[str, Any] = {
        "format": format_selector(opts),
        "outtmpl": str(opts.out_dir / outtmpl),
        "noplaylist": not (opts.playlist or opts.playlist_items),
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
    if opts.playlist_items:
        o["playlist_items"] = opts.playlist_items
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
    cookiefile, cookie_err = _resolve_cookies(opts)
    if cookiefile:
        o["cookiefile"] = cookiefile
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
        if opts.container == "mp4":
            # The "best" streams of many sites (YouTube) are VP9/AV1 + Opus: merged into .mp4 as-is they fail in
            # video editors ("Error decoding full resolution media"). At the same resolution prefer H.264 + AAC,
            # and convert whatever is still incompatible right after the merge (before subtitles / metadata / cover).
            o["format_sort"] = ["res", "fps", "vcodec:h264", "acodec:aac"]
            pps.append({"key": MP4_COMPAT_PP_KEY})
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
    return o, cookie_err


def ydl_options(opts: DownloadOptions, ffmpeg: Path | None) -> dict[str, Any]:
    """Full yt-dlp options dict for a download (output template, cookies, proxy, post-processors)."""
    return _ydl_options_and_cookie_err(opts, ffmpeg)[0]


def _analysis_options_and_cookie_err(opts: DownloadOptions, ffmpeg: Path | None) -> tuple[dict[str, Any], str]:
    o, cookie_err = _ydl_options_and_cookie_err(opts, ffmpeg)
    for k in ("writesubtitles", "writeautomaticsub", "subtitleslangs", "writethumbnail", "merge_output_format", "format_sort"):
        o.pop(k, None)
    o.update(
        simulate=True, skip_download=True, extract_flat="in_playlist", lazy_playlist=True,
        noplaylist=not opts.playlist, ignore_no_formats_error=True, check_formats=False,
        postprocessors=[], retries=2, extractor_retries=1, socket_timeout=15,
        extractor_args={"youtube": {"skip": ["hls", "dash", "translated_subs"]}},
    )
    o["format"] = "bv*+ba/b/all"
    return o, cookie_err


def analysis_options(opts: DownloadOptions, ffmpeg: Path | None) -> dict[str, Any]:
    """Lean yt-dlp options for the metadata pass: nothing is written and costly extras are skipped.

    Long videos/streams are the slow case: their HLS/DASH manifests can be huge, and YouTube also lists ~150
    translated caption tracks. The download pass re-extracts with everything enabled, so skipping them here
    only drops a few duplicate rows from the format list.
    """
    return _analysis_options_and_cookie_err(opts, ffmpeg)[0]


# --------------------------------------------------------------------------- #
# Posts with images / carousels (Instagram, X/Twitter...): yt-dlp only downloads videos, so the images of a
# post are listed here and downloaded directly, in their original format.
# --------------------------------------------------------------------------- #
_NO_VIDEO = re.compile(r"(?i)\bno video\b|is not a video|no (?:video )?formats? found")


def _best_image(entry: dict[str, Any]) -> tuple[str, str]:
    """(largest, small) image URL of an entry without video (its "thumbnails" are the image itself)."""
    thumbs = [t for t in entry.get("thumbnails") or [] if isinstance(t, dict) and t.get("url")]
    if not thumbs:
        url = entry.get("thumbnail") or ""
        return url, url

    def area(it: tuple[int, dict[str, Any]]) -> tuple[int, int]:
        t = it[1]
        return (t.get("width") or 0) * (t.get("height") or 0), it[0]  # same size: the last one (yt-dlp: best last)

    ranked = sorted(enumerate(thumbs), key=area)
    small = next((t for _, t in ranked if (t.get("width") or 0) >= 150), ranked[-1][1])
    return ranked[-1][1]["url"], small["url"]


def _media_from_info(info: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Media of a post as resolved by yt-dlp: videos (with formats) and images (entries without formats)."""
    if not info:
        return []
    multi = info.get("_type") in ("playlist", "multi_video")
    try:
        entries = list(info.get("entries") or []) if multi else [info]
    except TypeError:  # lazy playlist: a real playlist, not a post
        return []
    items: list[dict[str, Any]] = []
    for n, e in enumerate(entries, 1):
        if not isinstance(e, dict) or e.get("_type") in ("url", "url_transparent"):
            return []  # a playlist of links (YouTube...), not the media of one post
        title = e.get("title") or info.get("title") or ""
        if e.get("formats") or e.get("url"):
            items.append({"index": n, "kind": "video", "url": "", "thumb": e.get("thumbnail") or "", "entry": n,
                          "title": title, "duration": e.get("duration") or 0})
            continue
        big, small = _best_image(e)
        if big:
            items.append({"index": n, "kind": "image", "url": big, "thumb": small, "entry": None, "title": title,
                          "headers": dict(e.get("http_headers") or {})})
    return items


def _twitter_media(ydl: Any, url: str) -> tuple[list[dict[str, Any]], str]:
    """Every photo and video of a tweet, in order (yt-dlp's extractor drops the photos), and the tweet title."""
    try:
        ie = ydl.get_info_extractor("Twitter")
        if not ie.suitable(url):
            return [], ""
        status = ie._extract_status(ie._match_valid_url(url).group("id"))  # noqa: SLF001 - yt-dlp internals
    except Exception:  # noqa: BLE001 - optional enrichment: fall back to what yt-dlp returned
        return [], ""
    medias = traverse_obj(status, ((None, "quoted_status"), "extended_entities", "media", ..., {dict})) or []
    card = status.get("card") or {}
    if str(card.get("name") or "").split(":")[-1] == "unified_card":  # media of a card come after the tweet's own
        try:
            unified = json.loads(traverse_obj(card, ("binding_values", "unified_card", "string_value")) or "{}")
        except ValueError:
            unified = {}
        medias += traverse_obj(unified, ("media_entities", ..., {dict})) or []
    text = re.sub(r"\s+https?://\S+", "", (status.get("full_text") or status.get("text") or "").replace("\n", " "))
    user = (status.get("user") or {}).get("name") or ""
    title = f"{user} - {text[:72]}".strip(" -")
    items: list[dict[str, Any]] = []
    videos = 0
    for n, m in enumerate(medias, 1):
        base = m.get("media_url_https") or m.get("media_url") or ""
        if m.get("type") == "photo":
            if base:
                items.append({"index": n, "kind": "image", "url": update_url_query(base, {"name": "orig"}),
                              "thumb": update_url_query(base, {"name": "small"}), "entry": None, "title": title,
                              "headers": {}})
        else:  # video / animated GIF: the n-th video entry of yt-dlp's playlist
            videos += 1
            items.append({"index": n, "kind": "video", "url": "", "thumb": base, "entry": videos, "title": title,
                          "duration": (traverse_obj(m, ("video_info", "duration_millis")) or 0) / 1000})
    return items, title


def _post_media(ydl: Any, url: str, info: dict[str, Any] | None) -> tuple[list[dict[str, Any]], str]:
    """The media of a post when it has images or several items (empty for a plain video / a playlist)."""
    items, title = [], ""
    if (info or {}).get("extractor_key", "Twitter") == "Twitter":
        items, title = _twitter_media(ydl, url)
    if not items:
        items, title = _media_from_info(info), (info or {}).get("title") or ""
    if any(it["kind"] == "image" for it in items) or len(items) > 1:
        return items, title
    return [], title


def list_post_media(opts: DownloadOptions, ffmpeg: Path | None = None) -> tuple[list[dict[str, Any]], str]:
    """Media of a post (see :func:`_post_media`) — used when "Download" is clicked without analysing first."""
    o = analysis_options(replace(opts, playlist=True), ffmpeg)
    with yt_dlp.YoutubeDL(o) as ydl:
        try:
            info = ydl.extract_info(opts.url, download=False)
        except DownloadError:
            info = None
        return _post_media(ydl, opts.url, info)


def fetch_info(opts: DownloadOptions, ffmpeg: Path | None = None) -> dict[str, Any]:
    """Resolve metadata for a URL without downloading. Returns a compact dict for the UI."""
    if yt_dlp is None:
        raise DownloadFailure(tr("yt-dlp não está instalado."))
    # A video opened from a playlist/Mix (watch?v=X&list=Y) is analysed as that single video unless the
    # user asked for the playlist; pure playlist links still return the playlist.
    o, cookie_err = _analysis_options_and_cookie_err(opts, ffmpeg)
    media: list[dict[str, Any]] = []
    try:
        with yt_dlp.YoutubeDL(o) as ydl:
            try:
                info = ydl.extract_info(opts.url, download=False)
            except DownloadError:
                media, title = _twitter_media(ydl, opts.url)  # e.g. a tweet with photos only
                if not media:
                    raise
                info = {"title": title or opts.url, "extractor_key": "Twitter", "formats": []}
            else:
                media, _title = _post_media(ydl, opts.url, info)
        if info and not media and not info.get("formats") and info.get("_type", "video") == "video":
            # live streams only offer HLS/DASH (skipped above) and unavailable videos land here too:
            # run the full extraction so the formats — or the real error message — come back
            o.pop("extractor_args", None)
            o["ignore_no_formats_error"] = False
            with yt_dlp.YoutubeDL(o) as ydl:
                info = ydl.extract_info(opts.url, download=False)
    except (DownloadError, FileNotFoundError) as exc:
        if isinstance(exc, DownloadError) and (img := _probe_direct_image(opts.url, opts)):
            title, _ext = img
            media_item = {"index": 1, "kind": "image", "url": opts.url, "thumb": opts.url,
                          "entry": None, "title": title, "headers": dict(opts.headers)}
            return {
                "title": title,
                "uploader": "",
                "duration": 0,
                "thumbnail": opts.url,
                "extractor": "DirectImage",
                "is_playlist": False,
                "count": 1,
                "heights": [],
                "formats": [],
                "drm": False,
                "playlist_available": False,
                "media": [media_item],
                "images_only": True,
            }
        raise _maybe_cookie_failure(exc, cookie_err) from exc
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
    if not thumb and media:
        thumb = media[0]["thumb"] or media[0]["url"]
    if media:  # a post: its media are listed one by one, not as a playlist
        is_playlist, count = False, len(media)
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
        "playlist_available": not media and (is_playlist or has_playlist_param(opts.url)),
        "media": media,
        "images_only": bool(media) and all(m["kind"] == "image" for m in media),
    }


def download_summary(opts: DownloadOptions) -> str:
    """What a download produces, for the queue's "Encoder" column (e.g. ``Vídeo 1080p · MP4``, ``MP3 · CBR 320 kbps``)."""
    if opts.media_items:
        n_img = sum(1 for m in opts.media_items if m["kind"] == "image")
        n_vid = len(opts.media_items) - n_img
        bits = ([tr("{n} imagem(ns) · original", n=n_img)] if n_img else []) + \
               ([tr("{n} vídeo(s)", n=n_vid)] if n_vid else [])
        return " + ".join(bits)
    if opts.quality == "audio":
        fmt = dict(AUDIO_FORMATS).get(opts.audio_format, opts.audio_format.upper())
        if opts.audio_format in ("", "best"):
            return tr("Áudio original")
        q = dict(audio_quality_items(opts.audio_format)).get(
            opts.audio_quality or AUDIO_DEFAULT_QUALITY.get(opts.audio_format, ""), "")
        return f"{fmt.split(' (')[0]} · {q}" if q else fmt
    if opts.format_id:
        quality = tr("formato {f}", f=opts.format_id)
    else:
        quality = tr("melhor qualidade") if opts.quality == "best" else f"{opts.quality}p"
    container = tr("automático") if opts.container == "auto" else opts.container.upper()
    return f"{tr('Vídeo')} {quality} · {container}"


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
# MP4 for video editors: H.264/HEVC video + AAC audio at a constant frame rate
# --------------------------------------------------------------------------- #
MP4_COMPAT_PP_KEY = "IrisMp4Compat"
MP4_VIDEO_OK = frozenset({"h264", "hevc"})
MP4_AUDIO_OK = frozenset({"aac"})
_STANDARD_FPS = (24000 / 1001, 24.0, 25.0, 30000 / 1001, 30.0, 48.0, 50.0, 60000 / 1001, 60.0, 120.0)
_STANDARD_FPS_ARG = {24000 / 1001: "24000/1001", 30000 / 1001: "30000/1001", 60000 / 1001: "60000/1001"}


def standard_fps(fps: float) -> str:
    """FFmpeg ``-r`` value: the broadcast rate closest to ``fps`` (within 1 %), else ``fps`` rounded."""
    if fps <= 0:
        return "30000/1001"
    best = min(_STANDARD_FPS, key=lambda r: abs(r - fps))
    if abs(best - fps) / best <= 0.01:
        return _STANDARD_FPS_ARG.get(best, f"{best:g}")
    return f"{round(fps, 3):g}"


def mp4_compat_args(video_codec: str, audio_codec: str, has_audio: bool, fps: float,
                    remux: bool = False, gpu: hwaccel.HwChoice | None = None) -> list[str] | None:
    """FFmpeg arguments that make an editor-friendly MP4; ``None`` when nothing needs doing.

    ``remux``: the input is not an MP4 yet (a single-file download yt-dlp did not merge), so it is rewritten even
    when its codecs are already fine. ``gpu``: encode the H.264 on this GPU encoder instead of libx264 (its
    global options, see :func:`hwaccel.pre_input_args`, go before ``-i``).
    """
    fix_video = video_codec not in MP4_VIDEO_OK
    fix_audio = has_audio and audio_codec not in MP4_AUDIO_OK
    if not (fix_video or fix_audio or remux):
        return None
    args = ["-map", "0:v:0", "-map", "0:a?", "-map_metadata", "0", "-map_chapters", "0"]
    if fix_video:
        # VP9 / AV1 / VP8 from the web: H.264 8-bit 4:2:0 at a constant frame rate (editors expect CFR)
        if gpu:
            args += hwaccel.encoder_args(gpu, "crf", 17, 0, "medium")
            args += ["-vf", ",".join([f"format={hwaccel.pix_fmt(8)}", *hwaccel.filter_tail(gpu)])]
            args += [] if gpu.family.key == "mf" else ["-profile:v", "high"]
        else:
            args += ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-profile:v", "high"]
        args += ["-fps_mode", "cfr", "-r", standard_fps(fps)]
    else:
        args += ["-c:v", "copy"]
    args += ["-c:a", "aac", "-b:a", "320k"] if fix_audio else ["-c:a", "copy"]
    return args + ["-movflags", "+faststart"]


class Mp4CompatPP(PostProcessor):  # type: ignore[misc,valid-type]
    """yt-dlp post-processor: converts the codecs a video editor cannot decode (VP9/AV1, Opus...) in an MP4."""
    def __init__(self, downloader, ffmpeg: Path, job: Job | None, scale: tuple[float, float] = (0.0, 1.0),  # noqa: ANN001
                 render: hwaccel.RenderPolicy | None = None) -> None:
        super().__init__(downloader)
        self.ffmpeg, self.job, self.scale, self.render = ffmpeg, job, scale, render

    def run(self, info: dict[str, Any]):  # noqa: ANN201
        from .builder import BuildResult
        from .converter import ConvertError, run_commands
        from .ffmpeg import probe

        src = Path(info["filepath"])
        media = probe(src, self.ffmpeg)
        if media is None or not media.has_video or media.is_image:
            return [], info
        out = src.with_suffix(".mp4")
        video = media.video_codec not in MP4_VIDEO_OK
        gpu = self.render.choose("h264", 8)[0] if self.render and video else None
        args = mp4_compat_args(media.video_codec, media.audio_codec, media.has_audio, media.fps, remux=out != src)
        if args is None:
            return [], info
        tmp = out.with_name(f"{out.stem}.iris-transcode-tmp.mp4")

        def command(choice: hwaccel.HwChoice | None) -> list[str]:
            a = mp4_compat_args(media.video_codec, media.audio_codec, media.has_audio, media.fps, remux=out != src, gpu=choice)
            pre = hwaccel.pre_input_args(choice) if choice else []
            return [str(self.ffmpeg), "-hide_banner", "-nostdin", "-y", *pre, "-i", str(src), *(a or []),
                    "-progress", "pipe:1", "-nostats", str(tmp)]

        job, (lo, hi) = self.job, self.scale

        def announce(choice: hwaccel.HwChoice | None, note: str = "") -> None:
            if not job:
                return
            msg = tr("Convertendo para H.264 (compatível com editores)") if video else tr("Convertendo áudio ({f})", f="AAC")
            if choice:
                msg += f" ({choice.label})"
            if note:
                msg += " — " + note
            job.update(progress=lo, message=msg, speed="", eta="")

        def on_progress(frac: float, speed: str) -> None:
            if job:
                job.update(progress=lo + (hi - lo) * frac, speed=speed)

        cancel = job.cancel_event if job else threading.Event()
        duration = float(info.get("duration") or media.duration or 0)
        paused = job.is_paused if job else None
        announce(gpu)
        try:
            try:
                run_commands(BuildResult([command(gpu)], tmp), duration, on_progress, cancel, paused)
            except ConvertError:
                if gpu is None or cancel.is_set():
                    raise
                announce(None, tr("a GPU falhou; refazendo na CPU"))
                run_commands(BuildResult([command(None)], tmp), duration, on_progress, cancel, paused)
        except ConvertError as exc:
            last = str(exc).splitlines()[-1] if str(exc) else ""
            raise DownloadError(tr("Falha ao converter para MP4 compatível: {e}", e=last)) from exc
        os.replace(tmp, out)
        info["filepath"], info["ext"] = str(out), "mp4"
        if video:
            info["vcodec"] = "avc1"
        if media.has_audio and media.audio_codec not in MP4_AUDIO_OK:
            info["acodec"] = "mp4a.40.2"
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
        for pkey in ("playlist_title", "playlist_id"):
            if str(info.get(pkey) or "").strip() in (".", ".."):
                info[pkey] = "_"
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


_IMAGE_TYPES = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif",
                "image/heic": "heic", "image/heif": "heif", "image/avif": "avif", "image/bmp": "bmp",
                "image/tiff": "tif", "image/jxl": "jxl"}
IMAGE_EXTS = frozenset(_IMAGE_TYPES.values()) | {"jpeg", "tiff"}


def image_ext(url: str, content_type: str | None = None) -> str:
    """Extension of a downloaded image: from its Content-Type, else the link (``?format=png``, ``.webp``...)."""
    from urllib.parse import parse_qs, urlparse

    ct = (content_type or "").split(";")[0].strip().lower()
    if ct in _IMAGE_TYPES:
        return _IMAGE_TYPES[ct]
    u = urlparse(url)
    fmt = (parse_qs(u.query).get("format") or [""])[0].lower()
    if fmt in IMAGE_EXTS:
        return fmt
    ext = Path(u.path).suffix.lstrip(".").lower()
    return ext if ext in IMAGE_EXTS else "jpg"


def _probe_direct_image(url: str, opts: DownloadOptions) -> tuple[str, str] | None:
    """Return ``(title, ext)`` if ``url`` points directly to an image (by URL or HTTP Content-Type)."""
    import urllib.request
    from urllib.parse import parse_qs, unquote, urlparse

    u = urlparse(url)
    if u.scheme not in ("http", "https"):
        return None
    name_part = unquote(Path(u.path).stem) or u.netloc or "image"
    fmt = (parse_qs(u.query).get("format") or [""])[0].lower()
    path_ext = Path(u.path).suffix.lstrip(".").lower()
    if fmt in IMAGE_EXTS:
        return name_part, fmt
    if path_ext in IMAGE_EXTS:
        return name_part, path_ext
    headers = {"User-Agent": "Mozilla/5.0", **opts.headers}
    try:
        req = urllib.request.Request(url, headers=headers, method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310
            ct = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ct in _IMAGE_TYPES or ct.startswith("image/"):
                return name_part, image_ext(url, ct)
    except Exception:  # noqa: BLE001
        pass
    return None


def _safe_name(text: str) -> str:
    return re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "_", text).strip(" .")[:150] or "image"


def _download_images(job: Job, opts: DownloadOptions, images: list[dict[str, Any]], scale: tuple[float, float]) -> list[Path]:
    """Download images as they are (original format and resolution), through yt-dlp's networking (cookies/proxy)."""
    from yt_dlp.networking import Request

    lo, hi = scale
    o = ydl_options(opts, None)
    o.pop("postprocessors", None)
    paths: list[Path] = []
    reserved: list[str] = []
    numbered = len(images) > 1 or len(opts.media_items) > 1
    try:
        with yt_dlp.YoutubeDL(o) as ydl:
            for k, it in enumerate(images):
                job.check_cancel()
                job.update(message=tr("Baixando imagem {i} de {n}", i=k + 1, n=len(images)), eta="")
                base = _safe_name(opts.filename or it.get("title") or "image")
                if numbered:
                    base = f"{base} ({it.get('index', k + 1)})"
                headers = {**opts.headers, **(it.get("headers") or {})}
                try:
                    resp = ydl.urlopen(Request(it["url"], headers=headers))
                except Exception as exc:  # noqa: BLE001 - network error, HTTP 403...
                    raise DownloadFailure(tr("Falha ao baixar a imagem: {e}", e=exc)) from exc
                with resp:
                    ext = image_ext(it["url"], resp.headers.get("Content-Type"))
                    with _names_lock:
                        suffix = unique_suffix(opts.out_dir / base, ext)
                        path = opts.out_dir / f"{base}{suffix}.{ext}"
                        _reserved_names.add(str(path).lower())
                        reserved.append(str(path).lower())
                    total = int(resp.headers.get("Content-Length") or 0)
                    tmp = path.with_name(path.name + ".part")
                    done, t0 = 0, time.monotonic()
                    try:
                        with open(tmp, "wb") as fh:
                            while chunk := resp.read(256 * 1024):
                                if job.paused:
                                    job.wait_if_paused()
                                job.check_cancel()
                                fh.write(chunk)
                                done += len(chunk)
                                frac = (k + (min(done / total, 1.0) if total else 0.5)) / len(images)
                                rate = done / max(time.monotonic() - t0, 1e-3)
                                job.update(progress=lo + (hi - lo) * frac, speed=f"{human_bytes(rate)}/s")
                        os.replace(tmp, path)
                    except BaseException:
                        tmp.unlink(missing_ok=True)
                        raise
                paths.append(path)
    finally:
        release_names(reserved)
    return paths


def _download_post(job: Job, opts: DownloadOptions, ffmpeg: Path | None, scale: tuple[float, float]) -> list[Path]:
    """Download the chosen media of a post: videos through yt-dlp, images directly (original format)."""
    images = [m for m in opts.media_items if m["kind"] == "image" and m.get("url")]
    videos = [m for m in opts.media_items if m["kind"] == "video" and m.get("entry")]
    if not images and not videos:
        raise DownloadFailure(tr("Nenhuma mídia selecionada."))
    lo, hi = scale
    paths: list[Path] = []
    if videos:
        mid = lo + (hi - lo) * len(videos) / (len(videos) + len(images))
        vopts = replace(opts, media_items=[], playlist=True, is_playlist=False,
                        playlist_items=",".join(str(v["entry"]) for v in videos))
        paths += _download_ytdlp(job, vopts, ffmpeg, (lo, mid))
        lo = mid
    if images:
        opts.out_dir.mkdir(parents=True, exist_ok=True)
        paths += _download_images(job, opts, images, (lo, hi))
    return paths


def download(job: Job, opts: DownloadOptions, ffmpeg: Path | None, scale: tuple[float, float] = (0.0, 1.0)) -> list[Path]:
    """Download inside a job. Returns the produced file paths.

    A post whose media were chosen on the Download page (``opts.media_items``) downloads just those; a link
    downloaded without analysis that turns out to hold only images (no video) downloads its images.
    """
    if yt_dlp is None:
        raise DownloadFailure(tr("yt-dlp não está instalado."))
    if opts.media_items:
        return _download_post(job, opts, ffmpeg, scale)
    try:
        return _download_ytdlp(job, opts, ffmpeg, scale)
    except DownloadFailure as exc:
        if job.cancel_event.is_set():
            raise
        msg = str(exc)
        if not (_NO_VIDEO.search(msg) or "unsupported url" in msg.lower()):
            raise
        if img := _probe_direct_image(opts.url, opts):
            title, _ext = img
            item = {"index": 1, "kind": "image", "url": opts.url, "thumb": opts.url,
                    "entry": None, "title": opts.filename or title, "headers": dict(opts.headers)}
            return _download_post(job, replace(opts, media_items=[item]), ffmpeg, scale)
        job.update(message=tr("Procurando imagens…"))
        try:
            items, _title = list_post_media(opts, ffmpeg)
        except Exception:  # noqa: BLE001 - report the original error
            raise exc from None
        images = [m for m in items if m["kind"] == "image"]
        if not images:
            raise
        return _download_post(job, replace(opts, media_items=images), ffmpeg, scale)


def _cookie_header_for(url: str, cookiefile: str | None) -> str:
    """Format a ``Cookie`` HTTP header for ``url`` from a Netscape cookies.txt file (used by FFmpeg fallback)."""
    if not cookiefile or not Path(cookiefile).is_file():
        return ""
    try:
        import urllib.request
        from http.cookiejar import MozillaCookieJar

        jar = MozillaCookieJar(cookiefile)
        jar.load(ignore_discard=True, ignore_expires=True)
        req = urllib.request.Request(url)
        jar.add_cookie_header(req)
        return req.get_header("Cookie") or ""
    except Exception:  # noqa: BLE001
        return ""


def _sanitize_ffmpeg_headers(headers: dict[str, str]) -> str:
    """Format HTTP headers for FFmpeg ``-headers``, stripping CR/LF and invalid header names."""
    lines: list[str] = []
    for k, v in headers.items():
        name = str(k).strip()
        if not name or any(c.isspace() or c == ":" or ord(c) < 32 or ord(c) > 126 for c in name):
            continue
        val = str(v).replace("\r", "").replace("\n", "")
        lines.append(f"{name}: {val}\r\n")
    return "".join(lines)


def _download_direct_ffmpeg(job: Job, opts: DownloadOptions, ffmpeg: Path, scale: tuple[float, float]) -> list[Path]:
    """Fallback for direct stream URLs (HLS/DASH/media) when yt-dlp fails: stream directly through FFmpeg."""
    from .builder import BuildResult
    from .converter import ConvertError, run_commands

    opts.out_dir.mkdir(parents=True, exist_ok=True)
    lo, hi = scale
    audio = opts.quality == "audio"
    if audio and opts.audio_format not in ("", "best"):
        ext, enc_args = audio_encode_args(opts.audio_format, opts.audio_quality, opts.audio_sample_rate, opts.audio_channels)
        out_args = ["-vn", *enc_args]
    elif audio:
        ext = "m4a"
        out_args = ["-vn", "-c:a", "copy"]
    else:
        ext = opts.container if opts.container != "auto" else "mp4"
        out_args = ["-c", "copy"]
        if ext == "mp4":
            out_args += ["-movflags", "+faststart"]

    base = _safe_name(opts.filename or "video")
    reserved: list[str] = []
    with _names_lock:
        suffix = unique_suffix(opts.out_dir / base, ext)
        out = opts.out_dir / f"{base}{suffix}.{ext}"
        _reserved_names.add(str(out).lower())
        reserved.append(str(out).lower())

    from urllib.parse import urlparse

    if urlparse(opts.url).scheme.lower() not in ("http", "https"):
        raise DownloadFailure(tr("URL inválida para download direto (apenas HTTP/HTTPS)."))

    tmp = out.with_name(f"{out.stem}.iris-transcode-tmp.{ext}")
    cmd: list[str] = [str(ffmpeg), "-hide_banner", "-nostdin", "-y"]
    headers = dict(opts.headers)
    if "cookie" not in {k.lower() for k in headers}:
        cookiefile, _ = _resolve_cookies(opts)
        if cookie_val := _cookie_header_for(opts.url, cookiefile):
            headers["Cookie"] = cookie_val
    if headers:
        hdr_blob = _sanitize_ffmpeg_headers(headers)
        if hdr_blob:
            cmd += ["-headers", hdr_blob]
    if opts.proxy:
        cmd += ["-http_proxy", opts.proxy]
    cmd += ["-protocol_whitelist", "http,https,tcp,tls,crypto", "-i", opts.url, *out_args, "-progress", "pipe:1", "-nostats", str(tmp)]

    job.update(progress=lo, message=tr("Baixando via FFmpeg…"), speed="", eta="")

    def on_progress(frac: float, speed: str) -> None:
        job.update(progress=lo + (hi - lo) * frac, speed=speed)

    try:
        try:
            run_commands(BuildResult([cmd], tmp), 0.0, on_progress, job.cancel_event, job.is_paused)
        except ConvertError as exc:
            if job.cancel_event.is_set():
                raise Cancelled() from exc
            last = str(exc).splitlines()[-1] if str(exc) else ""
            raise DownloadFailure(last or str(exc)) from exc
        os.replace(tmp, out)
        return [out]
    finally:
        tmp.unlink(missing_ok=True)
        release_names(reserved)


def _download_ytdlp(job: Job, opts: DownloadOptions, ffmpeg: Path | None, scale: tuple[float, float]) -> list[Path]:
    """The yt-dlp download (videos / audio) inside a job."""
    opts.out_dir.mkdir(parents=True, exist_ok=True)
    lo, hi = scale
    o, cookie_err = _ydl_options_and_cookie_err(opts, ffmpeg)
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
        if d["status"] == "started" and d.get("postprocessor") not in (AudioConvertPP.pp_key(), Mp4CompatPP.pp_key()):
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
                elif key == MP4_COMPAT_PP_KEY:
                    if not ffmpeg:
                        continue  # no FFmpeg: yt-dlp cannot merge either, the single-file fallback is used as-is
                    pp = Mp4CompatPP(ydl, ffmpeg, job, scale=(lo, hi), render=opts.render)
                else:
                    pp = get_postprocessor(key)(ydl, **pp_def)
                ydl.add_post_processor(pp, when=when)
            # a stream found in the browser (manifest / file on the site's own CDN, e.g. *.video.<site>.com) would
            # otherwise go to the site's page extractor, which expects an HTML page and fails: read it directly
            info = ydl.extract_info(opts.url, download=True, ie_key="Generic" if opts.direct else None)
    except DownloadCancelled as exc:
        raise Cancelled() from exc
    except (DownloadError, FileNotFoundError, Cancelled) as exc:
        if job.cancel_event.is_set():
            raise Cancelled() from exc
        low_err = str(exc).lower()
        if isinstance(exc, DownloadError) and ffmpeg and not opts.prefer_ffmpeg_hls and (
            opts.direct or ".m3u8" in opts.url.lower()
            or any(k in low_err for k in ("hls", "m3u8", "fragment", "mpegurl"))
        ):
            return _download_ytdlp(job, replace(opts, prefer_ffmpeg_hls=True), ffmpeg, scale)
        if isinstance(exc, DownloadError) and opts.direct and ffmpeg and any(
            k in low_err for k in ("unsupported url", "no video formats", "unable to extract", "hls", "m3u8")
        ):
            try:
                return _download_direct_ffmpeg(job, opts, ffmpeg, scale)
            except DownloadFailure:
                pass
        drm = stream_drm(opts.url, o) if opts.direct and "drm" not in low_err else ""
        if drm:  # yt-dlp misses some DRM'd HLS (SAMPLE-AES + Widevine/PlayReady/FairPlay) and FFmpeg fails obscurely
            raise DownloadFailure(f"{exc}\nThis video is DRM protected ({drm})") from exc
        raise _maybe_cookie_failure(exc, cookie_err) from exc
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


# DRM markers in HLS / DASH manifests. AES-128 / identity keys are plain encryption that FFmpeg handles: not DRM.
_DRM_IN_MANIFEST = (
    (re.compile(r"(?i)edef8ba9-79d6-4ace-a3c8-27dcd51d21ed|com\.widevine"), "Widevine"),
    (re.compile(r"(?i)9a04f079-9840-4286-ab92-e65be0885f95|com\.microsoft\.playready"), "PlayReady"),
    (re.compile(r"(?i)URI=\"skd://|com\.apple\.streamingkeydelivery"), "FairPlay"),
    (re.compile(r"(?i)#EXT-X-(?:SESSION-)?KEY:[^\n]*METHOD=SAMPLE-AES[^\n]*KEYFORMAT=\"(?!identity\")"), "DRM"),
)


def manifest_drm(text: str) -> str:
    """DRM system named by an HLS / DASH manifest (``Widevine``, ``PlayReady``, ``FairPlay``, ``DRM``) or ``""``."""
    return next((name for rx, name in _DRM_IN_MANIFEST if rx.search(text)), "")


def stream_drm(url: str, ydl_opts: dict[str, Any] | None = None) -> str:
    """Fetch a stream's manifest (and the first variant of an HLS master) and report its DRM system, if any."""
    from urllib.parse import urljoin

    o = {k: v for k, v in (ydl_opts or {}).items() if k in ("http_headers", "cookiefile", "proxy", "socket_timeout")}
    o.update(quiet=True, no_warnings=True)
    try:
        with yt_dlp.YoutubeDL(o) as ydl:
            def get(u: str) -> str:
                with ydl.urlopen(u) as r:
                    head = r.read(2_000_000)
                return head.decode("utf-8", "ignore") if b"#EXTM3U" in head[:64] or b"<MPD" in head[:4096] else ""
            text = get(url)
            found = manifest_drm(text)
            if not found and "#EXT-X-STREAM-INF" in text:
                m = re.search(r"#EXT-X-STREAM-INF[^\n]*\n\s*([^#\s][^\n]*)", text)
                if m:
                    found = manifest_drm(get(urljoin(url, m.group(1).strip())))
            return found
    except Exception:  # noqa: BLE001 - only a diagnostic: keep the original error
        return ""


def playwright_node() -> Path | None:
    """The Node.js runtime shipped inside Playwright's driver (always present: Playwright is a core dependency).

    Reusing it for yt-dlp avoids bundling a second JavaScript runtime (~100 MB).
    """
    try:
        from playwright._impl._driver import compute_driver_executable

        node = Path(compute_driver_executable()[0])
    except Exception:  # noqa: BLE001 - Playwright missing or its private API changed
        return None
    return node if node.is_file() else None


def js_runtimes() -> dict[str, dict[str, str]]:
    """JavaScript runtimes for yt-dlp (needed by YouTube).

    A bundled Deno (older builds) first, then Deno on PATH, then the Node.js inside Playwright (what the
    standalone builds rely on — yt-dlp needs Node >= 22, Playwright ships a recent one), then any other on PATH.
    """
    out: dict[str, dict[str, str]] = {}
    deno = find_bundled("deno")
    if deno:
        out["deno"] = {"path": str(deno)}
    elif shutil.which("deno"):
        out["deno"] = {}
    node = playwright_node()
    if node:
        out["node"] = {"path": str(node)}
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
