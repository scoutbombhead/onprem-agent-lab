#!/usr/bin/env python3
"""Split parsed documents into retrieval chunks with permission and version metadata (Phase 1, step 1b).

Company-agnostic: settings come from platform/config/<company>.toml, documents from the parse
step's manifest. Runs in the ingest container without network access.

How chunks are made (Docling's HybridChunker):
  - split along the document structure first (sections, lists, tables), then merge small
    neighbouring pieces and split oversized ones, up to max_tokens of the embedding model's tokenizer
  - tables are kept as Markdown; a table split across chunks repeats its header row in each
  - every chunk carries the document's metadata, so retrieval can filter by who may read it and
    whether the document is current, and answers can cite title, version and page

Output: <work dir>/chunks.jsonl, one chunk per line:
    id, doc_id, path, title, version, date, status, superseded_by, readable_by, scanned,
    headings, pages, notes, tokens, text (the chunk itself), embed_text (title + headings + notes + text)

Lookup tables (at least row_chunks_min_rows rows, e.g. price lists and data sheets): one chunk per row,
with the header (and label rows) repeated, so a search for one article finds exactly its row instead
of a ~20-row slice that looks like its neighbours.

Spreadsheets: notes in single-column cells (units, validity, weighting) are attached to every chunk
that holds a data table, because they often sit on another sheet than the table they explain.

    python ingest/chunk.py config/kessler.toml
"""

import json
import os
import sys
import tomllib
from collections import Counter
from pathlib import Path

REPO = Path(os.environ.get("REPO", "/repo"))
TOKENIZERS = Path(os.environ.get("TOKENIZERS_PATH", "/opt/tokenizers"))
META_KEYS = ("doc_id", "path", "title", "version", "date", "status", "superseded_by", "readable_by", "scanned")


def make_chunker(c):
    """Returns a factory: max_tokens -> chunker, plus the tokenizer used for counting."""
    from docling_core.transforms.chunker.hierarchical_chunker import ChunkingDocSerializer, ChunkingSerializerProvider
    from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
    from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
    from docling_core.transforms.serializer.markdown import MarkdownTableSerializer

    class MarkdownTables(ChunkingSerializerProvider):
        """Tables as Markdown rows instead of Docling's default 'row, column = value' triplets."""

        def get_serializer(self, doc):
            return ChunkingDocSerializer(doc=doc, table_serializer=MarkdownTableSerializer())

    class KeepFittingChunks(HybridChunker):
        """HybridChunker re-joins the items of every multi-item chunk with newlines, even when the
        chunk already fits; that puts each bold run of a sentence on its own line. Chunks that fit
        keep the serializer's text; only oversized ones are split."""

        def _split_by_doc_items(self, doc_chunk, doc_serializer):
            if self._count_chunk_tokens(doc_chunk) <= self.max_tokens:
                return [doc_chunk]
            return super()._split_by_doc_items(doc_chunk, doc_serializer)

    base = HuggingFaceTokenizer.from_pretrained(model_name=str(TOKENIZERS / c["tokenizer"]),
                                                max_tokens=c["max_tokens"])

    def chunker(max_tokens):
        tok = HuggingFaceTokenizer(tokenizer=base.tokenizer, max_tokens=max_tokens)
        return KeepFittingChunks(tokenizer=tok, merge_peers=True, repeat_table_header=True,
                                 serializer_provider=MarkdownTables())

    return chunker, base


def has_data_table(ch):
    from docling_core.types.doc import TableItem

    return any(isinstance(i, TableItem) and i.data.num_cols > 1 for i in ch.meta.doc_items)


def spreadsheet_notes(doc, tokenizer, max_tokens):
    """In a workbook, notes such as 'Alle Preise in Euro je 100 Stück' sit in single-column cells,
    often on another sheet than the data table they explain. Collect them (all single-column tables
    except the first, which is the title) so every data-table chunk can carry them."""
    from docling_core.types.doc import TableItem

    single = [i for i, _ in doc.iterate_items() if isinstance(i, TableItem) and i.data.num_cols == 1]
    lines = [cell.text.strip() for t in single[1:] for cell in t.data.table_cells if cell.text.strip()]
    out = []
    for line in lines:
        if tokenizer.count_tokens(" ".join(out + [line])) > max_tokens:
            break
        out.append(line)
    return " ".join(out)


