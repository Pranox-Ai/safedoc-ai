"""Real redaction (content is removed from the PDF, not just covered) plus verification."""
import pymupdf

from .scanner import scan_pdf


def redact_pdf(src: str, dst: str, findings):
    doc = pymupdf.open(src)
    for f in findings:
        if f.rect is None:
            continue
        doc[f.page - 1].add_redact_annot(pymupdf.Rect(f.rect), fill=(0, 0, 0))
    for page in doc:
        page.apply_redactions()          # physically removes the text under each box
    try:
        doc.set_metadata({})             # drop author/title/etc.
    except Exception:
        pass
    doc.save(dst, garbage=4, deflate=True, clean=True)
    doc.close()


def verify_redaction(redacted_path: str, selected, all_findings):
    """Return (leaked_count, remaining_findings).
    leaked  = redacted values that can still be extracted from the output file.
    remaining = everything the scanner still finds in the output (e.g. items the user chose to keep)."""
    doc = pymupdf.open(redacted_path)
    page_text = {i + 1: p.get_text() for i, p in enumerate(doc)}
    doc.close()

    selected_ids = {id(f) for f in selected}
    kept = [f for f in all_findings if id(f) not in selected_ids]
    leaked = 0
    for f in selected:
        occurrences = page_text.get(f.page, "").count(f.value)
        allowed = sum(1 for k in kept if k.page == f.page and k.value == f.value)
        if occurrences > allowed:
            leaked += 1
    return leaked, scan_pdf(redacted_path)