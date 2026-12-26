"""Error codes: turn any failure (yt-dlp, FFmpeg, disk, network...) into a code, a short title and a likely cause.

Every error shown to the user looks like::

    [DL-108] Acesso negado pelo site (403).
    Possível causa: o site bloqueia downloads sem login ou de fora do navegador. ...

    Detalhe técnico: <last line of the original message>

Code families: ``DL`` download/site, ``NET`` network, ``FF`` FFmpeg/conversion, ``CV`` conversion settings,
``IO`` disk/files, ``GEN`` anything else. The full table is in docs/ERROS.md (generated from ``CATALOG``).
"""

from __future__ import annotations

import errno
import re
from dataclasses import dataclass

from ..i18n import tr

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


@dataclass(frozen=True)
class ErrorInfo:
    """A classified error: code (e.g. ``DL-108``), title, likely cause and technical detail."""
    code: str
    title: str  # what happened (already translated)
    cause: str  # likely cause / what to do (already translated)
    detail: str = ""  # technical detail (original message, last line)

    def format(self) -> str:
        """Full user-facing text: ``[code] title``, possible cause and technical detail."""
        text = f"[{self.code}] {self.title}\n{tr('Possível causa:')} {self.cause}"
        if self.detail:
            text += "\n\n" + tr("Detalhe técnico: {d}", d=self.detail)
        return text

    @property
    def short(self) -> str:
        """``code · title`` — used in the queue's status column."""
        return f"{self.code} · {self.title}"


@dataclass(frozen=True)
class _Entry:
    code: str
    needles: tuple[str, ...]  # lower-case substrings of the raw message that identify this error
    title: str
    cause: str


# Order matters: the first entry whose needle appears in the message wins.
CATALOG: tuple[_Entry, ...] = (
    _Entry("DL-117", ("could not copy chrome cookie database", "could not copy cookie database"),
           "O navegador está aberto e bloqueou a leitura dos cookies.",
           "Feche completamente o navegador escolhido em Configurações → Download (incluindo na bandeja do sistema) "
           "e tente de novo, ou use Firefox, um arquivo cookies.txt ou “Buscar no navegador”."),
    _Entry("DL-118", ("failed to decrypt with dpapi",),
           "O navegador bloqueou a leitura dos cookies (criptografia do Windows).",
           "Versões recentes do Chrome e Edge impedem a leitura direta de cookies no Windows. Em Configurações → "
           "Download, use Firefox, Opera (fechado), um arquivo cookies.txt ou “Buscar no navegador”."),
    _Entry("DL-119", ("cookies database in",),
           "Banco de cookies do navegador não encontrado.",
           "O navegador escolhido em Configurações → Download não foi encontrado ou nunca foi aberto. Escolha outro "
           "navegador, defina como “Nenhum” ou use um arquivo cookies.txt."),
    _Entry("DL-111", ("confirm your age", "age-restricted", "age restricted", "inappropriate for some users"),
           "Conteúdo com restrição de idade.",
           "O site exige uma conta maior de idade. Em Configurações → Download, escolha os cookies do navegador em que "
           "você está logado."),
    _Entry("DL-101", ("sign in to confirm", "logged-in", "login required", "log in", "--cookies", "authentication",
                      "empty media response", "you need to log in", "requires authentication"),
           "Este conteúdo exige login.",
           "Em Configurações → Download, escolha em “Cookies do navegador” o navegador em que você está logado no site "
           "e tente de novo."),
    _Entry("DL-102", ("private video", "is private"),
           "Vídeo privado.",
           "Só pode ser baixado com cookies de uma conta que tenha acesso ao vídeo."),
    _Entry("DL-103", ("drm",),
           "Conteúdo protegido por DRM.",
           "O vídeo é criptografado pelo site (Netflix, Prime, Disney+ etc.) e não pode ser baixado."),
    _Entry("DL-113", ("video unavailable", "has been removed", "recording is not available", "this video is not available",
                      "no longer available", "account associated with this video has been terminated"),
           "Vídeo indisponível ou removido.",
           "O vídeo foi apagado, ficou privado ou a gravação da live ainda não foi disponibilizada."),
    _Entry("DL-114", ("live event will begin", "premieres in", "will begin in", "this live event", "is upcoming"),
           "A transmissão ainda não começou.",
           "Tente novamente quando a live ou estreia estiver no ar."),
    _Entry("DL-104", ("no video could be found", "no video formats", "there's no video", "no media found"),
           "Nenhum vídeo encontrado neste link.",
           "O post pode ter só imagem ou texto. Se o vídeo aparece no navegador, use “Buscar no navegador”."),
    _Entry("DL-112", ("requested format is not available", "format is not available", "no such format"),
           "O formato escolhido não está disponível.",
           "Escolha “Automático” em Formato específico ou outra qualidade e tente de novo."),
    _Entry("DL-116", ("is not a valid url", "invalid url", "unsupported url scheme"),
           "Endereço inválido.",
           "Confira se o link foi copiado inteiro, começando por https://."),
    _Entry("DL-105", ("unsupported url",),
           "Site não suportado diretamente.",
           "Use “Buscar no navegador” para capturar o vídeo do player da página."),
    _Entry("DL-106", ("not available in your country", "geo restrict", "geo-restrict", "not available in your region"),
           "Vídeo bloqueado na sua região.",
           "O site só libera o vídeo para outros países. Um proxy em Configurações → Download pode resolver."),
    _Entry("DL-110", ("http error 429", "too many requests", "rate-limit", "rate limit"),
           "O site limitou as requisições (429).",
           "Muitos downloads seguidos do mesmo endereço. Espere alguns minutos ou reduza as tarefas simultâneas."),
    _Entry("DL-107", ("http error 404", "not found (404)"),
           "Link não encontrado (404).",
           "O endereço está errado ou o conteúdo foi removido."),
    _Entry("DL-108", ("http error 403", "forbidden"),
           "Acesso negado pelo site (403).",
           "O site bloqueia downloads sem login ou fora do navegador. Tente com cookies do navegador ou “Buscar no navegador”."),
    _Entry("NET-501", ("certificate verify failed", "ssl:", "sslerror", "certificate"),
           "Falha na conexão segura (SSL).",
           "Data/hora do computador errada, antivírus/proxy interceptando HTTPS ou certificado inválido do site."),
    _Entry("NET-502", ("timed out", "timeout", "getaddrinfo failed", "connection refused", "connection reset",
                       "network is unreachable", "name or service not known", "temporary failure in name resolution",
                       "remote end closed connection", "connection aborted", "urlopen error"),
           "Falha de conexão.",
           "Sem internet, conexão instável, site fora do ar ou proxy mal configurado em Configurações."),
    _Entry("IO-401", ("no space left", "disk full", "não há espaço"),
           "Disco cheio.",
           "Libere espaço na unidade da pasta de saída ou escolha outra pasta."),
    _Entry("IO-402", ("permission denied", "access is denied", "acesso negado", "being used by another process",
                      "read-only file system"),
           "Sem permissão para gravar o arquivo.",
           "A pasta de saída é protegida, o arquivo está aberto em outro programa ou o antivírus bloqueou a gravação."),
    _Entry("IO-403", ("file name too long", "filename too long", "path too long", "name too long"),
           "Nome ou caminho do arquivo longo demais.",
           "Escolha uma pasta de saída com caminho mais curto."),
    _Entry("FF-201", ("ffmpeg não encontrado", "ffmpeg not found", "ffprobe and ffmpeg not found", "ffmpeg is not installed"),
           "FFmpeg não encontrado.",
           "Reinstale o Iris Transcode (o FFmpeg vem embutido) ou instale o FFmpeg no PATH."),
    _Entry("FF-202", ("codificador indisponível", "nenhum codificador disponível", "unknown encoder", "encoder not found"),
           "Codificador indisponível neste FFmpeg.",
           "Escolha outro codec ou use um FFmpeg compilado com esse codificador."),
    _Entry("CV-302", ("invalid data found when processing input", "moov atom not found", "could not find codec parameters",
                      "não foi possível ler"),
           "Não foi possível ler o arquivo de origem.",
           "O arquivo está corrompido, incompleto (download interrompido) ou não é um arquivo de mídia."),
    _Entry("FF-204", ("falha ao converter o áudio",),
           "Falha ao converter o áudio.",
           "A combinação de formato, taxa de bits e taxa de amostragem não é aceita pelo codificador; tente outra qualidade."),
)

