"""Format layer. PDF, images (OCR), Word, Excel, PowerPoint and text files share one scan / redact / verify API.
Office and text files are split into SEGMENTS (a paragraph, a cell, a line). Findings point at a segment and the
redaction rewrites exactly that span, so the original layout and formatting survive."""
import re
from collections import defaultdict
from pathlib import Path

import pymupdf

from .detectors import find_matches
from .redactor import redact_pdf, verify_redaction
from .scanner import Finding, mask, page_text, scan_pdf

TEXT_EXT = {".txt", ".csv", ".tsv", ".md", ".json", ".log", ".html", ".htm", ".xml", ".yaml", ".yml", ".ini",
            ".cfg", ".conf", ".env", ".properties", ".sql", ".toml"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"}
SUPPORTED = ("PDF, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), images (PNG, JPG, TIFF...) "
             "and text files (TXT, CSV, JSON, LOG, MD, HTML, XML, YAML, .env)")
TOKEN = "[REDACTED]"
PAGED = ("pdf", "image")        # kinds that are processed as PDF pages


def ext_of(filename):
    p = Path((filename or "").lower())
    return p.suffix or p.name


def kind_of(filename):
    ext = ext_of(filename)
    if ext == ".pdf":
        return "pdf"
    if ext in IMAGE_EXT:
        return "image"
    if ext in (".docx", ".xlsx", ".pptx"):
        return ext[1:]
    return "text" if ext in TEXT_EXT else None


# ---------------------------------------------------------------- segment-based documents
def _set_par(p, text):
    runs = list(p.runs)
    if runs:
        runs[0].text = text
        for r in runs[1:]:
            r.text = ""
    else:
        p.add_run().text = text


class TextDoc:
    def __init__(self, path):
        raw = Path(path).read_bytes()
        try:
            self.enc, text = "utf-8", raw.decode("utf-8")
        except UnicodeDecodeError:
            self.enc, text = "latin-1", raw.decode("latin-1")
        self.lines = text.split("\n")

    def segments(self):
        for i in range(len(self.lines)):
            yield f"Line {i + 1}", self.lines[i], (lambda t, i=i: self.lines.__setitem__(i, t))

    def save(self, dst):
        Path(dst).write_bytes("\n".join(self.lines).encode(self.enc))


class DocxDoc:
    def __init__(self, path):
        import docx
        self.d = docx.Document(path)

    def _pars(self):
        seen, out = set(), []

        def walk(container):
            out.extend(container.paragraphs)
            for t in container.tables:
                for row in t.rows:
                    for cell in row.cells:
                        if cell._tc in seen:
                            continue
                        seen.add(cell._tc)
                        walk(cell)
        walk(self.d)
        for s in self.d.sections:
            for part in (s.header, s.footer, s.first_page_header, s.first_page_footer,
                         s.even_page_header, s.even_page_footer):
                if not part.is_linked_to_previous and part._element not in seen:
                    seen.add(part._element)
                    walk(part)
        return out

    def segments(self):
        for i, p in enumerate(self._pars()):
            yield f"Paragraph {i + 1}", p.text, (lambda t, p=p: _set_par(p, t))

    def save(self, dst):
        cp = self.d.core_properties
        cp.author = cp.last_modified_by = cp.comments = cp.title = ""
        self.d.save(dst)


class XlsxDoc:
    def __init__(self, path):
        import openpyxl
        self.wb = openpyxl.load_workbook(path)

    def segments(self):
        for ws in self.wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    v = c.value
                    if isinstance(v, bool) or v is None or not isinstance(v, (str, int, float)):
                        continue
                    if isinstance(v, str) and v.startswith("="):
                        continue                                   # formulas are left alone
                    text = str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
                    yield f"{ws.title}!{c.coordinate}", text, (lambda t, c=c: setattr(c, "value", t))

    def save(self, dst):
        self.wb.properties.creator = self.wb.properties.lastModifiedBy = ""
        self.wb.save(dst)


class PptxDoc:
    def __init__(self, path):
        from pptx import Presentation
        self.p = Presentation(path)

    def _pars(self, shape):
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            for s in shape.shapes:
                yield from self._pars(s)
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            yield from shape.text_frame.paragraphs
        if getattr(shape, "has_table", False) and shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    yield from cell.text_frame.paragraphs

    def segments(self):
        for si, slide in enumerate(self.p.slides, start=1):
            for shape in slide.shapes:
                for para in self._pars(shape):
                    yield f"Slide {si}", para.text, (lambda t, p=para: _set_par(p, t))
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                for para in slide.notes_slide.notes_text_frame.paragraphs:
                    yield f"Slide {si} notes", para.text, (lambda t, p=para: _set_par(p, t))

    def save(self, dst):
        self.p.core_properties.author = self.p.core_properties.last_modified_by = ""
        self.p.save(dst)


OPENERS = {"text": TextDoc, "docx": DocxDoc, "xlsx": XlsxDoc, "pptx": PptxDoc}


def scan_segments(path, kind):
    findings = []
    for i, (loc, text, _set) in enumerate(OPENERS[kind](path).segments()):
        for cat, risk, s, e, val, _p in find_matches(text):
            f = Finding(cat, risk, 1, val, mask(val))
            f.loc, f.seg, f.start, f.end = loc, i, s, e
            findings.append(f)
    return findings


def redact_segments(src, dst, kind, findings):
    doc, by_seg = OPENERS[kind](src), defaultdict(list)
    for f in findings:
        by_seg[f.seg].append(f)
    for i, (_loc, text, setter) in enumerate(doc.segments()):
        if i in by_seg:
            for f in sorted(by_seg[i], key=lambda f: -f.start):
                text = text[:f.start] + TOKEN + text[f.end:]
            setter(text)
    doc.save(dst)


def verify_segments(path, kind, selected, all_findings):
    full = "\n".join(t for _l, t, _s in OPENERS[kind](path).segments())
    selected_ids = {id(f) for f in selected}
    kept = [f for f in all_findings if id(f) not in selected_ids]
    leaked = 0
    for f in selected:
        if len(f.value) < 6 or f.value.isalpha():
            continue
        if full.count(f.value) > sum(1 for k in kept if k.value == f.value):
            leaked += 1
    return leaked, scan_segments(path, kind)


# ---------------------------------------------------------------- images
def image_to_pdf(src, dst):
    """Wrap an image in a normal-sized PDF page (the image keeps its full resolution) so OCR + redaction work."""
    img = pymupdf.open(src)
    out = pymupdf.open()
    if img.page_count == 1:
        pix = pymupdf.Pixmap(src)
        w = 595 if pix.width <= pix.height else 842
        page = out.new_page(width=w, height=w * pix.height / pix.width)
        page.insert_image(page.rect, filename=src)
        px = pix.width
    else:                                   # multi-frame TIFF/GIF
        for fr in img:
            pix = fr.get_pixmap(dpi=150)
            page = out.new_page(width=595, height=595 * pix.height / pix.width)
            page.insert_image(page.rect, stream=pix.tobytes("png"))
        px = 1650
    out.save(dst)
    out.close()
    img.close()
    return px


def pdf_to_png(pdf_path, png_path, px_width):
    d = pymupdf.open(pdf_path)
    page = d[0]
    scale = max(1.0, px_width / page.rect.width)
    page.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).save(png_path)
    d.close()


