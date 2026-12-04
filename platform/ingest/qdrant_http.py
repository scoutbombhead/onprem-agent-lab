"""Small helpers for the embedding server (TEI) and Qdrant REST APIs. Standard library only.

Both services are reached over the internal Compose network; URLs come from the config.
"""

import json
import time
import urllib.error
import urllib.request


def call(method, url, body=None, timeout=300):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {url} -> {e.code}: {e.read().decode('utf-8', 'replace')[:500]}") from None
    return json.loads(raw) if raw else None


def wait_ready(url, seconds=600):
    """Wait until a service answers (TEI loads the model on start, which takes a while on CPU)."""
    end = time.time() + seconds
    while True:
        try:
            urllib.request.urlopen(url, timeout=5).read()
            return
        except Exception:
            if time.time() > end:
                raise
            time.sleep(3)


def embed(embed_url, texts, batch=16):
    """Dense vectors from TEI's /embed (normalised, so cosine = dot product)."""
    out = []
    for i in range(0, len(texts), batch):
        out.extend(call("POST", f"{embed_url}/embed", {"inputs": texts[i:i + batch], "normalize": True}))
    return out
