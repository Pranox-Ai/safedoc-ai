"""Policy RAG: company policy -> chunks -> embeddings -> ChromaDB -> retrieval -> local LLM explanation.
Embeddings come from the local Ollama model; if it is not available a local hashing embedder is used,
so the app still works (retrieval is then keyword-based, not semantic)."""
import hashlib
import math
import os
import re
import threading

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")     # Chroma must not phone home
from pathlib import Path

from . import llm
from .policies import POLICIES

BASE = Path(__file__).resolve().parent.parent
POLICY_FILE = BASE / "data" / "policies" / "company_policy.md"
CHROMA_DIR = BASE / "data" / "chroma"

LABEL = {"AWS_ACCESS_KEY": "AWS access key", "AWS_SECRET_KEY": "AWS secret key", "PASSWORD": "password",
         "AADHAAR": "Aadhaar number", "PAN": "PAN number", "CREDIT_CARD": "payment card number",
         "EMAIL": "email address", "PHONE_IN": "phone number"}
# Queries use only the category name: the RAG layer never sees the document's real values.
QUERY = {"AWS_ACCESS_KEY": "AWS access key cloud credential found in a document",
         "AWS_SECRET_KEY": "AWS secret access key cloud credential found in a document",
         "PASSWORD": "plain text password found in a document",
         "AADHAAR": "Aadhaar government identity number found in a document",
         "PAN": "PAN government identity number found in a document",
         "CREDIT_CARD": "credit or debit card number found in a document",
         "EMAIL": "personal email address found in a document",
         "PHONE_IN": "personal phone number found in a document"}

_STOP = set("the a an and or of to in on for is are be must not any with by as at it this that from".split())


def _tokens(text):
    w = [t[:-1] if len(t) > 3 and t.endswith("s") else t       # crude plural stemming
         for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP]
    return w + [a + "_" + b for a, b in zip(w, w[1:])]


def _norm(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def hash_embed(texts, dim=1024):
    out = []
    for t in texts:
        v = [0.0] * dim
        for tok in _tokens(t):
            v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % dim] += 1.0
        out.append(_norm(v))
    return out


def embed(texts, backend=None):
    """Returns (vectors, backend_name). backend=None picks the best available one."""
    if backend in (None, "ollama"):
        try:
            return [_norm(v) for v in llm.embed(texts)], "ollama"
        except Exception:
            if backend == "ollama":
                raise
    return hash_embed(texts), "hash"


def _builtin_chunks():
    """Used only if data/policies/company_policy.md is missing, so the app never crashes."""
    seen, out = set(), []
    for cat, p in POLICIES.items():
        if p["id"] not in seen:
            seen.add(p["id"])
            out.append({"id": p["id"], "title": p["title"], "text": f'{p["text"]} {p["action"]} ({LABEL.get(cat, cat)})'})
    return out


def load_chunks():
    if not POLICY_FILE.exists():
        print(f"[SafeDoc] WARNING: policy file not found: {POLICY_FILE}. Using built-in policies.")
        return _builtin_chunks()
    text = POLICY_FILE.read_text(encoding="utf-8")
    chunks = []
    for block in re.split(r"(?m)^## ", text)[1:]:
        head, _, body = block.partition("\n")
        pid, _, title = head.strip().partition(" ")
        chunks.append({"id": pid, "title": title.strip(), "text": body.strip()})
    return chunks


class PolicyIndex:
    def __init__(self):
        self.chunks = load_chunks()
        self.backend, self.embedder, self.col, self.vecs = "building", "", None, None
        self.build()

    def build(self, force_hash=False):
        vecs, name = embed([c["text"] for c in self.chunks], "hash" if force_hash else None)
        self.embedder = name
        try:
            import chromadb
            client = chromadb.PersistentClient(path=str(CHROMA_DIR),
                                               settings=chromadb.Settings(anonymized_telemetry=False))
            cname = f"policies_{name}"
            try:
                client.delete_collection(cname)
            except Exception:
                pass
            col = client.create_collection(cname, embedding_function=None)
            col.add(ids=[c["id"] for c in self.chunks], documents=[c["text"] for c in self.chunks],
                    metadatas=[{"title": c["title"]} for c in self.chunks], embeddings=vecs)
            self.col, self.vecs, self.backend = col, None, "chromadb"
        except Exception:
            self.col, self.vecs, self.backend = None, vecs, "in-memory"

    def retrieve(self, query, k=2):
        try:
            qv, _ = embed([query], self.embedder)
        except Exception:                      # Ollama went away: rebuild with the local fallback
            self.build(force_hash=True)
            qv, _ = embed([query], self.embedder)
        qv = qv[0]
        if self.col is not None:
            r = self.col.query(query_embeddings=[qv], n_results=min(k, len(self.chunks)))
            by_id = {c["id"]: c for c in self.chunks}
            return [{"id": i, "title": by_id[i]["title"], "text": by_id[i]["text"], "score": round(1 - d / 2, 3)}
                    for i, d in zip(r["ids"][0], r["distances"][0])]
        sims = sorted(((sum(a * b for a, b in zip(qv, v)), c) for v, c in zip(self.vecs, self.chunks)),
                      key=lambda x: -x[0])[:k]
        return [{"id": c["id"], "title": c["title"], "text": c["text"], "score": round(s, 3)} for s, c in sims]


_index, _lock = None, threading.Lock()


def get_index():
    global _index
    with _lock:
        if _index is None:
            _index = PolicyIndex()
        return _index


def info():
    return {"backend": _index.backend if _index else "building",
            "embedder": ("ollama:" + llm.EMBED_MODEL if _index.embedder == "ollama" else "local-hash") if _index else "-"}


SYSTEM = ("You are a security assistant inside an offline document-security tool. "
          "Use ONLY the policy text provided. Reply in two short sentences: why this finding is risky, "
          "and the action required. Never ask for or repeat the sensitive value.")


def explain_finding(category, risk, page, masked):
    top = get_index().retrieve(QUERY.get(category, category), k=2)[0]
    fallback = POLICIES.get(category, {}).get("action", "Review and redact if not needed.")
    prompt = (f"Finding: {LABEL.get(category, category)} ({risk} risk) on page {page}, masked value {masked}.\n"
              f"Policy {top['id']} {top['title']}: {top['text']}\nExplain the risk and the required action.")
    try:
        text, used = llm.chat(SYSTEM, prompt, max_tokens=90), True
    except Exception:
        text, used = f"{top['text']} Action: {fallback}", False
    return {"policy": {"id": top["id"], "title": top["title"], "score": top["score"]},
            "explanation": text, "llm": used}