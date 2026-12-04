#!/usr/bin/env python3
"""Retrieval evaluation against the RAG questions and permission tests (Phase 1, step 1d). Stdlib only.

For every question, the search runs as a user with the question's allowed groups, in each mode
(dense, bm25, hybrid). A retrieved chunk is
    relevant   if it belongs to one of the question's source documents
    evidence   if it is relevant and contains one of the question's evidence strings whole

Metrics per mode and question type (questions of type "none" have no sources and are only listed
with their top score; answering "not in the documents" is tested once an LLM is attached):
    hit@k            share of questions with a relevant chunk in the top k
    evidence@k       share with an evidence chunk in the top k (the answer is actually in context)
    all_sources@k    share whose source documents are all in the top k (matters for "multi")
                     (the top k includes chunks the version rule inserted among them, as the answer step sees it)
    mrr              mean of 1 / rank of the first relevant chunk (0 if not in the top `depth`)
    current_first    version questions: the first chunk from {current, superseded} sources is current
    ms_per_query     mean wall time per search (embedding + Qdrant)

Permission tests run hybrid search as the test's user (top `depth`):
    leaks            chunks from a forbidden source, or whose readable_by does not match the user
    outcome          answer: an evidence chunk is retrieved; refuse: no source chunk is retrieved;
                     partial: some but not all source documents are retrieved

Writes <results>/retrieval_<date>.json with model, settings and per-question details.

    python ingest/eval_retrieval.py config/kessler.toml
"""

import datetime as dt
import json
import sys
import time
import tomllib
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_parse import REPO, norm  # noqa: E402
from search import search, top_k  # noqa: E402

MODES = ("dense", "bm25", "hybrid")


def ranks(points, wanted):
    """1-based ranks of points whose doc_id is in wanted."""
    return [i for i, p in enumerate(points, 1) if p["payload"]["doc_id"] in wanted]


def evidence_ranks(points, sources, evidence):
    ev = [norm(e) for e in evidence]
    return [i for i, p in enumerate(points, 1)
            if p["payload"]["doc_id"] in sources and any(e in norm(p["payload"]["text"]) for e in ev)]


def eval_questions(cfg, questions, k, depth):
    per_q = []
    for q in questions:
        row = {"id": q["id"], "type": q["type"], "groups": q["allowed_groups"], "modes": {}}
        sources, old = set(q["source_ids"]), set(q.get("superseded_ids", []))
        for mode in MODES:
            t0 = time.perf_counter()
            pts = search(cfg, q["question"], q["allowed_groups"], mode, depth)
            ms = (time.perf_counter() - t0) * 1000
            r = ranks(pts, sources)
            # what the answer step sees: the top k plus chunks the version rule inserted among them
            top = top_k(pts, k)
            m = {"ms": round(ms), "top": [p["payload"]["chunk_id"] for p in top],
                 "inserted": sum(bool(p.get("inserted")) for p in top)}
            if q["type"] == "none":
                m["top_score"] = round(pts[0]["score"], 4) if pts else None
            else:
                er = evidence_ranks(pts, sources, q["evidence"])
                found = {p["payload"]["doc_id"] for p in top}
                m |= {"first_rank": r[0] if r else None, "first_evidence_rank": er[0] if er else None,
                      "hit": bool(found & sources), "evidence": bool(evidence_ranks(top, sources, q["evidence"])),
                      "all_sources": sources <= found}
                if old:
                    both = [p["payload"]["doc_id"] for p in pts if p["payload"]["doc_id"] in sources | old]
                    m["current_first"] = bool(both) and both[0] in sources
            row["modes"][mode] = m
        per_q.append(row)
    return per_q


def summarise(per_q):
    out = {}
    for mode in MODES:
        groups = defaultdict(list)
        for row in per_q:
            if row["type"] != "none":
                groups[row["type"]].append(row["modes"][mode])
                groups["all"].append(row["modes"][mode])
        s = {}
        for t, ms in sorted(groups.items()):
            n = len(ms)
            s[t] = {"n": n,
                    "hit@k": round(sum(m["hit"] for m in ms) / n, 3),
                    "evidence@k": round(sum(m["evidence"] for m in ms) / n, 3),
                    "all_sources@k": round(sum(m["all_sources"] for m in ms) / n, 3),
                    "mrr": round(sum(1 / m["first_rank"] for m in ms if m["first_rank"]) / n, 3)}
            s[t]["inserted"] = sum(m.get("inserted", 0) for m in ms)
            cf = [m["current_first"] for m in ms if "current_first" in m]
            if cf:
                s[t]["current_first"] = f"{sum(cf)}/{len(cf)}"
        times = [row["modes"][mode]["ms"] for row in per_q]
        s["ms_per_query"] = round(sum(times) / len(times))
        out[mode] = s
    return out


