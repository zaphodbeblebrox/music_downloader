"""
MusicDownload - YouTube Playlist Audio Downloader

A tkinter GUI application that downloads all audio from a YouTube playlist
at the highest available quality using yt-dlp, converting to the user's
chosen audio format.
"""

import re
import threading
import queue
from datetime import datetime
from pathlib import Path
from typing import Any, cast
from tkinter import Tk, StringVar, END, DISABLED, NORMAL
from tkinter import ttk, messagebox, scrolledtext

import yt_dlp

# Supported output audio formats (handled by ffmpeg via yt-dlp)
AUDIO_FORMATS = ["mp3", "wav", "flac", "m4a", "aac", "opus", "vorbis"]
DEFAULT_FORMAT = "mp3"

# Characters that are invalid in Windows folder names
INVALID_FOLDER_CHARS = r'<>:"/\|?*'


def sanitize_folder_name(name: str) -> str:
    """Strip characters that are invalid in Windows folder names."""
    cleaned = "".join(c for c in name if c not in INVALID_FOLDER_CHARS)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    # Avoid trailing dots/spaces which Windows disallows34

    cleaned = cleaned.rstrip(". ")
    return cleaned or "Playlist"


def get_documents_folder() -> Path:
    """Return the current user's Documents folder."""
    return Path.home() / "Documents"


class DownloadLogger:
    """yt-dlp logger that pushes messages onto a queue for the GUI."""

    def __init__(self, msg_queue: "queue.Queue[str]") -> None:
        self.queue = msg_queue

    def debug(self, msg: str) -> None:
        # yt-dlp sends both debug and info messages here; only show info
        if msg.startswith("[debug] "):
            return
        self.info(msg)

    def info(self, msg: str) -> None:
        self.queue.put(msg)

    def warning(self, msg: str) -> None:
        self.queue.put(f"WARNING: {msg}")

    def error(self, msg: str) -> None:
        self.queue.put(f"ERROR: {msg}")


