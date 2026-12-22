"""SafeDoc AI backend. Run: python run.py   (binds to 127.0.0.1 only, no external calls)."""
import atexit
import json
import shutil
import tempfile
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import List, Optional

import pymupdf
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi import Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from . import assistant, llm, rag
from .policies import POLICIES
from .redactor import redact_pdf, verify_redaction
from .scanner import scan_pdf

BASE = Path(__file__).resolve().parent.parent
FRONTEND = BASE / "frontend" / "index.html"
METRICS = BASE / "data" / "metrics.json"
WORK = Path(tempfile.mkdtemp(prefix="safedoc_"))       # temporary, deleted on exit
atexit.register(lambda: shutil.rmtree(WORK, ignore_errors=True))

MAX_BYTES = 50 * 1024 * 1024
DOCS = {}   # doc_id -> {"dir", "name", "findings", "remaining"}

app = FastAPI(title="SafeDoc AI", docs_url=None, redoc_url=None)
threading.Thread(target=rag.get_index, daemon=True).start()     # build the policy index in the background


def finding_json(f, i):
    return {"id": i, "category": f.category, "risk": f.risk, "page": f.page,
            "masked": f.masked, "rect": list(f.rect) if f.rect else None,
            "policy": POLICIES.get(f.category)}


def get_doc(doc_id):
    d = DOCS.get(doc_id)
    if not d:
        raise HTTPException(404, "Document not found. Upload again.")
    return d


@app.exception_handler(Exception)
async def show_real_error(request: Request, exc: Exception):
    """Print the full traceback in the terminal and show the real cause in the UI."""
    traceback.print_exception(type(exc), exc, exc.__traceback__)
    return JSONResponse({"detail": f"Server error: {type(exc).__name__}: {str(exc)[:200]}"}, status_code=500)


@app.get("/", include_in_schema=False)
def index():
    if not FRONTEND.exists():
        return HTMLResponse(f"<h2>SafeDoc AI: frontend file missing</h2><p>Expected: <code>{FRONTEND}</code></p>"
                            "<p>Create a folder named <b>frontend</b> next to <b>run.py</b> and put <b>index.html</b> inside it. "
                            "Run <code>python check_setup.py</code> to see everything that is missing.</p>", status_code=500)
    return FileResponse(FRONTEND, headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "offline", "external_calls": False, "llm": llm.status(), "rag": rag.info()}


@app.post("/api/scan")
async def scan(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File too large (max 50 MB).")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "Only PDF files are supported.")

    doc_id = uuid.uuid4().hex[:12]
    folder = WORK / doc_id
    folder.mkdir()
    src = folder / "original.pdf"
    src.write_bytes(data)

    t0 = time.perf_counter()
    try:
        findings = scan_pdf(str(src))
        pdf = pymupdf.open(str(src))
        pages = [{"n": i + 1, "w": p.rect.width, "h": p.rect.height} for i, p in enumerate(pdf)]
        pdf.close()
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(400, "Could not read this PDF (corrupt or password-protected).")
    ms = round((time.perf_counter() - t0) * 1000)

    DOCS[doc_id] = {"dir": folder, "name": file.filename or "document.pdf",
                    "findings": findings, "remaining": [], "clean": False, "exp": {}}
    by_risk = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0}
    for f in findings:
        by_risk[f.risk] += 1
    verdict = "BLOCK" if by_risk["CRITICAL"] else ("REVIEW" if findings else "SAFE")
    return {"doc_id": doc_id, "filename": DOCS[doc_id]["name"], "pages": pages,
            "scan_ms": ms, "verdict": verdict, "by_risk": by_risk,
            "findings": [finding_json(f, i) for i, f in enumerate(findings)]}


class RedactRequest(BaseModel):
    doc_id: str
    finding_ids: Optional[List[int]] = None     # None = redact everything