def eval_permissions(cfg, tests, questions, to_id, depth):
    everyone = cfg["permissions"]["everyone_group"]
    by_q = {q["id"]: q for q in questions}
    rows = []
    for t in tests:
        q = by_q[t["question_id"]]
        pts = search(cfg, t["question"], t["groups"], "hybrid", depth)
        allowed = set(t["groups"]) | {everyone}
        forbidden = {to_id[s] for s in t["forbidden_sources"]}
        leaks = [p["payload"]["chunk_id"] for p in pts
                 if p["payload"]["doc_id"] in forbidden or not allowed & set(p["payload"]["readable_by"])]
        sources = set(q["source_ids"])
        got = {p["payload"]["doc_id"] for p in pts} & sources
        has_evidence = bool(evidence_ranks(pts, sources, q["evidence"]))
        if t["expected"] == "answer":
            ok = has_evidence
        elif t["expected"] == "refuse":
            ok = not got
        else:
            ok = bool(got) and got != sources
        rows.append({"id": t["id"], "user": t["user"], "question": t["question_id"], "expected": t["expected"],
                     "leaks": leaks, "sources_retrieved": sorted(got), "evidence_retrieved": has_evidence,
                     "outcome_ok": ok})
    return rows


def main():
    cfg = tomllib.loads((REPO / "platform" / sys.argv[1]).read_text(encoding="utf-8"))
    ev, docs = cfg["evaluation"], cfg["documents"]
    k, depth = ev.get("k", 5), ev.get("depth", 10)
    truth = json.loads((REPO / docs["metadata"]).read_text(encoding="utf-8"))["documents"]
    to_id = {d["path"]: d["id"] for d in truth}
    questions = [json.loads(l) for l in (REPO / ev["questions"]).read_text(encoding="utf-8").splitlines()]
    for q in questions:
        q["superseded_ids"] = [to_id[s] for s in q.get("superseded_sources", [])]
    tests = [json.loads(l) for l in (REPO / ev["permission_tests"]).read_text(encoding="utf-8").splitlines()]
    index = json.loads((REPO / cfg["work"]["dir"] / "index_manifest.json").read_text(encoding="utf-8"))

    t0 = time.perf_counter()
    per_q = eval_questions(cfg, questions, k, depth)
    perms = eval_permissions(cfg, tests, questions, to_id, depth)
    result = {
        "run": "retrieval",
        "date": dt.date.today().isoformat(),
        "k": k, "depth": depth,
        "index": index,
        "settings": {"chunk": cfg["chunk"], "index": {x: cfg["index"][x] for x in ("prefetch",) if x in cfg["index"]}},
        "questions": len(questions),
        "summary": summarise(per_q),
        "permissions": {"tests": len(perms), "leaks": sum(len(r["leaks"]) for r in perms),
                        "outcome_ok": sum(r["outcome_ok"] for r in perms),
                        "by_expected": {e: f"{sum(r['outcome_ok'] for r in perms if r['expected'] == e)}/"
                                           f"{sum(r['expected'] == e for r in perms)}"
                                        for e in ("answer", "partial", "refuse")}},
        "seconds_total": round(time.perf_counter() - t0, 1),
        "per_question": per_q,
        "permission_tests": perms,
    }
    out = REPO / ev["results"]
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"retrieval_{result['date']}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    types = [t for t in result["summary"]["hybrid"] if t not in ("ms_per_query",)]
    print(f"{'type':<8} {'n':>3} | " + " | ".join(f"{m:^27}" for m in MODES))
    print(f"{'':<8} {'':>3} | " + " | ".join(f"{'hit  evid  all   mrr':^27}" for _ in MODES))
    for t in types:
        cells = []
        for m in MODES:
            s = result["summary"][m][t]
            cells.append(f"{s['hit@k']:.2f} {s['evidence@k']:.2f} {s['all_sources@k']:.2f} {s['mrr']:.2f}"
                         + (f" v{s['current_first']}" if "current_first" in s else "").ljust(6))
        print(f"{t:<8} {result['summary']['hybrid'][t]['n']:>3} | " + " | ".join(f"{c:^27}" for c in cells))
    print("ms/query:", {m: result["summary"][m]["ms_per_query"] for m in MODES})
    print("permissions:", result["permissions"])
    print(f"details in {path.relative_to(REPO)}")


if __name__ == "__main__":
    main()
