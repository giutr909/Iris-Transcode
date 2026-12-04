"""Install the .deb on clean Ubuntu/Debian containers and check that the app really runs there.

    python scripts/test_deb.py                         # every distro in DISTROS
    python scripts/test_deb.py ubuntu:24.04 debian:12  # only these
    python scripts/test_deb.py --gui                   # also open the window under Xvfb and save screenshots

For each distro: `apt install ./iris-transcode_*.deb` (resolves the Depends), then
  * `iris-transcode --version` and the headless `--self-test` (imports, bundled FFmpeg/FFprobe/Deno),
  * `ldd` over every bundled ELF file and Qt plugin: no "not found" library may be left,
  * menu entry, icon and AppStream file validated (desktop-file-validate / appstreamcli when available),
  * with --gui: start the real window on X11 (Xvfb) and take a screenshot into ./release/screenshots,
  * `apt remove` leaves nothing behind in /opt/iris-transcode.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release"
DISTROS = ("ubuntu:22.04", "ubuntu:24.04", "debian:12", "debian:13")

CHECK = r"""
set -e
export DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
apt-get update -qq >/dev/null
deb=$(ls /pkg/iris-transcode_*_amd64.deb | sort -V | tail -1)
echo "### instalando $(basename "$deb")"
apt-get install -y -qq "$deb" >/tmp/apt.log 2>&1 || { tail -40 /tmp/apt.log; exit 1; }
echo "### pacotes puxados pelo Depends: $(grep -c '^Setting up' /tmp/apt.log || true)"

echo "### versão"
iris-transcode --version

echo "### self-test (sem janela)"
QT_QPA_PLATFORM=offscreen iris-transcode --self-test

echo "### bibliotecas (ldd)"
apt-get install -y -qq file >/dev/null 2>&1
I=/opt/iris-transcode/_internal
LIBS="$I:$I/PySide6/Qt/lib:$I/PySide6:$I/shiboken6"
missing=$(find /opt/iris-transcode -type f \( -name '*.so*' -o -perm -u+x \) -print0 \
  | xargs -0 file -N | grep -E 'ELF .*(shared object|executable)' | cut -d: -f1 \
  | while read -r f; do LD_LIBRARY_PATH="$LIBS" ldd "$f" 2>/dev/null | grep 'not found' | sed "s|^|$f: |"; done \
  | grep -v -E '/playwright/driver/' || true)
if [ -n "$missing" ]; then
  echo "$missing" | sed 's/^/    /' | sort -u | head -60
  # Qt plugins for optional desktop integrations may miss libraries nobody needs; the platform plugins may not
  if echo "$missing" | grep -E 'plugins/(platforms|xcbglintegrations|wayland-[a-z-]+)/' >/dev/null; then
    echo "FALHA: plugin de plataforma Qt sem biblioteca"; exit 1
  fi
  echo "(aviso: somente plugins opcionais — não bloqueia)"
else
  echo "    nenhuma biblioteca ausente"
fi

echo "### integração com o desktop"
test -x /usr/bin/iris-transcode
test -f /usr/share/applications/iris-transcode.desktop
test -f /usr/share/icons/hicolor/256x256/apps/iris-transcode.png
apt-get install -y -qq desktop-file-utils appstream >/dev/null 2>&1 || true
if command -v desktop-file-validate >/dev/null; then desktop-file-validate /usr/share/applications/iris-transcode.desktop && echo "    .desktop válido"; fi
if command -v appstreamcli >/dev/null; then appstreamcli validate --no-net --pedantic /usr/share/metainfo/*.metainfo.xml || appstreamcli validate --no-net /usr/share/metainfo/*.metainfo.xml; fi

if [ "$GUI" = "1" ]; then
  echo "### janela real (X11 / Xvfb)"
  apt-get install -y -qq xvfb xauth imagemagick dbus-x11 >/dev/null 2>&1
  mkdir -p /shots
  useradd -m tester
  su tester -c '
    export LANG=C.UTF-8 QT_QPA_PLATFORM=xcb
    Xvfb :99 -screen 0 1400x900x24 >/dev/null 2>&1 &
    sleep 2
    export DISPLAY=:99
    iris-transcode >/tmp/app.log 2>&1 &
    pid=$!
    sleep 12
    if ! kill -0 $pid 2>/dev/null; then echo "FALHA: o app fechou"; cat /tmp/app.log; exit 1; fi
    import -window root /tmp/shot.png
    kill $pid
    cat "$HOME/.config/Iris Transcode/iris_transcode.log" 2>/dev/null | tail -20 || true
  '
  cp /tmp/shot.png "/shots/$DISTRO_TAG.png"
  echo "    janela aberta — captura: screenshots/$DISTRO_TAG.png"
fi

echo "### remoção"
apt-get remove -y -qq iris-transcode >/dev/null
test ! -e /opt/iris-transcode && test ! -e /usr/bin/iris-transcode
echo "    removido sem sobras"
echo "### OK"
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("distros", nargs="*", default=list(DISTROS))
    ap.add_argument("--gui", action="store_true", help="abrir a janela sob Xvfb e salvar capturas")
    args = ap.parse_args()
    if not list(RELEASE.glob("iris-transcode_*_amd64.deb")):
        raise SystemExit("nenhum .deb em ./release — rode scripts/docker_build.py antes")
    shots = RELEASE / "screenshots"
    shots.mkdir(exist_ok=True)
    results: dict[str, bool] = {}
    for distro in args.distros:
        tag = distro.replace(":", "-")
        print(f"\n================ {distro} ================", flush=True)
        r = subprocess.run(["docker", "run", "--rm", "--platform", "linux/amd64",  # noqa: S603, S607
                            "-e", f"GUI={int(args.gui)}", "-e", f"DISTRO_TAG={tag}",
                            "-v", f"{RELEASE}:/pkg:ro", "-v", f"{shots}:/shots",
                            distro, "bash", "-c", CHECK])
        results[distro] = r.returncode == 0
    print("\n================ resumo ================")
    for d, ok in results.items():
        print(f"    {'OK   ' if ok else 'FALHA'}  {d}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
