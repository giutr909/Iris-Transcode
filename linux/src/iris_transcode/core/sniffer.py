"""Browser-based media sniffer.

Opens the page in a real (Chromium-based) browser through Playwright and records the
media requests the player makes (HLS/DASH manifests, direct files). This works for
players that build their stream URLs dynamically with JavaScript and therefore can't
be resolved from the page URL alone.

It does **not** bypass DRM (Widevine/PlayReady/FairPlay): encrypted streams can't be
decrypted and are reported as unsupported by the downloader.

Playwright drives a browser already installed on the system (Google Chrome, Chromium or Microsoft Edge),
so no extra browser download is needed. ``auto`` picks the first one found.
"""

from __future__ import annotations

import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from ..i18n import tr
from .paths import data_dir

HLS_TYPES = {"application/vnd.apple.mpegurl", "application/x-mpegurl", "audio/mpegurl", "audio/x-mpegurl"}
VIDEO_EXT = (".mp4", ".webm", ".mkv", ".mov", ".m4v", ".flv", ".avi", ".wmv")
AUDIO_EXT = (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".flac")
SEGMENT_EXT = (".ts", ".m4s", ".cmfv", ".cmfa", ".aac.ts")
MIN_DIRECT_BYTES = 100 * 1024
# ad servers: their pre-roll clips / manifests are not the page's video
AD_HOSTS = ("2mdn.net", "doubleclick.net", "googlesyndication.com", "googleadservices.com", "imasdk.googleapis.com",
            "adnxs.com", "adsrvr.org", "pubmatic.com", "springserve.com", "spotxchange.com", "innovid.com", "teads.tv")
DRM_SYSTEMS = (("widevine", "Widevine"), ("playready", "PlayReady"), ("fps", "FairPlay"), ("fairplay", "FairPlay"),
               ("clearkey", "ClearKey"))

# Runs in every frame before the page's scripts: notes when the player plays encrypted media (Encrypted Media
# Extensions = DRM). Only a real use counts (MediaKeys attached to a video / "encrypted" event), not a capability probe.
_DRM_HOOK_JS = """
(() => {
  if (window.__irisDrmHook) return;
  window.__irisDrmHook = true;
  const mark = () => { window.__irisDrm = window.__irisKeySystem || 'drm'; };
  try {
    const ask = navigator.requestMediaKeySystemAccess;
    if (ask) navigator.requestMediaKeySystemAccess = function (ks) {
      return ask.apply(this, arguments).then(a => { window.__irisKeySystem = ks; return a; });
    };
  } catch (e) {}
  try {
    const set = HTMLMediaElement.prototype.setMediaKeys;
    if (set) HTMLMediaElement.prototype.setMediaKeys = function (mk) { if (mk) mark(); return set.apply(this, arguments); };
  } catch (e) {}
  document.addEventListener('encrypted', mark, true);
})();
"""
_DRM_READ_JS = "() => window.__irisDrm || ''"

_AUTOPLAY_JS = """
() => { document.querySelectorAll('video,audio').forEach(m => { try { m.muted = true; m.play().catch(()=>{}); } catch(e){} }); }
"""


@dataclass
class SniffedMedia:
    """A media request captured by “Find in browser” (URL, kind, size, headers)."""
    url: str
    kind: str  # hls | dash | mss | video | audio
    content_type: str = ""
    size: int = 0
    page_url: str = ""
    page_title: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    drm: str = ""  # DRM system the page's player was using when this stream was seen ("" = none noticed)

    @property
    def label(self) -> str:
        """Readable kind, e.g. ``HLS (.m3u8)``."""
        return {"hls": "HLS (.m3u8)", "dash": "DASH (.mpd)", "mss": "Smooth Streaming", "video": "Vídeo", "audio": "Áudio"}[self.kind]


def playwright_available() -> bool:
    """True if the browser-automation component is installed."""
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return False
    return True


