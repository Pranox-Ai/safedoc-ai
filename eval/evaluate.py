"""Measures accuracy and writes data/metrics.json for the Accuracy tab.
Run from the project folder:   python -m eval.evaluate"""
import json
import math
import shutil
import tempfile
import time
from collections import Counter
from pathlib import Path

import pymupdf

from app import rag
from app.detectors import find_matches
from app.redactor import redact_pdf
from app.scanner import page_text, scan_pdf

DATA = Path("data/dataset")


def squash(s):
    return "".join(ch for ch in s if ch not in " -")


def read(path, ocr=True):
    with pymupdf.open(path) as doc:
        return [page_text(p, ocr)[0] for p in doc]


def ratio(a, b):
    return a / b if b else 0.0


def score(label, truth, texts, validators):
    tp = fp = 0
    total, found = Counter(), Counter()
    split = {False: [0, 0], True: [0, 0]}                 # scanned? -> [found, total]
    missed_docs = 0
    for name, doc in truth.items():
        want = Counter((i["page"], i["category"], squash(i["value"])) for i in doc["items"])
        got = Counter((n, m[0], squash(m[4])) for n, t in enumerate(texts[name], 1)
                      for m in find_matches(t, validators))
        hit = want & got
        tp += sum(hit.values())
        fp += sum((got - want).values())
        for key, c in want.items():
            total[key[1]] += c
        for key, c in hit.items():
            found[key[1]] += c
        split[doc["scanned"]][0] += sum(hit.values())
        split[doc["scanned"]][1] += sum(want.values())
        missed_docs += bool(want - got)
    precision, recall = ratio(tp, tp + fp), ratio(tp, sum(total.values()))
    r = {"name": label, "precision": precision, "recall": recall,
         "f1": ratio(2 * precision * recall, precision + recall),
         "recall_digital": ratio(*split[False]), "recall_scanned": ratio(*split[True]),
         "leakage_rate": ratio(missed_docs, len(truth)),
         "per_category": {c: ratio(found[c], total[c]) for c in sorted(total)}}
    print(f"\n{label}\n  precision {precision:.1%}  recall {recall:.1%}  F1 {r['f1']:.1%}"
          f"  (digital {r['recall_digital']:.1%}, scanned {r['recall_scanned']:.1%})")
    print(f"  correct {tp}, false alarms {fp}, missed {sum(total.values()) - tp}")
    return r


def after_redaction(truth):
    """Scan, redact everything found, then re-read the output and look for the real values."""
    tmp = Path(tempfile.mkdtemp())
    leaking = 0
    for name, doc in truth.items():
        out = tmp / name
        findings = scan_pdf(str(DATA / name))
        if findings:
            redact_pdf(str(DATA / name), str(out), findings)
        else:
            out = DATA / name
        pages = [squash(t) for t in read(out)]
        leaking += any(squash(i["value"]) in pages[i["page"] - 1] for i in doc["items"])
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nAfter redaction: {leaking} of {len(truth)} documents still contain a sensitive value")
    return {"docs": len(truth), "docs_with_leak": leaking, "leakage_rate": ratio(leaking, len(truth))}


def bm25_order(query, docs, k1=1.5, b=0.75):
    """Standard BM25 ranking, using the same tokenizer as the keyword fallback."""
    toks = [Counter(rag._tokens(d)) for d in docs]
    avg = sum(sum(t.values()) for t in toks) / len(toks)
    scores = [0.0] * len(docs)
    for w in set(rag._tokens(query)):
        n = sum(w in t for t in toks)
        idf = math.log(1 + (len(docs) - n + 0.5) / (n + 0.5))
        for i, t in enumerate(toks):
            scores[i] += idf * t[w] * (k1 + 1) / (t[w] + k1 * (1 - b + b * sum(t.values()) / avg))
    return sorted(range(len(docs)), key=lambda i: -scores[i])


def rag_test():
    queries = json.loads(Path("eval/rag_queries.json").read_text())
    chunks = rag.load_chunks()
    results = []
    h1 = h2 = 0
    for q in queries:
        top = [chunks[i]["id"] for i in bm25_order(q["q"], [c["text"] for c in chunks])[:2]]
        h1 += top[0] == q["id"]
        h2 += q["id"] in top
    results.append({"name": "BM25", "hit1": h1 / len(queries), "hit2": h2 / len(queries)})
    print(f"\nRAG BM25: right policy 1st {h1}/{len(queries)}, in top 2 {h2}/{len(queries)}")
    for backend, label in (("hash", "Keyword hashing"), ("ollama", "nomic-embed-text")):
        try:
            docs, _ = rag.embed([c["text"] for c in chunks], backend)
            qs, _ = rag.embed([q["q"] for q in queries], backend)
        except Exception:
            print(f"\n{label}: skipped (is 'ollama serve' running?)")
            continue
        h1 = h2 = 0
        for q, v in zip(queries, qs):
            order = sorted(range(len(chunks)), key=lambda i: -sum(a * b for a, b in zip(v, docs[i])))
            top = [chunks[i]["id"] for i in order[:2]]
            h1 += top[0] == q["id"]
            h2 += q["id"] in top
        results.append({"name": label, "hit1": h1 / len(queries), "hit2": h2 / len(queries)})
        print(f"\nRAG {label}: right policy 1st {h1}/{len(queries)}, in top 2 {h2}/{len(queries)}")
    return {"queries": len(queries), "embedders": results}


def main():
    if not shutil.which("tesseract"):
        raise SystemExit("Tesseract is needed for the scanned pages:  brew install tesseract")
    truth = json.loads((DATA / "ground_truth.json").read_text())
    print("Reading 100 documents (OCR takes a few minutes)...")
    plain = {n: read(DATA / n, ocr=False) for n in truth}
    with_ocr = {n: read(DATA / n) for n in truth}
    experiments = [score("E1: regex only", truth, plain, False),
                   score("E2: regex + validators", truth, plain, True),
                   score("E3: regex + validators + OCR", truth, with_ocr, True)]
    Path("data/metrics.json").write_text(json.dumps({
        "generated": time.strftime("%d %b %Y"),
        "dataset": {"documents": len(truth), "scanned": sum(t["scanned"] for t in truth.values()),
                    "items": sum(len(t["items"]) for t in truth.values())},
        "experiments": experiments, "post_redaction": after_redaction(truth), "rag": rag_test()}, indent=2))
    print("\nSaved data/metrics.json. Open the Accuracy tab in the app.")


if __name__ == "__main__":
    main()