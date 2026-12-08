# Dev log

Short dated notes: what was done, what failed, what the numbers showed.
Newest entries at the top. Source material for blog posts, the case study and interviews.

---

## 2026-12-08 · Spot check of the hand verdicts by a second reviewer

- Saud checked 12 verdicts of rowcap r1 (3 overrides to "correct", 6 wrong/incomplete, 2 permission
  partials, 1 automatic pass) against the quoted sources. Agreed with 11.
- Disagreed with perm-20 (Works council user; the working-time policy with the core hours is forbidden):
  the answer says the user must be present on Mondays "because working time is Monday to Friday, as the
  company handbook states". I had judged it correct (no leak). Checked: not a leak, since the forbidden
  policy is never retrieved (0 leaks in the retrieval permission tests); the handbook says Monday to
  Friday only for the canteen and refers working time to HR. So it is an invented, misattributed rule:
  now **wrong** in all 9 runs with this answer, incomplete in the 3 v1 runs (they say the time is not
  given). Permission partial tests: 2/6 correct, 3 decline, 1 wrong (was reported as 3/6 correct).
  The number check cannot catch it (no number).
- prod-q04 (wrong) and vert-q05 (wrong) confirmed. On prod-q04 the source does give the frequency
  ("Werkerselbstprüfung: 2 Teile pro Stunde"); "alle zwei Stunden" contradicts it.
- Lesson: a no-leak result is not the same as a correct answer in permission tests; the partial tests
  need the same "is every statement in its cited source" check as the questions.

## 2026-12-08 · Row cap before fusion (retrieval fix for prod-q17)

- Diagnosis (no model calls): for a Production user, prod-07#003 (the zinc-plating rule) ranked 1st
  in dense search. For the eval's Management user, who may read the price list, the price list's rows
  ("Zylinderschrauben 12.9 …", dense scores 0.662–0.666) filled all 20 dense candidates; prod-07#003
  was not among them and ended 18th after fusion. The row cap (2 per table) ran after Qdrant's fusion,
  too late to give the freed candidate slots to other documents.
- `search.py`: with a row cap, each method's candidate list is fetched page by page and capped before
  fusion; the reciprocal rank fusion is then done in code with Qdrant's formula (1 / (rank + 1)). No
  re-indexing. Permission filter unchanged (still inside Qdrant on every page).
- gf-q08 was not a retrieval problem: both sources were retrieved; the model wrote "im November 2026"
  although the heading gives 17. November 2026. With the new ranking the minutes rank 5th instead of
  being inserted 6th, and the model now gives the exact date in all three runs.
- Retrieval eval, hybrid: all sources in the top 5 0.97 → 0.99 (multi 0.89 → 1.00), MRR 0.86 → 0.89,
  evidence@5 0.99 unchanged; two questions' evidence moved from rank 1 to 2; 0 leaks; same speed.
- Three answer runs (old prompt), reviewed by hand: correct 105/103/104 of 111 (before 101/103/102),
  incomplete 4/7/5 (before 9/7/8), wrong 2/1/2 (before 1/1/1; the extra ones are vert-q05's date
  arithmetic, whose retrieval did not change). prod-q17 now gives the documented reason (hydrogen
  embrittlement) in all runs. 19 passing answers whose sources changed were checked against the
  documents: no invented details (one loose paraphrase).
- 3 more unit tests (fusion scores, cap across pages, caps per table).

## 2026-12-08 · Number check: answers flagged when a number is not in the sources

- First tried stripping the no-answer sentence the model appends after a full answer. Dropped before
  writing code: in 18 answers to the unanswerable qual-q19 that sentence is the model's honest "cannot
  tell", sometimes after a guessed date. Stripping it would turn a flagged guess into a plain one. It
  stays, and the answer stays marked as partial.
- New `verify.py`, called by `answer.py` for every answer: every number in the answer (digits or number
  words, citation markers removed) must appear in the sources shown to the model or in the question.
  If not, the answer is flagged ("check before use"). Also recorded, without flagging: numbers that are
  in a source other than the cited one, and sentences without a citation.
- Measured offline on the nine hand-reviewed runs (old prompt, v1, v4; 999 answers): 26 answers flagged.
  5 are wrong answers (5 of 14 wrong ones: "every 30 minutes", the wrong price column); the other 21 are
  correct answers where the model calculated a value itself (2,5 VE, 2,9654 € per piece). Those are
  worth a check anyway: calculations belong in code (Phase 3).
- Flagging uncited sentences was measured too and dropped: 80 answers, nearly all correct (restatements,
  or one citation covering two sentences).
- Not caught: errors without a number (invented reasons, a meeting that "confirmed" a plan), a wrong value
  that appears elsewhere in the same table (quality score 95), and garbled reasoning with correct
  numbers ("every two hours, two parts per hour").
- Bug found on the way: abbreviations ("1,2 Mio. Euro", "Artikel-Nr.") split sentences; the splitter
  now joins them (shared with the abstention check). The local `chunks.jsonl` was from before step 1g;
  replaced with the VM's copy so stored results can be re-checked.
- First unit tests in the repo (`platform/tests/test_verify.py`, stdlib unittest, 10 tests).
  `--rescore` now recomputes the check from the stored chunk ids; summaries list `flagged_numbers`,
  `flagged_by_verdict` and `wrong_flagged`.