class MusicDownloaderApp:
    def __init__(self, root: Tk):
        self.root = root
        self.root.title("YouTube Playlist Audio Downloader")
        self.root.geometry("720x520")
        self.root.minsize(640, 460)

        self.url_var = StringVar()
        self.format_var = StringVar(value=DEFAULT_FORMAT)
        self.status_var = StringVar(value="Ready.")

        self.msg_queue: "queue.Queue[str]" = queue.Queue()
        self.worker_thread: threading.Thread | None = None

        self._build_ui()
        self.root.after(100, self._drain_queue)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        pad_x = 10
        pad_y = 6

        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        # URL input
        ttk.Label(frame, text="YouTube Playlist URL:").grid(
            row=0, column=0, sticky="w", padx=pad_x, pady=pad_y
        )
        url_entry = ttk.Entry(frame, textvariable=self.url_var, width=70)
        url_entry.grid(row=0, column=1, sticky="ew", padx=pad_x, pady=pad_y)
        url_entry.focus_set()

        # Format combo box
        ttk.Label(frame, text="Audio Format:").grid(
            row=1, column=0, sticky="w", padx=pad_x, pady=pad_y
        )
        format_combo = ttk.Combobox(
            frame,
            textvariable=self.format_var,
            values=AUDIO_FORMATS,
            state="readonly",
            width=10,
        )
        format_combo.grid(row=1, column=1, sticky="w", padx=pad_x, pady=pad_y)

        # Start button
        self.start_button = ttk.Button(
            frame, text="Start Download", command=self._on_start
        )
        self.start_button.grid(row=2, column=1, sticky="w", padx=pad_x, pady=pad_y)

        # Log output
        ttk.Label(frame, text="Log:").grid(
            row=3, column=0, sticky="nw", padx=pad_x, pady=pad_y
        )
        self.log_widget = scrolledtext.ScrolledText(
            frame, height=16, state=DISABLED, wrap="word"
        )
        self.log_widget.grid(row=3, column=1, sticky="nsew", padx=10, pady=6)

        # Status bar
        status_bar = ttk.Label(
            self.root, textvariable=self.status_var, relief="sunken", anchor="w"
        )
        status_bar.pack(side="bottom", fill="x")

        # Make column 1 expandable
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(3, weight=1)

    # ---------------------------------------------------------- GUI helpers
    def _log(self, message: str) -> None:
        self.log_widget.configure(state=NORMAL)
        self.log_widget.insert(END, message + "\n")
        self.log_widget.see(END)
        self.log_widget.configure(state=DISABLED)

    def _drain_queue(self) -> None:
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                self._log(msg)
        except queue.Empty:
            pass
        self.root.after(100, self._drain_queue)

    def _set_running(self, running: bool) -> None:
        self.start_button.configure(state=DISABLED if running else NORMAL)
        self.status_var.set("Downloading..." if running else "Ready.")

    # --------------------------------------------------------- Event handler
    def _on_start(self) -> None:
        url = self.url_var.get().strip()
        fmt = self.format_var.get().strip() or DEFAULT_FORMAT

        if not url:
            messagebox.showerror("Missing URL", "Please enter a YouTube playlist URL.")
            return
        if fmt not in AUDIO_FORMATS:
            messagebox.showerror("Invalid Format", f"Format '{fmt}' is not supported.")
            return
        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showinfo("In Progress", "A download is already running.")
            return

        self._set_running(True)
        self.worker_thread = threading.Thread(
            target=self._run_download, args=(url, fmt), daemon=True
        )
        self.worker_thread.start()

    # ---------------------------------------------------------- Worker logic
    def _run_download(self, url: str, fmt: str) -> None:
        try:
            output_dir = self._prepare_output_dir(url)
            self.msg_queue.put(f"Saving downloads to: {output_dir}")

            ydl_opts: dict[str, Any] = {
                # Best audio at the highest quality available per video
                "format": "bestaudio/best",
                "outtmpl": str(output_dir / "%(playlist_index)s - %(title)s.%(ext)s"),
                "ignoreerrors": True,
                "yesplaylist": True,
                "noprogress": False,
                "logger": DownloadLogger(self.msg_queue),
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": fmt,
                        # 0 == best quality for ffmpeg VBR codecs;
                        # ignored for lossless formats like wav/flac
                        "preferredquality": "0",
                    }
                ],
            }

            with yt_dlp.YoutubeDL(cast(Any, ydl_opts)) as ydl:
                ydl.download([url])

            self.msg_queue.put("Download complete.")
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "Done", f"Downloads finished.\n\nFolder:\n{output_dir}"
                ),
            )
        except Exception as exc:  # noqa: BLE001 - surface any failure to user
            self.msg_queue.put(f"ERROR: {exc}")
            self.root.after(
                0, lambda: messagebox.showerror("Download Failed", str(exc))
            )
        finally:
            self.root.after(0, lambda: self._set_running(False))

    def _prepare_output_dir(self, url: str) -> Path:
        """Resolve playlist name and build the timestamped output folder."""
        self.msg_queue.put("Fetching playlist metadata...")

        info_opts: dict[str, Any] = {
            "quiet": True,
            "skip_download": True,
            "extract_flat": True,
            "ignoreerrors": True,
        }
        playlist_title = "Playlist"
        with yt_dlp.YoutubeDL(cast(Any, info_opts)) as ydl:
            info = ydl.extract_info(url, download=False)
            if info:
                playlist_title = (
                    info.get("title")
                    or info.get("playlist_title")
                    or info.get("uploader")
                    or "Playlist"
                )

        safe_title = sanitize_folder_name(playlist_title)
        timestamp = datetime.now().strftime("%m-%d-%Y_%H-%M-%S")
        folder_name = f"{safe_title}{timestamp}"

        base_dir = get_documents_folder() / "MusicDownload"
        base_dir.mkdir(parents=True, exist_ok=True)

        output_dir = base_dir / folder_name
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir


def main() -> None:
    root = Tk()
    try:
        # Use a nicer ttk theme when available
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except Exception:
        pass

    MusicDownloaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
