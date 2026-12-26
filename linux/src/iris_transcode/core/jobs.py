"""Thread-based job queue shared by downloads and conversions (no Qt dependency).

* ``Job``      — one unit of work (a download or a conversion) with live progress, pause/resume and cancel.
* ``JobQueue`` — runs jobs in background threads, at most ``limit`` at a time (0 = no limit).

Pausing: a job's runner calls :meth:`Job.wait_if_paused` at safe points (the yt-dlp progress hook) and FFmpeg
processes are suspended by :func:`converter.run_commands`; a paused job that has not started stays in the queue.
"""

from __future__ import annotations

import itertools
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..i18n import tr
from .errors import classify

QUEUED, RUNNING, DONE, FAILED, CANCELLED = "queued", "running", "done", "failed", "cancelled"
_PROGRESS_INTERVAL = 0.1
_PROGRESS_KEYS = frozenset({"progress", "speed", "eta"})
_ids = itertools.count(1)


class Cancelled(Exception):
    """Raised inside a runner when the user cancels the job."""


@dataclass
class Job:
    """One download or conversion: progress, status, pause/resume/cancel and the error (with code) if it fails."""
    kind: str  # "download" | "convert"
    title: str
    run: Callable[[Job], Path | None]
    source: str = ""  # link (downloads) or input file (conversions)
    encoder: str = ""  # what the job produces, e.g. "ProRes 422 HQ + PCM 24-bit · MOV" (queue column)
    id: int = field(default_factory=lambda: next(_ids))
    status: str = QUEUED
    paused: bool = False
    progress: float = 0.0  # 0..1
    message: str = ""
    speed: str = ""
    eta: str = ""
    output: Path | None = None
    error: str = ""  # full user-facing text: [code] title / possible cause / technical detail
    error_code: str = ""
    error_cause: str = ""
    media_duration: float = 0.0  # seconds, when known (for the error log)
    created_at: float = field(default_factory=time.time)
    started_at: float = 0.0
    finished_at: float = 0.0
    cancel_event: threading.Event = field(default_factory=threading.Event)
    _resume: threading.Event = field(default_factory=threading.Event, repr=False)
    _notify: Callable[[Job], None] | None = field(default=None, repr=False)
    _on_resume: Callable[[], None] | None = field(default=None, repr=False)
    _last_emit: float = field(default=0.0, repr=False)

    def __post_init__(self) -> None:
        self._resume.set()

    def update(self, **changes) -> None:
        """Change fields and notify the UI (thread-safe through the Qt signal)."""
        for k, v in changes.items():
            setattr(self, k, v)
        if not self._notify:
            return
        now = time.monotonic()
        progress_only = changes and set(changes) <= _PROGRESS_KEYS
        if not progress_only or changes.get("progress", 0.0) >= 1.0 or now - self._last_emit >= _PROGRESS_INTERVAL:
            self._last_emit = now
            self._notify(self)

    # --- cancel ------------------------------------------------------------ #
    def check_cancel(self) -> None:
        """Raise :class:`Cancelled` if the user cancelled — call it at safe points of a runner."""
        if self.cancel_event.is_set():
            raise Cancelled()

    def cancel(self) -> None:
        """Ask the job to stop (immediately if it has not started yet)."""
        self.cancel_event.set()
        self._resume.set()  # wake a paused runner so it can stop
        if self.status == QUEUED:
            self.update(status=CANCELLED, paused=False, message=tr("Cancelado"))

    # --- pause / resume ------------------------------------------------------ #
    @property
    def can_pause(self) -> bool:
        """True when “Pause” makes sense (not finished and not already paused)."""
        return not self.finished and not self.paused

    @property
    def can_resume(self) -> bool:
        """True when “Resume” makes sense (paused and not finished)."""
        return not self.finished and self.paused

    def is_paused(self) -> bool:
        """True while paused (and not cancelled) — polled by FFmpeg runs to suspend the process."""
        return self.paused and not self.cancel_event.is_set()

    def pause(self) -> None:
        """Pause: a queued job will not start; a running one holds its download / suspends FFmpeg."""
        if not self.can_pause:
            return
        self._resume.clear()
        self.update(paused=True, speed="", eta="")

    def resume(self) -> None:
        """Resume a paused job (a queued one becomes eligible to start again)."""
        if not self.can_resume:
            return
        self._resume.set()
        self.update(paused=False)
        if self._on_resume:
            self._on_resume()

    def wait_if_paused(self) -> None:
        """Block the calling (worker) thread while the job is paused; returns at once when cancelled."""
        while not self._resume.wait(0.25):
            if self.cancel_event.is_set():
                return

    @property
    def finished(self) -> bool:
        """True once the job is done, failed or cancelled."""
        return self.status in (DONE, FAILED, CANCELLED)

    def fresh_copy(self) -> Job:
        """A new, queued job doing the same work (used by "Restart")."""
        return Job(self.kind, self.title, self.run, source=self.source, encoder=self.encoder)


