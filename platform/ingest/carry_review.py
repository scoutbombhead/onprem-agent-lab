#!/usr/bin/env python3
"""Carry manual review verdicts from an earlier answer run to a new one (standard library only).

A verdict is copied only when the new answer text is identical to the reviewed one, so every answer
that changed (and still fails the automatic check or has none) is listed for a fresh review. Covers the
questions and the permission tests where the user may read the answer (refuse tests stay automatic).

    python ingest/carry_review.py <old results.json> <new results.json>
"""

import json
import sys
from pathlib import Path


def main():
    old_path, new_path = Path(sys.argv[1]), Path(sys.argv[2])
    old = json.loads(old_path.read_text(encoding="utf-8"))
    new = json.loads(new_path.read_text(encoding="utf-8"))
    old_review = json.loads(old_path.with_name(old_path.stem + "_review.json").read_text(encoding="utf-8"))
    old_answers = {q["id"]: q["answer"] for q in old["questions"] + old.get("permission_tests", [])}
    by_q = {q["id"]: q for q in new["questions"]}
    # permission tests where the user may read the answer are reviewed like questions (refuse tests are not)
    perm = [{**by_q[p["question"]], **p, "question": by_q[p["question"]]["question"], "type": f"perm-{p['expected']}"}
            for p in new.get("permission_tests", [])
            if p["expected"] != "refuse" and p["question"] in by_q]

    review = {"_about": f"Verdicts copied from {old_path.name} where the answer text is identical; "
                        f"the rest reviewed by hand on {new['date']}."}
    todo = []
    for q in new["questions"] + perm:
        if q["type"] == "none" or q["ok"] is True:
            continue
        if q["id"] in old_review and old_answers.get(q["id"]) == q["answer"]:
            review[q["id"]] = old_review[q["id"]] | {"carried": True}
        else:
            todo.append(q)
    target = new_path.with_name(new_path.stem + "_review.json")
    target.write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(review) - 1} verdicts carried over; {len(todo)} answers need review -> {target.name}")
    for q in todo:
        missing = [f for f in q["facts"] if f not in q["facts_found"]]
        print(f"\n## {q['id']} {q['type']} auto={q['ok']} missing={missing}")
        print("Q:", q["question"])
        print("R:", q["reference"])
        print("A:", " ".join(q["answer"].split()))
        if q["id"] in old_review:
            print(f"   (1e verdict: {old_review[q['id']]['verdict']}: {old_review[q['id']]['note']})")


if __name__ == "__main__":
    main()
