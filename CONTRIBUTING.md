# Contributing

Thanks for helping! Bug reports, new presets and translations are all welcome.

## Setup

The repository holds two editions of the app: `x64/` (current release, Windows 10/11 64-bit) and `x86/`
(legacy edition in progress, Windows 8.1+ 32/64-bit). Work inside the folder of the edition you are changing.

```bash
cd x64                                           # or: cd x86
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

To run the app from source on Windows, download FFmpeg (and Deno) into the edition's `bin/` folder with
`python scripts/build.py --tools-only`, run inside `x64/` (or `x86/`). Do it again after cloning or switching
branches. **Never commit `bin/`, `build/`, `dist/` or `release/`** — they are ignored by `.gitignore`, and FFmpeg's
DLLs exceed GitHub's 100 MB file limit (the push is rejected).

You need FFmpeg on your `PATH` (or in `bin/`) to run the integration tests; they are skipped otherwise.

## Workflow

1. Fork and create a branch.
2. Keep `core/` free of Qt imports.
3. `ruff check src tests` and `pytest` must pass.
4. If you add a codec/container/profile, add a case to `tests/test_integration.py` (`VIDEO_CASES`) and run `python scripts/gen_formats_doc.py`.
5. Open a pull request describing what changed and how you tested it.

## Testing on Linux and macOS

Only the Windows build has been released and tested so far. If you can, run `python scripts/build.py` on Linux or
macOS, try the resulting package and open an issue with what worked and what didn't (OS version, FFmpeg version, logs).

## Scope

Iris Transcode does not accept contributions that circumvent DRM or other technical protection measures.

## Style

Python ≥ 3.10, type hints, `ruff` defaults from `pyproject.toml` (line length 120). UI strings are written in Portuguese in the code and translated through `tr()` (`i18n.py` / `i18n_data.py`); new strings need English and Spanish entries.
