"""Bounded, revision-scoped passage indexes for selected uploads only."""
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass
from math import log1p
import re
from threading import BoundedSemaphore, Lock
from typing import TYPE_CHECKING

from app.connectors import embeddings
from app.connectors.pdf_text import Unavailable

if TYPE_CHECKING:
    import numpy as np

MAX_INDEXES = 12
MAX_PASSAGES = 2048
MAX_TOKENS = 32768
MAX_MATCHES = 80
MIN_SIMILARITY = 0.45
WORKERS = BoundedSemaphore(2)
LOCK = Lock()
STOP = frozenset("a an and are at be by did do for from how in is it of on or that the to was what when where which who will with".split())


@dataclass
class Index:
    locations: list[tuple[int, int, int]]
    lengths: list[int]
    postings: dict[str, list[tuple[int, int]]]
    vectors: "np.ndarray | None"


_cache: OrderedDict[tuple, Index] = OrderedDict()


def forget(document_id):
    with LOCK:
        for key in list(_cache):
            if key[1] == document_id:
                del _cache[key]


def terms(value):
    return [word for word in re.findall(r"[^\W_]+", value.casefold()) if word not in STOP]


def build(doc, semantic):
    locations, lengths, values = [], [], []
    postings = defaultdict(list)
    tokens = 0
    for page, lines in enumerate(doc.pages, 1):
        for line, text in enumerate(lines, 1):
            # Index the same 400 characters that can be displayed with a citation.
            for start in range(0, len(text), 320):
                value = text[start:start + 400]
                words = terms(value)
                tokens += len(words)
                if len(locations) >= MAX_PASSAGES or tokens > MAX_TOKENS:
                    raise Unavailable("Too many passages or words to rank. Use literal search or split the file.")
                for word, count in Counter(words).items():
                    postings[word].append((len(locations), count))
                locations.append((page, line, start))
                lengths.append(len(words))
                values.append(value)
                if start + 400 >= len(text):
                    break
    return Index(locations, lengths, dict(postings), embeddings.encode(values) if semantic else None)


def index(doc, semantic):
    key = (doc.owner, doc.id, doc.ref, semantic)
    with LOCK:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    result = build(doc, semantic)
    with LOCK:
        for old in list(_cache):
            if old[:2] == key[:2] and old[2] != key[2]:
                del _cache[old]
        _cache[key] = result
        while len(_cache) > MAX_INDEXES:
            _cache.popitem(last=False)
    return result


def rank(texts, query, semantic):
    if not WORKERS.acquire(blocking=False):
        raise Unavailable("Document ranking is busy. Try again shortly.")
    try:
        vector = embeddings.encode([query])[0] if semantic else None
        indexes = [index(doc, semantic) for doc in texts]
        return score(indexes, query, vector)
    finally:
        WORKERS.release()


def score(indexes, query, vector):
    """BM25 statistics cover this selection only. Keep each line's best passage."""
    count = sum(len(item.locations) for item in indexes)
    average = sum(sum(item.lengths) for item in indexes) / max(count, 1) or 1
    weights = {}
    for term in dict.fromkeys(terms(query)):
        frequency = sum(len(item.postings.get(term, ())) for item in indexes)
        weights[term] = log1p((count - frequency + 0.5) / (frequency + 0.5))
    best = {}
    for slot, item in enumerate(indexes, 1):
        lexical = defaultdict(float)
        for term, weight in weights.items():
            for i, hits in item.postings.get(term, ()):
                norm = 1.2 * (0.25 + 0.75 * item.lengths[i] / average)
                lexical[i] += weight * hits * 2.2 / (hits + norm)
        if vector is not None:
            similarities = (item.vectors * vector).sum(axis=1)
        for i, (page, line, start) in enumerate(item.locations):
            raw = lexical.get(i, 0)
            similarity = float(similarities[i]) if vector is not None else 0
            if not raw and similarity < MIN_SIMILARITY:
                continue
            value = raw if vector is None else (0.4 * raw / (1 + raw) + 0.6 * max(0, similarity))
            key = (slot, page, line)
            if key not in best or value > best[key][0]:
                best[key] = (value, start, bool(raw))
    ordered = sorted(best, key=lambda key: (-best[key][0], *key))
    return [(*key, *best[key][1:]) for key in ordered[:MAX_MATCHES]], len(ordered) > MAX_MATCHES