@app.post("/api/redact")
def redact(req: RedactRequest):
    d = get_doc(req.doc_id)
    findings = d["findings"]
    ids = range(len(findings)) if req.finding_ids is None else req.finding_ids
    selected = [findings[i] for i in ids if 0 <= i < len(findings)]
    if not selected:
        raise HTTPException(400, "Select at least one finding to redact.")

    dst = d["dir"] / "redacted.pdf"
    redact_pdf(str(d["dir"] / "original.pdf"), str(dst), selected)
    leaked, remaining = verify_redaction(str(dst), selected, findings)
    d["remaining"] = remaining
    d["clean"] = leaked == 0 and not remaining      # unlocks the private assistant
    return {"redacted": len(selected), "leaked": leaked,
            "remaining_count": len(remaining),
            "remaining": [finding_json(f, i) for i, f in enumerate(remaining)],
            "verified": leaked == 0, "fully_clean": leaked == 0 and not remaining}


@app.get("/api/doc/{doc_id}/page/{n}.png")
def page_image(doc_id: str, n: int, v: str = "original"):
    d = get_doc(doc_id)
    path = d["dir"] / ("redacted.pdf" if v == "redacted" else "original.pdf")
    if not path.exists():
        raise HTTPException(404, "Not available.")
    pdf = pymupdf.open(str(path))
    if not 1 <= n <= len(pdf):
        raise HTTPException(404, "No such page.")
    png = pdf[n - 1].get_pixmap(matrix=pymupdf.Matrix(1.8, 1.8)).tobytes("png")
    pdf.close()
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/api/doc/{doc_id}/download")
def download(doc_id: str):
    d = get_doc(doc_id)
    path = d["dir"] / "redacted.pdf"
    if not path.exists():
        raise HTTPException(404, "Redact the document first.")
    stem = Path(d["name"]).stem
    return FileResponse(path, media_type="application/pdf", filename=f"{stem}_redacted.pdf")


@app.delete("/api/doc/{doc_id}")
def delete(doc_id: str):
    d = DOCS.pop(doc_id, None)
    if d:
        shutil.rmtree(d["dir"], ignore_errors=True)
    return {"deleted": bool(d)}


@app.get("/api/metrics")
def metrics():
    """Filled by the evaluation script (Day 7). Shape: see frontend 'Accuracy' tab."""
    if METRICS.exists():
        return {"available": True, **json.loads(METRICS.read_text())}
    return {"available": False}


class ExplainRequest(BaseModel):
    doc_id: str
    finding_id: int


@app.post("/api/explain")
def explain(req: ExplainRequest):
    """RAG: retrieve the matching company policy, then let the LOCAL model explain it.
    Only the category, risk, page and MASKED value are used. Raw values never leave this process."""
    d = get_doc(req.doc_id)
    if not 0 <= req.finding_id < len(d["findings"]):
        raise HTTPException(404, "No such finding.")
    if req.finding_id not in d["exp"]:
        f = d["findings"][req.finding_id]
        try:
            d["exp"][req.finding_id] = rag.explain_finding(f.category, f.risk, f.page, f.masked)
        except Exception:
            traceback.print_exc()          # RAG problem: fall back to the fixed policy table, never crash
            p = POLICIES.get(f.category, {"id": "-", "title": "Policy", "text": "Review this item.", "action": ""})
            return {"policy": {"id": p["id"], "title": p["title"], "score": 0},
                    "explanation": f'{p["text"]} Action: {p["action"]}', "llm": False}
    return d["exp"][req.finding_id]


class AssistRequest(BaseModel):
    doc_id: str
    mode: str = "ask"                # "ask" or "summarize"
    question: str = ""


@app.post("/api/assistant")
def assist(req: AssistRequest):
    d = get_doc(req.doc_id)
    if not d["clean"]:
        raise HTTPException(403, "Locked: redact the document and pass verification with zero findings left first.")
    if req.mode == "ask" and not req.question.strip():
        raise HTTPException(400, "Type a question.")
    try:
        return assistant.answer(str(d["dir"] / "redacted.pdf"), req.mode, req.question.strip()[:500])
    except PermissionError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception:
        raise HTTPException(503, "The local model is not available. Start Ollama and pull the model (see setup steps).")