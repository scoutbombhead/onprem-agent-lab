"""Fix-ups applied to a file before Docling sees it (Phase 1, step 1b).

Both were found by measuring step 1a against ground truth:

  localise_xlsx   Docling reads Excel cell *values*, so a price shown as 9,80 arrives as 9.8.
                  Here every number is replaced by the text the cell displays: its number format,
                  with the company's decimal and thousands separators from config.
  deskew_scan     On a slightly rotated scan, Docling's layout boxes overlap neighbouring lines
                  and sentences end up in the wrong section. Image-only PDFs are straightened
                  first (projection-profile search, -3 to +3 degrees).

Each returns the path of a prepared copy in a temporary directory (same file name, so Docling's
document name is unchanged), or None when nothing needs changing (deskew_scan also returns the angles it applied).
"""

import re
from pathlib import Path

NUM_FORMAT = re.compile(r"(#,##)?0(?:\.(0+))?(%?)")


def display_number(value, fmt, dec, thou):
    """The text Excel shows for a number, for the simple formats used in office sheets."""
    m = NUM_FORMAT.fullmatch(fmt.split(";")[0].replace('"', "").replace("\\", "").strip())
    if not m:  # "General" and anything exotic: shortest form, no trailing .0
        s = str(int(value)) if float(value).is_integer() else f"{value:.10g}"
        return s.replace(".", dec)
    group, decimals, pct = m.group(1), len(m.group(2) or ""), m.group(3)
    v = value * 100 if pct else value
    s = f"{v:,.{decimals}f}" if group else f"{v:.{decimals}f}"
    return s.replace(",", "\0").replace(".", dec).replace("\0", thou) + pct


def localise_xlsx(src, tmp, dec, thou):
    from openpyxl import load_workbook

    wb = load_workbook(src)
    changed = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, (int, float)) and not isinstance(c.value, bool):
                    c.value = display_number(c.value, c.number_format, dec, thou)
                    c.number_format = "@"
                    changed += 1
    if not changed:
        return None
    out = Path(tmp) / Path(src).name
    wb.save(out)
    return out


def skew_angle(img, limit=3.0, step=0.1):
    """Angle that makes text lines most horizontal: the row sums of ink vary most when aligned."""
    import numpy as np
    from PIL import Image

    small = img.convert("L").resize((img.width // 2, img.height // 2))
    ink = Image.fromarray(((np.asarray(small) < 128) * 255).astype("uint8"))
    best_score, best = -1.0, 0.0
    for a in np.arange(-limit, limit + step / 2, step):
        score = float(np.var((np.asarray(ink.rotate(a, fillcolor=0)) > 0).sum(axis=1)))
        if score > best_score:
            best_score, best = score, round(float(a), 1)
    return best


def deskew_scan(src, tmp, dpi=300):
    """Straighten an image-only PDF; PDFs with a text layer on any page are left alone."""
    import pypdfium2 as pdfium
    from PIL import Image

    pdf = pdfium.PdfDocument(str(src))
    if any(page.get_textpage().count_chars() for page in pdf):
        return None
    pages, angles = [], []
    for page in pdf:
        img = page.render(scale=dpi / 72).to_pil().convert("L")
        a = skew_angle(img)
        angles.append(a)
        pages.append(img.rotate(a, resample=Image.BICUBIC, fillcolor=255) if a else img)
    out = Path(tmp) / Path(src).name
    pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=dpi)
    return out, angles
