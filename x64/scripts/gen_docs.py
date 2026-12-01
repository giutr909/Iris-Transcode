"""Regenerate the reference docs from the code, so they never drift from it.

    python scripts/gen_docs.py

Writes:
    docs/API.md    — every module, class and public function with its signature and docstring
    docs/ERROS.md  — table of error codes (code, message, possible cause) in Portuguese, English and Spanish
"""

from __future__ import annotations

import importlib
import inspect
import os
import pkgutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import iris_transcode  # noqa: E402
from iris_transcode import i18n  # noqa: E402

SKIP_MODULES = {"iris_transcode.i18n_data", "iris_transcode.__main__"}


def _doc(obj: object) -> str:
    return inspect.cleandoc(inspect.getdoc(obj) or "").strip()


def _sig(obj: object) -> str:
    try:
        return str(inspect.signature(obj)).replace("'", "")
    except (TypeError, ValueError):
        return "(...)"


def _public_members(mod) -> list[tuple[str, object]]:  # noqa: ANN001
    out = []
    for name, obj in vars(mod).items():
        if name.startswith("_") or getattr(obj, "__module__", None) != mod.__name__:
            continue
        if inspect.isclass(obj) or inspect.isfunction(obj):
            out.append((name, obj))
    return sorted(out, key=lambda kv: (not inspect.isclass(kv[1]), kv[0].lower()))


def gen_api() -> str:
    lines = [
        "# Referência do código (API)",
        "",
        "> Gerado por `python scripts/gen_docs.py` a partir das docstrings — não edite à mão.",
        "> Para usar o aplicativo, veja o [Guia do usuário](GUIA_DO_USUARIO.md).",
        "",
        "Pacote `iris_transcode`: `core/` não depende de Qt (pode ser usado em scripts e testes); `ui/` é a interface PySide6.",
        "",
    ]
    names = [m.name for m in pkgutil.walk_packages(iris_transcode.__path__, "iris_transcode.")]
    for modname in ["iris_transcode"] + sorted(names):
        if modname in SKIP_MODULES:
            continue
        mod = importlib.import_module(modname)
        members = _public_members(mod)
        doc = _doc(mod)
        if not members and not doc:
            continue
        lines += [f"## `{modname}`", ""]
        if doc:
            lines += [doc, ""]
        for name, obj in members:
            if inspect.isclass(obj):
                lines += [f"### class `{name}`", ""]
                if _doc(obj):
                    lines += [_doc(obj), ""]
                for mname, meth in sorted(vars(obj).items()):
                    if mname.startswith("_"):
                        continue
                    target = meth.fget if isinstance(meth, property) else getattr(meth, "__func__", meth)
                    if not (inspect.isfunction(target)) or not _doc(target):
                        continue
                    kind = "propriedade" if isinstance(meth, property) else "método"
                    sig = "" if isinstance(meth, property) else _sig(target).replace("(self, ", "(").replace("(self)", "()")
                    lines += [f"- **`{mname}{sig}`** ({kind}) — {_doc(target).splitlines()[0]}"]
                lines.append("")
            else:
                lines += [f"### `{name}{_sig(obj)}`", ""]
                if _doc(obj):
                    lines += [_doc(obj), ""]
    return "\n".join(lines).rstrip() + "\n"


def gen_errors() -> str:
    from iris_transcode.core import errors

    rows = [(e.code, e.title, e.cause) for e in errors.CATALOG]
    rows += [(code, title, cause) for code, title, cause in errors._DEFAULTS.values()]
    rows.sort(key=lambda r: r[0])
    out = [
        "# Códigos de erro",
        "",
        "> Gerado por `python scripts/gen_docs.py` a partir de `core/errors.py` — não edite à mão.",
        "",
        "Toda falha mostra `[CÓDIGO] mensagem`, a **possível causa** e o detalhe técnico original. O código também",
        "aparece na coluna *Estado* da Fila (ex.: `Erro DL-108`) e no log de erros em TXT (Configurações → Log de erros).",
        "",
        "| Família | Significado |",
        "|---|---|",
        "| `DL` | download / site (yt-dlp) |",
        "| `NET` | rede / conexão |",
        "| `FF` | FFmpeg / conversão |",
        "| `CV` | configuração de conversão ou arquivo de origem |",
        "| `IO` | disco / arquivos / permissões |",
        "| `GEN` | erro inesperado |",
        "",
    ]
    for lang, heading in (("pt", "Português"), ("en", "English"), ("es", "Español")):
        i18n.set_language(lang)
        out += [f"## {heading}", "", "| Código | Mensagem | Possível causa / o que fazer |", "|---|---|---|"]
        out += [f"| `{c}` | {i18n.tr(t)} | {i18n.tr(k)} |" for c, t, k in rows]
        out.append("")
    i18n.set_language("pt")
    return "\n".join(out)


def main() -> int:
    docs = ROOT / "docs"
    (docs / "API.md").write_text(gen_api(), encoding="utf-8")
    (docs / "ERROS.md").write_text(gen_errors(), encoding="utf-8")
    print("docs/API.md e docs/ERROS.md atualizados")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
