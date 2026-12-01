# Iris Transcode — x64 edition

Current release of Iris Transcode for **Windows 10/11 64-bit** (PySide6 / Qt 6, Python ≥ 3.10).
Linux and macOS builds are experimental.

See the [main README](../README.md) for features, requirements and downloads.

```bash
pip install -e .                                  # run from source: iris-transcode
pip install -e . "pyinstaller>=6" pillow
python scripts/build.py                           # installer + zip in ./release
```
