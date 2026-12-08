"""Tests for verify.py (rules in code are tested code).

    python -m unittest discover -s platform/tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingest"))
from verify import check, numbers, sentences, source_numbers  # noqa: E402

GAPS = ("enthalten die dokumente keine angabe",)
PRICE = "[1] Preisliste 2026 | Version 1.0\nM8x30 8.8 verzinkt: 9,80 Euro je 100 Stück, ab 10 VE 9,02 Euro."
RULE = "[2] Arbeitsanweisung | Version 2\nDie ersten drei Teile prüfen. Maßnahmenplan bis 30.04.2026."


class Numbers(unittest.TestCase):
    def test_answer_numbers_skip_citations_and_read_words(self):
        self.assertEqual(numbers("Drei Teile [2] kosten 9,02 Euro [1]."), ["9,02", "3"])

    def test_leading_zeros_and_thousands(self):
        self.assertEqual(numbers("Artikel KV-125-08 ab 20.000 Stück"), ["125", "8", "20000"])

    def test_source_numbers_include_parts_and_words(self):
        found = source_numbers(RULE)
        self.assertTrue({"3", "30", "4", "2026", "30.04.2026"} <= found)


class Sentences(unittest.TestCase):
    def test_no_split_after_day_number_or_abbreviation(self):
        text = "Die Presse kostet 1,2 Mio. Euro [1]. Ab 1. März gilt das, z. B. für Artikel-Nr. KV-1 [2]. Ende."
        self.assertEqual(len(sentences(text)), 3)


class Check(unittest.TestCase):
    def test_supported_answer_is_not_flagged(self):
        r = check("Der Preis ab 10 VE beträgt 9,02 Euro je 100 Stück [1].", "Was kostet M8x30?", [PRICE, RULE])
        self.assertFalse(r["flagged"])
        self.assertEqual(r["unsupported"], [])

    def test_calculated_or_invented_number_is_flagged(self):
        r = check("Der Stückpreis beträgt 0,0902 Euro [1].", "Was kostet ein Stück?", [PRICE, RULE])
        self.assertTrue(r["flagged"])
        self.assertEqual([u["value"] for u in r["unsupported"]], ["0,0902"])

    def test_numbers_from_the_question_are_allowed(self):
        r = check("Für 250 Stück gilt der Preis ab 10 VE [1].", "Ein Kunde bestellt 250 Stück.", [PRICE])
        self.assertFalse(r["flagged"])

    def test_number_from_another_source_is_miscited_not_flagged(self):
        r = check("Der Maßnahmenplan ist bis 30.04.2026 fällig [1].", "Bis wann?", [PRICE, RULE])
        self.assertFalse(r["flagged"])
        self.assertEqual({m["value"] for m in r["miscited"]}, {"30.04.2026"})

    def test_uncited_sentence_is_recorded_but_does_not_flag(self):
        r = check("Ja, das geht. Das gilt auch bei Eile und Termindruck. Preis 9,02 Euro [1].", "Geht das?", [PRICE])
        self.assertEqual(r["uncited"], ["Das gilt auch bei Eile und Termindruck."])
        self.assertFalse(r["flagged"])

    def test_gap_sentences_are_skipped(self):
        r = check("Preis 9,02 Euro [1]. Dazu enthalten die Dokumente keine Angabe.", "?", [PRICE], GAPS)
        self.assertEqual(r["uncited"], [])


if __name__ == "__main__":
    unittest.main()
