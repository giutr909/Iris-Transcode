"""Optional plain-text error log (Settings → "Salvar log de erros em TXT").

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
"""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

from ..i18n import tr
from .jobs import Job

LOG_NAME = "IrisTranscode-erros.txt"
_lock = threading.Lock()
_CREDENTIAL_URL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@")
_SENSITIVE_PARAM_RE = re.compile(
    r"([?&](?:token|sig|signature|auth|key|apikey|api_key|access_token|session|cookie|passwd|password|secret)=)([^&\s]+)",
    re.IGNORECASE,
)


def redact_sensitive(text: str) -> str:
    """Mask URL credentials and sensitive query parameters before writing logs."""
    if not text:
        return text
    masked = _CREDENTIAL_URL_RE.sub(r"\1***:***@", text)
    return _SENSITIVE_PARAM_RE.sub(r"\1***", masked)


def _when(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else "—"


def _hms(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def format_entry(job: Job) -> str:
    """Text block describing a failed job (title, link, timecode, times, code, cause, detail)."""
    kind = tr("Download") if job.kind == "download" else tr("Conversão")
    if job.media_duration:
        position = tr("duração {d} · erro em ~{p} ({pct}%)", d=_hms(job.media_duration),
                      p=_hms(job.media_duration * job.progress), pct=int(job.progress * 100))
    else:
        position = tr("duração desconhecida · erro em {pct}% do progresso", pct=int(job.progress * 100))
    lines = job.error.splitlines()
    title = lines[0].split("] ", 1)[-1] if lines else ""
    detail = next((ln for ln in lines if ln.startswith(tr("Detalhe técnico: {d}", d=""))), "")
    rows = [
        f"===== {_when(job.finished_at or time.time())} =====",
        f"{tr('Título')}: {redact_sensitive(job.title)}",
        f"{tr('Link')}: {redact_sensitive(job.source) if job.source else '—'}",
        f"{tr('Tipo')}: {kind}",
        f"{tr('Minutagem')}: {position}",
        f"{tr('Início')}: {_when(job.started_at)}",
        f"{tr('Erro')}: {_when(job.finished_at)}",
        f"{tr('Código')}: {job.error_code or '—'}",
        f"{tr('Mensagem')}: {redact_sensitive(title)}",
        f"{tr('Possível causa:')} {job.error_cause}",
    ]
    if detail:
        rows.append(redact_sensitive(detail))
    return "\n".join(rows) + "\n\n"


def append(job: Job, folder: Path) -> Path:
    """Append the job's error to the log file in ``folder``; returns the log path."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / LOG_NAME
    entry = format_entry(job)
    with _lock:
        if os.name != "nt":
            flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(path, flags, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(entry)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        else:
            with open(path, "a", encoding="utf-8") as f:
                f.write(entry)
    return path
