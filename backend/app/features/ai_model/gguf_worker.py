"""Read a GGUF in a short-lived process so mappings close before publication."""
from collections import Counter
import json
import math
from pathlib import Path
import sys


def inspect_model(path: Path):
    from gguf import GGUFReader

    reader = GGUFReader(path)
    architecture = reader.fields["general.architecture"].contents()
    if not isinstance(architecture, str) or not architecture.strip() or not reader.tensors:
        raise ValueError
    if "split.count" in reader.fields and reader.fields["split.count"].contents() != 1:
        raise ValueError
    size = path.stat().st_size
    end = reader.data_offset
    kinds = Counter()
    for tensor in sorted(reader.tensors, key=lambda item: item.data_offset):
        shape = tuple(map(int, tensor.shape))
        if (not tensor.name or not 1 <= len(shape) <= 4 or min(shape) <= 0
                or math.prod(shape) != tensor.n_elements or tensor.n_bytes <= 0
                or tensor.data_offset < end or tensor.data_offset % reader.alignment
                or tensor.data.nbytes != tensor.n_bytes):
            raise ValueError
        end = tensor.data_offset + tensor.n_bytes
        if end > size:
            raise ValueError
        if tensor.tensor_type.name not in {"F32", "F16"}:
            kinds[tensor.tensor_type.name] += 1

    name = None
    for key in ("general.name", "general.basename", "general.base_model.0.name"):
        if key in reader.fields:
            value = reader.fields[key].contents()
            if isinstance(value, str) and value.strip():
                name = value.strip()[:220]
                break
    return name, kinds.most_common(1)[0][0] if kinds else None


if __name__ == "__main__":
    try:
        print(json.dumps(inspect_model(Path(sys.argv[1]))))
    except Exception:
        sys.exit(1)
