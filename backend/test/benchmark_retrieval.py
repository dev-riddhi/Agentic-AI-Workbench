"""Offline relevance and warm-index timing sample. Uses only synthetic lines."""
from statistics import median
from time import perf_counter
from uuid import uuid4

from app.connectors import document_index, embeddings, uploads

LINES = [
    "Travel expenses must be submitted within 30 days.",
    "Automobiles are parked in the north lot.",
    "The deployment will begin on Monday.",
    "The customer can return defective items within two weeks.",
    "Design signs off before the launch window.",
    "The canine ran through the garden.",
    "A physician treats patients in a hospital.",
    "Budget | Travel approval within five days.",
]
CASES = [
    ("Travel expenses", 1), ("north lot", 2), ("on Monday", 3), ("launch window", 5),
    ("expenses submitted", 1), ("Monday deployment", 3), ("window design", 5), ("approval budget", 8),
    ("car parking", 2), ("refund damaged goods", 4), ("dog", 6), ("medical doctor", 7),
    ("volcano eruption", None), ("football player", None),
]


def benchmark():
    owner = uuid4()
    for mode in ("literal", "ranked", "semantic"):
        if mode == "semantic" and not embeddings.available():
            print("Semantic sample requires WORKBENCH_EMBEDDINGS.")
            continue
        sample = uploads.Text(uuid4(), "cases.txt", "0" * 64, [LINES], owner)
        found = []
        for query, expected in CASES:
            result = uploads.search([sample], uploads.Search(query=query, mode=mode))
            hits = result["document_sources"]
            found.append((hits[0]["line"] if hits else None) == expected)
        print(mode, "top-1 by group", [sum(found[i:i + 4]) for i in (0, 4, 8)],
              "empty negatives", sum(found[12:]))
        # Use the same bytes and query on each read. Exclude parsing, HTTP and model startup.
        rows = [f"Record {i} - " + LINES[i % len(LINES)] for i in range(1500)]
        doc = uploads.Text(uuid4(), "timing.txt", "1" * 64, [rows], owner)
        request = uploads.Search(query="Travel expenses", mode=mode)
        times = []
        for _ in range(10):
            start = perf_counter()
            uploads.search([doc], request)
            times.append((perf_counter() - start) * 1000)
        print(mode, "first ms", round(times[0], 2), "warm median ms", round(median(times[1:]), 2))
        document_index.forget(doc.id)
        document_index.forget(sample.id)


if __name__ == "__main__":
    benchmark()
