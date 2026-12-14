"""Load a pinned local static embedding table. No network access during search."""
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
from threading import Lock

from app.connectors.pdf_text import Unavailable

MODEL = "minishlab/potion-base-8M"
COMMIT = "bf8b056651a2c21b8d2565580b8569da283cab23"
FILES = {
    "model.safetensors": "f65d0f325faadc1e121c319e2faa41170d3fa07d8c89abd48ca5358d9a223de2",
    "tokenizer.json": "e67e803f624fb4d67dea1c730d06e1067e1b14d830e2c2202569e3ef0f70bb50",
}
LOCK = Lock()


def directory() -> Path:
    return Path(os.getenv("WORKBENCH_EMBEDDINGS", ""))


def available() -> bool:
    folder = directory()
    return folder.is_absolute() and all((folder / name).is_file() for name in FILES)


def verified(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(32 * 1024 * 1024)
    if sha256(data).hexdigest() != FILES[path.name]:
        raise ValueError("Embedding artifact failed verification")
    return data


@lru_cache(maxsize=1)
def _load(folder: Path):
    from safetensors.numpy import load
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_str(verified(folder / "tokenizer.json").decode())
    weights = load(verified(folder / "model.safetensors"))["embeddings"]
    return tokenizer, weights


def encode(values):
    """Average the static token vectors and L2-normalize each passage."""
    import numpy as np
    if not available():
        raise Unavailable("Semantic search needs the local embedding model. Choose Ranked or configure WORKBENCH_EMBEDDINGS.")
    try:
        with LOCK:
            tokenizer, weights = _load(directory())
    except (OSError, ValueError, RuntimeError):
        raise Unavailable("Could not verify the local semantic model. Check its files.") from None
    vectors = np.zeros((len(values), weights.shape[1]), dtype=np.float32)
    for i, value in enumerate(values):
        ids = tokenizer.encode(value, add_special_tokens=False).ids
        if ids:
            vectors[i] = weights[ids].mean(axis=0)
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-10)