class JobQueue:
    """Runs jobs in background threads, at most ``limit`` at a time (0 = no limit)."""
    def __init__(self, limit: int = 4, on_change: Callable[[Job], None] | None = None,
                 on_failed: Callable[[Job], None] | None = None) -> None:
        self.jobs: list[Job] = []
        self.on_change = on_change
        self.on_failed = on_failed
        self._pending: deque[Job] = deque()
        self._running = 0
        self._limit = max(0, limit)
        self._lock = threading.Lock()

    @property
    def limit(self) -> int:
        """Maximum simultaneous jobs; 0 means no limit."""
        return self._limit

    def set_limit(self, n: int) -> None:
        """Change the number of simultaneous jobs (0 = no limit); applies immediately."""
        self._limit = max(0, int(n))
        self._pump()

    set_workers = set_limit  # backwards compatible name

    def submit(self, job: Job) -> Job:
        """Add a job to the queue; it starts as soon as there is a free slot."""
        job._notify = self._emit
        job._on_resume = self._pump
        with self._lock:
            self.jobs.append(job)
            self._pending.append(job)
        self._emit(job)
        self._pump()
        return job

    def _emit(self, job: Job) -> None:
        if self.on_change:
            self.on_change(job)

    def _pump(self) -> None:
        """Start as many pending jobs as the limit allows (paused ones wait in the queue)."""
        start: list[Job] = []
        with self._lock:
            for job in list(self._pending):
                if job.cancel_event.is_set() or job.status == CANCELLED:
                    self._pending.remove(job)
                    continue
                if self._limit and self._running >= self._limit:
                    break
                if job.paused:
                    continue
                self._pending.remove(job)
                self._running += 1
                start.append(job)
        for job in start:
            threading.Thread(target=self._run, args=(job,), daemon=True, name=f"iris-job-{job.id}").start()

    def _run(self, job: Job) -> None:
        try:
            job.update(status=RUNNING, started_at=time.time(), message=tr("Iniciando…"))
            try:
                out = job.run(job)
                job.update(status=DONE, progress=1.0, output=out, message=tr("Concluído"), speed="", eta="",
                           paused=False, finished_at=time.time())
            except Cancelled:
                job.update(status=CANCELLED, message=tr("Cancelado"), speed="", eta="", paused=False,
                           finished_at=time.time())
            except Exception as exc:  # noqa: BLE001 - surfaced to the user
                if job.cancel_event.is_set():
                    job.update(status=CANCELLED, message=tr("Cancelado"), speed="", eta="", paused=False,
                               finished_at=time.time())
                else:
                    info = classify(exc, "download" if job.kind == "download" else "convert")
                    job.update(status=FAILED, error=info.format(), error_code=info.code, error_cause=info.cause,
                               message=info.short, speed="", eta="", paused=False, finished_at=time.time())
                    if self.on_failed:
                        try:
                            self.on_failed(job)
                        except Exception:  # noqa: BLE001 - logging must never break the queue
                            pass
        finally:
            with self._lock:
                self._running -= 1
            self._pump()

    def clear_finished(self) -> None:
        """Forget every finished job."""
        with self._lock:
            self.jobs = [j for j in self.jobs if not j.finished]

    def clear_failed(self) -> None:
        """Forget every failed job."""
        with self._lock:
            self.jobs = [j for j in self.jobs if j.status != FAILED]

    def remove(self, job: Job) -> None:
        """Forget a finished job (unfinished jobs must be cancelled first)."""
        with self._lock:
            self.jobs = [j for j in self.jobs if j is not job]

    def cancel_all(self) -> None:
        """Cancel every job that has not finished."""
        for j in list(self.jobs):
            if not j.finished:
                j.cancel()
