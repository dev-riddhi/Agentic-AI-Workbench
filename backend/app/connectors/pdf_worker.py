"""Isolated document extraction. Only file bytes and bounded page text cross the boundary."""
import io
import json
import os
import sys
import subprocess
from zipfile import ZipFile

MAX_BYTES = 4 * 1024 * 1024
MAX_PAGES = 50
MAX_CHARS = 128 * 1024
MEMORY = 256 * 1024 * 1024
INVALID, ENCRYPTED, TOO_LARGE, EMPTY, LIMITED, OCR_FAILED = range(10, 16)
MAX_OCR_PAGES = 4


def limit_memory():
    if os.name == "posix":
        import resource
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        limit = MEMORY if hard == resource.RLIM_INFINITY else min(MEMORY, hard)
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        return

    # Place only this short-lived Windows worker in a process-memory-limited job.
    import ctypes as c
    from ctypes import wintypes as w

    class BasicLimits(c.Structure):
        _fields_ = [
            ("process_time", c.c_longlong), ("job_time", c.c_longlong), ("flags", w.DWORD),
            ("min_set", c.c_size_t), ("max_set", c.c_size_t), ("active", w.DWORD),
            ("affinity", c.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD),
        ]

    class ExtendedLimits(c.Structure):
        _fields_ = [
            ("basic", BasicLimits), ("io", c.c_uint64 * 6), ("memory", c.c_size_t),
            ("job_memory", c.c_size_t), ("peak", c.c_size_t), ("job_peak", c.c_size_t),
        ]

    kernel = c.WinDLL("kernel32")
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    limits = ExtendedLimits()
    limits.basic.flags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    limits.memory = MEMORY
    job = kernel.CreateJobObjectW(None, None)
    if not (job and kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits))
            and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())):
        raise OSError
    # Keep the job handle open for the lifetime of the worker.


def docx_text(raw: bytes):
    """Read only the main Word XML part. Never resolve relationships or unpack paths."""
    from defusedxml.ElementTree import fromstring

    with ZipFile(io.BytesIO(raw)) as archive:
        if len(archive.infolist()) > 512 or archive.namelist().count("word/document.xml") != 1:
            return INVALID
        info = archive.getinfo("word/document.xml")
        if info.file_size > MAX_BYTES:
            return TOO_LARGE
        with archive.open(info) as stream:
            part = stream.read(MAX_BYTES + 1)
        if len(part) > MAX_BYTES:
            return TOO_LARGE
    root = fromstring(part, forbid_dtd=True)
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    body = root.find(w + "body")
    if root.tag != w + "document" or body is None:
        return INVALID

    def runs(node):
        for child in node:
            if child.tag == w + "r":
                yield child
            elif child.tag == w + "hyperlink":
                yield from child.findall(w + "r")

    def paragraph(node):
        pieces = []
        for run in runs(node):
            if run.find(w + "rPr/" + w + "vanish") is not None:
                continue
            for child in run:
                if child.tag == w + "t":
                    pieces.append(child.text or "")
                elif child.tag in (w + "br", w + "tab", w + "cr"):
                    pieces.append(" ")
        return " ".join("".join(pieces).split())

    lines = []
    for block in body:
        if block.tag == w + "p":
            lines.append(paragraph(block))
        elif block.tag == w + "tbl":
            for row in block.findall(w + "tr"):
                cells = [" ".join(paragraph(p) for p in cell.findall(w + "p")).strip()
                         for cell in row.findall(w + "tc")]
                if any(cells):
                    lines.append(" | ".join(cells))
    text = "\n".join(filter(None, lines))
    if len(text) > MAX_CHARS:
        return TOO_LARGE
    return [text] if text else EMPTY


def recognize(raw: bytes, pages: list[str]):
    """Rasterize only pages lacking text. The executable is selected by the host."""
    import pypdfium2 as pdfium

    missing = [i for i, page in enumerate(pages) if not page]
    if len(missing) > MAX_OCR_PAGES:
        return OCR_FAILED
    recognized = []
    with pdfium.PdfDocument(raw) as document:
        if len(document) != len(pages):
            return INVALID
        for i in missing:
            page = document[i]
            width, height = page.get_size()
            if min(width, height) <= 0:
                return INVALID
            bitmap = page.render(scale=min(2.5, 2100 / max(width, height)), grayscale=True)
            image = io.BytesIO()
            bitmap.to_pil().save(image, format="PNG")
            bitmap.close()
            page.close()
            result = subprocess.run(
                [os.environ["WORKBENCH_TESSERACT"], "stdin", "stdout", "-l", "eng"],
                input=image.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=4, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode:
                return OCR_FAILED
            text = result.stdout.decode("utf-8").strip()
            if text:
                pages[i] = text
                recognized.append(i + 1)
                if sum(map(len, pages)) > MAX_CHARS:
                    return TOO_LARGE
    if not any(pages):
        return EMPTY
    return {"pages": pages, "recognized": recognized}


def parse(raw, mode):
    if len(raw) > MAX_BYTES:
        return TOO_LARGE
    if mode == "docx":
        return docx_text(raw)
    if not raw.startswith(b"%PDF-"):
        return INVALID
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted:
        return ENCRYPTED
    if len(reader.pages) > MAX_PAGES:
        return TOO_LARGE
    pages = []
    remaining = MAX_CHARS
    for page in reader.pages:
        text = page.extract_text()
        remaining -= len(text)
        if remaining < 0 or len(pages) >= MAX_PAGES:
            return TOO_LARGE
        pages.append(text if text.strip() else "")
    if mode == "ocr":
        try:
            return recognize(raw, pages)
        except Exception:
            return OCR_FAILED
    return pages if any(pages) else EMPTY


def main():
    try:
        limit_memory()
    except Exception:
        return LIMITED
    try:
        output = parse(sys.stdin.buffer.read(MAX_BYTES + 1), sys.argv[2])
        if isinstance(output, int):
            return output
        sys.stdout.buffer.write(json.dumps(output, ensure_ascii=False).encode("utf-8"))
        return 0
    except (MemoryError, RecursionError):
        return LIMITED
    except Exception:
        return INVALID


if __name__ == "__main__":
    if os.name == "nt":
        # A Windows venv launcher may outlive its parent or be killed before the interpreter.
        from threading import Timer
        watchdog = Timer(float(sys.argv[1]), os._exit, args=(LIMITED,))
        watchdog.daemon = True
        watchdog.start()
    sys.exit(main())
