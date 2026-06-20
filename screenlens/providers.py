"""AI provider abstraction for vision analysis."""

import base64
import json
import ssl
import urllib.request
import urllib.error


def _make_ssl_context() -> ssl.SSLContext:
    """Build an SSL context that finds system CA certs reliably."""
    ctx = ssl.create_default_context()

    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
        return ctx
    except ImportError:
        pass

    import os
    for path in (
        "/etc/ssl/certs/ca-certificates.crt",
        "/etc/ca-certificates/extracted/tls-ca-bundle.pem",
        "/etc/pki/tls/certs/ca-bundle.crt",
        "/etc/ssl/ca-bundle.pem",
        "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",
        "/etc/ssl/cert.pem",
    ):
        if os.path.exists(path):
            ctx.load_verify_locations(path)
            return ctx

    return ctx


_SSL_CTX = _make_ssl_context()

_OPENAI_COMPAT = {"lm_studio", "llamacpp", "jan"}


class ProviderError(Exception):
    pass


# ── Public API ────────────────────────────────────────────────────────────────

def analyze(provider: str, settings: dict, image_bytes: bytes, prompt: str) -> str:
    """One-shot: send a screenshot and return the AI response."""
    return converse(provider, settings, [
        {"role": "user", "content": prompt, "image_bytes": image_bytes}
    ])


def converse(provider: str, settings: dict, messages: list) -> str:
    """Multi-turn conversation.

    messages: list of {"role": "user"|"assistant", "content": str,
                        "image_bytes": bytes | None}
    The image is only expected on the first user message.
    """
    if provider in _OPENAI_COMPAT:
        return _openai_compat_converse(settings, messages)
    fn = {
        "openai":    _openai_converse,
        "anthropic": _anthropic_converse,
        "gemini":    _gemini_converse,
        "ollama":    _ollama_converse,
    }.get(provider)
    if fn is None:
        raise ProviderError(f"Unknown provider: {provider}")
    return fn(settings, messages)


# ── Message format helpers ────────────────────────────────────────────────────

def _to_openai_messages(messages: list) -> list:
    out = []
    for msg in messages:
        role, text = msg["role"], msg["content"]
        image_bytes = msg.get("image_bytes")
        if image_bytes:
            b64 = base64.b64encode(image_bytes).decode()
            out.append({"role": role, "content": [
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]})
        else:
            out.append({"role": role, "content": text})
    return out


def _to_anthropic_messages(messages: list) -> list:
    out = []
    for msg in messages:
        role, text = msg["role"], msg["content"]
        image_bytes = msg.get("image_bytes")
        if image_bytes:
            b64 = base64.b64encode(image_bytes).decode()
            out.append({"role": role, "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
                {"type": "text", "text": text},
            ]})
        else:
            out.append({"role": role, "content": text})
    return out


def _to_gemini_contents(messages: list) -> list:
    out = []
    for msg in messages:
        role = "model" if msg["role"] == "assistant" else "user"
        parts = []
        image_bytes = msg.get("image_bytes")
        if image_bytes:
            b64 = base64.b64encode(image_bytes).decode()
            parts.append({"inline_data": {"mime_type": "image/png", "data": b64}})
        parts.append({"text": msg["content"]})
        out.append({"role": role, "parts": parts})
    return out


def _to_ollama_messages(messages: list) -> list:
    out = []
    for msg in messages:
        m: dict = {"role": msg["role"], "content": msg["content"]}
        image_bytes = msg.get("image_bytes")
        if image_bytes:
            m["images"] = [base64.b64encode(image_bytes).decode()]
        out.append(m)
    return out


# ── OpenAI ───────────────────────────────────────────────────────────────────

def _openai_converse(settings: dict, messages: list) -> str:
    api_key = settings.get("api_key", "")
    if not api_key:
        raise ProviderError("OpenAI API key not configured. Edit ~/.config/screenlens/config.json")
    base_url = settings.get("base_url", "https://api.openai.com/v1").rstrip("/")
    model = settings.get("model", "gpt-4o")

    body = json.dumps({
        "model": model, "max_tokens": 1024,
        "messages": _to_openai_messages(messages),
    }).encode()
    req = urllib.request.Request(
        f"{base_url}/chat/completions", data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    return _fetch_json(req)["choices"][0]["message"]["content"]


# ── Anthropic ────────────────────────────────────────────────────────────────

def _anthropic_converse(settings: dict, messages: list) -> str:
    api_key = settings.get("api_key", "")
    if not api_key:
        raise ProviderError("Anthropic API key not configured. Edit ~/.config/screenlens/config.json")
    model = settings.get("model", "claude-sonnet-4-6")

    body = json.dumps({
        "model": model, "max_tokens": 1024,
        "messages": _to_anthropic_messages(messages),
    }).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=body,
        headers={"Content-Type": "application/json",
                 "x-api-key": api_key, "anthropic-version": "2023-06-01"},
    )
    data = _fetch_json(req)
    return "".join(b["text"] for b in data["content"] if b["type"] == "text")


# ── Google Gemini ────────────────────────────────────────────────────────────

def _gemini_converse(settings: dict, messages: list) -> str:
    api_key = settings.get("api_key", "")
    if not api_key:
        raise ProviderError("Gemini API key not configured. Edit ~/.config/screenlens/config.json")
    model = settings.get("model", "gemini-2.0-flash")

    body = json.dumps({"contents": _to_gemini_contents(messages)}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
        data=body, headers={"Content-Type": "application/json"},
    )
    data = _fetch_json(req)
    return data["candidates"][0]["content"]["parts"][0]["text"]


# ── Ollama (local) ───────────────────────────────────────────────────────────

def _ollama_converse(settings: dict, messages: list) -> str:
    base_url = settings.get("base_url", "http://localhost:11434").rstrip("/")
    model = settings.get("model", "llava")

    payload = {
        "model": model,
        "messages": _to_ollama_messages(messages),
        "stream": False,
        "think": settings.get("think", False),  # off by default; Qwen3/DeepSeek-R1 respect this
    }

    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{base_url}/api/chat", data=body,
        headers={"Content-Type": "application/json"},
    )
    data = _fetch_json(req)
    msg = data.get("message", {})

    # content is the answer; thinking is the reasoning chain (Qwen3, DeepSeek-R1)
    content = msg.get("content", "").strip()
    if not content:
        content = msg.get("thinking", "").strip()
    if not content:
        raise ProviderError(f"Ollama returned an empty response for model '{model}'.")
    return content


# ── OpenAI-compatible local servers (LM Studio, llama.cpp, Jan) ─────────────

def _openai_compat_converse(settings: dict, messages: list) -> str:
    base_url = settings.get("base_url", "http://localhost:1234/v1").rstrip("/")
    model = settings.get("model", "local-model")
    api_key = settings.get("api_key", "ignored") or "ignored"

    body = json.dumps({
        "model": model, "max_tokens": 1024,
        "messages": _to_openai_messages(messages),
    }).encode()
    req = urllib.request.Request(
        f"{base_url}/chat/completions", data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    return _fetch_json(req)["choices"][0]["message"]["content"]


# ── Helpers ──────────────────────────────────────────────────────────────────

def _fetch_json(req: urllib.request.Request, timeout: int = 120) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise ProviderError(f"API error {e.code}: {body[:500]}")
    except urllib.error.URLError as e:
        raise ProviderError(f"Connection error: {e.reason}")
    except Exception as e:
        raise ProviderError(f"Request failed: {e}")
