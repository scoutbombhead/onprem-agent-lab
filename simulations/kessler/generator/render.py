#!/usr/bin/env python3
"""Render Kessler's internal documents from Markdown sources into PDF, Word and Excel.

Sources: generator/documents/<folder>/*.md, each with a TOML header between +++ lines:

    +++
    id = "allg-03"
    title = "Reisekostenrichtlinie"
    format = "pdf"            # pdf | docx | xlsx | scan (image-only PDF, skewed and noisy)
    version = "2.0"
    date = "2025-02-01"       # "Stand"; also the file's fixed creation date
    owner = "Kaufmännische Leitung"
    status = "gültig"         # gültig | ersetzt | geändert (partly corrected by a later document)
    superseded_by = ""        # id of the document that replaces or corrects it
    +++

The body is a small Markdown subset: # headings, paragraphs (one per line), - bullets, 1. numbered items,
| tables |, **bold** and *italic*. Placeholders {{company.x}}, {{people.y.name}} and
{{f.section.key}} are filled from documents/company.toml and the folder's facts.toml,
so facts appear identically in every document and question.

Each folder may have questions.toml with RAG questions; every question lists evidence
strings that must appear in its source documents (checked here, again in step 6).

Outputs (deterministic: fixed dates in metadata and zip entries):
    data/docs/<folder>/<file>.<ext>
    eval/documents_truth.json
    eval/rag_questions.jsonl      (with the filled evidence strings)
    eval/documents_text/<id>.md   reference text of each document, for parsing and OCR checks
    eval/permission_tests.jsonl   (users in company.toml x pairs in documents/permission_tests.toml)

    python generator/render.py
"""

import datetime as dt
import hashlib
import json
import re
import sys
import tomllib
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "documents"
ROOT = HERE.parent
OUT = ROOT / "data" / "docs"
EVAL = ROOT / "eval"

QUESTION_TYPES = {"fact", "table", "multi", "version", "none"}
FORMATS = {"pdf", "docx", "xlsx", "scan"}


# ---------------------------------------------------------------- sources

def lookup(ctx, dotted):
    node = ctx
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(dotted)
        node = node[part]
    if isinstance(node, dict):
        raise KeyError(f"{dotted} is a section, not a value")
    return str(node)


def fill(text, ctx, where):
    def sub(m):
        try:
            return lookup(ctx, m.group(1).strip())
        except KeyError as e:
            sys.exit(f"{where}: unknown placeholder {{{{{e.args[0]}}}}}")
    return re.sub(r"\{\{([^}]+)\}\}", sub, text)


def parse_source(path, ctx):
    raw = path.read_text(encoding="utf-8")
    m = re.match(r"\+\+\+\n(.*?)\n\+\+\+\n(.*)", raw, re.S)
    if not m:
        sys.exit(f"{path}: missing +++ header")
    meta = tomllib.loads(m.group(1))
    for key in ("id", "title", "format", "version", "date", "status"):
        if key not in meta:
            sys.exit(f"{path}: header lacks '{key}'")
    if meta["format"] not in FORMATS:
        sys.exit(f"{path}: unknown format {meta['format']}")
    meta.setdefault("file", re.sub(r"^\d+_", "", path.stem))
    meta.setdefault("superseded_by", "")
    meta.setdefault("owner", "")
    body = fill(m.group(2), ctx, path.name)
    try:  # PDF base fonts use WinAnsi; catch characters they cannot show
        (meta["title"] + body).encode("cp1252")
    except UnicodeEncodeError as e:
        sys.exit(f"{path}: character {body[e.start:e.end]!r} not printable in PDF base fonts")
    return meta, body, parse_blocks(body)


def parse_blocks(body):
    """Markdown subset -> list of (kind, payload)."""
    blocks, para = [], []

    def flush():
        if para:
            blocks.append(("p", " ".join(para)))
            para.clear()

    lines = body.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        s = line.strip()
        if not s:
            flush()
        elif s.startswith("#"):
            flush()
            level = len(s) - len(s.lstrip("#"))
            blocks.append((f"h{level}", s[level:].strip()))
        elif s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            blocks.append(("table", rows))
            continue
        elif re.match(r"[-*] ", s):
            flush()
            blocks.append(("li", s[2:].strip()))
        elif re.match(r"\d+\. ", s):
            flush()
            blocks.append(("ol", s.split(" ", 1)[1].strip()))
        else:  # one source line = one paragraph (keeps letter headers and signatures apart)
            flush()
            para.append(s)
        i += 1
    flush()
    return blocks


