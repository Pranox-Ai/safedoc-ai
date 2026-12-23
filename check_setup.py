"""Run:  python check_setup.py
Checks that every project file exists, packages import, and Ollama is reachable.
Paste the output here if anything is marked MISSING or FAILED."""
import importlib
import json
import shutil
import sys
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
FILES = ["run.py", "requirements.txt", "app/__init__.py", "app/main.py", "app/scanner.py", "app/detectors.py",
         "app/validators.py", "app/redactor.py", "app/policies.py", "app/rag.py", "app/llm.py", "app/assistant.py",
         "app/docs.py", "frontend/index.html", "data/policies/company_policy.md", "data/sample.pdf"]
PACKAGES = [("pymupdf", "pymupdf"), ("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("chromadb", "chromadb"),
            ("python-multipart", "python_multipart"),
            ("python-docx", "docx"), ("openpyxl", "openpyxl"), ("python-pptx", "pptx")]

print(f"\nProject folder : {BASE}")
print(f"Python         : {sys.version.split()[0]}  ({sys.executable})")
if sys.version_info >= (3, 14):
    print("  WARNING: Python 3.14+ is too new for some packages. Use Python 3.12 or 3.13.")
problems = []

print("\nFiles")
for f in FILES:
    ok = (BASE / f).exists()
    print(f"  {'OK     ' if ok else 'MISSING'} {f}")
    if not ok:
        problems.append(f"missing file: {f}")

print("\nPackages")
for label, mod in PACKAGES:
    try:
        m = importlib.import_module(mod)
        print(f"  OK      {label} {getattr(m, '__version__', '')}")
    except Exception as e:
        alt = "multipart" if mod == "python_multipart" else None
        try:
            importlib.import_module(alt) if alt else (_ for _ in ()).throw(e)
            print(f"  OK      {label}")
        except Exception:
            print(f"  FAILED  {label}: {type(e).__name__}: {e}")
            problems.append(f"package problem: {label}")

print("\nOCR (needed only for scanned PDFs)")
print("  OK      tesseract found" if shutil.which("tesseract") else "  NOTE    tesseract not installed (brew install tesseract): scanned PDFs will not be readable")

print("\nOllama (local model server)")
try:
    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as r:
        names = [m["name"] for m in json.loads(r.read()).get("models", [])]
    print("  OK      running, models:", ", ".join(names) or "none")
    if not any(n.startswith("llama3.2") for n in names):
        problems.append("no llama3.2 model downloaded")
    if not any(n.startswith("nomic-embed-text") for n in names):
        print("  NOTE    nomic-embed-text not downloaded yet: policy search uses the keyword fallback")
except Exception:
    print("  NOT RUNNING (start it with:  ollama serve)")

print("\n" + ("All required files and packages look good." if not problems else "Fix these first:\n  - " + "\n  - ".join(problems)))