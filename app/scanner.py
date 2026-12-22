"""Scan a PDF page by page and locate every finding on the page."""
from collections import defaultdict
from dataclasses import dataclass, field

import pymupdf

from .detectors import find_matches


@dataclass
class Finding:
    category: str
    risk: str
    page: int                 # 1-based
    value: str = field(repr=False)   # raw value: kept in memory only, never printed or logged
    masked: str = ""
    rect: tuple = None        # (x0, y0, x1, y1) on the page, used for redaction later

    def to_dict(self):
        """Safe export: masked value only."""
        return {"category": self.category, "risk": self.risk, "page": self.page,
                "value": self.masked, "rect": self.rect}


def mask(value: str) -> str:
    if len(value) <= 6:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


def scan_pdf(path: str):
    findings = []
    doc = pymupdf.open(path)
    for page_index, page in enumerate(doc):
        text = page.get_text()
        seen = defaultdict(int)   # nth occurrence of the same text on this page
        for category, risk, _s, _e, value, _p in find_matches(text):
            rects = page.search_for(value)
            n = seen[value]
            seen[value] += 1
            rect = tuple(rects[n]) if n < len(rects) else (tuple(rects[0]) if rects else None)
            findings.append(Finding(category, risk, page_index + 1, value, mask(value), rect))
    doc.close()
    return findings
