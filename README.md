# MusicDownload

A small Python/tkinter GUI that downloads every video in a YouTube playlist as
audio at the highest quality available per video, using
[yt-dlp](https://github.com/yt-dlp/yt-dlp).

## Features

- Simple tkinter GUI: paste a playlist URL, pick a format, click **Start Download**.
- Audio format choices: `mp3`, `wav`, `flac`, `m4a`, `aac`, `opus`, `vorbis`.
- Downloads the best available audio stream per video, then converts with ffmpeg.
- Creates `Documents\MusicDownload\` automatically (if missing).
- Each run gets its own subfolder named:
  `<PlaylistName><MM>-<DD>-<YYYY>_<HH>-<mm>-<SS>`.

## Requirements

- **Python 3.10+** (uses `str | None` style annotations).
- **ffmpeg** must be installed and available on your `PATH`.
  - Windows: install via `winget install Gyan.FFmpeg` or
    [download a build](https://www.gyan.dev/ffmpeg/builds/) and add `bin\` to PATH.
- Python packages (see `requirements.txt`):
  - `yt-dlp`

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

```powershell
python main.py
```

1. Paste the YouTube playlist URL.
2. Choose your audio format (default: `mp3`).
3. Click **Start Download**.

Files will be saved under
`%USERPROFILE%\Documents\MusicDownload\<PlaylistName><MM>-<DD>-<YYYY>_<HH>-<mm>-<SS>\`.

## Notes

- `bestaudio/best` is used as the source format so the highest-quality audio
  stream from YouTube is selected for each video. The post-processor then
  converts to your chosen container/codec.
- If a single video in the playlist fails, the rest will still attempt to
  download (`ignoreerrors=True`).
- Lossy format quality is set to ffmpeg's best VBR setting (`0`). Lossless
  formats (`wav`, `flac`) ignore that setting.
