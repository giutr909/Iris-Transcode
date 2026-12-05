# Changelog — Linux edition

The Linux edition has its own version numbers. For the history of the shared features see the
[main changelog](../CHANGELOG.md).

## 0.1.0
First Linux release, ported from the Windows x64 0.3.3 code: same features, interface and conversion catalogue.
- Installer **.deb** for Ubuntu 22.04+ and Debian 12+ (amd64) and derivatives: installs to `/opt/iris-transcode`,
  adds the `iris-transcode` command, the applications-menu entry, icons in every size, software-centre metadata
  and a man page. `sudo apt remove iris-transcode` removes everything except your settings.
- Portable **.tar.gz** for any distribution with glibc 2.35 or newer, with `install-portable.sh` to add a menu
  entry for the current user without root.
- FFmpeg / FFprobe (static build) and the Deno JavaScript runtime are bundled: nothing else to install.
- Works on X11 and Wayland sessions; the window is linked to its menu entry (correct icon in the dock and
  task switcher).
- Settings in `~/.config/Iris Transcode` (honours `XDG_CONFIG_HOME`); the default output folder follows
  `xdg-user-dirs`, so localised Downloads folders are found. Settings of an old OpenDL install are copied on
  first launch.
- Queue → **Show in folder** opens the file manager with the file selected (freedesktop D-Bus interface), or the
  folder when the file manager does not support it.
- **Pause / Resume** of conversions freezes and continues FFmpeg with the standard process signals.
- **Find in browser**: choose *Automatic*, Google Chrome, Chromium or Microsoft Edge; Chromium from the
  distribution or as a snap is detected. A clear message appears when no supported browser is installed.
- **Browser cookies**: Chromium-based browsers are unlocked through the desktop keyring (GNOME Keyring or
  KWallet); Firefox works directly.
- Programs started by the app (file manager, browsers, a system FFmpeg) no longer inherit the bundled libraries,
  which could make them crash.
- System tray: used where the desktop provides one (KDE Plasma, Cinnamon, MATE, Xfce, Budgie, GNOME with the
  AppIndicator extension); without a tray, closing the window quits.
- New `--version` option; `--self-test` also reports the system, glibc and Qt versions.