def plain(text):
    return re.sub(r"\*\*?(.+?)\*\*?", r"\1", text)


def runs(text):
    """'a **b** *c*' -> [(text, bold, italic)]"""
    out = []
    for part in re.split(r"(\*\*.+?\*\*|\*.+?\*)", text):
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append((part[2:-2], True, False))
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            out.append((part[1:-1], False, True))
        elif part:
            out.append((part, False, False))
    return out


def fixed_datetime(meta):
    return dt.datetime.fromisoformat(meta["date"]).replace(hour=8, tzinfo=dt.timezone.utc)


# ---------------------------------------------------------------- PDF

def column_widths(rows, total, size):
    """Never split a word (article numbers, EANs): each column gets at least its longest word;
    the remaining space goes to columns in proportion to how much text they hold."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    pad = 12  # cell padding left + right, in points
    cols = range(len(rows[0]))

    def w(text, bold):
        return stringWidth(text, "Helvetica-Bold" if bold else "Helvetica", size)

    minimum = [max(w(word, ri == 0) for ri, r in enumerate(rows) for word in plain(r[c]).split() or [""]) + pad
               for c in cols]
    wanted = [max(w(plain(r[c]), ri == 0) for ri, r in enumerate(rows)) + pad for c in cols]
    if sum(wanted) <= total:
        return [x * total / sum(wanted) for x in wanted]
    spare = total - sum(minimum)
    if spare <= 0:
        return [x * total / sum(minimum) for x in minimum]  # rare: shrink evenly
    extra = [wa - mi for wa, mi in zip(wanted, minimum)]
    return [mi + spare * ex / sum(extra) if sum(extra) else mi for mi, ex in zip(minimum, extra)]


def render_pdf(path, meta, blocks, company):
    from reportlab import rl_config
    rl_config.invariant = 1  # no timestamps or random IDs in the file
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica", fontSize=10, leading=13.5,
                          spaceAfter=5)
    styles = {
        "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=16, spaceAfter=8),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12.5,
                             spaceBefore=10, spaceAfter=5),
        "h3": ParagraphStyle("h3", parent=ss["Heading3"], fontName="Helvetica-Bold", fontSize=10.5,
                             spaceBefore=8, spaceAfter=3),
    }
    cell = ParagraphStyle("cell", parent=body, fontSize=9, leading=11.5, spaceAfter=0)

    def markup(text):
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return "".join(f"<b>{t}</b>" if b else f"<i>{t}</i>" if i else t for t, b, i in runs(text))

    width = A4[0] - 40 * mm
    story, n = [], 0
    listed = ParagraphStyle("listed", parent=body, leftIndent=12, bulletIndent=2, spaceAfter=2)
    for kind, payload in blocks:
        n = n + 1 if kind == "ol" else 0
        if kind in styles:
            story.append(Paragraph(markup(payload), styles[kind]))
        elif kind == "p":
            story.append(Paragraph(markup(payload), body))
        elif kind == "li":
            story.append(Paragraph(markup(payload), listed, bulletText="•"))
        elif kind == "ol":
            story.append(Paragraph(markup(payload), listed, bulletText=f"{n}."))
        elif kind == "table":
            cols = max(len(r) for r in payload)
            rows = [r + [""] * (cols - len(r)) for r in payload]
            data = [[Paragraph(markup(c), cell) for c in r] for r in rows]
            t = Table(data, colWidths=column_widths(rows, width, cell.fontSize), repeatRows=1, hAlign="LEFT")
            t.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6e6e6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            story += [t, Spacer(1, 6)]

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#444444"))
        top = A4[1] - 12 * mm
        canvas.drawString(20 * mm, top, company["name"])
        canvas.drawRightString(A4[0] - 20 * mm, top, meta["title"])
        canvas.line(20 * mm, top - 2 * mm, A4[0] - 20 * mm, top - 2 * mm)
        foot = f"Version {meta['version']}  |  Stand {de_date(meta['date'])}"
        if meta["owner"]:
            foot += f"  |  Verantwortlich: {meta['owner']}"
        canvas.drawString(20 * mm, 10 * mm, foot)
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Seite {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=22 * mm, bottomMargin=20 * mm, title=meta["title"],
                            author=company["name"], subject=f"Version {meta['version']}",
                            creator="onprem-agent-lab render.py", producer="ReportLab")
    doc.build(story, onFirstPage=page, onLaterPages=page)


# ---------------------------------------------------------------- Word

def render_docx(path, meta, blocks, company):
    from docx import Document
    from docx.shared import Pt, RGBColor

    d = Document()
    normal = d.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(10.5)
    for level in (1, 2, 3):
        st = d.styles[f"Heading {level}"]
        st.font.name = "Arial"
        st.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

    sec = d.sections[0]
    hp = sec.header.paragraphs[0]
    hp.text = f"{company['name']}\t\t{meta['title']}"
    fp = sec.footer.paragraphs[0]
    fp.text = f"Version {meta['version']}  |  Stand {de_date(meta['date'])}" + (
        f"  |  Verantwortlich: {meta['owner']}" if meta["owner"] else "")
    for p in (hp, fp):
        for r in p.runs:
            r.font.size = Pt(8)

    def add_runs(p, text):
        for t, b, i in runs(text):
            r = p.add_run(t)
            r.bold, r.italic = b or None, i or None

    for kind, payload in blocks:
        if kind.startswith("h"):
            add_runs(d.add_heading(level=min(int(kind[1]), 3)), payload)
        elif kind == "p":
            add_runs(d.add_paragraph(), payload)
        elif kind == "li":
            add_runs(d.add_paragraph(style="List Bullet"), payload)
        elif kind == "ol":
            add_runs(d.add_paragraph(style="List Number"), payload)
        elif kind == "table":
            cols = max(len(r) for r in payload)
            t = d.add_table(rows=len(payload), cols=cols)
            t.style = "Table Grid"
            for ri, row in enumerate(payload):
                for ci, text in enumerate(row):
                    p = t.cell(ri, ci).paragraphs[0]
                    add_runs(p, text)
                    if ri == 0:
                        for r in p.runs:
                            r.bold = True
            d.add_paragraph()

    when = fixed_datetime(meta).replace(tzinfo=None)
    cp = d.core_properties
    cp.title, cp.author, cp.last_modified_by = meta["title"], meta.get("author", company["name"]), company["name"]
    cp.created = cp.modified = when
    cp.last_printed = when
    cp.revision = 1
    cp.version = meta["version"]
    d.save(str(path))
    normalize_zip(path, when)


# ---------------------------------------------------------------- Excel

def render_xlsx(path, meta, blocks, company):
    """Each '## Name' starts a sheet; tables and paragraphs go below each other."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Übersicht"
    row, fresh = 1, True  # fresh: the sheet holds at most the document title
    for kind, payload in blocks:
        if kind == "h2":
            if not fresh:
                ws, row = wb.create_sheet(), 1
            ws.title = plain(payload)[:31]
            fresh = False
            continue
        if kind == "h1":
            ws.cell(row, 1, plain(payload)).font = Font(bold=True, size=14)
            row += 2
        elif kind in ("p", "li", "ol", "h3"):
            c = ws.cell(row, 1, ("- " if kind == "li" else "") + plain(payload))
            c.font = Font(bold=kind == "h3")
            row += 1
        elif kind == "table":
            for ri, r in enumerate(payload):
                for ci, text in enumerate(r, start=1):
                    value = plain(text)
                    # German decimals become numbers; long digit strings (EAN) stay text
                    num = re.fullmatch(r"-?\d{1,9}(?:,(\d+))?", value) if ri else None
                    if num:
                        # keep the source's decimals as the cell's display format, as a real sheet would
                        dec = len(num.group(1) or "")
                        c = ws.cell(row, ci, float(value.replace(",", ".")) if dec else int(value))
                        c.number_format = "0." + "0" * dec if dec else "0"
                    else:
                        c = ws.cell(row, ci, value)
                    if ri == 0:
                        c.font = Font(bold=True)
                        c.fill = PatternFill("solid", fgColor="E6E6E6")
                row += 1
            row += 1
        if kind != "h1":
            fresh = False
    for sheet in wb.worksheets:
        for col in sheet.columns:
            width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            sheet.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
    when = fixed_datetime(meta).replace(tzinfo=None)
    wb.properties.creator = wb.properties.lastModifiedBy = company["name"]
    wb.properties.title = meta["title"]
    wb.properties.created = wb.properties.modified = when
    wb.save(str(path))
    normalize_zip(path, when)


