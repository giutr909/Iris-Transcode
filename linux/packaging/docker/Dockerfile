# Build environment for the Linux edition of Iris Transcode.
#
# Ubuntu 22.04 (glibc 2.35) is the oldest supported target: binaries built here run on
# Ubuntu 22.04 / 24.04 / 25.x and Debian 12 / 13 (and derivatives such as Mint, Pop!_OS, Zorin, MX).
# Python 3.11 comes from the deadsnakes PPA (yt-dlp >= 2026.11 needs Python >= 3.11).
#
# Normally used through:  python scripts/docker_build.py
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends software-properties-common gpg-agent ca-certificates \
 && add-apt-repository -y ppa:deadsnakes/ppa \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      python3.11 python3.11-venv python3.11-dev \
      binutils patchelf file dpkg-dev xz-utils fakeroot \
      libgl1 libegl1 libopengl0 libglib2.0-0 libdbus-1-3 libfontconfig1 libfreetype6 \
      libxkbcommon0 libxkbcommon-x11-0 libx11-xcb1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
      libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 \
      libwayland-client0 libwayland-cursor0 libwayland-egl1 libnss3 \
 && rm -rf /var/lib/apt/lists/*

RUN python3.11 -m venv /venv && /venv/bin/pip install --upgrade pip wheel
ENV PATH=/venv/bin:$PATH

# Dependencies first (cached layer); the source is copied in at run time by docker_build.py.
COPY requirements-build.txt /tmp/requirements-build.txt
RUN pip install -r /tmp/requirements-build.txt

WORKDIR /work
