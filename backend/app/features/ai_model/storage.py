"""Single-file GGUF imports. Staging and final names share a filesystem."""
from contextlib import contextmanager
import json
import os
from pathlib import Path, PureWindowsPath
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, RLock

from fastapi import HTTPException

CATALOG = RLock()
IMPORTS = BoundedSemaphore(2)
CHECKS = BoundedSemaphore(2)
INVALID = "Invalid or incomplete GGUF. Select a complete, single-file model."


def root() -> Path:
    return (Path(__file__).resolve().parents[3] / os.getenv("AI_MODELS_DIR", "models")).resolve()


def safe_filename(filename: str, *, nested: bool = False) -> str:
    parts = filename.split("/")
    if (not filename.lower().endswith(".gguf") or (not nested and len(parts) != 1)
            or "\\" in filename or ":" in filename or len(filename) > 255
            or any(not part or part.startswith(".") or part.endswith((" ", "."))
                   or PureWindowsPath(part).is_reserved()
                   or any(ord(char) < 32 for char in part) for part in parts)):
        raise HTTPException(400, "Choose a valid GGUF filename.")
    return filename


@contextmanager
def staging():
    if not IMPORTS.acquire(blocking=False):
        raise HTTPException(503, "Two model imports are already in progress.")
    try:
        base = root() / ".staging"
        if base.resolve() != base:
            raise OSError("Invalid staging directory")
        base.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=base, ignore_cleanup_errors=True) as directory:
            yield Path(directory)
    finally:
        IMPORTS.release()


def validate(path: Path) -> tuple[str | None, str | None]:
    if not CHECKS.acquire(blocking=False):
        raise ValueError("Model validation is busy. Try again shortly.")
    try:
        with path.open("rb") as file:
            if file.read(4) != b"GGUF":
                raise ValueError(INVALID)
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).with_name("gguf_worker.py")), str(path)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=45,
            env={**{k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP") if k in os.environ},
                 "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise ValueError(INVALID)
        name, quant = json.loads(result.stdout)
        return name, quant
    except subprocess.TimeoutExpired:
        raise ValueError("GGUF validation timed out.") from None
    finally:
        CHECKS.release()


def publish(db, row, source: Path, name: str, quant: str | None):
    """Use a fresh destination and roll back unpublished files on commit failure."""
    target = root() / str(row.id) / Path(row.filename).name
    target.parent.mkdir(exist_ok=False)
    try:
        size = source.stat().st_size
        source.rename(target)
        row.file_path = str(target)
        row.size_bytes = size
        row.status = "ready"
        row.error_message = None
        row.name = name
        row.quantization = quant
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        target.unlink(missing_ok=True)
        target.parent.rmdir()
        raise
