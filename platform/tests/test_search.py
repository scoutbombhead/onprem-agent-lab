"""Tests for the row cap before fusion and the reciprocal rank fusion in search.py (no Qdrant needed).

    python -m unittest discover -s platform/tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingest"))
import search  # noqa: E402


def point(chunk_id):
    return {"id": chunk_id, "score": 0.0, "payload": {"chunk_id": chunk_id}}


class Fusion(unittest.TestCase):
    def test_rrf_matches_qdrant_scores(self):
        # first in both lists: 1/2 + 1/2; first in one list and 7th in the other: 1/2 + 1/8
        dense = [point("a"), point("b")] + [point(f"x{i}") for i in range(5)]
        sparse = [point("a")] + [point(f"y{i}") for i in range(5)] + [point("b")]
        fused = search.rrf([dense, sparse], 3)
        self.assertEqual([p["id"] for p in fused[:2]], ["a", "b"])
        self.assertAlmostEqual(fused[0]["score"], 1.0)
        self.assertAlmostEqual(fused[1]["score"], 1 / 3 + 1 / 8)


class RowCap(unittest.TestCase):
    def setUp(self):
        # a method whose first 50 results are rows of one price table, then two text chunks
        self.results = [point(f"vert-22#t01r{i:03d}") for i in range(50)] + [point("prod-07#003"), point("qual-03#004")]
        self.calls = []

        def fake_call(method, url, body):
            self.calls.append(body["offset"])
            return {"result": {"points": self.results[body["offset"]:body["offset"] + body["limit"]]}}
        self.real_call, search.call = search.call, fake_call

    def tearDown(self):
        search.call = self.real_call

    def test_rows_of_one_table_cannot_fill_the_candidate_list(self):
        got = [p["id"] for p in search.candidates("url", {"using": "dense"}, {}, 4, 2)]
        self.assertEqual(got, ["vert-22#t01r000", "vert-22#t01r001", "prod-07#003", "qual-03#004"])
        self.assertGreater(len(self.calls), 1)  # had to page past the rows

    def test_rows_of_different_tables_are_capped_separately(self):
        self.results = [point("a#t01r001"), point("a#t01r002"), point("a#t01r003"), point("a#t02r001")]
        got = [p["id"] for p in search.candidates("url", {}, {}, 10, 2)]
        self.assertEqual(got, ["a#t01r001", "a#t01r002", "a#t02r001"])


if __name__ == "__main__":
    unittest.main()
