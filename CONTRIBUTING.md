# Contributing

Thanks for helping! Bug reports, new presets and translations are all welcome.

## Setup

The repository holds three editions of the app: `x64/` (current release, Windows 10/11 64-bit), `linux/` (current
release, Ubuntu 22.04+ / Debian 12+ 64-bit) and `x86/` (legacy edition, frozen at 0.3.2, no longer updated). Since
1.0.0, `x64/` and `linux/` share one version number, so a feature or fix usually goes into both. Work inside the
folder of the edition you are changing.

```bash
cd x64                                           # or: cd linux
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

To run the app from source on Windows, download FFmpeg (and Deno) into the edition's `bin/` folder with
`python scripts/build.py --tools-only`, run inside `x64/` (or `linux/`). Do it again after cloning or switching
branches. **Never commit `bin/`, `build/`, `dist/` or `release/`** — they are ignored by `.gitignore`, and FFmpeg's
DLLs exceed GitHub's 100 MB file limit (the push is rejected).

You need FFmpeg on your `PATH` (or in `bin/`) to run the integration tests; they are skipped otherwise.

## Workflow

1. Fork and create a branch.
2. Keep `core/` free of Qt imports.
3. `ruff check src tests` and `pytest` must pass.
4. If you add a codec/container/profile, add a case to `tests/test_integration.py` (`VIDEO_CASES`) and run `python scripts/gen_formats_doc.py`.
5. GPU encoding lives in `core/hwaccel.py` (detection, encoder choice, CPU fallback); changes there need a case in `tests/test_hwaccel.py`. The GPU must never lower the requested quality: formats it cannot produce exactly stay on the CPU.
6. Open a pull request describing what changed and how you tested it.

## Testing on Linux, macOS and GPUs

Windows x64 and Linux builds are released and tested. The Linux `.deb` is built and tested on clean distributions
with Docker (`python scripts/docker_build.py` and `python scripts/test_deb.py --gui` in `linux/`). macOS has not been
released yet: if you can, run `python scripts/build.py` on macOS, try the resulting package and open an issue with what
worked and what didn't (OS version, FFmpeg version, logs).

GPU encoding depends on the graphics card and driver. Reports from different cards are welcome: include the output of
`iris-transcode --self-test` (it lists the graphics card and the GPU encoders that passed the test).

## Scope

Iris Transcode does not accept contributions that circumvent DRM or other technical protection measures.

## Authorship

Commits and pull requests must not include `Co-authored-by` trailers attributing AI tools or bots as co-authors.

## Style

Python ≥ 3.10, type hints, `ruff` defaults from `pyproject.toml` (line length 120). UI strings are written in Portuguese in the code and translated through `tr()` (`i18n.py` / `i18n_data.py`); new strings need English and Spanish entries.
