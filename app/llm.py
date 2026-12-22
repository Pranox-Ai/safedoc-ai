"""Tiny client for a LOCAL Ollama server. The host is hard-coded to loopback on purpose:
document content can never be sent to a remote server by changing an environment variable."""
import json
import os
import urllib.request

HOST = "http://127.0.0.1:11434"
MODEL = os.environ.get("SAFEDOC_MODEL", "llama3.2:3b")
EMBED_MODEL = os.environ.get("SAFEDOC_EMBED_MODEL", "nomic-embed-text")


def _post(path, payload, timeout):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def status():
    try:
        with urllib.request.urlopen(HOST + "/api/tags", timeout=1.5) as r:
            names = [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return {"running": False, "chat_ready": False, "embed_ready": False, "model": MODEL}
    has = lambda m: m in names or f"{m}:latest" in names
    return {"running": True, "chat_ready": has(MODEL), "embed_ready": has(EMBED_MODEL), "model": MODEL}


def chat(system, user, max_tokens=200, timeout=180):
    resp = _post("/api/chat", {
        "model": MODEL, "stream": False, "keep_alive": "10m",
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "options": {"temperature": 0.2, "num_predict": max_tokens, "num_ctx": 4096},
    }, timeout)
    return resp["message"]["content"].strip()


def embed(texts):
    return _post("/api/embed", {"model": EMBED_MODEL, "input": texts}, 60)["embeddings"]