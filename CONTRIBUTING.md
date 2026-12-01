# Contributing

Thanks for helping! Bug reports, new presets and translations are all welcome.

## Setup

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

You need FFmpeg on your `PATH` (or in `./bin`) to run the integration tests; they are skipped otherwise.

## Workflow

1. Fork and create a branch.
2. Keep `core/` free of Qt imports.
3. `ruff check src tests` and `pytest` must pass.
4. If you add a codec/container/profile, add a case to `tests/test_integration.py` (`VIDEO_CASES`) and run `python scripts/gen_formats_doc.py`.
5. Open a pull request describing what changed and how you tested it.

## Scope

Iris Transcode does not accept contributions that circumvent DRM or other technical protection measures.

## Style

Python ≥ 3.10, type hints, `ruff` defaults from `pyproject.toml` (line length 120). UI strings are currently pt-BR; an i18n layer is a welcome contribution.
