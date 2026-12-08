#!/usr/bin/env python3
"""Check a generated answer against its sources in code (design rule P1: flag, never guess).

The model writes the answer; this module checks what can be checked without a second model:

  unsupported   a number (amount, percentage, date part, article-number part) in the answer that is in
                none of the sources shown to the model and not in the question. Typical causes: an
                invented or misread value, or a value the model calculated itself (a deadline, a price
                per piece). Both should be checked by a person before anyone acts on them.
  miscited      a number that is in a source, but not in the sources its sentence cites
  uncited       a sentence that states something without a citation (sentences that only say the
                information is missing, and very short lead-ins like "Ja, das geht.", are exempt)

An answer is flagged if it has unsupported numbers. Uncited sentences and miscited numbers are recorded
but do not flag: measured over 999 reviewed answers (2026-12-08), uncited sentences were almost always
restatements or one citation covering two sentences, while every unsupported number was either wrong or
calculated by the model. Claims without numbers (an invented reason, say) are not caught; this check
narrows the review, it does not replace it.
"""

import re

CITATION = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
NUMBER_WORDS = {"null": "0", "eins": "1", "zwei": "2", "drei": "3", "vier": "4", "fünf": "5", "sechs": "6",
                "sieben": "7", "acht": "8", "neun": "9", "zehn": "10", "elf": "11", "zwölf": "12"}
WORDS = re.compile(r"\b(" + "|".join(NUMBER_WORDS) + r")\b", re.I)
# a sentence ends at . ! ? before a capital letter, but not after a day number ("am 17. November")
SENTENCE_END = re.compile(r"(?<=[.!?])(?<!\d\.)\s+(?=[A-ZÄÖÜ])")
ABBREVIATION = re.compile(r"(?:\b(?:mio|mrd|tsd|nr|ca|bzw|ggf|inkl|zzgl|evtl|vgl|usw|etc|abs|art|std|min|max|"
                          r"st|stk|dr|hr|fr|kap|bspw|ff)|\b[a-zäöü])\.$", re.I)
SHORT = 3  # sentences of at most this many words need no citation ("Ja, das geht.")


def norm(token):
    """'08' and '8' are the same number; a thousands separator is optional (6.000 = 6000)."""
    if token.isdigit():
        return token.lstrip("0") or "0"
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):
        return token.replace(".", "")
    return token


def numbers(text):
    """Numbers in an answer, in digits or as words (drei Monate = 3); citation markers removed."""
    text = CITATION.sub(" ", text)
    return [norm(t) for t in NUMBER.findall(text)] + [NUMBER_WORDS[w.lower()] for w in WORDS.findall(text)]


def source_numbers(text):
    """Every number a source contains, also split into parts (30.04.2026 contains 30, 4 and 2026)
    and with number words as digits (drei Teile = 3 Teile)."""
    found = set()
    for t in NUMBER.findall(text):
        found.add(norm(t))
        found.update(norm(p) for p in re.split(r"[.,]", t) if p)
    found.update(NUMBER_WORDS[w.lower()] for w in WORDS.findall(text))
    return found


def sentences(text):
    """Split at sentence ends, but not after an abbreviation ("1,2 Mio. Euro", "Artikel-Nr. KV-…", "z. B.")."""
    out = []
    for piece in SENTENCE_END.split(text.strip()):
        if out and ABBREVIATION.search(out[-1]):
            out[-1] += " " + piece
        else:
            out.append(piece)
    return [s.strip() for s in out if s.strip()]


def check(answer, question, sources, gap_markers=()):
    """answer: the model's text; sources: the texts shown to the model, in order ([1] = sources[0]);
    gap_markers: lower-case phrases that mark a sentence as 'not in the sources'."""
    per_source = [source_numbers(s) for s in sources]
    anywhere = set().union(*per_source) if per_source else set()
    asked = source_numbers(question)
    out = {"unsupported": [], "miscited": [], "uncited": []}
    for s in sentences(answer):
        cited = {int(n) for m in CITATION.findall(s) for n in re.split(r"\s*[,;]\s*", m)}
        plain = CITATION.sub("", s).strip()
        if any(m in plain.lower() for m in gap_markers):
            continue
        if not cited and len(plain.split()) > SHORT:
            out["uncited"].append(plain)
        in_cited = set().union(*(per_source[n - 1] for n in cited if 1 <= n <= len(per_source)))
        for value in dict.fromkeys(numbers(s)):
            if value in asked:
                continue
            if value not in anywhere:
                out["unsupported"].append({"value": value, "sentence": plain})
            elif cited and value not in in_cited:
                out["miscited"].append({"value": value, "sentence": plain})
    out["flagged"] = bool(out["unsupported"])
    return out
