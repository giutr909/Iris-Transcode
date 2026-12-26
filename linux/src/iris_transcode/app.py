"""Application entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __version__
from .core.paths import restore_system_env
from .i18n import set_language, tr
from .ui.chrome import install_app_polish
from .ui.context import AppContext
from .ui.main_window import MainWindow
from .ui.theme import load_fonts, stylesheet

DESKTOP_ID = "iris-transcode"


def self_test() -> int:
    """Headless check used by the build: every module imports and the bundled tools are found.

    Exit code 0 = OK. The report goes to $IRIS_TRANSCODE_SELFTEST_OUT (windowed builds have no stdout).
    """
    import os
    import pkgutil
    import platform
    from importlib import import_module

    from PySide6 import __version__ as pyside_version

    from . import core, ui
    from .core import downloader, ffmpeg

    lines = [f"Iris Transcode {__version__} (Linux)",
             f"sistema: {platform.platform()} · glibc {platform.libc_ver()[1] or '?'}",
             f"Qt/PySide6: {pyside_version}"]
    ok = True
    for pkg in (core, ui):
        for m in pkgutil.iter_modules(pkg.__path__, pkg.__name__ + "."):
            try:
                import_module(m.name)
            except Exception as exc:  # noqa: BLE001
                ok = False
                lines.append(f"FALHA import {m.name}: {exc}")
    ff = ffmpeg.find_ffmpeg()
    lines.append(f"ffmpeg: {ff or 'NÃO encontrado'}")
    if ff:
        lines.append(f"ffprobe: {ffmpeg.ffprobe_for(ff) or 'NÃO encontrado'}")
        caps = ffmpeg.Capabilities.detect(ff)
        lines.append(f"versão: {caps.version}")
        from .core import hwaccel

        gpu = hwaccel.detect(caps, force=True)
        lines.append(f"placa de vídeo: {', '.join(gpu.gpus) or 'não identificada'}")
        lines.append(f"codificadores de GPU: {gpu.summary() or 'nenhum (CPU)'}")
    lines += downloader.diagnostics()
    from .core.paths import is_frozen

    if is_frozen() and not downloader.js_runtimes():
        ok = False
        lines.append("FALHA: nenhum runtime JavaScript encontrado (Node.js do Playwright ou Deno)")
    url = os.environ.get("IRIS_TRANSCODE_SELFTEST_URL")
    if url:  # optional online check: analyse a real URL inside the frozen app
        import time
        import traceback

        t0 = time.monotonic()
        try:
            info = downloader.fetch_info(downloader.DownloadOptions(url=url, out_dir=Path.cwd()), ff)
            lines.append(f"análise ok ({time.monotonic() - t0:.1f}s): {info['title']} · {len(info['formats'])} formatos")
        except BaseException:  # noqa: BLE001
            ok = False
            lines.append("FALHA análise:\n" + traceback.format_exc())
    lines.append("resultado: " + ("OK" if ok else "FALHA"))
    text = "\n".join(lines)
    out = os.environ.get("IRIS_TRANSCODE_SELFTEST_OUT")
    if out:
        Path(out).write_text(text, encoding="utf-8")
    if sys.stdout:
        print(text)
    return 0 if ok else 1


def _install_error_handling() -> Path:
    """Log to a file and surface unexpected errors in a dialog.

    The windowed executable has no console: without this, sys.stdout/stderr are None (libraries that
    print crash) and exceptions raised inside Qt slots vanish silently.
    """
    import threading
    import traceback

    from .core.paths import data_dir

    log_path = data_dir() / "iris_transcode.log"
    try:
        if log_path.is_file() and log_path.stat().st_size > 2_000_000:
            log_path.unlink()
        log = open(log_path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - lives for the whole process
    except OSError:
        return log_path
    if sys.stdout is None:
        sys.stdout = log
    if sys.stderr is None:
        sys.stderr = log

    def report(exc_type, exc, tb, where: str = "") -> None:  # noqa: ANN001
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        log.write(f"\n--- erro {where}\n{text}")
        app = QApplication.instance()
        if app is not None and threading.current_thread() is threading.main_thread():
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.critical(None, tr("Iris Transcode — erro inesperado"),
                                 f"{exc_type.__name__}: {exc}\n\n{tr('Detalhes em:')}\n{log_path}")

    sys.excepthook = report
    threading.excepthook = lambda a: report(a.exc_type, a.exc_value, a.exc_traceback, f"(thread {a.thread.name})")
    return log_path


def main(argv: list[str] | None = None) -> int:
    """Start the desktop app (or run ``--self-test``). Returns the process exit code."""
    argv = list(sys.argv if argv is None else argv)
    if "--version" in argv:
        print(f"Iris Transcode {__version__}")
        return 0
    if "--self-test" in argv:
        restore_system_env()
        return self_test()
    restore_system_env()  # programs we launch must not inherit the bundled libraries
    _install_error_handling()
    app = QApplication(argv)
    app.setApplicationName("Iris Transcode")
    app.setApplicationVersion(__version__)
    # matches /usr/share/applications/iris-transcode.desktop: window icon and dock grouping on Wayland/X11
    app.setDesktopFileName(DESKTOP_ID)
    icon = Path(__file__).with_name("assets") / "icon.png"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    app.setStyle("Fusion")
    load_fonts()  # Plus Jakarta Sans for all text, Unbounded for the app name (bundled, SIL OFL)
    install_app_polish(app)  # rounded fading menus, fading dialogs, smooth progress bars
    app.setQuitOnLastWindowClosed(False)  # closing may just hide to the tray; quitting is explicit
    ctx = AppContext()
    set_language(ctx.config.language)
    app.setStyleSheet(stylesheet(ctx.config.theme))
    holder: dict[str, MainWindow] = {"win": MainWindow(ctx)}

    def rebuild(lang: str) -> None:
        """Apply a new language by rebuilding the window (queued jobs keep running)."""
        old = holder["win"]
        set_language(lang)
        geo, page = old.saveGeometry(), old.stack.currentIndex()
        win = MainWindow(ctx)
        win.restoreGeometry(geo)
        win.show_page(page)
        holder["win"] = win
        old.dispose()
        win.show()

    ctx.languageChanged.connect(rebuild)
    holder["win"].show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
