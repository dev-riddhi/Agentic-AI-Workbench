import logging
from pathlib import Path
import re
import shutil
from typing import Any
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, HTTPException, UploadFile, status
from huggingface_hub import hf_hub_download
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.features.ai_model import model
from app.features.ai_model.schemas import AIModelDownloadRequest
from database import database
from app import network
from app.features.ai_model import storage
from database.models import AIModel

# In-memory store for active Hugging Face download progress: model_id_str -> dict
ACTIVE_DOWNLOADS: dict[str, dict[str, Any]] = {}


def make_progress_tracker(model_id_str: str):
    from tqdm.auto import tqdm

    class DownloadProgressTracker(tqdm):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if model_id_str in ACTIVE_DOWNLOADS:
                ACTIVE_DOWNLOADS[model_id_str]["total_bytes"] = self.total or 0

        def update(self, n=1):
            super().update(n)
            if model_id_str in ACTIVE_DOWNLOADS:
                rec = ACTIVE_DOWNLOADS[model_id_str]
                rec["downloaded_bytes"] = self.n
                if self.total and self.total > 0:
                    rec["total_bytes"] = self.total
                    rec["percent"] = round((self.n * 100) / self.total, 1)
                rate = self.format_dict.get("rate")
                if rate:
                    if rate >= 1024 * 1024:
                        rec["speed"] = f"{rate / (1024 * 1024):.1f} MB/s"
                    elif rate >= 1024:
                        rec["speed"] = f"{rate / 1024:.1f} KB/s"
                    else:
                        rec["speed"] = f"{rate:.0f} B/s"

    return DownloadProgressTracker


def normalize_repo_id(repo_id: str) -> tuple[str, str | None]:
    clean = repo_id.strip()
    for prefix in ("https://huggingface.co/", "http://huggingface.co/"):
        if clean.startswith(prefix):
            clean = clean[len(prefix):]
    clean = clean.strip("/")
    parts = clean.split("/")
    if len(parts) >= 2:
        extracted = f"{parts[0]}/{parts[1]}"
        if len(parts) >= 5 and parts[2] in ("blob", "resolve") and parts[-1].lower().endswith(".gguf"):
            return extracted, parts[-1]
        return extracted, None
    return clean, None


def resolve_repo_gguf_file(repo_id: str) -> str:
    network.require_connected()
    try:
        from huggingface_hub import list_repo_files
        files = list_repo_files(repo_id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Could not list model files. Check repository access.",
        )
    gguf_files = [f for f in files if f.lower().endswith(".gguf")]
    if not gguf_files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No .gguf model files found in Hugging Face repository '{repo_id}'",
        )
    preferred_quants = ["q4_k_m", "q4_0", "q5_k_m", "q4_k_s", "q5_0", "q8_0"]
    for pref in preferred_quants:
        for gf in gguf_files:
            if pref in gf.lower():
                return gf
    return gguf_files[0]


def extract_gguf_metadata(file_path: Path, filename: str) -> tuple[str, str | None]:
    name, quant = storage.validate(file_path)
    name = name or Path(filename).stem
    quant = quant or extract_quantization(filename)
    if quant and quant not in name.upper():
        name = f"{name} ({quant})"
    return name, quant


def extract_quantization(filename: str) -> str | None:
    match = re.search(r"(?i)\b(q[0-9]_[a-z0-9_]+|f16|f32|bf16)\b", filename)
    return match.group(1).upper() if match else None


def execute_hf_download(model_id: UUID, repo_id: str, filename: str) -> None:
    key = str(model_id)
    try:
        network.require_connected()
        storage.safe_filename(filename, nested=True)
        with storage.staging() as stage:
            source = Path(hf_hub_download(
                repo_id=repo_id, filename=filename, local_dir=str(stage),
                tqdm_class=make_progress_tracker(key),
            ))
            if source.resolve() != stage / filename or source.resolve() != source:
                raise ValueError("Unexpected model location")
            ACTIVE_DOWNLOADS[key]["status"] = "extracting_metadata"
            name, quant = extract_gguf_metadata(source, filename)
            with storage.CATALOG, database.SessionLocal() as db:
                row = db.get(AIModel, model_id)
                if row and row.status == "downloading":
                    storage.publish(db, row, source, name, quant)
    except Exception as exc:
        message = ("Model validation failed. Select a complete, single-file GGUF."
                   if isinstance(exc, ValueError) else "Model download failed. Check access and storage.")
        logger.warning("Import failed for model %s (%s)", model_id, type(exc).__name__)
        with storage.CATALOG, database.SessionLocal() as db:
            row = db.get(AIModel, model_id)
            if row and row.status == "downloading":
                model.update_ai_model_status(db, row, "failed", error_message=message)
    finally:
        ACTIVE_DOWNLOADS.pop(key, None)


