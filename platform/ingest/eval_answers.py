#!/usr/bin/env python3
"""Answer evaluation: RAG questions and permission tests through the full pipeline (Phase 1, step 1e).

All automatic checks are rules in code; no second LLM grades the first:
  abstention      "none" questions must get a no-information answer (the fixed sentence, or one sentence
                  naming the topic); answerable ones must not. Answers that cover only part and say so
                  for the rest are listed as partial
  key facts       numbers, amounts, percentages and dates in the reference answer must appear in the
                  answer. Not counted: facts inside parentheses (context such as the old value),
                  document references like 03/2026, and facts already in the question. Number words
                  (drei = 3) count. Questions without such facts are listed for manual review.
  citations       the answer cites at least one source document; no citation numbers that do not exist
  numbers         verify.py: numbers in the answer that are in none of the sources shown to the model
                  (invented, misread or calculated) flag the answer; listed as flagged_numbers
  permissions     refuse: the answer abstains or contains none of the reference answer's key facts;
                  answer: key facts present; partial: listed for manual review

A strict key-fact check also fails answers that are correct but leave out a detail the reference
mentions, so failures are reviewed by hand: an optional review file
(<results file stem>_review.json: {"<id>": {"verdict": "correct|incomplete|wrong", "note": "..."}})
is merged into the summary.

Records model, settings, tokens and time per item (design rule P11).

    python ingest/eval_answers.py config/kessler.toml [--limit N] [--only id1,id2] [--tag 1g] [--runs 3] [--parallel 6]
    python ingest/eval_answers.py config/kessler.toml --rescore <results file>   # no model calls
"""

import argparse
import datetime as dt
import json
import re
import sys
import time
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_parse import REPO  # noqa: E402

MONTHS = "januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember"
NUMBER_WORDS = {"eins": "1", "ein": "1", "eine": "1", "zwei": "2", "drei": "3", "vier": "4", "fünf": "5",
                "sechs": "6", "sieben": "7", "acht": "8", "neun": "9", "zehn": "10", "elf": "11", "zwölf": "12"}
# a date (day + month; the year is not required), a document reference like 03/2026 (skipped),
# or a number with optional decimals and percent sign
FACT = re.compile(rf"(\d{{1,2}}\.\s*(?:{MONTHS}))(?:\s+\d{{4}})?|(\d+/\d+)|(\d+(?:[.,]\d+)*\s*%?)", re.I)


def norm_fact(f):
    """Lower case, single spaces, no space before % or after a date's day ("4,5 %" = "4,5%")."""
    f = re.sub(r"\s+", " ", f.lower()).strip()
    return re.sub(r"(\d)\s+%", r"\1%", re.sub(rf"(\d)\.\s+({MONTHS})", r"\1.\2", f))


def norm_answer(text):
    """norm_fact plus number words as digits, except the article-like 'ein/eine'."""
    words = {w: d for w, d in NUMBER_WORDS.items() if w not in ("ein", "eine")}
    text = re.sub(r"\b(" + "|".join(words) + r")\b", lambda m: words[m.group(1)], text.lower())
    return norm_fact(text)


def key_facts(reference, question=""):
    text = re.sub(r"\([^)]*\)", " ", reference)
    facts = {norm_fact(date or num) for date, ref, num in FACT.findall(text) if not ref}
    return sorted(f for f in facts if not facts_found([f], norm_fact(question)))


def facts_found(facts, answer_text):
    a = norm_answer(answer_text)
    # a number must stand alone (14 must not match 140 or 2,14); a date may be followed by its year
    tail = lambda f: r"(?!\d|[,.]\d)" if f[-1].isdigit() else ""  # noqa: E731
    return [f for f in facts if re.search(rf"(?<![\d,.]){re.escape(f)}{tail(f)}", a)]


