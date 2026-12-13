"""File Security & Sandbox Utility for Tools.

Restricts file operations performed by agent tools:
- Read operations can execute across permitted folders (uploads, outputs).
- Destructive/write operations (create, edit, delete, rename) are strictly constrained to the backend/outputs folder.
"""

import os
from uuid import UUID
from pathlib import Path


def _get_backend_dir() -> Path:
    """Safely locates the backend root directory."""
    current = Path(__file__).resolve().parent
    for p in [current, *current.parents]:
        if (p / "outputs").exists() or ((p / "app").exists() and (p / "main.py").exists()):
            return p
    return Path(__file__).resolve().parents[3]


def _owner_directory(root: Path, owner_id: UUID | None = None) -> Path:
    from app.runtime.agent_runtime import current_execution_context

    owner_id = owner_id or (current_execution_context.get() or {}).get("owner_id")
    if owner_id is None:
        return root
    path = root / str(UUID(str(owner_id)))
    if path.resolve() != path:
        raise PermissionError("Workspace directory must not be redirected")
    return path


def get_upload_dir(owner_id: UUID | None = None) -> Path:
    """Retrieves and creates the canonical uploads directory path."""
    env_dir = os.getenv("UPLOAD_DIR")
    if env_dir:
        p = Path(env_dir)
        if not p.is_absolute():
            backend_dir = _get_backend_dir()
            upload_dir = (backend_dir / p).resolve()
        else:
            upload_dir = p.resolve()
    else:
        backend_dir = _get_backend_dir()
        upload_dir = (backend_dir / "uploads").resolve()

    upload_dir = _owner_directory(upload_dir, owner_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def get_outputs_dir() -> Path:
    """Retrieves and creates the canonical backend/outputs directory path."""
    backend_dir = _get_backend_dir()
    outputs_dir = (backend_dir / "outputs").resolve()
    outputs_dir = _owner_directory(outputs_dir)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    return outputs_dir


def resolve_output_path(
    user_path: str | Path | None,
    default_to_root: bool = False,
) -> Path:
    """Resolves a user/agent provided path strictly within the backend/outputs directory.

    Ensures all writes, creations, edits, and deletions are strictly confined to backend/outputs.

    Args:
        user_path: Target filename or relative path inside backend/outputs.
        default_to_root: If True, empty paths default to outputs root.

    Returns:
        Path: Canonical resolved Path inside the backend/outputs directory.

    Raises:
        ValueError: If path is empty and default_to_root is False.
        PermissionError: If path attempts path traversal or points outside backend/outputs.
    """
    outputs_dir = get_outputs_dir()

    if not user_path or str(user_path).strip() in ("", "."):
        if default_to_root:
            return outputs_dir
        raise ValueError("File path cannot be empty.")

    raw = str(user_path).strip().replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]

    # Normalize leading prefixes for outputs
    if raw.startswith("outputs/"):
        raw = raw[len("outputs/") :]
    elif raw.startswith("uploads/outputs/"):
        raw = raw[len("uploads/outputs/") :]
    elif raw.startswith("uploads/"):
        raise PermissionError(
            f"Access denied: Operation cannot target the uploads directory ('{user_path}'). Writes and mutations are strictly restricted to the outputs folder."
        )

    p = Path(raw)
    if p.is_absolute():
        resolved = p.resolve()
    else:
        resolved = (outputs_dir / p).resolve()

    norm_resolved = Path(os.path.normcase(str(resolved)))
    norm_outputs = Path(os.path.normcase(str(outputs_dir)))

    # Strict containment check in outputs directory
    if not (norm_resolved == norm_outputs or norm_resolved.is_relative_to(norm_outputs)):
        raise PermissionError(
            f"Access denied: Operation is strictly restricted to the outputs folder. Target '{user_path}' is outside permitted outputs directory ({outputs_dir})."
        )

    return resolved


def resolve_safe_path(
    user_path: str | Path | None,
    default_to_root: bool = False,
) -> Path:
    """Resolves a path for reading and inspection tools.

    Permits reading from the uploads directory as well as the outputs directory.

    Args:
        user_path: Relative or absolute path provided to a tool.
        default_to_root: If True, empty paths default to the uploads root.

    Returns:
        Path: Canonical resolved Path.

    Raises:
        ValueError: If path is empty and default_to_root is False.
        PermissionError: If path points outside permitted workspaces.
    """
    upload_dir = get_upload_dir()
    outputs_dir = get_outputs_dir()

    if not user_path or str(user_path).strip() in ("", "."):
        if default_to_root:
            return upload_dir
        raise ValueError("File path cannot be empty.")

    raw = str(user_path).strip().replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]

    if raw.startswith(("outputs/", "uploads/outputs/")):
        return resolve_output_path(raw)

    if raw == "uploads":
        return upload_dir
    relative = Path(raw.removeprefix("uploads/"))
    path = (upload_dir / relative).resolve()
    if not (path.is_relative_to(upload_dir) or path.is_relative_to(outputs_dir)):
        raise PermissionError("File is outside the workspace.")

    if not relative.is_absolute() and not path.exists():
        candidate = (outputs_dir / relative).resolve()
        if candidate.is_relative_to(outputs_dir) and candidate.exists():
            return candidate
    return path