def download_ai_model_controller(
    db: Session,
    download_req: AIModelDownloadRequest,
    background_tasks: BackgroundTasks | None = None,
    run_in_background: bool = True,
) -> AIModel:
    network.require_connected()
    norm_repo, extracted_filename = normalize_repo_id(download_req.repo_id)
    filename = (download_req.filename.strip() if download_req.filename and download_req.filename.strip() else None) or extracted_filename

    if not re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", norm_repo):
        raise HTTPException(400, "Use a Hugging Face owner/repository ID.")
    filename = storage.safe_filename(filename or resolve_repo_gguf_file(norm_repo), nested=True)
    with storage.CATALOG:
        row = model.get_ai_model_by_repo_and_file(db, norm_repo, filename)
        if row and row.status in ("ready", "downloading"):
            return row
        if not row:
            row = AIModel(id=uuid4(), repo_id=norm_repo, filename=filename,
                          name=download_req.name or filename, quantization=download_req.quantization)
        row.status = "downloading"
        row.error_message = None
        row.file_path = str(storage.root() / str(row.id) / Path(filename).name)
        db.add(row)
        db.commit()
        key = str(row.id)
        ACTIVE_DOWNLOADS[key] = dict(model_id=key, repo_id=norm_repo, filename=filename,
                                     status="downloading", downloaded_bytes=0, total_bytes=0,
                                     percent=0.0, speed=None, error=None)
    if run_in_background and background_tasks is not None:
        background_tasks.add_task(execute_hf_download, row.id, norm_repo, filename)
    else:
        execute_hf_download(row.id, norm_repo, filename)
        db.refresh(row)
    return row


def get_download_progress_controller(db: Session, model_id: UUID) -> dict[str, Any]:
    model_id_str = str(model_id)
    if model_id_str in ACTIVE_DOWNLOADS:
        return ACTIVE_DOWNLOADS[model_id_str]

    ai_model = model.get_ai_model_by_id(db, model_id)
    if not ai_model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AI Model not found",
        )

    return {
        "model_id": model_id_str,
        "repo_id": ai_model.repo_id,
        "filename": ai_model.filename,
        "name": ai_model.name,
        "quantization": ai_model.quantization,
        "status": ai_model.status,
        "downloaded_bytes": ai_model.size_bytes or 0,
        "total_bytes": ai_model.size_bytes or 0,
        "percent": 100.0 if ai_model.status == "ready" else 0.0,
        "speed": None,
        "error": ai_model.error_message,
    }


def get_ai_models_controller(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> list[AIModel]:
    return model.get_ai_models(db=db, skip=skip, limit=limit)


def get_ai_model_by_id_controller(db: Session, model_id: UUID) -> AIModel:
    ai_model = model.get_ai_model_by_id(db=db, model_id=model_id)
    if not ai_model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AI Model not found",
        )
    return ai_model


def delete_ai_model_controller(db: Session, model_id: UUID) -> None:
    with storage.CATALOG:
        row = get_ai_model_by_id_controller(db, model_id)
        if row.status == "downloading":
            raise HTTPException(409, "Wait for the model download to finish.")
        path = Path(__file__).resolve().parents[3] / row.file_path
        if row.status == "ready" and path.is_file():
            if (not path.is_relative_to(storage.root()) or path.resolve() != path
                    or path.suffix.lower() != ".gguf"):
                raise HTTPException(409, "Model file is outside managed storage.")
            try:
                path.unlink()
            except OSError:
                raise HTTPException(409, "Could not delete this model. Stop it first.") from None
        model.delete_ai_model(db=db, model=row)


def upload_ai_model_controller(
    db: Session,
    file: UploadFile,
    name: str | None = None,
    quantization: str | None = None,
    repo_id: str = "local-upload",
) -> AIModel:
    try:
        filename = storage.safe_filename(file.filename or "")
        with storage.staging() as stage:
            source = stage / filename
            with source.open("xb") as buffer:
                shutil.copyfileobj(file.file, buffer, length=1024 * 1024)
            friendly, quant = extract_gguf_metadata(source, filename)
            with storage.CATALOG:
                if model.get_ai_model_by_repo_and_file(db, repo_id, filename):
                    raise HTTPException(409, "This filename is installed. Choose a different name.")
                row = AIModel(id=uuid4(), repo_id=repo_id, filename=filename)
                storage.publish(db, row, source, (name or "").strip() or friendly,
                                (quantization or "").strip().upper() or quant)
                return row
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except OSError:
        raise HTTPException(507, "Could not store this model. Check available disk space.") from None
    finally:
        file.file.close()


def check_llama_server_and_get_models(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> dict:
    backend_dir = Path(__file__).resolve().parents[3]
    primary_server_exe = backend_dir / "llama.cpp" / "bin" / "Release" / "llama-server.exe"

    candidate_paths = [
        primary_server_exe,
        backend_dir / "llama.cpp" / "build" / "bin" / "Release" / "llama-server.exe",
        backend_dir / "llama.cpp" / "build" / "bin" / "llama-server.exe",
        backend_dir / "llama.cpp" / "bin" / "llama-server.exe",
    ]

    server_path = None
    for candidate in candidate_paths:
        if candidate.is_file():
            server_path = candidate
            break

    if not server_path:
        return {
            "installed": False,
            "message": "llama.cpp is not installed",
            "server_path": None,
            "models": model.get_ai_models(db=db, skip=skip, limit=limit),
        }

    # If binary found in build/bin but primary bin/Release path missing, ensure directory link
    if not primary_server_exe.is_file() and server_path.is_file():
        try:
            primary_server_exe.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(server_path, primary_server_exe)
            server_path = primary_server_exe
        except Exception:
            pass

    models_list = model.get_ai_models(db=db, skip=skip, limit=limit)
    return {
        "installed": True,
        "message": "llama.cpp is installed",
        "server_path": str(server_path),
        "models": models_list,
    }