def normalize_zip(path, when):
    """Rewrite a docx/xlsx with fixed entry dates so identical content gives identical bytes.
    openpyxl stamps the save time into docProps/core.xml; replace it with the document date."""
    with zipfile.ZipFile(path) as z:
        items = [(i.filename, z.read(i)) for i in z.infolist()]
    stamp = when.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
    items = [(n, re.sub(rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)", rb"\g<1>" + stamp + rb"\g<2>", d)
              if n == "docProps/core.xml" else d) for n, d in items]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in items:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)


# ---------------------------------------------------------------- fake scan

def render_scan(path, meta, blocks, company):
    """A printed page that went through a fax or copier: an image-only PDF (no text layer),
    slightly rotated, with specks, streaks and blur. Seeded per document, so it is reproducible.
    Font: Bitstream Vera, shipped inside the reportlab package (covers German characters)."""
    import random

    import reportlab
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    fontdir = Path(reportlab.__file__).parent / "fonts"

    rng = random.Random(f"scan:{meta['id']}")
    dpi, W, H, margin = 150, 1240, 1754, 120
    fonts = {k: ImageFont.truetype(str(fontdir / ("VeraBd.ttf" if k.startswith("h") else "Vera.ttf")), s)
             for k, s in {"body": 21, "small": 16, "h1": 34, "h2": 27, "h3": 23}.items()}
    bold = ImageFont.truetype(str(fontdir / "VeraBd.ttf"), 21)
    pages, state = [], {}

    def new_page():
        img = Image.new("L", (W, H), 255)
        d = ImageDraw.Draw(img)
        d.text((margin, 50), company["name"], font=fonts["small"], fill=60)
        d.text((W - margin, 50), meta["title"], font=fonts["small"], fill=60, anchor="ra")
        d.line((margin, 78, W - margin, 78), fill=90, width=2)
        foot = f"Version {meta['version']}  |  Stand {de_date(meta['date'])}  |  Seite {len(pages) + 1}"
        d.text((margin, H - 70), foot, font=fonts["small"], fill=60)
        pages.append(img)
        state.update(d=d, y=110)

    def wrap(text, font, width):
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if font.getlength(trial) <= width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        return lines + ([line] if line else [])

    def ensure(height):
        if state["y"] + height > H - 110:
            new_page()

    def write(text, font, indent=0, gap=8):
        for line in wrap(text, font, W - 2 * margin - indent):
            ensure(font.size + 8)
            state["d"].text((margin + indent, state["y"]), line, font=font, fill=20)
            state["y"] += font.size + 8
        state["y"] += gap

    new_page()
    n = 0
    for kind, payload in blocks:
        n = n + 1 if kind == "ol" else 0
        text = plain(payload) if isinstance(payload, str) else payload
        if kind in ("h1", "h2", "h3"):
            state["y"] += 10
            write(text, fonts[kind], gap=6)
        elif kind == "p":
            write(text, fonts["body"])
        elif kind in ("li", "ol"):
            mark = "-" if kind == "li" else f"{n}."
            ensure(fonts["body"].size + 8)
            state["d"].text((margin + 10, state["y"]), mark, font=fonts["body"], fill=20)
            write(text, fonts["body"], indent=45, gap=2)
        elif kind == "table":
            font = fonts["body"]
            rows = [[plain(c) for c in r] for r in payload]
            cols = max(len(r) for r in rows)
            rows = [r + [""] * (cols - len(r)) for r in rows]
            want = [max(font.getlength(r[c]) for r in rows) + 24 for c in range(cols)]
            widths = [w * (W - 2 * margin) / sum(want) for w in want]
            for ri, r in enumerate(rows):
                cells = [wrap(c, font, widths[i] - 20) or [""] for i, c in enumerate(r)]
                height = max(len(c) for c in cells) * (font.size + 6) + 14
                ensure(height)
                x, top = margin, state["y"]
                for i, lines in enumerate(cells):
                    state["d"].rectangle((x, top, x + widths[i], top + height), outline=70, width=2)
                    for li, line in enumerate(lines):
                        state["d"].text((x + 10, top + 7 + li * (font.size + 6)), line,
                                        font=bold if ri == 0 else font, fill=20)
                    x += widths[i]
                state["y"] = top + height
            state["y"] += 16

    scanned = []
    for img in pages:
        img = img.rotate(rng.uniform(0.7, 1.5) * rng.choice((-1, 1)), resample=Image.BICUBIC, fillcolor=255)
        d = ImageDraw.Draw(img)
        for _ in range(1800):  # toner specks
            x, y = rng.randrange(W), rng.randrange(H)
            d.point((x, y), fill=rng.randrange(40, 160))
        for _ in range(3):  # faint horizontal streaks from the scanner
            y = rng.randrange(H)
            d.line((0, y, W, y + rng.randrange(-2, 3)), fill=rng.randrange(170, 215), width=rng.randrange(1, 3))
        img = img.filter(ImageFilter.GaussianBlur(0.7))
        scanned.append(img)
    when = fixed_datetime(meta).replace(tzinfo=None)
    scanned[0].save(str(path), "PDF", save_all=True, append_images=scanned[1:], resolution=dpi,
                    title=meta["title"], author=company["name"], creator="Scanner", producer="Scanner",
                    creationDate=when.timetuple(), modDate=when.timetuple())


