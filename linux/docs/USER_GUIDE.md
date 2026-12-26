# Iris Transcode for Linux — User guide

Iris Transcode downloads video and audio from the web (social media, video sites, HLS/DASH links and many more
sites) and converts media files between formats. Everything runs on your computer; the Linux package bundles FFmpeg,
yt-dlp and a JavaScript runtime (Deno). *Versão em português: [GUIA_DO_USUARIO.md](GUIA_DO_USUARIO.md).*

Other documents: [Error codes](ERROS.md) · [Code reference](API.md) · [Architecture](ARCHITECTURE.md) ·
[Supported formats](FORMATS.md)

## 1. Install

Supported systems: **Ubuntu 22.04 or newer** and **Debian 12 or newer**, 64-bit (amd64), and derivatives (Linux Mint
21+, Pop!_OS, Zorin OS, elementary OS, MX Linux…). Works on X11 and Wayland sessions.

| System | File | How |
|---|---|---|
| Ubuntu / Debian | `iris-transcode_<ver>_amd64.deb` | Double-click it (Software centre) or run `sudo apt install ./iris-transcode_<ver>_amd64.deb` |
| Any distro (portable) | `IrisTranscode-<ver>-linux-x64.tar.gz` | Extract and run `IrisTranscode/IrisTranscode`. Menu entry: `./IrisTranscode/install-portable.sh` |

After installing the `.deb`, open **Iris Transcode** from the applications menu or run `iris-transcode`. The program
lives in `/opt/iris-transcode` (bundled FFmpeg in `/opt/iris-transcode/bin`).

**Uninstall:** `sudo apt remove iris-transcode`. Your settings in `~/.config/Iris Transcode` are kept; delete that
folder to remove everything.

**Coming from OpenDL?** Settings in `~/.config/OpenDL` are copied over on first launch.

## 2. The window

| Page | Purpose |
|---|---|
| **Download** | Paste a link and download the video or just the audio. |
| **Convert** | Convert files already on your computer. |
| **Queue** | Follow, pause, resume, restart and cancel downloads and conversions. |
| **Settings** | Output folder, language, theme, simultaneous tasks, closing behaviour, rendering (GPU / CPU), cookies, proxy, error log. |

Number fields have **▲▼ arrows**; drop-down boxes have a **“…”** button. Drop files anywhere on the window to open
them in **Convert**.

## 3. Download

1. Copy the video address, click **Paste**.
2. *(Optional)* **Analyze** shows title, duration, thumbnail and the available formats.
3. Choose **Video** or **Audio only** and the options.
4. Click **Download** — the task goes to the **Queue**.

Analyzing is optional: **Download** starts immediately (and cancels an analysis in progress); the queue picks up the
real title once it is known.

**Video mode** — *Quality* (144p to 8K or best available), *Container* (Automatic, MP4, MKV, WebM) and, after
analyzing, *Specific format*. **MP4** is always H.264 (or HEVC) + AAC at a constant frame rate, ready for video
editors: at the same resolution the site's H.264/AAC streams are preferred, and VP9/AV1/Opus are converted after the
download when nothing else is offered.

**Audio-only mode**

| Format | Qualities |
|---|---|
| MP3 | CBR 8–320 kbps, VBR V0–V9 |
| WAV | PCM 8/16/24/32-bit integer, 32/64-bit float (RF64 above 4 GB) |
| AIFF | PCM 8/16/24/32-bit integer, 32/64-bit float (AIFF-C) |
| OGG (Vorbis) | Quality Q-1–Q10 or ABR 32–500 kbps |
| M4A (AAC) | 32–320 kbps |
| Opus | 6–510 kbps (256 kbps max in mono; Opus always plays at 48 kHz) |
| FLAC | 16 or 24-bit, compression 0/5/8 |
| Original | Keep the site's audio, no re-encoding |

Plus *Sample rate* and *Channels* (Original, Stereo, Mono).

**Other options** — subtitles (with *Embed*), thumbnail, metadata, whole playlist, HLS via FFmpeg (also used automatically as a fallback when native HLS fails), convert after
downloading, output folder, and **Find in browser** for dynamic players (ads are skipped; cookies, `Authorization`/`Referer` headers, and your Download page options are forwarded).

**Repeated downloads are never overwritten:** `My video.mp4`, then `My video(2).mp4` … `My video(5).mp4`.
Playlists are saved in a new folder named after the playlist (Settings → *Create a folder named after the
playlist*).

**Posts with images / carousels / direct image URLs** — direct image links (`.jpg`, `.png`, `.webp`…) and images-only
posts download immediately in their original format and resolution; after *Analyze*, a carousel lists its media (*Post media*) so
you can download all of them or only the ones you tick.

## 4. Convert

Add files (drag & drop or **Add…**), pick a preset or adjust the tabs (*Format & video*, *Audio*, *Image*, *Color*),
choose the output folder and click **Convert**. Output kinds: *Video / Audio*, *Image sequence*, *Image*.
Right-click the file list for **Add… / Remove / Clear**; the **Delete** key removes the selected files. Long file
names are shortened in the middle (hover for the full path). Still images (JPEG, PNG, TIFF…) cannot be converted to
*Video / Audio* — choose *Image* or *Image sequence* for them.

**Presets (XML)** — the **“…”** button next to *Presets…* lets you **save the current settings as a preset**,
**import** and **export** presets as XML (to back them up or move them to another PC) and **delete** a saved preset.
Your presets appear with a ★. Format:

