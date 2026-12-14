"""Real GGUF parsing and simulated downloads against a disposable catalog."""
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from gguf import GGUFWriter
import numpy as np

from app.features.ai_model import controller, storage
from app.runtime.model_runtime import ModelRuntime
from app.runtime.recovery import recover_on_startup
from database.models import AIModel
from test.test_access_and_schedule import WorkspaceFixture


class ModelImports(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.models = self.root / "models"
        self.enterContext(patch.dict("os.environ", AI_MODELS_DIR=str(self.models)))
        sample = self.root / "fixture.gguf"
        writer = GGUFWriter(sample, "llama")
        writer.add_name("Example")
        writer.add_tensor("weight", np.ones((8, 8), dtype=np.float32))
        writer.write_header_to_file()
        writer.write_kv_data_to_file()
        writer.write_tensors_to_file()
        writer.close()
        self.raw = sample.read_bytes()

    def upload(self, raw, filename="example.gguf"):
        return self.client.post("models/upload", files={"file": (filename, raw)})

    def test_valid_upload_duplicate_and_damaged_activation(self):
        first = self.upload(self.raw)
        self.assertEqual(first.status_code, 201, first.text)
        item = first.json()
        file = Path(item["file_path"])
        self.assertEqual((item["status"], item["name"]), ("ready", "Example"))
        self.assertEqual(self.upload(self.raw).status_code, 409)
        self.assertEqual(self.upload(self.raw[:-8]).status_code, 422)
        self.assertEqual(file.read_bytes(), self.raw)
        runtime = ModelRuntime()
        self.assertEqual(runtime.resolve_model_path(item["id"])[0], file)
        file.write_bytes(b"bad!" + self.raw[4:])
        with patch.object(runtime, "resolve_llama_server_path"), patch.object(runtime, "_stop_unlocked") as stop:
            with self.assertRaisesRegex(ValueError, "Invalid"):
                runtime.start(item["id"])
            stop.assert_not_called()
        self.assertFalse(any((self.models / ".staging").iterdir()))

    def test_bad_bytes_and_storage_failure_leave_no_installed_file(self):
        for raw in (b"", b"GGUF", b"not a gguf", self.raw[:-1]):
            self.assertEqual(self.upload(raw).status_code, 422)
        with patch.object(controller.shutil, "copyfileobj", side_effect=OSError("private path")):
            response = self.upload(self.raw)
            self.assertEqual(response.status_code, 507)
            self.assertNotIn("private", response.text)
        self.assertFalse(list(self.models.rglob("*.gguf")))
        with self.sessions() as db:
            self.assertEqual(db.query(AIModel).count(), 1)

    def test_download_worker_retries_and_preserves_local_file(self):
        local = self.upload(self.raw).json()
        body = dict(repo_id="studio/test", filename="example.gguf")
        def write(*, filename, local_dir, **kwargs):
            path = Path(local_dir) / filename
            path.write_bytes(content)
            return str(path)

        with patch.object(controller, "hf_hub_download", side_effect=write) as download:
            content = b"incomplete"
            failed = self.client.post("models/download?background=false", json=body).json()
            self.assertEqual(failed["status"], "failed")
            self.assertFalse(Path(failed["file_path"]).exists())
            content = self.raw
            retry = self.client.post("models/download", json=body).json()
            self.assertEqual(retry["id"], failed["id"])
            progress = self.client.get("models/" + retry["id"] + "/progress").json()
            self.assertEqual((progress["status"], progress["error"]), ("ready", None))
            self.assertNotEqual(retry["file_path"], local["file_path"])
            self.assertEqual(Path(local["file_path"]).read_bytes(), self.raw)
            self.client.post("models/download", json=body)
            self.assertEqual(download.call_count, 2)
        self.assertNotIn(retry["id"], controller.ACTIVE_DOWNLOADS)

    def test_interrupted_download_and_invalid_names(self):
        with patch.object(controller, "hf_hub_download", side_effect=OSError("operator detail")):
            item = self.client.post("models/download", json=dict(repo_id="a/b", filename="nested/a.gguf")).json()
        link = "models/" + item["id"]
        response = self.client.get(link)
        self.assertEqual(response.json()["status"], "failed")
        self.assertNotIn("operator detail", response.text)
        with self.sessions.begin() as db:
            db.get(AIModel, UUID(item["id"])).status = "downloading"
        self.assertEqual(self.client.delete(link).status_code, 409)
        recover_on_startup()
        self.assertEqual(self.client.get(link).json()["status"], "failed")
        for name in ("../outside.gguf", "/outside.gguf", "bad:part.gguf"):
            with self.assertRaisesRegex(Exception, "valid GGUF"):
                storage.safe_filename(name, nested=True)