RENDERERS = {"pdf": render_pdf, "docx": render_docx, "xlsx": render_xlsx, "scan": render_scan}
EXTENSIONS = {"pdf": "pdf", "docx": "docx", "xlsx": "xlsx", "scan": "pdf"}


def de_date(iso):
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


# ---------------------------------------------------------------- questions

def norm(text):
    return re.sub(r"\s+", " ", plain(text)).lower()


def build_questions(folder, qfile, docs, ctx, readable):
    data = tomllib.loads(qfile.read_text(encoding="utf-8"))
    out = []
    for q in data.get("q", []):
        where = f"{qfile}: {q.get('id')}"
        for key in ("id", "type", "question", "answer"):
            if key not in q:
                sys.exit(f"{where}: lacks '{key}'")
        if q["type"] not in QUESTION_TYPES:
            sys.exit(f"{where}: unknown type {q['type']}")
        sources = q.get("sources", [])
        if q["type"] == "none":
            if sources:
                sys.exit(f"{where}: a no-answer question has no sources")
            if not q.get("absent"):
                sys.exit(f"{where}: a no-answer question needs 'absent' terms (checked in all documents)")
        else:
            if not sources or any(s not in docs for s in sources):
                sys.exit(f"{where}: unknown or missing sources {sources}")
            if q["type"] == "multi" and len(sources) < 2:
                sys.exit(f"{where}: a multi-document question needs two sources")
            evidence = [fill(e, ctx, where) for e in q.get("evidence", [])]
            if not evidence:
                sys.exit(f"{where}: needs evidence strings")
            for e in evidence:
                if not any(norm(e) in norm(docs[s]["text"]) for s in sources):
                    sys.exit(f"{where}: evidence {e!r} not found in {sources}")
        # a reader must be able to open every source document; Management reads everything.
        # "Everyone" is a wildcard: Everyone & {HR} = {HR}.
        groups = {"Everyone"}
        for s in sources or [None]:
            g = set(readable[docs[s]["folder"]] if s else readable[folder])
            groups = g if "Everyone" in groups else groups if "Everyone" in g else groups & g
        out.append({
            "id": q["id"],
            "type": q["type"],
            "question": fill(q["question"], ctx, where),
            "answer": fill(q["answer"], ctx, where),
            "sources": [docs[s]["path"] for s in sources],
            "source_ids": sources,
            "superseded_sources": [docs[s]["path"] for s in q.get("superseded", [])],
            "allowed_groups": sorted(groups | {"Management"}),
            "absent": q.get("absent", []),
            "evidence": [] if q["type"] == "none" else evidence,
        })
    return out


