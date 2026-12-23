"""Scan a PDF page by page and locate every finding. Scanned (image-only) pages are read with OCR."""
import os
import re
from dataclasses import dataclass, field

import pymupdf

from .detectors import find_matches

_TESSDATA = ("/opt/homebrew/share/tessdata", "/usr/local/share/tessdata", "/usr/share/tesseract-ocr/5/tessdata",
             "/usr/share/tesseract-ocr/4.00/tessdata", "/usr/share/tessdata")


def _tessdata():
    return next((p for p in _TESSDATA if os.path.isdir(p)), None)


def page_text(page, ocr=True):
    """Return (text, textpage_or_None, used_ocr). Falls back to OCR when a page has no real text layer."""
    text = page.get_text()
    if len(text.strip()) >= 20 or not ocr:
        return text, None, False
    try:
        tp = page.get_textpage_ocr(language="eng", dpi=200, full=True, tessdata=_tessdata())
        return page.get_text(textpage=tp), tp, True
    except Exception:                       # Tesseract not installed: scanned pages stay unreadable
        return text, None, False


@dataclass
class Finding:
    category: str
    risk: str
    page: int                 # 1-based
    value: str = field(repr=False)   # raw value: kept in memory only, never printed or logged
    masked: str = ""
    rects: list = field(default_factory=list)   # one box per line the value occupies
    ocr: bool = False
    loc: str = ""            # human-readable place for non-PDF formats (Sheet1!B4, Slide 3, Line 12)
    seg: int = -1             # segment index inside the file (non-PDF formats)
    start: int = 0
    end: int = 0

    @property
    def rect(self):
        return self.rects[0] if self.rects else None

    def to_dict(self):
        """Safe export: masked value only."""
        return {"category": self.category, "risk": self.risk, "page": self.page,
                "value": self.masked, "rect": self.rect, "ocr": self.ocr, "loc": self.loc}


def mask(value: str) -> str:
    if len(value) <= 6:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


def locate(page, value, tp, n):
    """Find the boxes covering `value`. If it is wrapped over several lines, box each piece."""
    kw = {"textpage": tp} if tp else {}
    hits = page.search_for(value, **kw)
    if hits:
        return [tuple(hits[n] if n < len(hits) else hits[0])]
    parts = [p for p in re.split(r"\s+", value) if len(p) >= 3]
    boxes = []
    for part in parts:
        h = page.search_for(part, **kw)
        if h:
            boxes.append(tuple(h[0]))
    return boxes


def scan_pdf(path: str, ocr: bool = True):
    findings = []
    doc = pymupdf.open(path)
    for page_index, page in enumerate(doc):
        text, tp, used_ocr = page_text(page, ocr)
        for category, risk, start, _e, value, _p in find_matches(text):
            n = text.count(value, 0, start)       # which occurrence of this string on the page is this match?
            findings.append(Finding(category, risk, page_index + 1, value, mask(value),
                                    locate(page, value, tp, n), used_ocr))
    doc.close()
    return findings