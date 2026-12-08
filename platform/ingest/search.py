#!/usr/bin/env python3
"""Permission-aware search over the Qdrant index (Phase 1, step 1c). Standard library only.

Modes
    dense    bge-m3 embedding similarity
    bm25     keyword match (lexical.py)
    hybrid   both, each fetching `prefetch` candidates, merged by reciprocal rank fusion (RRF)

Permissions are applied inside Qdrant as a filter on every candidate list, before ranking:
a chunk is visible only if its readable_by shares a group with the user, or holds the
config's everyone-group. Chunks the user may not read never leave the database.

Version rule (index.prefer_current, a rule in code rather than a ranking accident): when a result
comes from a superseded document, the best-matching chunk of its successor is placed directly
before it. A successor that was already further down is moved up; one that had to be fetched is
added on top of the k results (marked "inserted") instead of pushing another source out. The model
then always sees the current version first; the old one stays available for "what was it before?".

Row cap (index.max_rows_per_table): lookup tables are indexed one row per chunk, and near-identical
rows of one table can fill the whole top k. At most this many rows of one table are kept; the next
candidates take the freed places. The cap applies inside each method's candidate list, before fusion
(the fusion is then done here instead of in Qdrant): a price list of 400 similar rows otherwise filled
all dense candidates, and the one chunk with the rule never reached the fusion (prod-q17, 2026-12-08).

    python ingest/search.py config/kessler.toml "Wie lange gilt die Rückgabefrist?" --groups Sales
"""

import argparse
import os
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lexical import query_vector  # noqa: E402
from qdrant_http import call, embed  # noqa: E402

REPO = Path(os.environ.get("REPO", "/repo"))
ROW_CHUNK = re.compile(r"^(.*#t\d+)r\d+$")  # chunk ids of table rows: <doc>#t<table>r<row>


def permission_filter(cfg, groups):
    allowed = sorted(set(groups) | {cfg["permissions"]["everyone_group"]})
    return {"must": [{"key": "readable_by", "match": {"any": allowed}}]}


def search(cfg, query, groups, mode="hybrid", k=5):
    """k ranked chunks, plus any successor chunks the version rule inserted (marked "inserted")."""
    cap = cfg["index"].get("max_rows_per_table", 0)
    points = ranked(cfg, query, groups, mode, k * 4 if cap else k)
    points = cap_rows(points, cap)[:k] if cap else points
    return prefer_current(cfg, query, groups, mode, points) if cfg["index"].get("prefer_current") else points


def top_k(points, k):
    """The first k ranked results together with the chunks inserted among them."""
    out, n = [], 0
    for p in points:
        if not p.get("inserted"):
            if n == k:
                break
            n += 1
        out.append(p)
    return out


def cap_rows(points, cap):
    seen = Counter()
    out = []
    for p in points:
        m = ROW_CHUNK.match(p["payload"]["chunk_id"])
        if m:
            seen[m.group(1)] += 1
            if seen[m.group(1)] > cap:
                continue
        out.append(p)
    return out


def prefer_current(cfg, query, groups, mode, points):
    out, seen = [], set()
    ids = lambda: {q["id"] for q in out}  # noqa: E731
    for p in points:
        successor = p["payload"].get("superseded_by")
        if successor and successor not in seen:
            best = next((q for q in points if q["payload"]["doc_id"] == successor), None)
            if best is None:
                best = next(iter(ranked(cfg, query, groups, mode, 1, doc_id=successor)), None)
                if best:
                    best["inserted"] = True
            if best and best["id"] not in ids():
                out.append(best)
            seen.add(successor)
        if p["id"] not in ids():
            out.append(p)
        seen.add(p["payload"]["doc_id"])
    return out


def candidates(url, method, flt, n, cap):
    """The first n results of one method, with at most `cap` rows of one table. Rows of a large table
    can fill whole pages, so results are fetched page by page until n are collected (or 10 pages)."""
    out, seen, size = [], Counter(), max(2 * n, 20)
    for page in range(10):
        pts = call("POST", url, {**method, "filter": flt, "limit": size, "offset": page * size,
                                 "with_payload": True})["result"]["points"]
        for p in pts:
            m = ROW_CHUNK.match(p["payload"]["chunk_id"])
            if m:
                seen[m.group(1)] += 1
                if seen[m.group(1)] > cap:
                    continue
            out.append(p)
            if len(out) == n:
                return out
        if len(pts) < size:
            break
    return out


def rrf(lists, k):
    """Reciprocal rank fusion as Qdrant computes it: score = sum of 1 / (rank + 1), rank counted from 1."""
    fused = {}
    for pts in lists:
        for rank, p in enumerate(pts, 1):
            fused.setdefault(p["id"], {**p, "score": 0.0})["score"] += 1 / (rank + 1)
    return sorted(fused.values(), key=lambda p: -p["score"])[:k]


def ranked(cfg, query, groups, mode, k, doc_id=None):
    ix = cfg["index"]
    url = f"{ix['qdrant_url']}/collections/{ix['collection']}/points/query"
    flt = permission_filter(cfg, groups)
    if doc_id:
        flt["must"].append({"key": "doc_id", "match": {"value": doc_id}})
    dense = lambda: {"query": embed(ix["embed_url"], [query])[0], "using": "dense"}  # noqa: E731
    sparse = lambda: {"query": query_vector(query), "using": "bm25"}  # noqa: E731
    cap = ix.get("max_rows_per_table", 0)
    if cap and not doc_id:
        # row cap inside each candidate list, before fusion: otherwise near-identical rows of one table
        # fill a method's whole candidate list and push other documents out before fusion sees them
        n = ix.get("prefetch", 20) if mode == "hybrid" else k
        lists = [candidates(url, m(), flt, n, cap) for m in ((dense, sparse) if mode == "hybrid"
                                                             else (dense,) if mode == "dense" else (sparse,))]
        return rrf(lists, k) if mode == "hybrid" else lists[0][:k]
    if mode == "hybrid":
        n = ix.get("prefetch", 20)
        body = {"prefetch": [{**dense(), "limit": n, "filter": flt}, {**sparse(), "limit": n, "filter": flt}],
                "query": {"fusion": "rrf"}}
    else:
        body = dense() if mode == "dense" else sparse()
    body |= {"filter": flt, "limit": k, "with_payload": True}
    return call("POST", url, body)["result"]["points"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("query")
    ap.add_argument("--groups", nargs="*", default=[])
    ap.add_argument("--mode", choices=["hybrid", "dense", "bm25"], default="hybrid")
    ap.add_argument("-k", type=int, default=5)
    a = ap.parse_args()
    cfg = tomllib.loads((REPO / "platform" / a.config).read_text(encoding="utf-8"))
    for i, p in enumerate(search(cfg, a.query, a.groups, a.mode, a.k), start=1):
        pl = p["payload"]
        text = " ".join(pl["text"].split())
        print(f"{i}. {p['score']:.3f}  {pl['chunk_id']}  {pl['title']} (v{pl['version']}, {pl['status']})")
        print(f"   {' > '.join(pl['headings'])}" if pl["headings"] else "", end="")
        print(f"   {text[:160]}{'…' if len(text) > 160 else ''}")


if __name__ == "__main__":
    main()
