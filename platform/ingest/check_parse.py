#!/usr/bin/env python3
"""Measure how much of each document survives parsing (Phase 1, step 1a). Standard library only.

Two measurements, both against ground truth the simulation already has:

  evidence recall   share of the RAG questions' evidence strings that can still be found in
                    the parsed text of their source documents (if parsing breaks a table or
                    drops a page, answers become impossible to find)
  text fidelity     per document, share of the reference text's words found in the parsed
                    text; for scanned documents also the character error rate (OCR quality)

Writes <results>/parse_<date>.json and prints a summary.

    python ingest/check_parse.py config/kessler.toml
"""

import datetime as dt
import json
import os
import re
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(os.environ.get("REPO", Path(__file__).resolve().parents[2]))


def norm(text):
    """Compare content, not markup: drop Markdown syntax and table rules, unify spaces and case."""
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"\*\*?|__|`", "", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*(?:[-*•]|\d+\.)\s+", "", text, flags=re.M)
    text = re.sub(r"\|?\s*:?-{3,}:?\s*", " ", text)
    text = text.replace("|", " ")
    return re.sub(r"\s+", " ", text).strip().lower()


def words(text):
    return re.findall(r"[\wäöüß][\wäöüß.,/%-]*", text)


def cer(ref, hyp):
    """Character error rate: edit distance / reference length (two-row Levenshtein)."""
    prev = list(range(len(hyp) + 1))
    for i, a in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, b in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a != b))
        prev = cur
    return prev[-1] / max(1, len(ref))


def main():
    cfg = tomllib.loads((REPO / "platform" / sys.argv[1]).read_text(encoding="utf-8"))
    parsed_dir = REPO / cfg["work"]["dir"] / "parsed"
    manifest = json.loads((parsed_dir / "manifest.json").read_text(encoding="utf-8"))
    ev = cfg["evaluation"]
    by_id = {f["id"]: f for f in manifest["files"] if "id" in f}
    root_rel = Path(cfg["documents"]["root"]).relative_to(cfg["documents"].get("metadata_base", ""))
    by_source = {(root_rel / f["path"]).as_posix(): f for f in manifest["files"]}
    parsed = {f["path"]: norm((parsed_dir / f["parsed"]).read_text(encoding="utf-8")) for f in manifest["files"]}

    # text fidelity per document
    docs = []
    for doc_id, f in sorted(by_id.items()):
        ref = norm((REPO / ev["reference_texts"] / f"{doc_id}.md").read_text(encoding="utf-8"))
        rw, pw = Counter(words(ref)), Counter(words(parsed[f["path"]]))
        recall = sum((rw & pw).values()) / max(1, sum(rw.values()))
        row = {"id": doc_id, "path": f["path"], "format": f["format"], "scanned": f.get("scanned", False),
               "seconds": f["seconds"], "word_recall": round(recall, 4)}
        if f.get("scanned"):
            row["cer"] = round(cer(ref, parsed[f["path"]]), 4)
        docs.append(row)

    # evidence recall per question
    questions = [json.loads(l) for l in (REPO / ev["questions"]).read_text(encoding="utf-8").splitlines()]
    misses, per_type, per_format = [], defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    for q in questions:
        for e in q.get("evidence", []):
            hit = [s for s in q["sources"] if norm(e) in parsed[by_source[s]["path"]]]
            fmt = "scan" if any(by_source[s].get("scanned") for s in q["sources"]) else \
                by_source[q["sources"][0]]["format"]
            for key, table in ((q["type"], per_type), (fmt, per_format)):
                table[key][0] += 1
                table[key][1] += bool(hit)
            if not hit:
                misses.append({"question": q["id"], "evidence": e, "sources": [by_source[s]["path"] for s in q["sources"]]})
    total = sum(n for n, _ in per_type.values())
    found = sum(h for _, h in per_type.values())

    result = {
        "run": "parse",
        "date": dt.date.today().isoformat(),
        "docling": manifest["docling"],
        "settings": manifest["settings"],
        "documents": len(docs),
        "seconds_total": manifest["seconds_total"],
        "evidence_recall": {"found": found, "total": total, "rate": round(found / max(1, total), 4),
                            "by_question_type": {k: {"found": h, "total": n} for k, (n, h) in sorted(per_type.items())},
                            "by_format": {k: {"found": h, "total": n} for k, (n, h) in sorted(per_format.items())}},
        "word_recall_mean": {fmt: round(sum(d["word_recall"] for d in docs if (d["format"], d["scanned"]) == key)
                                        / max(1, sum((d["format"], d["scanned"]) == key for d in docs)), 4)
                             for key in sorted({(d["format"], d["scanned"]) for d in docs})
                             for fmt in [key[0] + (" (scan)" if key[1] else "")]},
        "documents_detail": docs,
        "evidence_misses": misses,
    }
    out = REPO / ev["results"]
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"parse_{result['date']}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    print(f"evidence recall: {found}/{total} = {found / max(1, total):.1%}")
    for k, v in result["evidence_recall"]["by_format"].items():
        print(f"  {k:<6} {v['found']}/{v['total']}")
    print("word recall (mean):", result["word_recall_mean"])
    for d in docs:
        if d.get("scanned"):
            print(f"scan {d['id']}: CER {d['cer']:.1%}, word recall {d['word_recall']:.1%}")
    worst = sorted(docs, key=lambda d: d["word_recall"])[:5]
    print("lowest word recall:", [(d["id"], d["word_recall"]) for d in worst])
    print(f"{len(misses)} evidence misses; details in {path.relative_to(REPO)}")


if __name__ == "__main__":
    main()