# Fallbacks per origin when no catalogue entry matches.
_DEFAULTS = {
    "download": ("DL-100", "Falha no download.", "Veja o detalhe técnico; tente analisar o link de novo ou usar “Buscar no navegador”."),
    "convert": ("FF-203", "O FFmpeg não conseguiu converter o arquivo.",
                "Algum parâmetro não é aceito pelo codificador/contêiner escolhido; tente outra predefinição."),
    "settings": ("CV-301", "Configuração inválida.", "Revise as opções de conversão destacadas."),
    "other": ("GEN-900", "Erro inesperado.", "Tente de novo. Se continuar, ative o log de erros em Configurações e reporte o problema."),
}


def _clean(text: str) -> str:
    return _ANSI.sub("", text or "").strip()


def classify_text(raw: str, origin: str = "other") -> ErrorInfo:
    """Classify a raw error message; ``origin`` (download/convert/settings/other) picks the fallback code."""
    text = _clean(raw)
    low = text.lower()
    lines = [ln for ln in text.splitlines() if ln.strip()]
    detail = lines[-1] if lines else ""
    for e in CATALOG:
        if any(n in low for n in e.needles):
            return ErrorInfo(e.code, tr(e.title), tr(e.cause), detail)
    code, title, cause = _DEFAULTS.get(origin, _DEFAULTS["other"])
    return ErrorInfo(code, tr(title), tr(cause), detail)


class AppError(RuntimeError):
    """An error that already knows its code. ``str(err)`` is the full user-facing text."""

    origin = "other"

    def __init__(self, what: str | ErrorInfo = "", origin: str | None = None) -> None:
        self.info = what if isinstance(what, ErrorInfo) else classify_text(what, origin or self.origin)
        super().__init__(self.info.format())


def classify(exc: BaseException, origin: str = "other") -> ErrorInfo:
    """ErrorInfo for any exception raised while running a job."""
    if isinstance(exc, AppError):
        return exc.info
    if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EACCES, errno.EPERM, errno.ENAMETOOLONG):
        code = {errno.ENOSPC: "IO-401", errno.ENAMETOOLONG: "IO-403"}.get(exc.errno, "IO-402")
        entry = next(e for e in CATALOG if e.code == code)
        return ErrorInfo(code, tr(entry.title), tr(entry.cause), _clean(str(exc)))
    name = type(exc).__name__
    if name == "ConvertError":
        origin = "convert"
    elif name in ("BuildError",):
        origin = "settings"
    info = classify_text(str(exc) or name, origin)
    if info.code == "GEN-900" and not info.detail:
        info = ErrorInfo(info.code, info.title, info.cause, name)
    return info