```xml
<IrisTranscodePresets version="1">
  <Preset name="YouTube 1080p" description="MP4 · h264 · aac">
    <Setting name="container" type="str">mp4</Setting>
    <Setting name="quality" type="int">21</Setting>
  </Preset>
</IrisTranscodePresets>
```

## 5. Queue

Columns: type, title, status, progress, **speed** (MB/s for downloads, fps for video conversions, MB/s for
audio) and **encoder** (what the task produces, e.g. `H.264 + AAC-LC 192 kbps · MP4`).
Double-click a finished item to play it, or a failed one to read the full error. **Right-click menu:**

| Action | What it does |
|---|---|
| ▶ Play | Opens the file in the default player. |
| Show in folder | Opens the file manager (Nautilus, Dolphin, Nemo…) with the file selected. |
| **Pause / Resume** | One entry that follows the item's state: *Pause* on active items, *Resume* on paused ones. A paused task that has not started waits in the queue. |
| Restart | Runs the task again (a running task is stopped and re-queued). |
| Cancel | Stops the task. |
| Clear | Removes finished tasks from the list. |

Several rows can be selected at once. Buttons: *Cancel selected*, *Show file*, **Clear errors**, *Clear finished*.

Pausing holds a download's transfer, and freezes FFmpeg during conversions (it continues from the same point).

## 6. Settings

| Option | Default | Meaning |
|---|---|---|
| Default output folder | your **Downloads** folder | Where files are saved. |
| Language | system language | Português (Brasil), English, Español — applied immediately. |
| Theme | Light | Light or Dark. The switch at the bottom of the sidebar also changes it and saves the choice at once; **Restore default** goes back to light. |
| Simultaneous tasks | 4 | How many tasks run at once. **0 = no limit.** |
| When closing the window | Ask | Ask, Minimize to tray, or Quit. |
| **Encode video with** | Automatic | Where video is encoded (see below). |
| GPU encoder | Best available | Which GPU encoder to use when there is more than one. **Detect again** re-tests them (after a driver update). |
| Browser cookies / cookies file | — | Use your login for content that requires an account. Firefox works directly; Chromium-based browsers unlock their cookies through the session keyring (GNOME Keyring / KWallet). |
| “Find in browser” browser | Automatic | Automatic (first one found), Google Chrome, Chromium (snap supported) or Microsoft Edge. |
| Proxy, speed limit, parallel fragments | — | Network options. |
| Create a folder named after the playlist | on | Each playlist goes into a new folder. |
| **Save an error log as TXT** | off | Appends every error to `IrisTranscode-erros.txt` in the chosen folder. |

### Rendering (GPU / CPU)

*Encode video with* chooses where video is **encoded**: on the graphics card (GPU), much faster, or on the
processor (CPU). Decoding and every filter (scaling, colour, tone mapping, deinterlacing) stay on the CPU, so every
option works the same in all three modes.

- **Automatic** (default): the GPU when it produces exactly the requested format (H.264, HEVC or AV1 in 4:2:0); the
  CPU for everything else and at the *Slow* / *Very slow* speeds. **GPU**: the GPU whenever possible, at any speed.
  **CPU**: everything on the processor (maximum compatibility and compression, slower).
- On first launch every GPU encoder is checked with a short test encode; only those that work are offered, and the
  test runs again only when the graphics driver or FFmpeg changes. With none, the **GPU** option is disabled.
- The GPU never lowers the requested quality: 4:2:2, 4:4:4, alpha, lossless, 2-pass, interlaced output, unsupported
  10-bit and professional formats (ProRes, DNxHR…) are encoded on the CPU (in **GPU** mode a warning says why).
- If the GPU fails during a task, the task is **redone on the CPU** automatically. The queue shows when the GPU is
  used (e.g. *Converting (GPU · …)*).
- Downloads too: the editor-friendly H.264 conversion uses the GPU when available.
- **Linux:** the GPU is used through VA-API (integrated and dedicated graphics with open drivers) or through the
  vendors' own encoders when their driver is installed. Your user needs access to `/dev/dri/renderD*` (the `render`
  group, the default on desktop distributions).

## 7. Closing and running in the background

When you close the window you can **Minimize (background)** — downloads keep going, an icon stays in the system tray
(click to reopen; right-click for *Open*, *Show queue*, *Quit*) and you get a notification when each task ends — or
**Quit**. Tick *Remember my choice* to stop asking (change it later in Settings).

On **GNOME** (Ubuntu and Debian's default desktop) the tray needs the *AppIndicator* extension — enabled by default on
Ubuntu; on Debian install `gnome-shell-extension-appindicator`. KDE Plasma, Cinnamon, MATE, Xfce and Budgie have a
tray built in. Without a tray, closing the window quits the program.

**Settings file:** `~/.config/Iris Transcode/config.json` (honours `$XDG_CONFIG_HOME`). **Window does not open?** Run
`iris-transcode` in a terminal to see the message, try `QT_QPA_PLATFORM=xcb iris-transcode` on Wayland, or
`iris-transcode --self-test` for a headless diagnosis.

## 8. Errors

Every failure shows a code, the message and a possible cause, e.g. `[DL-108] Access denied by the site (403).` The
Queue's *Status* column shows `Error DL-108`. All codes: [ERROS.md](ERROS.md). With the error log on, each entry records
title, link, timecode (media duration and the approximate point of failure), start and error date/time, code, message,
possible cause and technical detail.
