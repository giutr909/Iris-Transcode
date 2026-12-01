# Iris Transcode — x64 edition

Current release of Iris Transcode for **Windows 10/11 64-bit** (PySide6 / Qt 6, Python ≥ 3.10).
Linux and macOS builds are experimental.

See the [main README](../README.md) for features, requirements and downloads.

```bash
pip install -e .                                  # install the app from source
python scripts/build.py --tools-only              # Windows: FFmpeg + Deno into ./bin (needed to run from source)
iris-transcode                                    # run from source
pip install -e . "pyinstaller>=6" pillow
python scripts/build.py                           # installer + zip in ./release
```

`bin/` is not stored in Git (FFmpeg files exceed GitHub's 100 MB limit): recreate it with
`python scripts/build.py --tools-only` after cloning or switching branches. Never commit it.
