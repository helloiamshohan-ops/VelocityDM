"""Video/media downloading via yt-dlp when available (legally permitted content)."""
from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable


def ytdlp_available() -> bool:
    return shutil.which("yt-dlp") is not None


FORMAT_PRESETS = {
    "Best quality": "bestvideo+bestaudio/best",
    "1080p": "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
    "720p": "bestvideo[height<=720]+bestaudio/best[height<=720]",
    "480p": "bestvideo[height<=480]+bestaudio/best[height<=480]",
    "Audio only (MP3)": "bestaudio/best",
}


def download_video(url: str, save_dir: str, fmt: str = "best",
                   subtitles: bool = False, playlist: bool = False,
                   audio_only: bool = False,
                   on_line: Callable[[str], None] | None = None,
                   on_done: Callable[[bool, str], None] | None = None) -> threading.Thread:
    def run() -> None:
        Path(save_dir).mkdir(parents=True, exist_ok=True)
        cmd = ["yt-dlp", "-f", fmt or "best", "--newline", "--no-playlist"
               if not playlist else "--yes-playlist",
               "-o", str(Path(save_dir) / "%(title).200s.%(ext)s")]
        if subtitles:
            cmd += ["--write-subs", "--write-auto-subs", "--sub-langs", "en.*"]
        if audio_only:
            cmd += ["-x", "--audio-format", "mp3"]
        if not url.startswith(("http://", "https://")):
            if on_done:
                on_done(False, "invalid URL scheme")
            return
        cmd += ["--", url]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            last = ""
            for line in proc.stdout:  # type: ignore[union-attr]
                last = line.strip()
                if on_line:
                    on_line(last)
            proc.wait()
            if on_done:
                on_done(proc.returncode == 0, last)
        except Exception as exc:
            if on_done:
                on_done(False, str(exc))

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t