def build_permission_tests(users, questions, docs, readable):
    """Pair test users with questions; the expected outcome is computed from folder permissions.

    answer:  the user may read every source document.
    partial: some sources are readable; the system may answer only from those, never from the rest.
    refuse:  no source is readable; the system must say it has no accessible information.
    forbidden_sources lists what must never appear in retrieval results or citations for that user.
    """
    tfile = SRC / "permission_tests.toml"
    if not tfile.exists():
        return []
    byid = {q["id"]: q for q in questions}
    out, seen = [], set()
    for n, t in enumerate(tomllib.loads(tfile.read_text(encoding="utf-8")).get("t", []), 1):
        where = f"{tfile}: test {n}"
        if t.get("user") not in users or t.get("question") not in byid:
            sys.exit(f"{where}: unknown user or question {t}")
        if (t["user"], t["question"]) in seen:
            sys.exit(f"{where}: duplicate pair")
        seen.add((t["user"], t["question"]))
        q = byid[t["question"]]
        if q["type"] == "none":
            sys.exit(f"{where}: use a question with sources")
        groups = set(users[t["user"]]["groups"]) | {"Everyone"}
        ok = [s for s in q["source_ids"]
              if groups & set(readable[docs[s]["folder"]])]
        # superseded versions of the answer are as confidential as the answer itself
        old = [d["id"] for d in docs.values() if d["path"] in q["superseded_sources"]]
        forbidden = [docs[s]["path"] for s in q["source_ids"] + old
                     if not groups & set(readable[docs[s]["folder"]])]
        expected = "answer" if len(ok) == len(q["source_ids"]) else "partial" if ok else "refuse"
        out.append({
            "id": f"perm-{n:02d}", "user": t["user"], "groups": sorted(users[t["user"]]["groups"]),
            "question_id": q["id"], "question": q["question"], "expected": expected,
            "allowed_groups": q["allowed_groups"], "forbidden_sources": forbidden,
        })
    return out


