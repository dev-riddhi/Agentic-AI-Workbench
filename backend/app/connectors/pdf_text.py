"""Bound local PDF extraction separately from ordinary file tools."""
import json
import os
import subprocess
import sys
from threading import BoundedSemaphore
from time import monotonic

from app.connectors import local_notes as notes, pdf_worker as worker

BATCH_SECONDS = 15
WORKERS = BoundedSemaphore(2)
ERRORS = {
    worker.INVALID: "Could not read this PDF. Try exporting a new copy.",
    worker.ENCRYPTED: "Encrypted PDFs are unsupported. Select an unlocked copy.",
    worker.TOO_LARGE: "Select a PDF with at most 50 pages and 131,072 extracted characters.",
    worker.EMPTY: "No searchable text in this PDF. Scanned pages may need OCR.",
    worker.LIMITED: "PDF extraction unavailable or over budget. Try a smaller PDF.",
}


class Unavailable(notes.Unavailable):
    """Only fixed, user-facing messages cross the process boundary."""


def extract(raw: bytes, deadline: float) -> list[list[str]]:
    timeout = min(8, deadline - monotonic())
    if timeout <= 0:
        raise Unavailable(ERRORS[worker.LIMITED])
    if not WORKERS.acquire(blocking=False):
        raise Unavailable("PDF search is busy. Try again shortly.")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", worker.__file__, str(timeout)], input=raw, timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP") if k in os.environ},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise Unavailable(ERRORS.get(result.returncode, ERRORS[worker.LIMITED]))
        pages = json.loads(result.stdout)
        if not (isinstance(pages, list) and 1 <= len(pages) <= worker.MAX_PAGES
                and all(isinstance(page, str) for page in pages)
                and sum(map(len, pages)) <= worker.MAX_CHARS):
            raise Unavailable(ERRORS[worker.INVALID])
        return [page.splitlines() for page in pages]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise Unavailable(ERRORS[worker.LIMITED]) from None
    finally:
        WORKERS.release()