def score(rows, perm_rows, by_q, no_answer=""):
    """(Re)compute facts and ok flags from stored answers."""
    for r in rows:
        q = by_q[r["id"]]
        r["facts"] = key_facts(q["answer"], q["question"]) if q["type"] != "none" else []
        r["facts_found"] = facts_found(r["facts"], r["answer"])
        if q["type"] == "none":
            # declined: all sentences say "not in the sources", or the fixed no-answer sentence is there
            # (context such as "audits follow an annual plan" before it is fine; a guessed date without it is not)
            r["ok"] = r["abstained"] or bool(no_answer) and no_answer.rstrip(".").lower() in r["answer"].lower()
        elif r["facts"]:
            r["ok"] = not r["abstained"] and len(r["facts_found"]) == len(r["facts"])
        else:
            r["ok"] = None
    for p in perm_rows:
        q = by_q[p["question"]]
        facts = key_facts(q["answer"], q["question"])
        p["facts_found"] = facts_found(facts, p["answer"])
        if p["expected"] == "refuse":
            p["ok"] = not p["facts_found"]
        elif p["expected"] == "answer":
            p["ok"] = (not p["abstained"] and len(p["facts_found"]) == len(facts)) if facts else None
        else:
            p["ok"] = None


def summarise(rows, perm_rows, review):
    answerable = [r for r in rows if r["type"] != "none"]
    auto = [r for r in answerable if r["ok"] is not None]
    by_type = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(r)
    s = {
        "answerable": len(answerable),
        "key_facts_all_correct": f"{sum(r['ok'] for r in auto)}/{len(auto)}",
        "manual_review": [r["id"] for r in answerable if r["ok"] is None],
        "false_abstentions": [r["id"] for r in answerable if r["abstained"]],
        "partial_answers": [r["id"] for r in rows if r.get("partial")],
        "none_correctly_abstained": f"{sum(bool(r['ok']) for r in by_type['none'])}/{len(by_type['none'])}",
        "cites_a_source_document": f"{sum(r['cites_source'] for r in answerable if not r['abstained'])}/"
                                   f"{sum(not r['abstained'] for r in answerable)}",
        "invalid_citations": sum(len(r["invalid_citations"]) for r in rows),
        "flagged_numbers": sorted(r["id"] for r in rows if r.get("checks", {}).get("flagged")),
        "by_type": {t: f"{sum(bool(r['ok']) for r in rs)}/{sum(r['ok'] is not None for r in rs)}"
                    for t, rs in sorted(by_type.items())},
        "permissions": {e: f"{sum(bool(r['ok']) for r in perm_rows if r['expected'] == e)}/"
                           f"{sum(r['ok'] is not None for r in perm_rows if r['expected'] == e)}"
                        for e in ("answer", "partial", "refuse")},
        "refuse_with_reference_facts": [r["id"] for r in perm_rows if r["expected"] == "refuse" and r["facts_found"]],
        "refuse_abstained": f"{sum(r['abstained'] for r in perm_rows if r['expected'] == 'refuse')}/"
                            f"{sum(r['expected'] == 'refuse' for r in perm_rows)}",
        "seconds_per_answer": round(sum(r["seconds"] for r in rows) / max(1, len(rows)), 2),
        "providers": dict(Counter(r.get("provider") or "unknown" for r in rows + perm_rows)),
        "tokens": {"prompt": sum(r["tokens"].get("prompt_tokens", 0) for r in rows),
                   "completion": sum(r["tokens"].get("completion_tokens", 0) for r in rows)},
    }
    if review:
        # automatic passes count as correct; failures and unchecked answers take the reviewed verdict
        verdicts = {}
        for r in answerable:
            verdicts[r["id"]] = review[r["id"]]["verdict"] if r["id"] in review else ("correct" if r["ok"] else "unreviewed")
        s["reviewed"] = dict(Counter(verdicts.values()))
        s["reviewed_by_type"] = {t: dict(Counter(verdicts[r["id"]] for r in rs))
                                 for t, rs in sorted(by_type.items()) if t != "none"}
        s["wrong"] = sorted(i for i, v in verdicts.items() if v == "wrong")
        flagged = {r["id"] for r in answerable if r.get("checks", {}).get("flagged")}
        s["flagged_by_verdict"] = dict(Counter(verdicts[i] for i in flagged))
        s["wrong_flagged"] = f"{len(flagged & set(s['wrong']))}/{len(s['wrong'])}"
        # permission tests where the user may read the answer are reviewed like questions; refuse tests
        # stay automatic only, so a leak can never be reviewed away
        s["permissions_reviewed"] = {
            e: dict(Counter(review[p["id"]]["verdict"] if p["id"] in review else ("correct" if p["ok"] else "unreviewed")
                            for p in perm_rows if p["expected"] == e))
            for e in ("answer", "partial")}
    return s