# ---------------------------------------------------------------- one API for every format
def scan(path, kind):
    return scan_pdf(path) if kind in PAGED else scan_segments(path, kind)


def redact(src, dst, kind, findings):
    redact_pdf(src, dst, findings) if kind in PAGED else redact_segments(src, dst, kind, findings)


def verify(dst, kind, selected, all_findings):
    if kind in PAGED:
        return verify_redaction(dst, selected, all_findings)
    return verify_segments(dst, kind, selected, all_findings)


def pages_text(path, kind):
    """[(label, text)] for the private assistant. Scanned pages are read with OCR."""
    if kind in PAGED:
        d = pymupdf.open(path)
        out = [(f"Page {i + 1}", page_text(p)[0].strip()) for i, p in enumerate(d)]
        d.close()
        return [(n, t) for n, t in out if t]
    parts, buf, n = [], "", 1
    for _l, text, _s in OPENERS[kind](path).segments():
        buf += text + "\n"
        if len(buf) >= 2500:
            parts.append((f"Part {n}", buf.strip()))
            buf, n = "", n + 1
    if buf.strip():
        parts.append((f"Part {n}", buf.strip()))
    return parts


def preview(path, kind, limit=400):
    """Text view for formats that have no pages: segments plus highlight ranges."""
    segs = []
    for i, (loc, text, _s) in enumerate(OPENERS[kind](path).segments()):
        if not text.strip():
            continue
        hits = [{"s": s, "e": e, "risk": r, "cat": c} for c, r, s, e, _v, _p in find_matches(text) if e <= 600]
        segs.append({"i": i, "loc": loc, "text": text[:600], "hits": hits})
    if len(segs) > limit:
        # Always show the header, every flagged or redacted line and its neighbours; then fill up from the top.
        keep = {0}
        for k, s in enumerate(segs):
            if s["hits"] or TOKEN in s["text"]:
                keep.update(range(max(0, k - 2), min(len(segs), k + 3)))
        for k in range(len(segs)):
            if len(keep) >= limit:
                break
            keep.add(k)
        segs = [segs[k] for k in sorted(keep)]
    return segs