"""
GLM (Zhipu AI) chat client for long-form writing.

GLM's API is OpenAI-compatible (chat/completions), so we call it with plain
`requests` — no dedicated SDK needed. Used by the newsletter and Reddit post
generators instead of Anthropic.

Configuration (in order of precedence):
  1. env vars: GLM_API_KEY (or ZHIPU_API_KEY)
  2. config.json -> glm.api_key, glm.model, glm.base_url
"""

import json
import os

import requests

DEFAULT_BASE_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
DEFAULT_MODEL = "glm-5.3"

# Values that mean "no key configured yet"
_PLACEHOLDER_KEYS = {"", "YOUR_GLM_API_KEY_HERE", "YOUR_GLM_API_KEY"}


def _load_config() -> dict:
    config = {}
    try:
        with open('config.json', 'r') as f:
            config = json.load(f)
    except Exception:
        pass
    return config


def get_api_key() -> str:
    """Resolve the GLM/Zhipu API key from env or config.json."""
    key = os.environ.get('GLM_API_KEY') or os.environ.get('ZHIPU_API_KEY')
    if not key:
        key = _load_config().get('glm', {}).get('api_key', '')
    if not key or key in _PLACEHOLDER_KEYS:
        return ''
    return key


def has_api_key() -> bool:
    return bool(get_api_key())


def get_model() -> str:
    return _load_config().get('glm', {}).get('model') or DEFAULT_MODEL


def get_base_url() -> str:
    return _load_config().get('glm', {}).get('base_url') or DEFAULT_BASE_URL


def call_glm(prompt: str, model: str = None, max_tokens: int = 8192,
             temperature: float = 1) -> str:
    """Single-turn chat completion. Returns the assistant text, or '' on failure."""
    api_key = get_api_key()
    if not api_key:
        print("❌ GLM API key not found (set GLM_API_KEY or config.json -> glm.api_key)")
        return ""

    model = model or get_model()
    url = get_base_url()

    try:
        resp = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
            timeout=300,
        )
    except Exception as e:
        print(f"⚠️  GLM API Error: {e}")
        return ""

    if resp.status_code == 200:
        try:
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, ValueError) as e:
            print(f"⚠️  GLM response parse error: {e}")
            return ""
    else:
        print(f"⚠️  GLM HTTP {resp.status_code}: {resp.text[:200]}")
        return ""
