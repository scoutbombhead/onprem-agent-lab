#!/usr/bin/env python3
"""Check the chunks against ground truth (Phase 1, step 1b). Standard library only.

  evidence in one chunk   share of the RAG questions' evidence strings found whole inside a single
                          chunk of a source document (an answer split across chunks can only be
                          half-retrieved); compared with the same strings in the parsed text, so
                          losses caused by chunking are separated from losses caused by parsing
  metadata                every chunk carries readable_by, status and version, and matches the
                          document's ground truth (permission filtering depends on it)
  sizes                   tokens per chunk, chunks per document

Writes <results>/chunks_<date>.json and prints a summary.

    python ingest/check_chunks.py config/kessler.toml
"""

import datetime as dt
import json
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_parse import REPO, norm  # noqa: E402


def main():
    cfg = tomllib.loads((REPO / "platform" / sys.argv[1]).read_text(encoding="utf-8"))
    ev, docs_cfg = cfg["evaluation"], cfg["documents"]
    work = REPO / cfg["work"]["dir"]
    chunks = [json.loads(l) for l in (work / "chunks.jsonl").read_text(encoding="utf-8").splitlines()]
    manifest = json.loads((work / "parsed" / "manifest.json").read_text(encoding="utf-8"))
    parsed = {f["path"]: norm((work / "parsed" / f["parsed"]).read_text(encoding="utf-8")) for f in manifest["files"]}
    root_rel = Path(docs_cfg["root"]).relative_to(docs_cfg.get("metadata_base", ""))
    to_path = {(root_rel / f["path"]).as_posix(): f["path"] for f in manifest["files"]}
    by_path = defaultdict(list)
    for c in chunks:
        by_path[c["path"]].append(norm(c["text"]))

    # evidence: whole in one chunk, versus present in the parsed text at all
    questions = [json.loads(l) for l in (REPO / ev["questions"]).read_text(encoding="utf-8").splitlines()]
    per_type = defaultdict(lambda: [0, 0, 0])  # total, in parsed text, in one chunk
    split = []
    for q in questions:
        paths = [to_path[s] for s in q["sources"]]
        for e in q.get("evidence", []):
            ne = norm(e)
            in_text = any(ne in parsed[p] for p in paths)
            in_chunk = any(ne in t for p in paths for t in by_path[p])
            row = per_type[q["type"]]
            row[0] += 1
            row[1] += in_text
            row[2] += in_chunk
            if in_text and not in_chunk:
                split.append({"question": q["id"], "evidence": e, "sources": paths})
    total, in_text, in_chunk = (sum(r[i] for r in per_type.values()) for i in range(3))

    # metadata against the documents' ground truth
    truth = json.loads((REPO / docs_cfg["metadata"]).read_text(encoding="utf-8"))["documents"]
    truth = {d["id"]: d for d in truth}
    meta_errors = []
    for c in chunks:
        t = truth.get(c["doc_id"])
        for k in ("readable_by", "status", "version"):
            if t is None or c.get(k) != t.get(k):
                meta_errors.append({"chunk": c["id"], "field": k, "chunk_value": c.get(k),
                                    "truth": None if t is None else t.get(k)})
    no_chunks = sorted(set(truth) - {c["doc_id"] for c in chunks})

    tokens = sorted(c["tokens"] for c in chunks)
    per_doc = defaultdict(int)
    for c in chunks:
        per_doc[c["doc_id"]] += 1
    result = {
        "run": "chunks",
        "date": dt.date.today().isoformat(),
        "settings": cfg["chunk"],
        "chunks": len(chunks),
        "documents": len(per_doc),
        "documents_without_chunks": no_chunks,
        "tokens": {"min": tokens[0], "median": tokens[len(tokens) // 2], "p90": tokens[int(len(tokens) * 0.9)],
                   "max": tokens[-1], "over_limit": sum(t > cfg["chunk"]["max_tokens"] for t in tokens)},
        "chunks_per_document": {"max": max(per_doc.values()), "top": sorted(per_doc.items(), key=lambda x: -x[1])[:5]},
        "evidence": {"total": total, "in_parsed_text": in_text, "whole_in_one_chunk": in_chunk,
                     "by_question_type": {k: {"total": n, "in_parsed_text": a, "whole_in_one_chunk": b}
                                          for k, (n, a, b) in sorted(per_type.items())}},
        "metadata_errors": meta_errors,
        "evidence_split_by_chunking": split,
    }
    out = REPO / ev["results"]
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"chunks_{result['date']}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    print(f"{len(chunks)} chunks from {len(per_doc)} documents; tokens {result['tokens']}")
    print(f"evidence in parsed text: {in_text}/{total}; whole in one chunk: {in_chunk}/{total}")
    for k, v in result["evidence"]["by_question_type"].items():
        print(f"  {k:<8} {v['whole_in_one_chunk']}/{v['total']}")
    print(f"metadata errors: {len(meta_errors)}; documents without chunks: {no_chunks or 'none'}")
    print(f"{len(split)} evidence strings split by chunking; details in {path.relative_to(REPO)}")


if __name__ == "__main__":
    main()
