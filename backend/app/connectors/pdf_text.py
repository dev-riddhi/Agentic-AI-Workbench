"""Bound local PDF and DOCX extraction separately from ordinary file tools."""
import json
import os
import subprocess
import sys
from pathlib import Path
from threading import BoundedSemaphore
from time import monotonic

from app.connectors import local_notes as notes, pdf_worker as worker

BATCH_SECONDS = 15
WORKERS = BoundedSemaphore(2)
DOCX_ERRORS = {
    worker.INVALID: "Could not read this DOCX. Try exporting a new copy.",
    worker.EMPTY: "No searchable paragraphs or tables in this DOCX.",
    worker.TOO_LARGE: "DOCX exceeds 4 MiB of body XML or 131,072 extracted characters.",
    worker.LIMITED: "DOCX extraction unavailable or over budget.",
}
ERRORS = {
    worker.OCR_FAILED: "Local OCR failed. Check English language data and select at most four image-only pages per PDF.",
    worker.INVALID: "Could not read this PDF. Try exporting a new copy.",
    worker.ENCRYPTED: "Encrypted PDFs are unsupported. Select an unlocked copy.",
    worker.TOO_LARGE: "Select a PDF with at most 50 pages and 131,072 extracted characters.",
    worker.EMPTY: "No searchable text in this PDF. Scanned pages may need OCR.",
    worker.LIMITED: "PDF extraction unavailable or over budget. Try a smaller PDF.",
}


class Unavailable(notes.Unavailable):
    """Only fixed, user-facing messages cross the process boundary."""


def extract(raw: bytes, deadline: float) -> list[list[str]]:
    return parse(raw, deadline, "pdf")[0]


def ocr_available() -> bool:
    executable = Path(os.getenv("WORKBENCH_TESSERACT", ""))
    return executable.is_absolute() and executable.is_file() and os.access(executable, os.X_OK)


def parse(raw: bytes, deadline: float, mode: str) -> tuple[list[list[str]], list[int]]:
    errors = DOCX_ERRORS if mode == "docx" else ERRORS
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP") if k in os.environ}
    if mode == "ocr":
        if not ocr_available():
            raise Unavailable("Local OCR unavailable. Configure WORKBENCH_TESSERACT on this host.")
        env.update(WORKBENCH_TESSERACT=os.environ["WORKBENCH_TESSERACT"], OMP_THREAD_LIMIT="1")
        if "TESSDATA_PREFIX" in os.environ:
            env["TESSDATA_PREFIX"] = os.environ["TESSDATA_PREFIX"]
    timeout = min(12 if mode == "ocr" else 8, deadline - monotonic())
    if timeout <= 0:
        raise Unavailable(errors[worker.LIMITED])
    if not WORKERS.acquire(blocking=False):
        raise Unavailable("Document search is busy. Try again shortly.")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", worker.__file__, str(timeout), mode], input=raw, timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise Unavailable(errors.get(result.returncode, errors[worker.LIMITED]))
        payload = json.loads(result.stdout)
        pages = payload.get("pages") if isinstance(payload, dict) else payload
        recognized = payload.get("recognized") if isinstance(payload, dict) else []
        if not (isinstance(pages, list) and 1 <= len(pages) <= worker.MAX_PAGES
                and isinstance(recognized, list)
                and all(type(p) is int and 1 <= p <= len(pages) for p in recognized)
                and all(isinstance(page, str) for page in pages)
                and sum(map(len, pages)) <= worker.MAX_CHARS):
            raise Unavailable(errors[worker.INVALID])
        return [page.splitlines() for page in pages], recognized
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise Unavailable(errors[worker.LIMITED]) from None
    finally:
        WORKERS.release()