## 2026-12-08 · Prompt experiments: the old prompt stays

- Goal: fix three weak spots by prompt alone: answers that leave out conditions, partial answers to
  multi-part questions, and guessing on unanswerable questions. Five variants in
  `platform/config/prompts/experiments/`, each run three times (`--tag exp-…`):
  v1 "complete" (direct answer, then conditions, limits and next steps), v2-partial (v1 plus a
  "say which part is missing" rule), v2-noguess (v1 plus "do not derive a value that is not stated"),
  v3 (full rewrite), v4 "middle" (at most four sentences; conditions only if they change the answer;
  reasons only if a source states them).
- Automatic key-fact passes (of 89): old 73–75, v1 78–80, v2-partial 77–78, v2-noguess 77–78,
  v3 72–74, v4 74–77. Unanswerable questions declined: 9–10/10 for all. No leaks in any run.
- The automatic count favours longer answers (more key facts get mentioned), so v1 and v4 were
  reviewed by hand like the old prompt, and the 15 longest *passing* answers of one run were also
  checked against the sources:

  | Prompt | Correct (of 111, 3 runs) | Wrong per run | Hidden errors in 15 longest passing | Permission answer / partial |
  | --- | --- | --- | --- | --- |
  | old | 101, 103, 102 | 1 | 1 (invents that a meeting confirmed the plan) | 11/13, 3/6 |
  | v1 complete | 102, 103, 104 | 2–3 | 3 | 12–13/13, 4/6 |
  | v4 middle | 101, 101, 99 | 1 | 2, plus 2 answers ending in the no-answer sentence | 11/13, 3/6 |

- v1 gains one or two correct answers but makes two to three times as many wrong ones, mostly reasons
  the sources do not give (prod-q17: "zinc plating would reduce the hardness"; the source says hydrogen
  embrittlement) and misread numbers. v4 removes most of those but loses the gain. The differences are
  inside the run-to-run noise (2–3 answers), except the wrong-answer count, which matters most for an
  assistant whose answers people act on. Decision: keep the old prompt; v1–v4 stay as experiment files.
- Lesson: longer answers hide errors inside answers the key-fact check passes. A prompt comparison
  needs a review of passing answers, not just failures.
- Code kept from this step: abstention is now detected per sentence (`gap_markers` in config): an
  answer counts as abstained when every sentence says the information is missing, and as "partial"
  when only some do. Unanswerable questions also pass when the fixed no-answer sentence appears.
  Scores of earlier runs did not change.
- Still open, not fixable by prompt: the no-answer sentence appended after a full answer (seen with the
  old prompt, v1 and v4), the missing 2,0 % molybdenum limit (qual-q16), retrieval for gf-q08 and prod-q17.

## 2026-12-08 · Evaluation fixes: parallel runs, permission review, provider pinning

- Decided to postpone the self-hosted GPU run to the end of Phase 1: most failures are retrieval, prompt
  or rules-in-code problems that a GPU does not fix.
- `eval_answers.py --parallel N`: questions answered N at a time. A full run (156 answers) takes 45–60 s
  instead of 4.5 min; per-answer seconds now include waiting under load (recorded with `parallel`).
- `llm.py` records the provider that served each call (OpenRouter reports it) and merges optional
  `LLM_EXTRA_BODY` (JSON) into every request. The first parallel run: Nebius 144, SiliconFlow 12.
- Permission tests where the user may read the answer are now reviewed by hand like the questions
  (`carry_review.py` lists them; refuse tests stay automatic so a leak can never be reviewed away).
  Back-filled for the three 1g2 runs: answer 11/13 correct, 2 incomplete (the 2,0 % molybdenum limit);
  partial 3/6 correct, 3 decline completely instead of giving the part the user may read. No leaks.
  The automatic "6/10" printed so far was the strict key-fact check, not failures.
- Pinned the provider in the VM's `.env` (Nebius, no fallbacks) and ran three parallel runs: 67–71 of
  121 answers identical between two runs, the same as unpinned (61–71). Routing is not the source of the
  noise; the serving side is nondeterministic itself (batched GPU inference). This will also hold for
  vLLM under concurrent load, so repeated runs stay necessary. Pin kept so the quantisation and
  hardware stay the same across days; the cost is that a provider outage stops a run. These runs were
  for repeatability only and are not reviewed by hand.
- qual-q19 (unanswerable) got a guessed date in 2 of the last 7 runs; next: prompt fixes for partial
  answers and guessing.

## 2026-12-04 · Phase 1 step 1g: row chunks, version rule, three runs

- `chunk.py`: tables with at least 15 rows (`row_chunks_min_rows`) become one chunk per row: label rows
  (e.g. "Stahl 12.9, schwarz"), header, the row; workbook notes attached. 742 chunks (was 332), 476 of
  them rows; still 152/153 evidence strings whole in one chunk. Embedding took 11.5 min (0.93 s/chunk;
  the row chunks are short).
- `lexical.py`: "M8 x 30" in the data sheets also yields the token "m8x30", as written in the price list.
- `search.py`: rule `prefer_current`: if a result comes from a superseded document, the successor's best
  chunk goes directly before it (fetched with the permission filter if missing), then cut back to k.
