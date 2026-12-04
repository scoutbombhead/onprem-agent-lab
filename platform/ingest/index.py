#!/usr/bin/env python3
"""Embed the chunks and load them into Qdrant with dense and keyword vectors (Phase 1, step 1c).

Company-agnostic: collection name and service URLs come from platform/config/<company>.toml.
Runs in the "index" container on the internal backend network (no internet). Standard library only.

Per chunk, one Qdrant point with
    dense   bge-m3 embedding of embed_text (1024 dims, cosine), from the TEI server
    bm25    sparse keyword vector (lexical.py); Qdrant applies IDF
    payload all chunk metadata and the text; keyword indexes on readable_by, status, doc_id
            so permission and version filters are cheap

The collection is rebuilt on every run, so the index always matches chunks.jsonl.
Writes <work dir>/index_manifest.json (model, settings, counts, timing).

    python ingest/index.py config/kessler.toml
"""

import json
import os
import sys
import time
import tomllib
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lexical import doc_vector, tokens  # noqa: E402
from qdrant_http import call, embed, wait_ready  # noqa: E402

REPO = Path(os.environ.get("REPO", "/repo"))
PAYLOAD_INDEXES = ("readable_by", "status", "doc_id")


def main():
    cfg = tomllib.loads((REPO / "platform" / sys.argv[1]).read_text(encoding="utf-8"))
    ix = cfg["index"]
    work = REPO / cfg["work"]["dir"]
    chunks = [json.loads(l) for l in (work / "chunks.jsonl").read_text(encoding="utf-8").splitlines()]
    q, col = ix["qdrant_url"], ix["collection"]

    wait_ready(f"{ix['embed_url']}/health")
    wait_ready(f"{q}/readyz")
    info = call("GET", f"{ix['embed_url']}/info")

    t0 = time.perf_counter()
    dense = embed(ix["embed_url"], [c["embed_text"] for c in chunks], batch=ix.get("batch", 16))
    t_embed = time.perf_counter() - t0
    dim = len(dense[0])

    avg_len = sum(len(tokens(c["embed_text"])) for c in chunks) / len(chunks)

    if call("GET", f"{q}/collections/{col}/exists")["result"]["exists"]:
        call("DELETE", f"{q}/collections/{col}")
    call("PUT", f"{q}/collections/{col}", {
        "vectors": {"dense": {"size": dim, "distance": "Cosine"}},
        "sparse_vectors": {"bm25": {"modifier": "idf"}},
    })
    for field in PAYLOAD_INDEXES:
        call("PUT", f"{q}/collections/{col}/index?wait=true", {"field_name": field, "field_schema": "keyword"})

    points = [{
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{col}/{c['id']}")),
        "vector": {"dense": v, "bm25": doc_vector(c["embed_text"], avg_len)},
        "payload": {k: c[k] for k in c if k != "embed_text"} | {"chunk_id": c["id"]},
    } for c, v in zip(chunks, dense)]
    t1 = time.perf_counter()
    for i in range(0, len(points), 64):
        call("PUT", f"{q}/collections/{col}/points?wait=true", {"points": points[i:i + 64]})
    t_upsert = time.perf_counter() - t1

    count = call("POST", f"{q}/collections/{col}/points/count", {"exact": True})["result"]["count"]
    manifest = {
        "collection": col,
        "points": count,
        "chunks": len(chunks),
        "embedding": {"model": info.get("model_id"), "revision": ix.get("model_revision"),
                      "tei_version": info.get("version"), "dim": dim, "dtype": info.get("model_dtype"),
                      "pooling": info.get("model_type")},
        "bm25": {"k1": 1.2, "b": 0.75, "avg_len": round(avg_len, 1)},
        "seconds": {"embed": round(t_embed, 1), "upsert": round(t_upsert, 1),
                    "embed_per_chunk": round(t_embed / len(chunks), 3)},
    }
    (work / "index_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                              encoding="utf-8", newline="\n")
    print(f"{count}/{len(chunks)} points in '{col}' (dim {dim}); embedding {t_embed:.1f} s "
          f"({t_embed / len(chunks):.2f} s/chunk), upsert {t_upsert:.1f} s")
    if count != len(chunks):
        sys.exit("point count does not match chunk count")


if __name__ == "__main__":
    main()
