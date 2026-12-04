#!/usr/bin/env python3
"""Permission-aware search over the Qdrant index (Phase 1, step 1c). Standard library only.

Modes
    dense    bge-m3 embedding similarity
    bm25     keyword match (lexical.py)
    hybrid   both, each fetching `prefetch` candidates, merged by reciprocal rank fusion (RRF)

Permissions are applied inside Qdrant as a filter on every candidate list, before ranking:
a chunk is visible only if its readable_by shares a group with the user, or holds the
config's everyone-group. Chunks the user may not read never leave the database.

    python ingest/search.py config/kessler.toml "Wie lange gilt die Rückgabefrist?" --groups Sales
"""

import argparse
import os
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lexical import query_vector  # noqa: E402
from qdrant_http import call, embed  # noqa: E402

REPO = Path(os.environ.get("REPO", "/repo"))


def permission_filter(cfg, groups):
    allowed = sorted(set(groups) | {cfg["permissions"]["everyone_group"]})
    return {"must": [{"key": "readable_by", "match": {"any": allowed}}]}


def search(cfg, query, groups, mode="hybrid", k=5):
    ix = cfg["index"]
    url = f"{ix['qdrant_url']}/collections/{ix['collection']}/points/query"
    flt = permission_filter(cfg, groups)
    dense = lambda: {"query": embed(ix["embed_url"], [query])[0], "using": "dense"}  # noqa: E731
    sparse = lambda: {"query": query_vector(query), "using": "bm25"}  # noqa: E731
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