def table_rows(table):
    """One Markdown snippet per data row of a lookup table: label rows, header row, the row itself.

    The header is the first row whose cells are all filled; rows above it (e.g. 'Stahl 12.9, schwarz')
    are labels that every row snippet repeats."""
    grid = [[" ".join(c.text.split()).replace("|", "/") for c in row] for row in table.data.grid]
    h = next((i for i, row in enumerate(grid[:3]) if all(row)), 0)
    labels = [" ".join(dict.fromkeys(x for x in row if x)) for row in grid[:h]]
    header = "| " + " | ".join(grid[h]) + " |\n|" + "---|" * len(grid[h])
    return ["\n".join(labels + [header, "| " + " | ".join(row) + " |"]) for row in grid[h + 1:] if any(row)]


def main():
    from docling_core.types.doc import DoclingDocument, TableItem

    cfg = tomllib.loads((REPO / "platform" / sys.argv[1]).read_text(encoding="utf-8"))
    c = cfg["chunk"]
    work = REPO / cfg["work"]["dir"]
    manifest = json.loads((work / "parsed" / "manifest.json").read_text(encoding="utf-8"))
    make, tokenizer = make_chunker(c)

    rows = []
    for f in manifest["files"]:
        doc = DoclingDocument.load_from_json(work / "parsed" / f["parsed"].replace(".md", ".json"))
        meta = {"doc_id": f.get("id", f["path"]), **{k: f[k] for k in META_KEYS[1:] if k in f}}
        notes = spreadsheet_notes(doc, tokenizer, c.get("notes_max_tokens", 150)) \
            if f["format"] == "xlsx" and c.get("spreadsheet_notes", True) else ""
        # title (and notes) are prepended to every chunk's embed_text, so leave room for them
        chunker = make(c["max_tokens"] - tokenizer.count_tokens(meta.get("title", "") + "\n" + notes + "\n"))
        min_rows = c.get("row_chunks_min_rows", 0)
        lookup = {t.self_ref: t for t, _ in doc.iterate_items()
                  if min_rows and isinstance(t, TableItem) and t.data.num_cols > 1 and t.data.num_rows >= min_rows}
        table_headings = {}  # lookup table -> headings of the section it appeared in

        def add(cid, headings, pages, chunk_notes, text):
            context = [meta.get("title", "")] + [h for h in headings if h != meta.get("title")]
            embed_text = "\n".join([x for x in context + [chunk_notes] if x] + [text])
            rows.append({"id": cid, **meta, "headings": headings, "pages": pages, "notes": chunk_notes,
                         "tokens": tokenizer.count_tokens(embed_text), "text": text, "embed_text": embed_text})

        n = 0
        for ch in chunker.chunk(dl_doc=doc):
            headings = list(ch.meta.headings or [])
            refs = [i.self_ref for i in ch.meta.doc_items]
            if any(r in lookup for r in refs):
                # lookup-table sections are replaced by one chunk per row (below); keep their headings
                for r in refs:
                    table_headings.setdefault(r, headings)
                if all(r in lookup for r in refs):
                    continue
            n += 1
            pages = sorted({p.page_no for item in ch.meta.doc_items for p in (item.prov or [])})
            add(f"{meta['doc_id']}#{n:03d}", headings, pages, notes if notes and has_data_table(ch) else "", ch.text)
        for ti, (ref, table) in enumerate(lookup.items(), start=1):
            pages = sorted({p.page_no for p in (table.prov or [])})
            for ri, text in enumerate(table_rows(table), start=1):
                add(f"{meta['doc_id']}#t{ti:02d}r{ri:03d}", table_headings.get(ref, []), pages, notes, text)

    out = work / "chunks.jsonl"
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    per_doc = Counter(r["doc_id"] for r in rows)
    tokens = sorted(r["tokens"] for r in rows)
    print(f"{len(rows)} chunks from {len(per_doc)} documents -> {out.relative_to(REPO)}")
    print(f"tokens per chunk: median {tokens[len(tokens) // 2]}, max {tokens[-1]}, "
          f"over limit {sum(t > c['max_tokens'] for t in tokens)}; most chunks: {per_doc.most_common(3)}")


if __name__ == "__main__":
    main()
