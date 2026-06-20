"""Configuration management for ScreenLens."""

import json
from pathlib import Path

_DEFAULT = {
    "default_provider": None,
    "prompt": "What is shown in this screenshot? Explain clearly and concisely.",
    "hotkey": "Super+Shift+a",
    "providers": {
        "openai": {
            "api_key": "",
            "model": "gpt-4o",
            "base_url": "https://api.openai.com/v1",
        },
        "anthropic": {
            "api_key": "",
            "model": "claude-sonnet-4-6",
        },
        "gemini": {
            "api_key": "",
            "model": "gemini-2.0-flash",
        },
        "ollama": {
            "base_url": "http://localhost:11434",
            "model": "llava",
            "think": False,
        },
        "lm_studio": {
            "base_url": "http://localhost:1234/v1",
            "model": "local-model",
        },
        "llamacpp": {
            "base_url": "http://localhost:8080/v1",
            "model": "local-model",
        },
        "jan": {
            "base_url": "http://localhost:1337/v1",
            "model": "local-model",
        },
    },
}


def _config_path():
    d = Path.home() / ".config" / "screenlens"
    d.mkdir(parents=True, exist_ok=True)
    return d / "config.json"


def load() -> dict:
    p = _config_path()
    if p.exists():
        with open(p) as f:
            saved = json.load(f)
        # merge with defaults so new keys are picked up
        merged = json.loads(json.dumps(_DEFAULT))
        _deep_merge(merged, saved)
        return merged
    else:
        save(_DEFAULT)
        return json.loads(json.dumps(_DEFAULT))


def save(cfg: dict):
    p = _config_path()
    with open(p, "w") as f:
        json.dump(cfg, f, indent=2)


def _deep_merge(base: dict, override: dict):
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