def classify(url: str, content_type: str = "") -> str | None:
    """Kind of media for a captured request (``hls``, ``dash``, ``video``, ``audio``) or ``None``."""
    path = urlparse(url).path.lower()
    ct = content_type.split(";")[0].strip().lower()
    if path.endswith(".m3u8") or ct in HLS_TYPES:
        return "hls"
    if path.endswith(".mpd") or ct == "application/dash+xml":
        return "dash"
    if ".ism/" in path and "manifest" in path:
        return "mss"
    if path.endswith(SEGMENT_EXT) or ct in ("video/mp2t", "video/iso.segment", "audio/mp2t"):
        return None
    if ct.startswith("video/") or path.endswith(VIDEO_EXT):
        return "video"
    if ct.startswith("audio/") or path.endswith(AUDIO_EXT):
        return "audio"
    return None


def drm_name(key_system: str) -> str:
    """Readable DRM name for an EME key system (``com.widevine.alpha`` → ``Widevine``)."""
    ks = key_system.lower()
    return next((name for needle, name in DRM_SYSTEMS if needle in ks), "DRM")


def is_ad(url: str) -> bool:
    """True for requests to known ad servers (pre-roll clips are not the page's video)."""
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in AD_HOSTS)


def _size_of(headers: dict[str, str]) -> int:
    rng = headers.get("content-range", "")
    if "/" in rng and rng.rsplit("/", 1)[1].isdigit():
        return int(rng.rsplit("/", 1)[1])
    cl = headers.get("content-length", "")
    return int(cl) if cl.isdigit() else 0


def write_cookie_file(cookies: list[dict], path: Path) -> Path:
    """Write Playwright cookies as a Netscape cookies.txt that yt-dlp can read."""
    session_expiry = int(time.time()) + 86400
    lines = ["# Netscape HTTP Cookie File"]
    for c in cookies:
        domain = c.get("domain", "")
        prefix = "#HttpOnly_" if c.get("httpOnly") else ""
        exp = c.get("expires", -1)
        exp = int(exp) if exp and exp > 0 else session_expiry
        lines.append("\t".join([
            prefix + domain, "TRUE" if domain.startswith(".") else "FALSE", c.get("path", "/"),
            "TRUE" if c.get("secure") else "FALSE", str(exp), c.get("name", ""), c.get("value", ""),
        ]))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


SNIFF_BROWSERS: tuple[tuple[str, str], ...] = (
    ("auto", "Automático"), ("chrome", "Google Chrome"), ("chromium", "Chromium"), ("msedge", "Microsoft Edge"),
)
# where the official .deb packages put the browsers Playwright knows as "channels"
_CHANNEL_PATHS = {"chrome": ("/opt/google/chrome/chrome",), "msedge": ("/opt/microsoft/msedge/msedge",)}
_CHANNEL_CMDS = {"chrome": "google-chrome", "msedge": "microsoft-edge"}
_CHROMIUM_NAMES = ("chromium", "chromium-browser")
_CHROMIUM_PATHS = ("/usr/bin/chromium", "/usr/lib/chromium/chromium", "/snap/bin/chromium")


def _find_chromium() -> str | None:
    for name in _CHROMIUM_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return next((p for p in _CHROMIUM_PATHS if Path(p).is_file()), None)


def _is_snap(exe: str) -> bool:
    """Ubuntu ships Chromium as a snap (``/snap/bin/chromium`` or a ``chromium-browser`` wrapper script)."""
    if exe.startswith("/snap/") or str(Path(exe).resolve()).startswith("/snap/"):
        return True
    try:
        head = Path(exe).read_bytes()[:4096]
    except OSError:
        return False
    return head.startswith(b"#!") and b"/snap/" in head


def resolve_browser(choice: str) -> tuple[str, dict, Path]:
    """Translate the Settings choice into (name, Playwright launch kwargs, profile folder).

    Raises ``RuntimeError`` when the requested browser (or, for ``auto``, any supported one) is not installed.
    """
    profile = data_dir() / "browser-profile"
    order = ("chrome", "chromium", "msedge") if choice in ("", "auto") else (choice,)
    for name in order:
        if name in _CHANNEL_PATHS:
            if any(Path(p).is_file() for p in _CHANNEL_PATHS[name]) or shutil.which(_CHANNEL_CMDS[name]):
                return name, {"channel": name}, profile
        elif name == "chromium":
            exe = _find_chromium()
            if exe:
                if _is_snap(exe):  # snap confinement: no access to hidden folders such as ~/.config
                    exe = "/snap/bin/chromium" if Path("/snap/bin/chromium").exists() else exe
                    profile = Path.home() / "snap" / "chromium" / "common" / "iris-transcode-profile"
                return name, {"executable_path": exe}, profile
    raise RuntimeError(tr("Nenhum navegador compatível encontrado. Instale o Google Chrome, o Chromium ou o "
                          "Microsoft Edge (Configurações → Navegador do “Buscar no navegador”)."))


