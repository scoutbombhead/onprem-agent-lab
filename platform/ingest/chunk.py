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


def main():
    from docling_core.types.doc import DoclingDocument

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
        for n, ch in enumerate(chunker.chunk(dl_doc=doc), start=1):
            headings = list(ch.meta.headings or [])
            pages = sorted({p.page_no for item in ch.meta.doc_items for p in (item.prov or [])})
            context = [meta.get("title", "")] + [h for h in headings if h != meta.get("title")]
            chunk_notes = notes if notes and has_data_table(ch) else ""
            embed_text = "\n".join([x for x in context + [chunk_notes] if x] + [ch.text])
            rows.append({"id": f"{meta['doc_id']}#{n:03d}", **meta, "headings": headings, "pages": pages,
                         "notes": chunk_notes, "tokens": tokenizer.count_tokens(embed_text), "text": ch.text,
                         "embed_text": embed_text})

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
