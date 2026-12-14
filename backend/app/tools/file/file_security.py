"""Resolve file-tool paths against the active account and execution."""

import os
from pathlib import Path
from uuid import UUID


def _get_backend_dir() -> Path:
    return Path(__file__).resolve().parents[3]


def _context() -> dict:
    from app.runtime.agent_runtime import current_execution_context

    ctx = current_execution_context.get() or {}
    if "pending_outputs" in ctx or ctx.get("execution_id") is not None:
        if not ctx.get("owner_id") or not ctx.get("execution_id"):
            raise PermissionError("Missing workspace identity")
    return ctx


def checked_path(root: Path, path: Path) -> Path:
    """Require a direct path inside root, including for files yet to be created."""
    if not path.is_relative_to(root) or ".." in path.parts:
        raise PermissionError("File is outside the workspace.")
    if os.name == "nt" and (os.path.isreserved(path) if hasattr(os.path, "isreserved") else path.is_reserved()):
        raise PermissionError("Reserved file path.")
    if path.resolve() != path or (path.is_file() and path.stat().st_nlink > 1):
        raise PermissionError("Workspace files must not be redirected.")
    return path


def get_upload_dir(owner_id: UUID | None = None) -> Path:
    """Uploaded documents remain account-scoped."""
    root = (_get_backend_dir() / (os.getenv("UPLOAD_DIR") or "uploads")).resolve()
    owner_id = owner_id or _context().get("owner_id")
    path = checked_path(root, root / str(UUID(str(owner_id)))) if owner_id else root
    path.mkdir(parents=True, exist_ok=True)
    return path


def output_root() -> Path:
    root = _get_backend_dir() / "outputs"
    return checked_path(root, root)


def get_outputs_dir() -> Path:
    """Use the process root only for standalone calls outside an agent run."""
    ctx = _context()
    root = output_root()
    path = root
    if ctx.get("owner_id"):
        path /= str(UUID(str(ctx["owner_id"])))
    if ctx.get("execution_id"):
        path = path / "runs" / str(UUID(str(ctx["execution_id"])))
    checked_path(root, path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _normalize(user_path: str | Path | None) -> str:
    raw = str(user_path or "").strip().replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]
    return raw


def output_path_in(root: Path, user_path: str | Path | None, default_to_root: bool = False) -> Path:
    """Interpret historical prefixes relative to an explicitly supplied root."""
    raw = _normalize(user_path)
    if raw in ("", "."):
        if default_to_root:
            return root
        raise ValueError("File path cannot be empty.")
    if raw.startswith("uploads/outputs/"):
        raw = raw.removeprefix("uploads/")
    elif raw.startswith("uploads/"):
        raise PermissionError("Cannot write to uploads.")
    return checked_path(root, root / raw.removeprefix("outputs/"))


def resolve_output_path(user_path: str | Path | None, default_to_root: bool = False) -> Path:
    return output_path_in(get_outputs_dir(), user_path, default_to_root)


def resolve_safe_path(user_path: str | Path | None, default_to_root: bool = False) -> Path:
    """Read the current run's files or the account's uploads."""
    raw = _normalize(user_path)
    if raw in ("", "."):
        if default_to_root:
            return get_upload_dir()
        raise ValueError("File path cannot be empty.")
    if raw.startswith(("outputs/", "uploads/outputs/")):
        return resolve_output_path(raw)

    uploads = get_upload_dir()
    if raw == "uploads":
        return uploads
    if raw.startswith("uploads/"):
        return checked_path(uploads, uploads / raw.removeprefix("uploads/"))

    outputs = get_outputs_dir()
    path = Path(raw)
    if path.is_absolute():
        return checked_path(uploads if path.is_relative_to(uploads) else outputs, path)
    # Prefer the file this run just wrote. Explicit uploads/ always selects the input.
    candidate = checked_path(outputs, outputs / path)
    return candidate if candidate.exists() else checked_path(uploads, uploads / path)
