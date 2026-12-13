"""One PDF per process. Only bytes go in and a bounded JSON array of page text comes out."""
import io
import json
import os
import sys

MAX_BYTES = 4 * 1024 * 1024
MAX_PAGES = 50
MAX_CHARS = 128 * 1024
MEMORY = 256 * 1024 * 1024
INVALID, ENCRYPTED, TOO_LARGE, EMPTY, LIMITED = range(10, 15)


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


def main():
    try:
        limit_memory()
        from pypdf import PdfReader
    except Exception:
        return LIMITED
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES or not raw.startswith(b"%PDF-"):
            return INVALID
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
        if not any(pages):
            return EMPTY
        sys.stdout.buffer.write(json.dumps(pages, ensure_ascii=False).encode("utf-8"))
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
