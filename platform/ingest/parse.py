#!/usr/bin/env python3
"""Parse a company's documents with Docling into Markdown + structured JSON (Phase 1, step 1a).

Company-agnostic: reads paths and settings from platform/config/<company>.toml.
Runs inside the ingest container without network access; Docling's models and Tesseract's
German language data are baked into the image.

Outputs, under the config's work dir:
    parsed/<folder>/<file>.md     Markdown export (headings, lists, tables)
    parsed/<folder>/<file>.json   Docling's structured document (for chunking in step 1b)
    parsed/manifest.json          per file: metadata, pages, seconds, characters, fix-ups applied

Before conversion, prepare.py localises Excel numbers and straightens image-only scans.

    python ingest/parse.py config/kessler.toml
"""

import json
import os
import sys
import tempfile
import time
import tomllib
from importlib.metadata import version
from pathlib import Path

REPO = Path(os.environ.get("REPO", "/repo"))


def load_metadata(cfg):
    """Sidecar metadata keyed by the file's path relative to the documents root."""
    docs = cfg["documents"]
    if not docs.get("metadata"):
        return {}
    data = json.loads((REPO / docs["metadata"]).read_text(encoding="utf-8"))
    base = REPO / docs.get("metadata_base", "")
    root = REPO / docs["root"]
    out = {}
    for d in data["documents"]:
        rel = (base / d["path"]).relative_to(root).as_posix()
        out[rel] = {k: d[k] for k in ("id", "title", "version", "date", "status", "superseded_by", "readable_by",
                                      "scanned") if k in d}
    return out


def converter(cfg):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractCliOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    p = cfg["parse"]
    pdf = PdfPipelineOptions(
        artifacts_path=os.environ["DOCLING_ARTIFACTS_PATH"],
        do_ocr=True,                      # OCR only where a page has no text layer (the scans)
        do_table_structure=p.get("table_structure", True),
        ocr_options=TesseractCliOcrOptions(lang=p["ocr_lang"]),
    )
    return DocumentConverter(
        allowed_formats=[InputFormat.PDF, InputFormat.DOCX, InputFormat.XLSX],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pdf)},
    )


def prepare(f, cfg, tmp):
    """Apply the fix-ups from prepare.py; returns (file to convert, notes for the manifest)."""
    from prepare import deskew_scan, localise_xlsx

    p = cfg["parse"]
    if f.suffix == ".xlsx" and p.get("decimal_separator"):
        out = localise_xlsx(f, tmp, p["decimal_separator"], p.get("thousands_separator", ""))
        if out:
            return out, {"localised_numbers": True}
    if f.suffix == ".pdf" and p.get("deskew_scans"):
        res = deskew_scan(f, tmp)
        if res:
            return res[0], {"deskewed_degrees": res[1]}
    return f, {}


def main():
    cfg = tomllib.loads((REPO / "platform" / sys.argv[1]).read_text(encoding="utf-8"))
    root = REPO / cfg["documents"]["root"]
    out = REPO / cfg["work"]["dir"] / "parsed"
    meta = load_metadata(cfg)
    files = sorted(f for f in root.rglob("*") if f.suffix.lstrip(".") in cfg["documents"]["formats"])
    conv = converter(cfg)
    manifest = {"docling": version("docling"), "settings": cfg["parse"], "files": []}
    t_all = time.perf_counter()
    for f in files:
        rel = f.relative_to(root).as_posix()
        t0 = time.perf_counter()
        with tempfile.TemporaryDirectory() as tmp:
            src, notes = prepare(f, cfg, tmp)
            doc = conv.convert(src).document
        seconds = round(time.perf_counter() - t0, 2)
        md = doc.export_to_markdown()
        target = out / Path(rel).with_suffix("")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.with_suffix(".md").write_text(md, encoding="utf-8", newline="\n")
        target.with_suffix(".json").write_text(json.dumps(doc.export_to_dict(), ensure_ascii=False),
                                               encoding="utf-8", newline="\n")
        entry = {"path": rel, "parsed": target.relative_to(out).as_posix() + ".md", "format": f.suffix[1:],
                 "pages": len(doc.pages) if doc.pages else None, "seconds": seconds, "chars": len(md),
                 **notes, **meta.get(rel, {})}
        manifest["files"].append(entry)
        print(f"{seconds:7.2f}s  {len(md):7d} chars  {rel}", flush=True)
    manifest["seconds_total"] = round(time.perf_counter() - t_all, 1)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8", newline="\n")
    print(f"{len(files)} files parsed in {manifest['seconds_total']} s -> {out.relative_to(REPO)}")


if __name__ == "__main__":
    main()
