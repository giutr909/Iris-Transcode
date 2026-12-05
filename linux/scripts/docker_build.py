"""Build the Linux release (.tar.gz + .deb) inside an Ubuntu 22.04 container — works from Linux, Windows or macOS.

    python scripts/docker_build.py                 # build image (cached) + app + .deb into ./release
    python scripts/docker_build.py --rebuild-image # also refresh the Python dependencies (new yt-dlp etc.)
    python scripts/docker_build.py -- --no-deno    # anything after "--" goes to scripts/build.py

Needs Docker (Docker Desktop on Windows/macOS). The source is copied into the container, so nothing in
the repository is modified apart from ./release. FFmpeg/Deno downloads are cached in a Docker volume.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # <repo>/linux
REPO = ROOT.parent
IMAGE = "iris-transcode-linux-build:22.04"
TOOLS_VOLUME = "iris-transcode-linux-tools"

INNER = r"""
set -e
mkdir -p /work/linux
tar -C /repo/linux --exclude=./build --exclude=./dist --exclude=./release --exclude=./bin --exclude=./.venv \
    --exclude='__pycache__' -cf - . | tar -C /work/linux -xf -
cp /repo/LICENSE /work/LICENSE
mkdir -p /work/linux/build/tools && cp -a /tools/. /work/linux/build/tools/ 2>/dev/null || true
cd /work/linux
python scripts/build.py "$@"
cp -a /work/linux/build/tools/. /tools/
cp -a /work/linux/release/. /out/
chown -R "${HOST_UID:-0}:${HOST_GID:-0}" /out 2>/dev/null || true
"""


def run(cmd: list[str]) -> None:
    print("==> " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)  # noqa: S603


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rebuild-image", action="store_true", help="reconstruir a imagem sem cache")
    ap.add_argument("--platform", default="linux/amd64", help="plataforma Docker (linux/amd64 ou linux/arm64)")
    ap.add_argument("build_args", nargs=argparse.REMAINDER, help="argumentos para scripts/build.py (após --)")
    args = ap.parse_args()
    if not shutil.which("docker"):
        raise SystemExit("Docker não encontrado. Instale o Docker (Desktop) e tente de novo.")

    docker_dir = ROOT / "packaging" / "docker"
    build = ["docker", "build", "--platform", args.platform, "-t", IMAGE, "-f", str(docker_dir / "Dockerfile")]
    if args.rebuild_image:
        build += ["--no-cache", "--pull"]
    run(build + [str(docker_dir)])

    release = ROOT / "release"
    release.mkdir(exist_ok=True)
    extra = [a for a in args.build_args if a != "--"]
    # on Linux hosts, give the files back to the user (Docker Desktop on Windows/macOS maps them already)
    uid, gid = (str(os.getuid()), str(os.getgid())) if hasattr(os, "getuid") else ("0", "0")
    run(["docker", "run", "--rm", "--platform", args.platform,
         "-e", f"HOST_UID={uid}", "-e", f"HOST_GID={gid}",
         "-v", f"{REPO}:/repo:ro", "-v", f"{release}:/out", "-v", f"{TOOLS_VOLUME}:/tools",
         IMAGE, "bash", "-c", INNER, "build", *extra])
    print(f"==> artefatos em {release}")
    for f in sorted(release.iterdir()):
        print(f"    {f.name}  ({f.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