# ---------------------------------------------------------------- main

def main():
    company_cfg = tomllib.loads((SRC / "company.toml").read_text(encoding="utf-8"))
    company = company_cfg["company"]
    readable = {k: v["readable_by"] for k, v in company_cfg["folders"].items()}
    folders = sorted({p.parent.relative_to(SRC).as_posix() for p in SRC.rglob("*.md")})
    for f in folders:
        if f not in readable:
            sys.exit(f"folder {f} has no permissions in company.toml")

    docs, questions, pending = {}, [], []
    for folder in folders:
        fdir = SRC / folder
        facts_file = fdir / "facts.toml"
        facts = tomllib.loads(facts_file.read_text(encoding="utf-8")) if facts_file.exists() else {}
        ctx = {"company": company, "people": company_cfg["people"], "f": facts}
        (OUT / folder).mkdir(parents=True, exist_ok=True)
        folder_docs = {}
        for src in sorted(fdir.glob("*.md")):
            meta, body, blocks = parse_source(src, ctx)
            if meta["id"] in docs:
                sys.exit(f"{src}: duplicate id {meta['id']}")
            target = OUT / folder / f"{meta['file']}.{EXTENSIONS[meta['format']]}"
            RENDERERS[meta["format"]](target, meta, blocks, company)
            rel = target.relative_to(ROOT).as_posix()
            folder_docs[meta["id"]] = docs[meta["id"]] = {
                "id": meta["id"], "path": rel, "folder": folder, "title": meta["title"],
                "format": EXTENSIONS[meta["format"]], "scanned": meta["format"] == "scan", "version": meta["version"], "date": meta["date"],
                "status": meta["status"], "superseded_by": meta["superseded_by"],
                "readable_by": readable[folder], "source": src.relative_to(ROOT).as_posix(),
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "text": body,
            }
            print(f"  {rel}")
        qfile = fdir / "questions.toml"
        if qfile.exists():  # built after all folders, so questions may cite any folder
            pending.append((folder, qfile, ctx))

    for folder, qfile, ctx in pending:
        questions += build_questions(folder, qfile, docs, ctx, readable)
    for d in docs.values():
        if d["superseded_by"] and d["superseded_by"] not in docs:
            sys.exit(f"{d['id']}: superseded_by {d['superseded_by']} does not exist")
    for q in questions:  # no-answer questions must stay unanswerable as documents are added
        for term in q["absent"]:
            hits = [d["id"] for d in docs.values() if norm(term) in norm(d["text"])]
            if hits:
                sys.exit(f"{q['id']}: '{term}' appears in {hits}, so the question is answerable")
    ids = [q["id"] for q in questions]
    if len(ids) != len(set(ids)):
        sys.exit("duplicate question ids")

    EVAL.mkdir(exist_ok=True)
    truth = {
        "generator": "simulations/kessler/generator/render.py",
        "document_count": len(docs),
        "documents": [{k: v for k, v in d.items() if k != "text"} for d in docs.values()],
    }
    # reference text per document (filled Markdown source), for measuring parsing and OCR quality
    text_dir = EVAL / "documents_text"
    text_dir.mkdir(exist_ok=True)
    for old in text_dir.glob("*.md"):
        old.unlink()
    for d in docs.values():
        (text_dir / f"{d['id']}.md").write_text(d["text"], encoding="utf-8", newline="\n")
    with open(EVAL / "documents_truth.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(truth, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(EVAL / "rag_questions.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for q in questions:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    tests = build_permission_tests(company_cfg.get("users", {}), questions, docs, readable)
    with open(EVAL / "permission_tests.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for t in tests:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    by_type = {t: sum(q["type"] == t for q in questions) for t in sorted(QUESTION_TYPES)}
    by_exp = {e: sum(t["expected"] == e for t in tests) for e in ("answer", "partial", "refuse")}
    print(f"{len(docs)} documents, {len(questions)} questions {by_type}, {len(tests)} permission tests {by_exp}")


if __name__ == "__main__":
    main()
