"""The one interface for all LLM calls (design rule P7). Standard library only.

Talks to any OpenAI-compatible /chat/completions endpoint: a hosted API in development, vLLM on a
GPU for evaluation runs, vLLM on the client's server in production. Endpoint, key and model come
from the environment (.env), so changing the model is configuration plus an evaluation run.

Every call returns the text together with what an evaluation must record: model, settings,
token usage, latency and, where the endpoint reports it, the provider that served the call (hosted
routers such as OpenRouter may send identical requests to different providers).

Optional LLM_EXTRA_BODY (JSON) is merged into every request, for endpoint-specific options such as
OpenRouter's provider routing: {"provider": {"order": ["<name>"], "allow_fallbacks": false}}.
"""

import json
import os
import time
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    pass


def settings():
    missing = [v for v in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL") if not os.environ.get(v)]
    if missing:
        raise LLMError(f"missing in environment (.env): {', '.join(missing)}")
    return os.environ["LLM_BASE_URL"].rstrip("/"), os.environ["LLM_API_KEY"], os.environ["LLM_MODEL"]


def extra_body():
    raw = os.environ.get("LLM_EXTRA_BODY", "").strip()
    try:
        return json.loads(raw) if raw else {}
    except json.JSONDecodeError as e:
        raise LLMError(f"LLM_EXTRA_BODY is not valid JSON: {e}") from None


def chat(messages, temperature=0.0, max_tokens=600, seed=42, retries=3, timeout=120):
    base, key, model = settings()
    body = {"model": model, "messages": messages, "temperature": temperature,
            "max_tokens": max_tokens, "seed": seed} | extra_body()
    req = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    for attempt in range(1, retries + 1):
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.load(r)
            break
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(5 * attempt)
                continue
            raise LLMError(f"HTTP {e.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < retries:
                time.sleep(5 * attempt)
                continue
            raise LLMError(str(e)) from None
    choice = data["choices"][0]
    return {
        "text": (choice["message"].get("content") or "").strip(),
        "finish_reason": choice.get("finish_reason"),
        "model": data.get("model", model),
        "usage": data.get("usage", {}),
        "seconds": round(time.perf_counter() - t0, 2),
        "provider": data.get("provider"),
        "settings": {"temperature": temperature, "max_tokens": max_tokens, "seed": seed, **extra_body()},
    }
