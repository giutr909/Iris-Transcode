"""Collect every user-visible Portuguese string (for the translation tables and their coverage test)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "iris_transcode"

# Calls whose first positional string argument is translated (directly or by the helper).
_CALLS = {"tr", "label"}
_PT_HINT = re.compile(
    r"[ãõçáéíóúâêôàÃÕÇÁÉÍÓÚÂÊÔ]|\b(de|da|do|para|sem|com|não|ou|em|um|uma|os|as|Original|Automático|Arquivo|Pasta|"
    r"Salvar|Baixar|Fila|Limpar|Cancelar|Reiniciar|Tipo|Tamanho|Velocidade|Restante|Progresso|Título|Estado|Erro|"
    r"Concluído|Cancelado|Tema|Escuro|Claro|Idioma|Nenhum|Mono|Estéreo|Perguntar|Sair|Personalizada|Cortar|Esticar|"
    r"Imagem|Cor|Avançado|Canais|Legendas|Embutir|Miniatura|Metadados|Colar|Analisar|Mídia|Lento|Rápido|Equilibrado|"
    r"Contêiner|Qualidade|Formato|Perfil|Resolução|Download|Conversão|Proxy|GERAL|DOWNLOAD|Dica|Aviso|fila|"
    r"andamento|filmico)\b",
    re.IGNORECASE,
)


def _const_str(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def strings_from_source() -> set[str]:
    out: set[str] = set()
    for path in SRC.rglob("*.py"):
        if path.name == "i18n_data.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
                if name in _CALLS and node.args:
                    s = _const_str(node.args[0])
                    if s:
                        out.add(s)
                if name in ("fill_combo", "Segmented", "set_item_enabled", "append"):
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Tuple) and len(sub.elts) == 2:
                            s = _const_str(sub.elts[1])
                            if s:
                                out.add(s)
                    if name == "set_item_enabled" and len(node.args) >= 4:
                        s = _const_str(node.args[3])
                        if s:
                            out.add(s)
    return out


def strings_from_tables() -> set[str]:
    from iris_transcode.core import downloader, presets
    from iris_transcode.core.settings import quick_presets
    from iris_transcode.ui import convert_options, queue_page, settings_page  # noqa: F401 - module-level tables

    out: set[str] = set()

    def add_pairs(seq) -> None:  # noqa: ANN001
        for item in seq:
            if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], str):
                out.add(item[1])

    for t in (downloader.QUALITIES, downloader.MERGE_CONTAINERS, downloader.AUDIO_FORMATS, downloader.AUDIO_CHANNELS,
              presets.RESOLUTIONS, presets.FRAME_RATES, presets.COLOR_SPACES, presets.COLOR_RANGES, presets.TONEMAPS,
              presets.SAMPLE_RATES, presets.CHANNELS, settings_page.CLOSE_ACTIONS):
        add_pairs(t)
    from iris_transcode.core import errors

    for e in errors.CATALOG:
        out.update((e.title, e.cause))
    for _code, title, cause in errors._DEFAULTS.values():
        out.update((title, cause))
    out.update(presets.RATE_MODES.values())
    out.update(queue_page._STATUS.values())
    out.update(queue_page._KIND.values())
    out.update(queue_page.QueuePage.COLS)
    for o in presets.SPEEDS:
        out.add(o.label)
    for c in presets.VIDEO_CODECS.values():
        out.update(x for x in (c.label, c.note) if x)
        for o in c.profiles or ():
            out.add(o.label)
        if c.quality:
            out.add(c.quality.label)
    for c in presets.AUDIO_CODECS.values():
        out.update(x for x in (c.label, c.note) if x)
    for c in presets.CONTAINERS.values():
        out.add(c.label)
    for f in presets.IMAGE_FORMATS.values():
        out.add(f.label)
        if f.quality:
            out.add(f.quality.label)
        for o in f.compressions or ():
            out.add(o.label)
    for p in quick_presets():
        out.update((p.name, p.description))
    return out


def needs_translation(s: str) -> bool:
    return bool(_PT_HINT.search(s))


def _wordy(s: str) -> bool:
    return bool(re.search(r"[A-Za-zÀ-ÿ]{2,}", s)) and s.strip() not in _SAME


# UI strings that are the same in every language.
_SAME = {"Iris Transcode", "Proxy", "Download", "Mono", "FFmpeg", "https://…", "URL", "DOWNLOAD", "Google Chrome", "Microsoft Edge",
         "RGB", "YUV", "Auto", "HLS via FFmpeg", "chrome"}


def all_strings() -> list[str]:
    src = {s for s in strings_from_source() if _wordy(s)}
    tables = {s for s in strings_from_tables() if needs_translation(s) and _wordy(s)}
    return sorted(src | tables)


if __name__ == "__main__":
    import json
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(all_strings(), ensure_ascii=False, indent=1))
