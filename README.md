# SafeDoc AI

An offline tool that finds sensitive data in documents, redacts it, checks the result, and only then lets a local AI assistant read the file.

## Features
- Detects AWS keys, passwords, Aadhaar, PAN, card numbers, emails and Indian phone numbers
- Reads PDF, images, scanned pages (OCR), Word, Excel, PowerPoint and text files
- Removes the content from the file, then rescans it
- Explains findings using a company policy (RAG) and a local model
- Private assistant for documents that passed verification
- Optional context check that suggests confidential text for human review

## How it works
Upload → Extract text (OCR if needed) → Detect → Review → Redact → Verify → Assistant

## Tech stack
| Part | Technology |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Frontend | HTML, CSS, JavaScript |
| Documents | PyMuPDF, python-docx, openpyxl, python-pptx, LibreOffice |
| OCR | Tesseract |
| Local AI | Ollama, llama3.2:3b, nomic-embed-text |
| Vector store | ChromaDB |

## Setup
Install Python, Ollama, Tesseract and LibreOffice. Start `ollama serve`, then:

```bash
git clone https://github.com/Pranox-Ai/safedoc-ai.git
cd safedoc-ai
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
ollama pull llama3.2:3b
ollama pull nomic-embed-text
python run.py
```

Open http://127.0.0.1:8000

## Evaluation
```bash
python -m eval.make_dataset
python -m eval.evaluate
python -m eval.holdout
python -m eval.context_eval
```

Test set: 100 synthetic PDFs (20 scanned), 200 labelled items.

| Method | Precision | Recall | F1 |
|---|---|---|---|
| Regex only | 53.5% | 76.5% | 63.0% |
| Regex + validators | 100% | 76.5% | 86.7% |
| Regex + validators + OCR | 98.5% | 98.0% | 98.2% |

The rules were improved after seeing this test set, so these figures are optimistic. On a small set with new wording, 10 of 12 sensitive lines were found, with no false alarms on 7 harmless lines.

## Limitations
- Rules do not understand context and can raise false alarms
- Unusual formats can be missed
- Text inside pictures in Office files is not scanned
- The test data is synthetic
- No user login; intended for a single computer

## Future work
Named entity recognition, more ID types, OCR for embedded pictures, and a multi-user office server with authentication.
