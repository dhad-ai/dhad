"""Read PDF pages in a separate process, so a slow or hostile page can be abandoned.

Protocol (one JSON object per line, UTF-8): the parent sends
``{"path": ..., "password": ...}``; the worker answers ``{"pages": n}`` or
``{"error": ...}``. Then for each ``{"page": i}`` it answers the page data from
``dhad.io.pdf.read_page`` or ``{"error": ...}``. A subprocess (not
multiprocessing) is used so callers need no ``if __name__ == "__main__"`` guard.

Run as ``python -m dhad.io.worker``.
"""

from __future__ import annotations

import contextlib
import json
import queue
import subprocess
import sys
import threading
from typing import Any

from dhad.errors import InputError

__all__ = ["PageReader", "main"]


class PageReader:
    """Parent side: one worker process; restarted after a timeout."""

    #: The worker command; tests replace it with a deliberately slow one.
    command: tuple[str, ...] = (sys.executable, "-m", "dhad.io.worker")

    def __init__(self, path: str, password: str | None) -> None:
        self.path, self.password = path, password
        self._proc: subprocess.Popen[str] | None = None
        self._pump_thread: threading.Thread | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()
        self.page_count = self._start()

    def _start(self) -> int:
        self._lines = queue.Queue()
        self._proc = subprocess.Popen(  # noqa: S603  (fixed argv: this interpreter, our module)
            list(self.command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
        self._pump_thread = threading.Thread(
            target=self._pump, args=(self._proc, self._lines), daemon=True
        )
        self._pump_thread.start()
        reply = self._request({"path": self.path, "password": self.password}, timeout=60.0)
        if reply is None or "error" in reply:
            self.close()
            raise InputError(f"could not open PDF: {(reply or {}).get('error', 'worker failed')}")
        return int(reply["pages"])

    @staticmethod
    def _pump(proc: subprocess.Popen[str], lines: queue.Queue[str | None]) -> None:
        assert proc.stdout is not None  # noqa: S101  (set by Popen above)
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    def _request(self, message: dict[str, Any], timeout: float) -> dict[str, Any] | None:
        assert self._proc is not None and self._proc.stdin is not None  # noqa: S101
        try:
            self._proc.stdin.write(json.dumps(message) + "\n")
            self._proc.stdin.flush()
            line = self._lines.get(timeout=timeout)
        except (queue.Empty, OSError):
            return None
        return None if line is None else dict(json.loads(line))

    def read(self, index: int, timeout: float) -> dict[str, Any]:
        """Page data, or ``{"timed_out": True}`` / ``{"error": ...}``."""
        reply = self._request({"page": index}, timeout)
        if reply is None:
            self.close()
            self._start()  # a fresh worker for the next page
            return {"timed_out": True}
        return reply

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        proc.kill()
        proc.wait()
        if self._pump_thread is not None:
            self._pump_thread.join(timeout=5)  # stdout reaches EOF once the process is gone
        for stream in (proc.stdin, proc.stdout):
            if stream is not None:
                with contextlib.suppress(OSError):
                    stream.close()


def main() -> int:
    """Worker side."""
    from dhad.io.pdf import open_pdf, read_page

    doc = None
    for line in sys.stdin:
        message = json.loads(line)
        try:
            if "path" in message:
                doc = open_pdf(message["path"], message.get("password"))
                reply: dict[str, Any] = {"pages": len(doc)}
            else:
                reply = read_page(doc, int(message["page"]))
        except Exception as exc:
            reply = {"error": f"{type(exc).__name__}: {exc}"}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
