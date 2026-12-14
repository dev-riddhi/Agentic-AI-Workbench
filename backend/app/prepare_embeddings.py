"""Explicit setup only. Search workers never download a model."""
from pathlib import Path
from tempfile import TemporaryDirectory

from app import network
from app.connectors.embeddings import COMMIT, FILES, MODEL, directory, verified


def main():
    network.require_connected()
    folder = directory()
    if not folder.is_absolute():
        raise SystemExit("Set WORKBENCH_EMBEDDINGS to a dedicated absolute directory.")
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if (folder / name).exists():
            verified(folder / name)
    with TemporaryDirectory(dir=folder) as tmp, network.web_client(follow_redirects=True, timeout=90) as client:
        for name in FILES:
            if (folder / name).exists():
                continue
            stage = Path(tmp) / name
            with client.stream("GET", f"https://huggingface.co/{MODEL}/resolve/{COMMIT}/{name}") as response:
                response.raise_for_status()
                with stage.open("xb") as output:
                    for chunk in response.iter_bytes():
                        if output.tell() + len(chunk) > 32 * 1024 * 1024:
                            raise ValueError("Unexpected model size")
                        output.write(chunk)
            verified(stage)
            stage.rename(folder / name)
    print("Local embedding files verified.")


if __name__ == "__main__":
    main()
