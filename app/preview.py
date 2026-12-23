"""Shows Word, PowerPoint and Excel files as real pages. LibreOffice (on this computer) turns a
temporary copy into PDF only for the screen; redaction and download still use the original format."""
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

import pymupdf

OFFICE = ("docx", "pptx", "xlsx")
_MAC = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
_WIN = r"C:\Program Files\LibreOffice\program\soffice.exe"


def soffice():
    return shutil.which("soffice") or next((p for p in (_MAC, _WIN) if Path(p).exists()), None)


def to_pdf(src):
    """Return the preview PDF path, or None (the app then shows the text view)."""
    exe, src = soffice(), Path(src)
    if not exe:
        return None
    out = src.with_suffix(".preview") / (src.stem + ".pdf")
    out.unlink(missing_ok=True)
    profile = (src.parent / "lo_profile").resolve().as_uri()   # works even if LibreOffice is already open
    try:
        subprocess.run([exe, f"-env:UserInstallation={profile}", "--headless", "--convert-to", "pdf",
                        "--outdir", str(out.parent), str(src)], capture_output=True, timeout=120, check=True)
    except Exception as e:
        print(f"[SafeDoc] preview conversion failed: {e}")
    return out if out.exists() else None


def page_sizes(pdf):
    with pymupdf.open(str(pdf)) as doc:
        return [{"n": i + 1, "w": p.rect.width, "h": p.rect.height} for i, p in enumerate(doc)]


def place(pdf, kind, findings):
    """Give every finding a page number and a box on the preview."""
    seen = defaultdict(int)
    with pymupdf.open(str(pdf)) as doc:
        for f in findings:
            slide = None
            if kind == "pptx" and f.loc.startswith("Slide "):
                slide = int(f.loc.split()[1])
            pages = [slide - 1] if slide and slide <= len(doc) else range(len(doc))
            hits = [] if "notes" in f.loc else [(i, r) for i in pages for r in doc[i].search_for(f.value)]
            key = (f.value, slide)
            n, seen[key] = seen[key], seen[key] + 1
            if hits:
                i, r = hits[min(n, len(hits) - 1)]
                f.page, f.rects = i + 1, [tuple(r)]
            else:
                f.page, f.rects = slide or 1, []
            if kind == "docx":
                f.loc = f"Page {f.page}" if hits else f.loc
            elif kind == "xlsx" and hits and " · " not in f.loc:
                f.loc = f"Page {f.page} · {f.loc}"