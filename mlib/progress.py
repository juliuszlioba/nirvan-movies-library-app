"""A one-line spinner for the terminal, so long steps (scan, lookups) visibly keep going.

    with Status() as status:
        status.set("Scanning E:\\FILM")
        status.log("Found 120 files")   # printed above the spinner line

When stdout isn't a terminal (tests, output piped to a file) nothing is animated and
log() is a plain print().
"""
from __future__ import annotations

import shutil
import sys
import threading
import time
from typing import TextIO

FRAMES = "|/-\\"  # plain ASCII: the classic Windows console can't draw braille spinners


def _elapsed(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}m {s % 60:02d}s" if s >= 60 else f"{s}s"


class Status:
    def __init__(self, stream: TextIO | None = None, interval: float = 0.1):
        self.stream = stream or sys.stdout
        try:
            self.enabled = self.stream.isatty()
        except (AttributeError, ValueError):
            self.enabled = False
        self.interval = interval
        self._text = ""
        self._since = time.monotonic()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._frame = 0
        self._drawn = 0  # length of the spinner line now on screen

    def __enter__(self) -> "Status":
        if self.enabled:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    def stop(self) -> None:
        """Stop the spinner and clear its line (safe to call more than once)."""
        self._stop.set()
        if self._thread:
            self._thread.join()
            self._thread = None
        with self._lock:
            self._clear()
            self.stream.flush()

    def set(self, text: str) -> None:
        """Start a new step: shown next to the spinner, with the time since it began."""
        with self._lock:
            self._text = text
            self._since = time.monotonic()
            self._draw()

    def update(self, text: str) -> None:
        """Change the text of the current step without resetting its timer."""
        with self._lock:
            self._text = text
            self._draw()

    def log(self, message: str) -> None:
        """Print a line above the spinner (works as a drop-in for print)."""
        with self._lock:
            self._clear()
            self.stream.write(f"{message}\n")
            self._draw()

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            with self._lock:
                self._frame += 1
                self._draw()

    def _clear(self) -> None:
        if self._drawn:
            self.stream.write("\r" + " " * self._drawn + "\r")
            self._drawn = 0

    def _draw(self) -> None:
        if not self.enabled or not self._text or self._stop.is_set():
            self.stream.flush()
            return
        width = shutil.get_terminal_size((80, 24)).columns - 1
        line = f"{FRAMES[self._frame % len(FRAMES)]} {self._text}  {_elapsed(time.monotonic() - self._since)}"
        if len(line) > width:
            line = line[:max(width - 3, 0)] + "..."
        pad = " " * max(self._drawn - len(line), 0)
        self.stream.write("\r" + line + pad)
        self.stream.flush()
        self._drawn = len(line)