def sniff(
    page_url: str,
    stop: threading.Event,
    on_found: Callable[[SniffedMedia], None],
    browser: str = "auto",
    headless: bool = False,
    on_status: Callable[[str], None] | None = None,
    max_seconds: float = 900,
    on_drm: Callable[[str], None] | None = None,
) -> Path | None:
    """Open ``page_url`` and report media requests until ``stop`` is set or the window is closed.

    ``on_drm`` is called once with the DRM name (Widevine, PlayReady...) when the page's player plays encrypted
    media. Returns the path of a cookies.txt exported from the browser session (or ``None``).
    """
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    status = on_status or (lambda _m: None)
    seen: set[str] = set()
    browser, launch, profile = resolve_browser(browser)
    profile.mkdir(parents=True, exist_ok=True)
    cookie_path = data_dir() / "sniffed-cookies.txt"
    state = {"title": "", "drm": ""}

    with sync_playwright() as pw:
        kwargs: dict = {
            "headless": headless,
            "no_viewport": True,
            "args": ["--disable-blink-features=AutomationControlled", "--autoplay-policy=no-user-gesture-required"],
        }
        kwargs.update(launch)
        try:
            ctx = pw.chromium.launch_persistent_context(str(profile), **kwargs)
        except PlaywrightError as exc:
            raise RuntimeError(
                tr("Não foi possível abrir o navegador '{b}'. Feche as janelas dele abertas pelo Iris Transcode "
                   "ou escolha outro navegador em Configurações.", b=browser) + f"\n{exc}"
            ) from exc

        def on_response(resp) -> None:  # noqa: ANN001
            try:
                url = resp.url
                if url in seen or url.startswith(("data:", "blob:")) or is_ad(url):
                    return
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                kind = classify(url, hdrs.get("content-type", ""))
                if not kind:
                    return
                size = _size_of(hdrs)
                if kind in ("video", "audio") and 0 < size < MIN_DIRECT_BYTES:
                    return
                seen.add(url)
                req = resp.request.headers
                send = {k: req[k] for k in ("referer", "user-agent", "origin") if k in req}
                on_found(SniffedMedia(url, kind, hdrs.get("content-type", ""), size, page_url, state["title"],
                                      {k.title(): v for k, v in send.items()}, state["drm"]))
            except Exception:  # noqa: BLE001 - never break the browser loop
                pass

        ctx.on("response", on_response)
        try:
            ctx.add_init_script(_DRM_HOOK_JS)
        except PlaywrightError:
            pass
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        status(tr("Abrindo página…"))
        try:
            page.goto(page_url, wait_until="domcontentloaded", timeout=45000)
        except PlaywrightError as exc:
            status(tr("Aviso ao carregar: {e}", e=str(exc).splitlines()[0]))
        status(tr("Reproduza o vídeo na janela do navegador; os links aparecem aqui."))

        start = time.monotonic()
        last_play = 0.0
        while not stop.is_set() and time.monotonic() - start < max_seconds:
            pages = [p for p in ctx.pages if not p.is_closed()]
            if not pages:
                break
            current = pages[-1]
            try:
                if time.monotonic() - last_play > 3:
                    last_play = time.monotonic()
                    state["title"] = current.title()
                    for frame in current.frames:
                        try:
                            frame.evaluate(_AUTOPLAY_JS)
                            ks = "" if state["drm"] else frame.evaluate(_DRM_READ_JS)
                        except PlaywrightError:
                            continue
                        if ks and not state["drm"]:
                            state["drm"] = drm_name(str(ks))
                            if on_drm:
                                on_drm(state["drm"])
                current.wait_for_timeout(300)
            except PlaywrightError:
                time.sleep(0.3)

        try:
            write_cookie_file(ctx.cookies(), cookie_path)
        except PlaywrightError:
            cookie_path = None  # type: ignore[assignment]
        try:
            ctx.close()
        except PlaywrightError:
            pass
    return cookie_path
