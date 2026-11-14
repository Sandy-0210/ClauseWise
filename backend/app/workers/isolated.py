"""
Run text extraction (step 4.2) in a separate, short-lived child process.

Why? Extraction reads files uploaded by strangers. A damaged or hostile PDF can make pypdf loop
forever inside one page, or crash pdfium (C code). Inside the worker that would hang or kill the
worker itself, and Python cannot interrupt a function that is stuck. A child process can simply be
killed. So the worker:
1. starts a child that runs extract_pdf() and sends the result back through a pipe,
2. waits, calling `on_wait()` every `wait_seconds` (the worker's heartbeat; returning False means
   "the job was cancelled, stop"),
3. kills the child if it runs past EXTRACT_TIMEOUT_SECONDS (+ a margin) or the job is cancelled.

"spawn" starts a fresh Python interpreter (no copied database connections or locks), the safe
choice on macOS and Linux alike. It costs ~0.3 s per document.
"""

from __future__ import annotations

import multiprocessing as mp
import time
from collections.abc import Callable
from multiprocessing.connection import Connection
from pathlib import Path

from app.core.config import Settings
from app.processing.extract import ExtractionError, ExtractionResult, extract_pdf

MARGIN_SECONDS = 30  # the child checks the deadline itself between pages; this is the hard backstop


class JobCancelled(Exception):
    """The job disappeared or was taken over while we worked (e.g. the document was deleted)."""


class ExtractorCrashed(Exception):
    """The child process died without an answer (killed by the OS, crashed in C code…). Worth a retry."""


def _child(path: str, settings: Settings, conn: Connection) -> None:
    """Runs in the child process. Sends exactly one message: ok / error / crash."""
    try:
        conn.send(("ok", extract_pdf(Path(path), settings)))
    except ExtractionError as exc:
        conn.send(("error", exc.code, exc.message))
    except Exception as exc:  # anything else is reported to the worker as a crash, with the reason
        conn.send(("crash", f"{type(exc).__name__}: {exc}"))
    finally:
        conn.close()


def extract_isolated(
    path: Path,
    settings: Settings,
    *,
    on_wait: Callable[[], bool] = lambda: True,
    wait_seconds: float = 10,
    target: Callable[[str, Settings, Connection], None] = _child,
) -> ExtractionResult:
    ctx = mp.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    process = ctx.Process(target=target, args=(str(path), settings, sender), daemon=True, name="clausewise-extract")
    process.start()
    sender.close()  # only the child writes; closing our copy lets recv() notice when the child dies
    deadline = time.monotonic() + settings.extract_timeout_seconds + MARGIN_SECONDS
    try:
        while True:
            if receiver.poll(min(wait_seconds, max(0.0, deadline - time.monotonic()))):
                try:
                    message = receiver.recv()
                except EOFError:  # the child exited without sending anything
                    process.join(5)
                    raise ExtractorCrashed(f"The extraction process stopped unexpectedly (exit code {process.exitcode}).") from None
                break
            if not process.is_alive() and not receiver.poll(0):
                raise ExtractorCrashed(f"The extraction process stopped unexpectedly (exit code {process.exitcode}).")
            if time.monotonic() >= deadline:
                raise ExtractionError("EXTRACT_TIMEOUT", f"Reading this PDF took longer than {settings.extract_timeout_seconds} s.")
            if not on_wait():
                raise JobCancelled("The job was cancelled while the PDF was being read.")
    finally:
        if process.is_alive():
            process.kill()
        process.join(5)
        receiver.close()
    kind, *details = message
    if kind == "ok":
        return details[0]
    if kind == "error":
        raise ExtractionError(*details)
    raise ExtractorCrashed(details[0])
