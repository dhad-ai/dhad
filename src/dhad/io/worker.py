"""Read PDF pages in a separate process, so a slow or hostile page can be abandoned.

Protocol (one JSON object per line, ASCII): the parent sends
``{"path": ..., "password": ...}``; the worker answers ``{"pages": n}`` or
``{"error": ...}``. Then for each ``{"page": i, "glyphs": bool, "max_chars": n}``
it answers the page data from ``dhad.io.pdf.read_page`` or ``{"error": ...}``.

Safety:
* The worker is started with ``-c`` code that removes the working directory from
  ``sys.path`` before importing anything else, so a ``json.py`` or ``dhad/`` in
  the caller's working directory is never imported (``-m`` would import it).
* Replies go to a private duplicate of the original stdout; file descriptor 1 is
  pointed at stderr (discarded), so stray output from libraries cannot corrupt
  the protocol.
* A subprocess, not multiprocessing: callers need no ``__main__`` guard.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import subprocess
import sys
import threading
from typing import Any

from dhad.errors import InputError

__all__ = ["PageReader", "main"]

# With -c, '' (the working directory) is sys.path[0]; PYTHONPATH may add '.' too.
# Remove every entry that resolves to the working directory (compared after
# resolving links and, on Windows, letter case), and only those (with
# -P or PYTHONSAFEPATH, sys.path[0] is a real entry). os and sys are already
# loaded by the interpreter's startup, so nothing is imported from the directory.
_BOOTSTRAP = (
    "import os, sys; same = lambda p: os.path.normcase(os.path.realpath(p)); "
    "cwd = same(os.getcwd()); "
    "sys.path[:] = [p for p in sys.path if p and same(p) != cwd]; "
    "from dhad.io.worker import main; raise SystemExit(main())"
)
MAX_REPLY_BYTES = 256 * 1024 * 1024  # a reply larger than this is treated as a failure


class PageReader:
    """Parent side: one worker process, restarted after a timeout or crash."""

    #: The worker command; tests replace it with deliberately slow or broken ones.
    command: tuple[str, ...] = (sys.executable, "-c", _BOOTSTRAP)

    def __init__(self, path: str, password: str | None, open_timeout: float = 60.0) -> None:
        self.path, self.password, self.open_timeout = path, password, open_timeout
        self._proc: subprocess.Popen[str] | None = None
        self._pump_thread: threading.Thread | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()
        self.page_count = self._start(open_timeout)

    def _start(self, open_timeout: float) -> int:
        try:
            self._lines = queue.Queue()
            self._proc = subprocess.Popen(  # noqa: S603  (fixed argv: this interpreter, our code)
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
            reply = self._request({"path": self.path, "password": self.password}, open_timeout)
        except BaseException:
            self.close()
            raise
        if reply is None or "error" in reply or "pages" not in reply:
            self.close()
            reason = (reply or {}).get("error") or (reply or {}).get("crashed") or "no answer"
            reason = str(reason)
            prefix = "could not open PDF: "
            raise InputError(reason if reason.startswith(prefix) else prefix + reason)
        return int(reply["pages"])

    @staticmethod
    def _pump(proc: subprocess.Popen[str], lines: queue.Queue[str | None]) -> None:
        stdout = proc.stdout
        if stdout is None:  # pragma: no cover - always set by Popen above
            lines.put(None)
            return
        while True:
            line = stdout.readline(MAX_REPLY_BYTES + 1)
            if not line or len(line) > MAX_REPLY_BYTES:
                break
            lines.put(line)
        lines.put(None)

    def _request(self, message: dict[str, Any], timeout: float) -> dict[str, Any] | None:
        """The reply; ``None`` on timeout; ``{"crashed": ...}`` if the worker failed."""
        proc = self._proc
        if proc is None or proc.stdin is None:
            return {"crashed": "no worker"}
        try:
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
        except OSError:
            return {"crashed": "the worker stopped"}
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            return None
        if line is None:
            return {"crashed": "the worker stopped or sent too much data"}
        try:
            reply = json.loads(line)
        except ValueError:
            return {"crashed": "the worker sent an unreadable reply"}
        return reply if isinstance(reply, dict) else {"crashed": "unexpected reply"}

    def read(
        self,
        index: int,
        timeout: float,
        *,
        glyphs: bool,
        max_chars: int,
        restart_within: float | None = None,
    ) -> dict[str, Any]:
        """Page data, or ``{"timed_out": True}`` / ``{"error": ...}``.

        After a timeout or crash the worker is restarted, waiting at most
        ``restart_within`` seconds (default: ``open_timeout``; zero or less: no
        restart, as the caller will read no more pages). If the restart fails,
        the result also has ``"restart_failed"``.
        """
        reply = self._request({"page": index, "glyphs": glyphs, "max_chars": max_chars}, timeout)
        if reply is not None and "crashed" not in reply:
            return reply
        self.close()
        restart_error = ""
        wait = (
            self.open_timeout if restart_within is None else min(self.open_timeout, restart_within)
        )
        if wait > 0:
            try:
                self._start(wait)  # a fresh worker for the next page
            except (InputError, OSError) as exc:
                restart_error = str(exc)
        result: dict[str, Any] = (
            {"timed_out": True}
            if reply is None
            else {"error": f"worker failed: {reply['crashed']}"}
        )
        if restart_error:
            result["restart_failed"] = restart_error
        return result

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
    # Private channel for replies; anything else written to stdout goes to stderr.
    reply_channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    sys.stdout = sys.stderr

    from dhad.io.pdf import open_pdf, read_page

    doc = None
    for line in sys.stdin:
        try:
            message = json.loads(line)
            if "path" in message:
                doc = open_pdf(message["path"], message.get("password"))
                reply: dict[str, Any] = {"pages": len(doc)}
            else:
                reply = read_page(
                    doc,
                    int(message["page"]),
                    with_glyphs=bool(message.get("glyphs")),
                    max_chars=int(message.get("max_chars", 100_000)),
                )
        except InputError as exc:  # already a message for the user
            reply = {"error": str(exc)}
        except Exception as exc:  # reported to the parent, which decides
            reply = {"error": f"{type(exc).__name__}: {exc}"}
        reply_channel.write(json.dumps(reply) + "\n")
        reply_channel.flush()
    return 0
