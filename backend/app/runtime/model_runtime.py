from collections import deque
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from typing import Any
import httpx
from uuid import UUID

from app import network
from app.features.ai_model import storage
from database import database
from database.models.ai_model import AIModel

logger = logging.getLogger(__name__)


class ModelRuntime:
    """Manages the lifecycle of a llama-server background subprocess
    running local GGUF models from backend/llama.cpp.
    """

    def __init__(self):
        self.process: subprocess.Popen | None = None
        self.current_model_path: Path | None = None
        self.current_model_name: str | None = None
        self.host: str = "127.0.0.1"
        self.port: int = 8080
        self.ctx_size: int = 4096
        self.n_gpu_layers: int = 99
        self.threads: int | None = None
        self.n_cpu_moe: int | None = None
        self.mmap: bool | None = None
        self.mlock: bool = False
        self.cache_type_k: str | None = None
        self.cache_type_v: str | None = None
        self.start_time: float | None = None
        self.logs: deque[str] = deque(maxlen=500)
        self._log_thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def resolve_llama_server_path(self) -> Path:
        """Locates the compiled llama-server executable in backend/llama.cpp."""
        backend_dir = Path(__file__).resolve().parents[2]
        candidate_paths = [
            backend_dir / "llama.cpp" / "bin" / "Release" / "llama-server.exe",
            backend_dir / "llama.cpp" / "build" / "bin" / "Release" / "llama-server.exe",
            backend_dir / "llama.cpp" / "build" / "bin" / "llama-server.exe",
            backend_dir / "llama.cpp" / "bin" / "llama-server.exe",
            backend_dir / "llama.cpp" / "build" / "bin" / "Release" / "llama-server",
            backend_dir / "llama.cpp" / "build" / "bin" / "llama-server",
            backend_dir / "llama.cpp" / "bin" / "llama-server",
        ]

        for candidate in candidate_paths:
            if candidate.is_file():
                return candidate

        raise FileNotFoundError(
            "llama-server executable not found in backend/llama.cpp. "
            "Please run 'powershell -File backend/build_llama.ps1' to compile it."
        )

    def resolve_model_path(self, model_identifier: str | Path | UUID) -> tuple[Path, str]:
        """Prefer the catalog by ID, then an unambiguous name or local file."""
        base = storage.root()
        backend = Path(__file__).resolve().parents[2]
        key = str(model_identifier).strip()
        filename = key if key.lower().endswith(".gguf") else key + ".gguf"
        with database.SessionLocal() as db:
            try:
                model_id = UUID(key)
            except ValueError:
                rows = db.query(AIModel).filter(
                    (AIModel.name == key) | (AIModel.filename == filename) | (AIModel.filename == key)
                ).limit(2).all()
                if len(rows) > 1:
                    raise ValueError("Multiple models match. Select a model by ID.")
                row = rows[0] if rows else None
            else:
                row = db.get(AIModel, model_id)
                if not row:
                    raise FileNotFoundError("Model not found.")
            if row:
                if row.status != "ready":
                    raise ValueError("Model installation is incomplete.")
                path = backend / row.file_path
                name = row.name
                expected_size = row.size_bytes
            else:
                candidate = Path(filename)
                if candidate.is_absolute() or candidate.parts[0] == base.name:
                    path = backend / candidate
                elif len(candidate.parts) > 1:
                    path = base / candidate
                else:
                    matches = [p for p in base.rglob("*.gguf") if ".staging" not in p.parts
                               and p.name.casefold() == filename.casefold()]
                    if len(matches) != 1:
                        raise ValueError("Select a unique installed GGUF model.")
                    path = matches[0]
                name, expected_size = path.stem, None

        if (not path.is_relative_to(base) or ".staging" in path.parts or path.resolve() != path
                or path.suffix.lower() != ".gguf" or not path.is_file()):
            raise ValueError("Choose a GGUF file inside the configured model directory.")
        if expected_size is not None and path.stat().st_size != expected_size:
            raise ValueError(storage.INVALID)
        storage.validate(path)
        return path, name

    def _stream_process_logs(self, proc: subprocess.Popen):
        """Reads stdout/stderr lines from the subprocess into the log ring buffer."""
        try:
            if proc.stdout:
                for line in iter(proc.stdout.readline, ""):
                    if not line:
                        break
                    clean_line = line.rstrip()
                    self.logs.append(clean_line)
        except Exception as e:
            logger.debug("Exception reading llama-server logs: %s", e)
        finally:
            if proc.stdout:
                proc.stdout.close()

    def is_running(self) -> bool:
        """Returns True if the llama-server subprocess is currently active."""
        with self._lock:
            return self.process is not None and self.process.poll() is None

    def is_ready(self) -> bool:
        """Checks if llama-server /health endpoint responds with status 200 and 'ok'."""
        if not self.is_running():
            return False

        try:
            url = network.runtime_url(self.host, self.port, "/health")
            response = httpx.get(url, trust_env=False, follow_redirects=False, timeout=1.5)
            return response.status_code == 200 and response.json().get("status") == "ok"
        except Exception:
            return False

        return False

    def wait_until_ready(self, timeout: float = 30.0, check_interval: float = 0.5) -> bool:
        """Waits until the server reports ready or timeout is reached."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.is_running():
                return False
            if self.is_ready():
                return True
            time.sleep(check_interval)
        return False

    def start(
        self,
        model_identifier: str | Path | UUID,
        host: str = "127.0.0.1",
        port: int = 8080,
        ctx_size: int = 4096,
        n_gpu_layers: int = 99,
        threads: int | None = None,
        n_cpu_moe: int | None = None,
        mmap: bool | None = None,
        mlock: bool = False,
        cache_type_k: str | None = None,
        cache_type_v: str | None = None,
        wait_ready: bool = True,
        timeout: float = 30.0,
        extra_args: list[str] | None = None,
    ) -> dict[str, Any]:
        """Starts the llama-server subprocess with the selected model."""
        network.runtime_url(host, port, "/health")
        if network.local_only() and extra_args:
            raise ValueError("Custom server arguments are disabled in local-only mode.")
        server_exe = self.resolve_llama_server_path()
        model_path, model_name = self.resolve_model_path(model_identifier)

        with self._lock:
            # If already running with identical model and port, keep it active
            if (
                self.process is not None
                and self.process.poll() is None
                and self.current_model_path == model_path
                and self.port == port
                and self.host == host
            ):
                logger.info("llama-server already running with model %s on port %d", model_name, port)
                return self.get_status()

            # Stop existing instance if running
            self._stop_unlocked(timeout=5.0)

            # Determine thread count
            cpu_threads = threads or os.cpu_count() or 4

            # Build command arguments
            cmd = [
                str(server_exe),
                "-m", str(model_path),
                "--host", host,
                "--port", str(port),
                "-c", str(ctx_size),
                "-ngl", str(n_gpu_layers),
                "-t", str(cpu_threads),
            ]

            # Optional performance and memory flags
            if n_cpu_moe is not None and n_cpu_moe > 0:
                cmd.extend(["--n-cpu-moe", str(n_cpu_moe)])

            if mmap is True:
                cmd.append("--mmap")

            if mlock:
                cmd.append("--mlock")

            if cache_type_k and str(cache_type_k).strip() != "":
                cmd.extend(["--cache-type-k", cache_type_k.strip()])

            if cache_type_v and str(cache_type_v).strip() != "":
                cmd.extend(["--cache-type-v", cache_type_v.strip()])

            if extra_args:
                cmd.extend(extra_args)

            logger.info("Starting llama-server: %s", " ".join(cmd))
            self.logs.append(f"[{datetime.now().isoformat()}] Starting: {' '.join(cmd)}")

            # Windows process configuration
            creationflags = 0
            if os.name == "nt":
                creationflags = subprocess.CREATE_NEW_PROCESS_GROUP

            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                cwd=str(server_exe.parent),
                creationflags=creationflags,
            )

            self.current_model_path = model_path
            self.current_model_name = model_name
            self.host = host
            self.port = port
            self.ctx_size = ctx_size
            self.n_gpu_layers = n_gpu_layers
            self.threads = cpu_threads
            self.n_cpu_moe = n_cpu_moe
            self.mmap = mmap
            self.mlock = mlock
            self.cache_type_k = cache_type_k
            self.cache_type_v = cache_type_v
            self.start_time = time.time()

            # Start background thread to capture stdout/stderr lines
            self._log_thread = threading.Thread(
                target=self._stream_process_logs,
                args=(self.process,),
                name="llama-server-logger",
                daemon=True,
            )
            self._log_thread.start()

        if wait_ready:
            is_ok = self.wait_until_ready(timeout=timeout)
            if not is_ok and not self.is_running():
                exit_code = self.process.poll() if self.process else -1
                recent_logs = "\n".join(list(self.logs)[-10:])
                raise RuntimeError(
                    f"llama-server process exited unexpectedly with code {exit_code}.\n"
                    f"Recent logs:\n{recent_logs}"
                )

        return self.get_status()

    def _stop_unlocked(self, timeout: float = 5.0) -> None:
        """Internal helper to terminate process while lock is already held."""
        if self.process is None:
            return

        if self.process.poll() is None:
            logger.info("Stopping llama-server PID %s", self.process.pid)
            self.logs.append(f"[{datetime.now().isoformat()}] Stopping llama-server PID {self.process.pid}")
            try:
                self.process.terminate()
                self.process.wait(timeout=timeout)
            except (subprocess.TimeoutExpired, Exception):
                logger.warning("llama-server did not terminate gracefully; killing PID %s", self.process.pid)
                try:
                    self.process.kill()
                    self.process.wait(timeout=2.0)
                except Exception:
                    pass

        self.process = None
        self.current_model_path = None
        self.current_model_name = None
        self.start_time = None

    def stop(self, timeout: float = 5.0) -> dict[str, Any]:
        """Gracefully stops the active llama-server process."""
        with self._lock:
            self._stop_unlocked(timeout=timeout)
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        """Returns the current operational status of the llama-server subprocess."""
        running = self.is_running()
        uptime = (time.time() - self.start_time) if (running and self.start_time) else None

        return {
            "running": running,
            "ready": self.is_ready() if running else False,
            "pid": self.process.pid if running and self.process else None,
            "model_path": str(self.current_model_path) if self.current_model_path else None,
            "model_name": self.current_model_name,
            "host": self.host,
            "port": self.port,
            "ctx_size": self.ctx_size,
            "n_gpu_layers": self.n_gpu_layers,
            "threads": self.threads,
            "n_cpu_moe": self.n_cpu_moe,
            "mmap": self.mmap,
            "mlock": self.mlock,
            "cache_type_k": self.cache_type_k,
            "cache_type_v": self.cache_type_v,
            "base_url": f"http://{self.host}:{self.port}/v1",
            "health_url": f"http://{self.host}:{self.port}/health",
            "uptime_seconds": round(uptime, 2) if uptime is not None else None,
        }

    def get_logs(self, lines: int = 100) -> list[str]:
        """Returns the most recent log entries from the llama-server process."""
        with self._lock:
            all_logs = list(self.logs)
            return all_logs[-lines:] if lines > 0 else all_logs


# Global singleton instance
model_runtime = ModelRuntime()


# Module-level convenience functions
def start_model_server(
    model_identifier: str | Path | UUID,
    host: str = "127.0.0.1",
    port: int = 8080,
    ctx_size: int = 4096,
    n_gpu_layers: int = 99,
    threads: int | None = None,
    n_cpu_moe: int | None = None,
    mmap: bool | None = None,
    mlock: bool = False,
    cache_type_k: str | None = None,
    cache_type_v: str | None = None,
    wait_ready: bool = True,
    timeout: float = 30.0,
    extra_args: list[str] | None = None,
) -> dict[str, Any]:
    """Starts the llama-server subprocess using the global model_runtime."""
    return model_runtime.start(
        model_identifier=model_identifier,
        host=host,
        port=port,
        ctx_size=ctx_size,
        n_gpu_layers=n_gpu_layers,
        threads=threads,
        n_cpu_moe=n_cpu_moe,
        mmap=mmap,
        mlock=mlock,
        cache_type_k=cache_type_k,
        cache_type_v=cache_type_v,
        wait_ready=wait_ready,
        timeout=timeout,
        extra_args=extra_args,
    )


def stop_model_server(timeout: float = 5.0) -> dict[str, Any]:
    """Stops the global llama-server instance."""
    return model_runtime.stop(timeout=timeout)


def get_model_server_status() -> dict[str, Any]:
    """Returns status of the global llama-server instance."""
    return model_runtime.get_status()


def get_model_server_logs(lines: int = 100) -> list[str]:
    """Returns recent log lines from the global llama-server instance."""
    return model_runtime.get_logs(lines=lines)