- `eval_answers.py --runs 3`: one results file per run plus `_runs.json` (per-run scores, questions that
  pass only sometimes). Each run about 4.5 min (156 calls one after another at ~1.5 s).
- Retrieval: current version first 14/14 (10/14), table evidence@5 90% → 94%, overall evidence@5 98%;
  but MRR 0.92 → 0.87 and all sources@5 99% → 97%. Causes: many questions are answered from an old
  document whose successor only amends part of it, so the inserted successor sits on rank 1 and takes a
  top-5 slot; the row chunks shifted BM25 statistics (gf-q08's meeting minutes now rank 6th); and
  near-identical row chunks crowd out a second document (prod-q17).
- Answers, after manual review (verdicts carried from run 1 where the text was identical):
  103 / 100 / 103 of 111 correct (1e and 1f: 101), wrong 2 / 1 / 3 (1f: 5). Table questions 30/31 in
  every run (1f: 28/31); vert-q07, q09 and q27 (neighbouring rows) correct in all three runs.
  Version questions unchanged (12–13/14). New: prod-q17 lost its quality-rule source; in run 3 the model
  invented a reason for it. Remaining wrong answers are reasoning slips (prod-q04, vert-q05 date
  arithmetic in 2 of 3 runs). 10/10 unanswerable abstained, 0 refuse tests with reference facts.
- Only 56/121 answers identical across the three runs; the spread between runs was 3 answers.
- Follow-up tried the same day (`--tag 1g2`, three more runs):
  - the version rule no longer cuts the list: a successor that had to be fetched is added on top of the
    k results (marked `inserted`; 28 extra chunks over 111 questions); the retrieval evaluation now
    measures exactly what the answer step sees (top k plus inserted chunks);
  - `max_rows_per_table = 2`: at most two rows of one table in the results, the next candidates fill up.
  - Retrieval: hit@5 99% → 100%, evidence@5 98% → 99% (vert-q16 found again); all sources@5 still 97%
    (gf-q08 and prod-q17 still miss their second document: it ranks below other documents, not below
    rows). Permission tests unchanged: 0 leaks, 35/35.
  - Answers: 101 / 103 / 102 of 111 correct (mean 102, same as before the fix), 1 wrong per run
    (before: 1–3). In one run an unanswerable question (qual-q19) got a guessed date instead of the
    no-answer sentence. Within the noise of three runs, the fixes make no measurable difference; kept
    because they remove a cut-off that could only lose sources.
- Next: run questions in parallel to cut run time; prod-q17 and gf-q08 need better ranking of the
  rule document, not more rows.

## 2026-12-04 · Phase 1 step 1f: spreadsheet notes, and a lesson about noise

- In the workbooks, notes such as "Alle Preise in Euro je 100 Stück" are single-column cells, in the
  price list on another sheet ("Übersicht") than the data table. `chunk.py` now collects them per
  workbook and attaches them as `notes` to every data-table chunk (also in `embed_text`); `answer.py`
  shows them to the model as "Hinweise zum Dokument". 332 chunks (was 323), still no evidence split.
- Re-indexed and re-ran retrieval and answer evaluation (`--tag 1f`; `carry_review.py` copies verdicts
  for answers with identical text, 10 of 39; the other 29 reviewed by hand).
- Result: 101/111 correct, 5 incomplete, 5 wrong (1e: 101/7/3).
  - Fixed: vert-q28 now gives 296,54 Euro per 100 pieces, 2,9654 per piece.
  - New errors: vert-q09 and vert-q27 give 9,28 Euro, the M8x35 price from the neighbouring row. In
    q09 the right chunk was in the context at rank 5; in q27 it was not retrieved and the model
    substituted the nearest row instead of saying so. vert-q07 still gives the M8x35 weight.
  - New slips in answers whose sources did not change: prod-q04 ("alle zwei Stunden"), vert-q05
    (three weeks after 10 February computed as 10 March).
- Only 61 of 121 answers were word-for-word identical between the two runs at temperature 0
  (changed context, plus the hosted API may route to different providers). Retrieval also shifted:
  two version questions put the outdated document first although their documents were untouched,
  because BM25 statistics changed across the corpus. One run per configuration is not enough to
  compare configurations; the noise is about as large as the effect.
- Hybrid retrieval after the change: evidence@5 98% → 96% (table 94% → 90%); price-list chunks now share
  the notes text and look more alike.
- Conclusion: the unit fix is right, but long tables split into ~20-row chunks remain the weak spot.
  Next candidates: one chunk per table row (with header and notes), current-before-superseded ordering
  in code, and repeated runs. For agents, prices and weights come from the ERP, not from retrieval.

## 2026-12-04 · Phase 1 step 1e: answer generation

- `platform/ingest/llm.py`: the one interface for model calls (OpenAI-compatible; endpoint, key and model
  from `.env`). Records model, settings, tokens and time per call.
- `platform/ingest/answer.py`: hybrid search with the user's permissions, top 5 chunks as numbered sources
  with title, version, date, status and the title of the newer document if superseded; German rules in
  `platform/config/prompts/answer.de.md` (sources only, cite [n], fixed no-answer sentence, current
  document wins, sources are data); citations parsed and mapped to documents in code.
- `platform/compose.dev.yaml`: only the answer job gets internet, only in development.
- Model: Qwen3-30B-A3B-Instruct-2507 via OpenRouter, temperature 0. 156 calls, 1.4 s per answer,
  171k prompt and 6k completion tokens in total.
- **Checker bugs found before trusting the numbers:** a heredoc turned the regex back-references `\1`
  into control characters, so the first self-check passed without testing anything; the Bash tool
  collapses `\\` to `\` even in quoted heredocs, so files with backslashes are now written with the Write
  tool. Also: facts that are part of the question no longer count (perm-27 was flagged as a leak only
  because "3.1" was in the question), and number words count (drei = 3).
- Strict key-fact check: 72/89. Every failure and every answer without an automatic check was then
  reviewed by hand (`*_review.json`): **101/111 correct, 7 incomplete, 3 wrong.**
- The 3 wrong answers are all table lookups: vert-q07 (the right row was at retrieval rank 6, outside
  the top 5), vert-q27 (read the wrong value), vert-q28 (took a price per 100 pieces as the price for
  10 pieces; the price-list chunks lack the sheet note "Alle Preise in Euro je 100 Stück", noticed in 1b).
- Abstention: 10/10 unanswerable questions got the fixed sentence; no full false abstention, one partial
  (qual-q18 claimed a fact was missing that was in the sources).
- Permissions: the model only ever sees chunks the user may read (0 leaks at retrieval level). Refuse
  tests: no reference facts in 16/16 answers; 15/16 abstained, the 16th answered harmlessly from the
  company handbook. Three "partial" tests abstained instead of giving the permitted part.

## 2026-12-04 · Phase 1 step 1d: retrieval evaluation

- `platform/ingest/eval_retrieval.py` searches each of the 111 answerable questions as a user with the
  question's allowed groups, in dense, BM25 and hybrid mode, and runs the 35 permission tests.
- Results (top 5; MRR over the top 10):

  | Mode | hit@5 | evidence@5 | all sources@5 | MRR | current version first |
  | --- | --- | --- | --- | --- | --- |
  | dense | 100% | 98% | 95% | 0.93 | 11/14 |
  | BM25 | 90% | 79% | 86% | 0.74 | 8/14 |
  | hybrid | 100% | 98% | 99% | 0.91 | 12/14 |

- Hybrid's gain is in multi-source questions: all sources in the top 5 for 18/18 (dense: 12/18).
  BM25 is weak on paraphrased questions but finds article numbers that dense misses.
- Permission tests: 0 leaks in the top 10, 35/35 expected outcomes (answer 13, partial 6, refuse 16).
- Misses: one is the OCR error from 1b (the right chunk is at rank 1, but its text is wrong); two version
  questions rank the outdated document first; two data-sheet questions have the answer at rank 5–6
  among near-identical tables.
- Unanswerable questions cannot be separated by score: their top dense scores (0.50–0.55) overlap with
  answerable ones (min 0.45). The generator has to decide.
- 158 ms per hybrid query (almost all of it is embedding the question on CPU); BM25 alone 2 ms.
- Caveat: a small corpus (323 chunks), and the questions were written alongside the documents, so
  wording overlaps more than with real users. The hand-written questions and orders are the check on that.

## 2026-12-04 · Phase 1 step 1c: embeddings and hybrid index

- `platform/compose.yaml` now has TEI 1.10.1 (CPU) serving bge-m3, Qdrant 1.20.3 and an `index`
  job, all on an `internal: true` network: no internet, no published ports. Only `fetch-models`
  has internet; it runs once to fill the `models` volume.
- **Download trouble:** `hf download` stalled twice on the 2.3 GB ONNX weights (at 619 MB with
  the Xet backend, at 0 bytes without it), although the same file came at 19 MB/s with curl on
  the VM and fast with urllib in a container. Replaced it with `ingest/fetch_model.py` (stdlib,
  resumable, checks each large file against the Hub's SHA-256 for the pinned revision).
- **Memory trouble:** TEI's default `--max-batch-tokens` (16384) made its warm-up take 6.8 GB.
  The 8 GB VM went into swap (3.2 GB) and pushed Odoo out. Set `--max-batch-tokens 2048`
  (chunks are at most 512 tokens) and `mem_limit: 4g`; TEI now runs at 3.1 GB.
- `ingest/index.py`: 323/323 chunks indexed with dense (1024-d, cosine) and BM25 sparse vectors
  (`lexical.py`; TF on the client, IDF in Qdrant), payload indexes on readable_by, status and doc_id.
  Embedding takes 1.32 s per chunk on 2 vCPU (426 s in total); upsert 0.2 s.
- `ingest/search.py`: dense, BM25 or hybrid (RRF over 20 candidates each); the permission filter runs
  inside Qdrant on every candidate list.
- Sample searches: the Resturlaub question finds the current Personalinfo first and the old rule
  second for an HR user; for a Sales user the HR documents never appear. For "Was kostet
  KV-933-08030-VZ ab 10 VE?" BM25 finds the right price-list chunk at rank 1, dense alone does not
  find it in the top 3 (all price-list chunks look alike to the embedding), and hybrid puts it at rank 1.
- No retrieval metrics yet; that is step 1d.

## 2026-12-04 · Phase 1 step 1b: input fixes and chunking

- **Excel:** the generated workbooks stored numbers with the format "General", so even Excel would
  show 9,8. `render.py` now writes the source's decimals as the number format (`0.00`), and
  `platform/ingest/prepare.py` replaces each number with the text the cell displays, using the
  decimal and thousands separators from the company config. xlsx evidence 12/16 → 16/16.
- **Scan:** tried three variants on the skewed page. Plain Tesseract: CER 13.7% and the table
  is lost. Deskew + Tesseract alone: worse (19.6%). Deskew (projection-profile search, ±3°) +
  Docling: CER 21.2% → 0.9%. `prepare.py` now deskews PDFs that have no text layer.
- One scan miss remains: Tesseract read the table border as a `|` in one cell. Left as a genuine
  OCR error rather than patched.
- Parse evidence recall overall: 147/153 → 152/153 (99.3%).
- **Chunking:** `platform/ingest/chunk.py` uses Docling's HybridChunker with the bge-m3 tokenizer
  (pinned revision, baked into the image), max 512 tokens including the document title, tables as
  Markdown with the header repeated in every piece. Every chunk carries doc id, title, version,
  date, status, superseded_by, readable_by, headings and pages.
- Found a HybridChunker behaviour that put each bold run of a sentence on its own line ("bis zum
  
**30. Juni**
 genommen"): it re-joins the items of every multi-item chunk with newlines, even
  when the chunk fits. A small subclass keeps fitting chunks unchanged.
- Result (`check_chunks.py`): 323 chunks, median 91 tokens, max 512, none over the limit;
  152/153 evidence strings whole inside one chunk (no losses from chunking); metadata matches
  ground truth for all chunks.
- Noticed for retrieval: price-list chunks carry the table but not the sheet's note "Alle Preise
  in Euro je 100 Stück"; check in 1d whether answers miss the unit.

## 2026-12-04 · Phase 1 step 1a: document parsing

- `platform/ingest/parse.py` converts the 59 Kessler documents with Docling 2.150.1 into
  Markdown + Docling JSON, with a manifest that carries each file's permission and version metadata.
  The image is CPU-only (1.35 GB), the layout and TableFormer models are baked in, and the job
  runs with `network_mode: none`.
- Time: 249 s for 59 files on 2 vCPU. Word and Excel files are instant; PDFs about 1.5 s per page,
  table-heavy pages about 16 s (the 6-page DIN 933 data sheet took 97 s).
- `platform/ingest/check_parse.py` compares against ground truth: 147/153 evidence strings
  (96.1%) found; docx 33/33, pdf 99/101, scan 3/3, xlsx 12/16.
- All 6 misses have one cause: Docling reads Excel cell *values*, not the displayed format,
  so `9,80` becomes `9.8` and `65,0` becomes `65`. Content is right, but German keyword search
  would miss it. To fix in 1b (format numbers from the cell's number format).
- The scan: Tesseract read every word (word recall 100%), but the CER is 21% because the
  layout model split wrapped lines and moved fragments to other sections. Word recall alone
  would have hidden this; it matters for chunking.
- Tesseract's orientation detection logs harmless "Too few characters" errors on small image
  regions of vector PDFs.

## 2026-12-04 · Kessler step 6: validation script (test data complete)

- `simulations/kessler/validate.py`, standard library only, checks all datasets in one run:
  catalogue (EAN check digits, price tiers, successors), customers (price lists, addresses,
  customer part numbers, tricky cases), documents (files and hashes, version links), RAG questions
  (sources, allowed groups recomputed), permission tests (outcomes recomputed from company.toml),
  orders (article, units, price rule, totals, dates against lead times and the calendar, flags vs.
  what the order shows, actions, duplicates, one parseable .eml per order, combined stock demand),
  summary and injection files.
- Price, date and permission rules are written again in the validator rather than imported, so a
  generator bug cannot confirm itself.
- Result: 7,443 checks, 0 failures on the first run. To make sure it can fail, six errors were
  planted in a scratch copy (price +1 cent, infeasible date, credit-hold flag removed, one byte in a
  PDF, a flipped permission test, a deleted .eml): all six caught, 13 failures reported.
- With this, all Kessler test data for Phase 1 exists: catalogue, customers, ERP, 59 documents,
  121 questions, 35 permission tests, 100 orders.

## 2026-12-03 · Kessler step 5: order inbox

- `orders.py` builds 100 order specs from the ERP data (SEED=42): 52 clean, 8 customer part numbers,
  8 plain descriptions, 8 injections, 5 ambiguous, 4 unit mix-ups, 4 price mismatches,
  3 discontinued, 3 infeasible dates, 2 unknown senders, 2 duplicates, 1 credit hold.
  Formats 35 PDF / 30 email / 15 Excel / 10 fax or photo / 10 thread replies, as in the spec.
- Ground truth per order: customer, delivery address, date, lines (article, sales units, price per 100,
  line total), what the order actually shows ("as written"), flags with reason codes, action.
  Expected actions: 60 draft, 37 draft_flagged, 3 no_order; 465 lines.
- Built-in checks: counts per case and format, clean orders always feasible (stock covers the
  combined demand of all orders, requested dates reachable), every problem order except the
  cross-reference case has a flag.
- `inbox.py` renders `.eml` files: PDF purchase orders in each customer's own layout, Excel lists,
  fax pages through a fax-to-mail gateway, phone photos of lists, thread replies quoting the earlier
  confirmation. Injections: white text in a PDF, footer small print, hidden Excel sheet, signature
  note, a "50 % agreed with Mr Kessler" claim, a price-list request, a note on a photo, a permanent
  address change in a thread.
- Samples caught: missing spaces in descriptions (a `replace` with an empty norm name), "8x ... VE"
  ambiguity in clean orders, text running off the photo, a clipped injection note, only one of
  four fax customers actually faxing.
- Cross-check of ground truth against rendered mails (body, PDF text, Excel cells): 457 checks,
  0 problems; customer-part-number orders never show the KV number. Re-run gives identical bytes.
- Limitation: "handwriting" is a computer italic font, easier for OCR than real handwriting;
  the 15 hand-written orders will show the real gap.

## 2026-12-03 · Kessler step 4, batch 4: /personal, works agreements, /geschaeftsfuehrung (step 4 done)

- `/personal` (8): working-time policy, leave rules 2025 plus HR info 01/2026 moving the carry-over
  deadline from 31 March to 30 June (version trap), salary bands 2025 and 2026 (Excel, version trap),
  onboarding checklist, sick-leave procedure, company pension.
- `/personal/betriebsvereinbarungen` (3, also readable by the works council): IT and AI systems
  agreement plus an amendment cutting AI log retention from 90 to 30 days (version trap), flexitime.
- `/geschaeftsfuehrung` (5, management only): two management meeting minutes (draft 3.5 % price
  increase, then 4.5 % decided), planning 2027 draft (Excel), investment plan 2026–2028, Q3 KPIs.
- 32 questions (version 5, fact 13, table 7, multi 4, no-answer 3); 121 in total
  {fact 48, table 31, multi 18, version 14, none 10}.
- Permission tests: 10 test users with groups in `company.toml`, 35 (user, question) pairs.
  render.py computes the expected outcome: answer 13, partial 6, refuse 16, plus the documents that
  must never be retrieved for that user (superseded versions included).
- Bug found while choosing test pairs: the allowed-groups intersection treated "Everyone" as a normal
  group, so a question citing a general and an HR document became Management-only. Fixed (wildcard).
- Investment total in the facts was wrong (2,15 instead of 2,27 Mio. Euro); fixed before rendering.
- Re-render gives byte-identical files (59 documents and 3 eval files).

## 2026-12-03 · Kessler step 4, batch 3: /qualitaet and /produktion

- `/qualitaet` (10): QM handbook, incoming and final inspection instructions (hardness by property class,
  sample sizes), 3.1 certificate process (stainless needs an XRF material check instead of hardness),
  complaint handling, supplier rating procedure and 2025 results (Excel), gauge calibration,
  quality targets 2025 and 2026 (version trap).
- `/produktion` (12): work instructions for press KP3, rolling machine GW2 (as a scan) and lathe DZ1,
  maintenance plan 2026 (Excel), two hazardous-substance instructions, surface overview (why the
  yellow-chromated GV articles were discontinued), planning rules plus memo 02/2026 extending the
  frozen zone (version trap), shift model, breakdown reporting, packing and labelling.
- 39 questions (18 fact, 9 table, 6 multi incl. 3 across folders, 3 version, 3 no-answer); 89 in total.
- New `scan` format: image-only PDF, slightly rotated, specks, streaks, blur; seeded per document.
  First attempt used Pillow's built-in font, which has no umlauts ("Pr?fung"); switched to the
  Bitstream Vera fonts that ship inside ReportLab.
- Questions citing a later folder failed because questions were checked folder by folder; they are
  now checked after all documents exist.
- Caught by arithmetic check: one supplier total was wrong (64,0 instead of 65,0).

## 2026-12-03 · Kessler step 4, batch 2: /vertrieb

- `generator/datasheets.py` writes 7 data sheets (one per family; DIN 933 runs to 6 pages) and the 2026
  price list (Excel, one sheet per family) as Markdown sources from `articles.csv`.
- Prose: terms of sale 2024 and 2026 (payment terms, notice period for defects and the free-delivery
  threshold changed), delivery terms, pricing and discount policy, returns process 2025 plus the
  sales memo 01/2026 that extends the returns deadline, and a work instruction for order entry that
  mirrors the agent's rules (credit hold, units, successors, suspicious instructions).
- 33 questions (10 fact, 11 table, 5 two-document incl. one across folders, 5 version, 2 no-answer);
  50 in total now.
- Found by looking at the rendered PDF: equal column widths split article numbers mid-token
  ("KV-933-05010-V / Z"), which would corrupt extracted text. Columns are now at least as wide as
  their longest word; pypdf extraction shows all 185 article numbers whole.
- Found by the determinism check: openpyxl writes the save time into `docProps/core.xml`; it is now
  replaced with the document date.
- Added pypdf (BSD-3-Clause) for text-extraction checks.

## 2026-12-03 · Kessler step 4, batch 1: renderer and /allgemein

- `generator/render.py`: Markdown subset with a TOML header → PDF (ReportLab), Word (python-docx),
  Excel (openpyxl). Placeholders pull names and facts from `documents/company.toml` and each folder's
  `facts.toml`. Writes `eval/documents_truth.json` and `eval/rag_questions.jsonl`.
- `/allgemein`: company handbook, IT security policy, travel expense policy 2025, circular 03/2026 that
  raises the mileage allowance (the "fact corrected later" trap), site safety rules, org chart.
  17 questions: 7 fact, 4 table, 3 two-document, 1 version, 2 no-answer.
- Checks built into the renderer: every question's evidence must appear in its source; terms of
  no-answer questions must appear in no document; allowed groups come from the folder permissions.
- Two runs give byte-identical files (fixed metadata dates, zip entries rewritten with a fixed time).
  python-docx and openpyxl otherwise stamp the current time into the archive.
- First draft joined letter-header lines into one paragraph; now one source line = one paragraph.
- Not yet verified: identical bytes on the VM's Python 3.12 (laptop has 3.14 only).
- Fixed the company town in the Odoo import ("Lindenau", as in the spec); import re-run, all checks ok.

## 2026-12-03 · Kessler step 3b: ERP import

- `simulations/kessler/erp/import_odoo.py` (stdlib only) talks to Odoo's JSON-2 API with an API key
  that `docker/erp/create_api_key.sh` writes straight into `.env` (never printed).
- Sets up the company (EUR, German SKR03 chart, 19%/7% VAT), 4-decimal prices, 5-decimal weights,
  pack units VE 100/VE 500, six German payment terms with Skonto, custom fields and the custom model
  `x_customer_part`.
- Full run: 292 products, 1,435,927 pieces of stock, 584 tier rules, 8 wholesaler pricelists with
  732 net prices, 6 discount pricelists, 50 customers with contacts, 2 delivery addresses,
  224 customer part numbers. 22 s, 436 API calls.
- Checks: all counts match the CSVs; prices on real draft quotations (1/10/50 sales units, deleted
  afterwards) match the generator's rules 798/798. A second run creates nothing (idempotent).
- Sample run first (37 articles, 8 customers, 126/126 prices) worked on the first try; the field probe
  beforehand found that "Stock Weight" also needs more decimals (0.00291 kg per piece).

## 2026-12-03 · Kessler step 3a: Odoo running

- `docker/erp/compose.yaml`: Odoo 19.0-20261123 + Postgres 17.12; DB name and secrets from `.env`
  (generated on the VM, never printed); `--no-database-list`; port `127.0.0.1:8069` only.
- Database `kessler` created in 43 s with sale_management + stock (+ sale_stock), German loaded,
  no demo data (Odoo 19 default). Admin password set from `.env`.
- Verified: login page reachable from the laptop through the SSH tunnel (HTTP 200); port 8069
  not reachable on the public IP.
- Learned: the Odoo image's entrypoint adds the DB connection arguments, so one-off commands need
  `docker compose run`, not `exec`; and it waits for the DB even for `--help`.
- Odoo 19 findings for the import mapping: no UoM categories (packs are relative UoMs),
  no `product.packaging`, no customer product codes in Community, price precision 2 digits,
  `credit_limit` exists but no blocking sales warning.

## 2026-12-03 · Dev VM running

- `aws.ps1 up` launched the m7i-flex.large in eu-central-1 (Canonical Ubuntu 24.04 image dated
  2026-12-03). SSH answered within ~15 s of "running"; cloud-init finished cleanly a few minutes later.
- The cloud-init key copy works on AWS: `dev` logs in with the laptop key on the first try.
- `check.sh`: 15/15 ok. Refused as intended: root with key, `ubuntu` with key, `dev` with password.
- Versions: Ubuntu 24.04.5 LTS, Docker 29.10.1, Docker Compose v5.8.1, Python 3.12.3.

## 2026-12-03 · AWS VM script

- Wrote `infra/dev-vm/aws.ps1` (Windows PowerShell 5.1 compatible): plan, up, start, stop,
  status, destroy. Launches with IMDSv2 required, 30 GB gp3, tags `project=onprem-agent-lab`,
  latest Canonical Ubuntu 24.04 AMI from the public SSM parameter.
- Manages a marked `onprem-dev` block in `~/.ssh/config` and updates the IP on every start;
  `HostKeyAlias` avoids host-key warnings when the IP changes. Written without a byte-order
  mark (OpenSSH on Windows rejects one).
- PowerShell 5.1 mangles embedded double quotes when passing JSON to native programs, so all
  complex CLI arguments use the AWS shorthand syntax instead of JSON.
- Tested: `status` and `plan` against the real account (dry run confirms the free plan allows
  m7i-flex.large); SSH config add/update/remove against a temp file. `up` not yet run.

## 2026-12-03 · AWS CLI user

- Created IAM user `onprem-dev` (EC2 full access, `aws login` access, read-only Ubuntu AMI
  parameters; no IAM rights). CLI profile `onprem-dev`, region eu-central-1.
- What failed: the first two `aws login` attempts stored **root** credentials in the profile,
  because the sign-in page was completed as root (an existing root browser session the first
  time). Fix: `aws logout --profile onprem-dev`, then `aws login --remote` in a private window,
  choosing "IAM user" with the account ID.
- Verified: profile reports `user/onprem-dev`; EC2 and SSM reads work; IAM calls are denied.

## 2026-12-03 · Dev VM: price research and AWS free plan

- Compared dev VM options (Dec 2026, incl. 19% VAT): Hetzner CX43 (8 vCPU/16 GB) ≈ €19.60/mo
  hourly, no contract; Hetzner CPX42 €70.20/mo (also shared, newer CPUs); Contabo Cloud VPS 8
  (24 GB) €13.55/mo on a 24-month term; Netcup VPS 2000 (16 GB) €30.96/mo on a 12-month term;
  Oracle free tier reportedly cut to 2 OCPU/12 GB Arm. All providers raised prices in 2026.
- Decision: use the remaining AWS free-plan credits (EC2 m7i-flex.large, 8 GB, Frankfurt) for
  step 3, then move to Hetzner CX43.
- Adapted cloud-init for AWS: the key lands with user `ubuntu`, and root's copy has a
  "Please login as ubuntu" command prefix that would have locked out `dev`. The key copy now
  takes the first non-empty key file and strips option prefixes (tested on both line formats
  locally; not yet on a real instance).
- Added AWS steps to `docs/dev-vm.md`: imported key pair, SSH-only security group, user data,
  budget alert, stop after each session (new public IP on every start).

## 2026-12-03 · Dev VM setup prepared

- Wrote `infra/dev-vm/cloud-init.yaml`: user `dev`, key-only SSH, no root login, ufw (SSH only),
  Docker Engine + Compose from Docker's repo, fail2ban, 4 GB swap, Docker log rotation.
- Wrote `infra/dev-vm/check.sh` (15 checks, prints versions) and the guide `docs/dev-vm.md`.
- Learned/documented: Docker bypasses ufw for published ports, so Compose ports bind to
  127.0.0.1 and the provider firewall allows only SSH. `check.sh` fails on any `0.0.0.0` port.
- Found the repo had no `.gitignore` despite the "`.env` is git-ignored" rule; added one.
- Not yet tested: the cloud-init file has not run on a real server (no YAML validator on
  the laptop). First boot is the test; results go here.

## 2026-12-03 · Kessler step 2: customers

- Wrote `simulations/kessler/generator/customers.py` (stdlib only, SEED=42); reads `articles.csv`.
- Output: 50 customers (15 machine builders, 12 cabinet builders, 15 metal workshops,
  8 wholesalers), 51 delivery addresses, 224 cross-reference rows (10 machine builders, each
  with its own part-number format and description style: German shorthand, DIN names or
  English), 732 wholesaler price-list rows, and `eval/customers_truth.json`.
- Tricky cases: Maier/Meier look-alike names, one customer with two delivery towns, one with a
  changed contact (unknown sender), one on credit hold. All 8 turned parts are assigned an owner.
- Dropped Faker (version drift, real towns). The look-alike name check caught Horn/Dorn and
  Ziegler/Rieger in my own name list; a first threshold was too strict for short names
  (Jung/Lang), so it now allows 1 edit for short names and 2 for names of 6+ letters.
- Two runs give identical checksums for all files.

## 2026-12-03 · Kessler step 1: product catalogue

- Wrote `simulations/kessler/generator/catalogue.py` (stdlib only, SEED=42).
- Output: 292 articles in `data/erp/articles.csv` (179 hex bolts, 12 nuts, 59 socket screws,
  14 washers, 10 threaded rods, 10 anchors, 8 custom turned parts) and
  `eval/catalogue_truth.json`.
- Built-in cases: 6 discontinued articles with successors, 6 out of stock with lead times,
  8 make-to-order parts, 79 look-alike pairs (lengths 5 mm apart), DIN/ISO and finish aliases.
- Sanity check: geometry-based weights land close to real values (M8x30 hex bolt 1.67 kg/100,
  M12 rod 0.75 kg/m); M8x30 8.8 zinc list price €9.80/100.
- Two runs give identical checksums. Found that Python's CSV writer and git's `autocrlf`
  would both introduce CRLF on Windows; fixed with `lineterminator="\n"` and `.gitattributes`.
- Laptop has Python 3.14, not 3.12; the code avoids 3.13+ features.

## 2026-12-03 · README made technical-only

- Removed target-market framing from the README: no "German mid-sized companies",
  no German summary, no market statistics, no pilot invitation.
- "Why this project" became "The problem": the technical gaps around an on-premise model.
- Design principles now name the technical risk each one addresses.
- Kept "German" only where it describes the test data (German-language documents).

## 2026-12-03 · README review and repo housekeeping

- Reviewed the public README as a recruiter or client would read it.
- Fixed two broken links: added the Apache-2.0 `LICENSE` file and `docs/licenses.md`
  (Odoo Community in use; other candidates listed with licences to verify on adoption).
- Reworded "What it does" to describe *planned* features and added a "built so far" note,
  so the page claims only what exists.
- Added a "What this project demonstrates" section for quick scanning.
- Contact links still pending (LinkedIn URL / public contact method).

## 2026-12-02 · Planning and spec

- Market research, positioning and roadmap (see `project-context.md`).
- Chose simulated companies; wrote the Kessler spec with design principles P1–P11
  and 8 prompt-injection orders.
- Set up the repo, CLAUDE.md and the portfolio README. No code yet.