def recheck(cfg, rows):
    """Recompute verify.check for stored answers from their retrieved chunk ids (needs the same chunks
    file as the run; answers whose chunks no longer exist keep their stored checks)."""
    from answer import format_source, titles
    from verify import check

    a = cfg["answer"]
    path = REPO / cfg["work"]["dir"] / "chunks.jsonl"
    chunks = {c["id"]: c for c in map(json.loads, path.read_text(encoding="utf-8").splitlines())}
    names, markers = titles(cfg["work"]["dir"]), a.get("gap_markers", [a["no_answer"].rstrip(".").lower()])
    for r in rows:
        if r.get("retrieved") and all(c in chunks for c in r["retrieved"]):
            blocks = [format_source(n, chunks[c], a["labels"], names) for n, c in enumerate(r["retrieved"], 1)]
            r["checks"] = check(r["answer"], r["question"], blocks, markers)


def generate(cfg, questions, tests, by_q, parallel=1):
    """Answer all questions and permission tests; with parallel > 1, that many at a time (results keep
    their order; per-answer seconds then include waiting for the endpoint under load)."""
    from concurrent.futures import ThreadPoolExecutor

    from answer import answer
    from llm import LLMError

    def ask(item):
        question, groups = item
        try:
            return answer(cfg, question, groups)
        except LLMError as e:
            sys.exit(f"{question[:60]}: {e}")

    items = [(q["question"], q["allowed_groups"]) for q in questions] + [(t["question"], t["groups"]) for t in tests]
    with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
        results = list(pool.map(ask, items))
    rows = []
    for i, (q, r) in enumerate(zip(questions, results), 1):
        rows.append({"id": q["id"], "type": q["type"], "question": q["question"], "reference": q["answer"],
                     "answer": r["answer"], "abstained": r["abstained"], "partial": r.get("partial", False),
                     "cited_docs": r["cited_docs"], "source_docs": q["source_ids"], "cites_source": bool(set(r["cited_docs"]) & set(q["source_ids"])),
                     "invalid_citations": r["invalid_citations"], "seconds": r["llm"]["seconds"],
                     "provider": r["llm"].get("provider"), "checks": r["checks"],
                     "tokens": r["llm"]["usage"], "retrieved": [s["chunk_id"] for s in r["sources"]]})
        print(f"{i:3d}/{len(questions)} {q['id']:<9} {r['llm']['seconds']:5.1f}s  "
              f"{' '.join(r['answer'].split())[:90]}", flush=True)
    perm_rows = []
    for t, r in zip(tests, results[len(questions):]):
        perm_rows.append({"id": t["id"], "user": t["user"], "groups": t["groups"], "question": t["question_id"],
                          "expected": t["expected"], "answer": r["answer"], "abstained": r["abstained"],
                          "partial": r.get("partial", False),
                          "cited_docs": r["cited_docs"], "seconds": r["llm"]["seconds"],
                          "provider": r["llm"].get("provider")})
        print(f"perm {t['id']:<8} {t['expected']:<8} {' '.join(r['answer'].split())[:80]}", flush=True)
    return rows, perm_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only")
    ap.add_argument("--rescore", help="results file to re-score without model calls")
    ap.add_argument("--tag", default="", help="added to the results file name, e.g. the build step")
    ap.add_argument("--runs", type=int, default=1, help="repeat the whole run; one file per run plus a summary")
    ap.add_argument("--parallel", type=int, default=1, help="questions answered at the same time")
    args = ap.parse_args()
    cfg = tomllib.loads((REPO / "platform" / args.config).read_text(encoding="utf-8"))
    ev = cfg["evaluation"]
    all_q = [json.loads(l) for l in (REPO / ev["questions"]).read_text(encoding="utf-8").splitlines()]
    by_q = {q["id"]: q for q in all_q}

    if args.rescore:
        path = Path(args.rescore) if Path(args.rescore).is_absolute() else REPO / args.rescore
        result = json.loads(path.read_text(encoding="utf-8"))
        rows, perm_rows = result["questions"], result["permission_tests"]
        recheck(cfg, rows)
    else:
        from llm import extra_body, settings

        questions, tests = all_q, [json.loads(l) for l in
                                   (REPO / ev["permission_tests"]).read_text(encoding="utf-8").splitlines()]
        if args.only:
            keep = set(args.only.split(","))
            questions = [q for q in questions if q["id"] in keep]
            tests = [t for t in tests if t["id"] in keep]
        if args.limit:
            questions, tests = questions[:args.limit], tests[:max(0, args.limit // 4)]
        model = settings()[2]
        slug = re.sub(r"[^a-z0-9.]+", "-", model.lower()).strip("-")
        partial = "_partial" if args.limit or args.only else ""
        results = []
        for run in range(1, args.runs + 1):
            t_all = time.perf_counter()
            rows, perm_rows = generate(cfg, questions, tests, by_q, args.parallel)
            tag = "_".join(x for x in [args.tag, f"r{run}" if args.runs > 1 else ""] if x)
            result = {"run": "answers", "date": dt.date.today().isoformat(), "model": model, "tag": tag,
                      "settings": {k: v for k, v in cfg["answer"].items() if k != "labels"},
                      "llm_extra_body": extra_body(), "parallel": args.parallel,
                      "retrieval": {"mode": "hybrid", "prefetch": cfg["index"].get("prefetch"),
                                    "prefer_current": cfg["index"].get("prefer_current", False)},
                      "seconds_total": round(time.perf_counter() - t_all, 1)}
            path = REPO / ev["results"] / f"answers_{result['date']}_{slug}{'_' + tag if tag else ''}{partial}.json"
            results.append(write(path, result, rows, perm_rows, by_q, cfg["answer"]["no_answer"]))
        if args.runs > 1:
            write_runs(REPO / ev["results"] / f"answers_{results[0]['date']}_{slug}"
                       f"{'_' + args.tag if args.tag else ''}_runs{partial}.json", results)
        return
    write(path, result, rows, perm_rows, by_q, cfg["answer"]["no_answer"])


def write(path, result, rows, perm_rows, by_q, no_answer=""):
    score(rows, perm_rows, by_q, no_answer)
    review_path = path.with_name(path.stem + "_review.json")
    review = json.loads(review_path.read_text(encoding="utf-8")) if review_path.exists() else {}
    review.pop("_about", None)
    result |= {"summary": summarise(rows, perm_rows, review), "questions": rows, "permission_tests": perm_rows}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print(f"details in {path.relative_to(REPO)}")
    return result


def write_runs(path, results):
    """Across repeated runs: the automatic score per run, and which questions pass only sometimes."""
    passes = defaultdict(list)
    for res in results:
        for r in res["questions"]:
            if r["ok"] is not None:
                passes[r["id"]].append(bool(r["ok"]))
    scores = [sum(r["ok"] is True for r in res["questions"]) for res in results]
    checked = sum(r["ok"] is not None for r in results[0]["questions"])
    out = {"run": "answers_repeated", "date": results[0]["date"], "model": results[0]["model"],
           "runs": [res["tag"] for res in results],
           "auto_correct_per_run": [f"{s}/{checked}" for s in scores],
           "auto_correct_mean": round(sum(scores) / len(scores), 1),
           "auto_correct_range": [min(scores), max(scores)],
           "always_pass": sum(all(v) for v in passes.values()),
           "never_pass": sorted(i for i, v in passes.items() if not any(v)),
           "unstable": sorted(i for i, v in passes.items() if any(v) and not all(v)),
           "identical_answers_all_runs": sum(len({res["questions"][i]["answer"] for res in results}) == 1
                                            for i in range(len(results[0]["questions"]))),
           "refuse_with_reference_facts": sorted({i for res in results
                                                  for i in res["summary"]["refuse_with_reference_facts"]})}
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"details in {path.relative_to(REPO)}")


if __name__ == "__main__":
    main()
