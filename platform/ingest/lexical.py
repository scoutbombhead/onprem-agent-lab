"""BM25 keyword vectors for Qdrant's sparse index (Phase 1, step 1c). Standard library only.

Why keyword search next to embeddings: article numbers, prices and drawing numbers
(KV-933-08030-VZ, 9,80, Z-10437) carry no meaning an embedding model can generalise from; an
exact token match finds them reliably.

How it is split:
  - documents get BM25's term-frequency part, tf * (k1 + 1) / (tf + k1 * (1 - b + b * len / avg_len))
  - queries get weight 1 per distinct term
  - Qdrant multiplies in the IDF part itself (sparse vector with modifier "idf"), so the
    corpus statistics stay correct as documents are added or removed

Tokens: lower-cased words; compound codes such as kv-933-08030-vz, m8x30, 8.8 or 9,80 are kept
whole and also split into their parts, so "933" or "08030" still match. No stemming yet
(German compounds and inflection are left to the dense model); that is a candidate for tuning
in the retrieval evaluation.
"""

import re
import zlib
from collections import Counter

K1, B = 1.2, 0.75
TOKEN = re.compile(r"[0-9a-zäöüß]+(?:[-./,x][0-9a-zäöüß]+)*")
PART = re.compile(r"[0-9a-zäöüß]+")


DIMENSION = re.compile(r"\b([0-9a-zäöüß]{1,6})\s+x\s+([0-9a-zäöüß]{1,6})\b")


def tokens(text):
    text = text.lower()
    out = []
    for t in TOKEN.findall(text):
        out.append(t)
        parts = PART.findall(t)
        if len(parts) > 1:
            out.extend(parts)
    # dimensions written with spaces ("M8 x 30") also match the compact form ("M8x30")
    out.extend(f"{a}x{b}" for a, b in DIMENSION.findall(text)
               if any(ch.isdigit() for ch in a) and any(ch.isdigit() for ch in b))
    return out


def term_id(term):
    """Stable 32-bit id per term (CRC32); collisions are negligible at this vocabulary size."""
    return zlib.crc32(term.encode("utf-8"))


def doc_vector(text, avg_len):
    tf = Counter(tokens(text))
    n = sum(tf.values())
    weights = {}
    for term, f in tf.items():
        i = term_id(term)
        weights[i] = weights.get(i, 0.0) + f * (K1 + 1) / (f + K1 * (1 - B + B * n / avg_len))
    return {"indices": list(weights), "values": [round(v, 5) for v in weights.values()]}


def query_vector(text):
    ids = sorted({term_id(t) for t in tokens(text)})
    return {"indices": ids, "values": [1.0] * len(ids)}
