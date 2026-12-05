#!/bin/sh
# Iris Transcode (portable .tar.gz) — add / remove a menu entry for the current user, without root.
#
#   ./install-portable.sh            create the menu entry and the `iris-transcode` command (~/.local/bin)
#   ./install-portable.sh --remove   remove them (this folder is left alone)
#
# On Ubuntu/Debian prefer the .deb installer: sudo apt install ./iris-transcode_<version>_amd64.deb
set -e

HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
APPS="$DATA/applications"
ICONS="$DATA/icons/hicolor/512x512/apps"
BIN="$HOME/.local/bin"

if [ "$1" = "--remove" ]; then
    rm -f "$APPS/iris-transcode.desktop" "$ICONS/iris-transcode.png" "$BIN/iris-transcode"
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$APPS" || true
    echo "Iris Transcode: menu entry removed."
    exit 0
fi

if [ ! -x "$HERE/IrisTranscode" ]; then
    echo "IrisTranscode executable not found next to this script." >&2
    exit 1
fi

mkdir -p "$APPS" "$ICONS" "$BIN"
cp "$HERE/iris-transcode.png" "$ICONS/iris-transcode.png"
ln -sf "$HERE/IrisTranscode" "$BIN/iris-transcode"
cat > "$APPS/iris-transcode.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Iris Transcode
GenericName=Video Downloader & Converter
Comment=Download and convert videos (yt-dlp + FFmpeg)
Exec="$HERE/IrisTranscode" %U
Icon=iris-transcode
Terminal=false
StartupNotify=true
StartupWMClass=IrisTranscode
Categories=AudioVideo;Video;AudioVideoEditing;Qt;
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$APPS" || true
echo "Iris Transcode: menu entry created (run 'iris-transcode' or open it from the applications menu)."
