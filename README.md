# SafeDoc AI

Local document security tool: find sensitive data, redact it, verify it is gone, then ask a local AI about the clean file. Runs on your own computer.

## Features
- **Formats:** PDF (including scanned), images, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), and text files (TXT, CSV, JSON, LOG, MD, HTML, XML, YAML, .env)
- **Detects:** Aadhaar (Verhoeff checksum), PAN, payment cards (Luhn), AWS keys, passwords, emails, Indian phone numbers
- **Redaction + verification:** values are removed from the file, which is then rescanned
- **Policy RAG:** ChromaDB finds the matching company policy and a local model explains it
- **Private assistant:** summarise or ask questions, only after the file passes verification
- **Confidential-text review:** the local model suggests passages a person should check (advisory only)

## Requirements
- macOS with Python 3.12 or 3.13 recommended
- [Ollama](https://ollama.com) for the local models
- Tesseract for scanned files and images: `brew install tesseract`
- Optional: LibreOffice, to preview Office files as pages

## Setup
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
ollama pull llama3.2:3b
ollama pull nomic-embed-text
```

## Run
Terminal 1:
```bash
OLLAMA_NO_CLOUD=1 ollama serve
```
Terminal 2:
```bash
source venv/bin/activate
python run.py
```
Open http://127.0.0.1:8000. To use a smaller model: `export SAFEDOC_MODEL=llama3.2:1b`

## Evaluate
```bash
python -m eval.make_dataset --n 100 --seed 42
python -m eval.evaluate
```
Results (precision, recall, F1, leakage) appear in the **Accuracy** tab. They are measured on synthetic PDFs, so real-world results will be lower. The optional Presidio comparison needs `requirements-eval.txt` and `python -m spacy download en_core_web_sm`.

## Privacy
- The app and Ollama are reached only on `127.0.0.1`.
- Raw values are never sent to the model in explanations. The assistant reads only verified, redacted files.
- Network check: `python tools/netcheck.py 90`, or turn Wi-Fi off and use the app.
- Do not deploy this publicly with real documents. It has no login, and the local model does not run on hosts such as Render.

## Project structure
```
app/        API, detectors, scanner, redactor, format handlers, RAG, assistant
frontend/   index.html
data/       company policy and sample PDF
eval/       test-set generator and evaluation
tools/      network check
```

## Limitations
- Old Office formats (.doc, .xls, .ppt) and RTF are not supported.
- Images embedded inside Office files are not scanned.
- Values split across lines or cells in Office and text files can be missed.
- OCR can miss long secrets or noisy scans. Review important files yourself.
