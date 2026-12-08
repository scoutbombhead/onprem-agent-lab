#!/usr/bin/env python3
"""Answer a question from the documents the user may read, with citations (Phase 1, step 1e).

Retrieval-augmented generation in three steps:
  1. search      hybrid search with the user's permission filter (search.py), top k chunks
  2. prompt      rules (config/prompts/answer.<lang>.md) as the system message; the numbered
                 chunks with title, version, date and status, then the question, as the user message
  3. generate    one call through llm.py; citations [n] are parsed and mapped back to documents

Rules stay in code and config: the model only writes the answer. Whether it abstained, which
documents it cited, whether a citation points outside the sources and whether its numbers appear in
the sources (verify.py) are determined here.

    python ingest/answer.py config/kessler.toml "Bis wann muss ich Resturlaub nehmen?" --groups HR
"""

import argparse
import functools
import json
import os
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from llm import chat  # noqa: E402
from search import search  # noqa: E402
from verify import check, sentences  # noqa: E402

REPO = Path(os.environ.get("REPO", Path(__file__).resolve().parents[2]))
CITATION = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]")


@functools.cache
def titles(work_dir):
    """Document id -> title, so 'superseded by' can name the newer document instead of an id."""
    manifest = json.loads((REPO / work_dir / "parsed" / "manifest.json").read_text(encoding="utf-8"))
    return {f["id"]: f["title"] for f in manifest["files"] if "id" in f}


def format_source(n, pl, labels, names):
    """One numbered source block as the model sees it (also what verify.check compares against)."""
    head = [f"[{n}] {pl['title']}", f"{labels['version']} {pl['version']}", f"{labels['date']} {pl['date']}",
            f"{labels['status']}: {pl['status']}"]
    if pl.get("superseded_by"):
        head.append(f"{labels['superseded_by']}: {names.get(pl['superseded_by'], pl['superseded_by'])}")
    section = " > ".join(pl.get("headings") or [])
    notes = f"\n{labels['notes']}: {pl['notes']}" if pl.get("notes") else ""
    return " | ".join(head) + (f"\n{labels['section']}: {section}" if section else "") + notes + f"\n{pl['text']}"


def source_blocks(points, labels, names):
    return [format_source(n, p["payload"], labels, names) for n, p in enumerate(points, 1)]


def gaps(text, a):
    """abstained: every sentence says the information is not in the sources (the fixed sentence, or
    sentences naming the topic). partial: an answer that also says a part is not covered."""
    markers = [m.lower() for m in a.get("gap_markers", [a["no_answer"].rstrip(".")])]
    plain = CITATION.sub("", text).strip()
    parts = sentences(plain)
    flagged = [x for x in parts if any(m in x.lower() for m in markers)]
    abstained = bool(flagged) and len(flagged) == len(parts)
    return {"abstained": abstained, "partial": bool(flagged) and not abstained}


def answer(cfg, question, groups):
    a = cfg["answer"]
    points = search(cfg, question, groups, "hybrid", a.get("k", 5))
    system = (REPO / "platform" / a["prompt"]).read_text(encoding="utf-8").format(
        company_name=a["company_name"], no_answer=a["no_answer"], missing_part=a.get("missing_part", a["no_answer"]))
    blocks = source_blocks(points, a["labels"], titles(cfg["work"]["dir"]))
    user = f"{a['labels']['sources']}:\n\n" + "\n\n".join(blocks) + f"\n\n{a['labels']['question']}: {question}"
    res = chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
               temperature=a.get("temperature", 0.0), max_tokens=a.get("max_tokens", 600))
    text = res["text"]
    nums = sorted({int(n) for m in CITATION.findall(text) for n in re.split(r"\s*[,;]\s*", m)})
    valid = [n for n in nums if 1 <= n <= len(points)]
    return {
        "question": question,
        "groups": groups,
        "answer": text,
        **gaps(text, a),
        "checks": check(text, question, blocks, a.get("gap_markers", [a["no_answer"].rstrip(".").lower()])),
        "citations": valid,
        "invalid_citations": [n for n in nums if n not in valid],
        "cited_docs": sorted({points[n - 1]["payload"]["doc_id"] for n in valid}),
        "sources": [{"n": i, "chunk_id": p["payload"]["chunk_id"], "doc_id": p["payload"]["doc_id"],
                     "title": p["payload"]["title"], "version": p["payload"]["version"],
                     "status": p["payload"]["status"], "readable_by": p["payload"]["readable_by"]}
                    for i, p in enumerate(points, 1)],
        "llm": {k: res[k] for k in ("model", "provider", "usage", "seconds", "settings", "finish_reason")},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("question")
    ap.add_argument("--groups", nargs="*", default=[])
    a = ap.parse_args()
    cfg = tomllib.loads((REPO / "platform" / a.config).read_text(encoding="utf-8"))
    r = answer(cfg, a.question, a.groups)
    print(r["answer"])
    if r["checks"]["flagged"]:
        values = ", ".join(u["value"] for u in r["checks"]["unsupported"])
        print(f"\n! Check before use: not in the sources (invented, misread or calculated): {values}")
    print()
    for s in r["sources"]:
        mark = "*" if s["n"] in r["citations"] else " "
        print(f"{mark}[{s['n']}] {s['title']} (v{s['version']}, {s['status']})  {s['chunk_id']}")
    print(f"\n{r['llm']['model']}, {r['llm']['seconds']} s, {r['llm']['usage']}")


if __name__ == "__main__":
    main()
