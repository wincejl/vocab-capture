from __future__ import annotations

import os
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class TranslatorConfig:
    api_key: str
    base_url: str
    model: str
    timeout_s: float = 30.0


def load_config_from_env() -> TranslatorConfig | None:
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None
    base_url = (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").strip()
    model = (os.getenv("OPENAI_MODEL") or "gpt-4.1-mini").strip()
    timeout_s = float(os.getenv("OPENAI_TIMEOUT_S") or "30")
    return TranslatorConfig(api_key=api_key, base_url=base_url, model=model, timeout_s=timeout_s)


SYSTEM_PROMPT = (
    "You are a precise bilingual assistant. Translate English to Simplified Chinese.\n"
    "Return ONLY the Chinese translation, no quotes, no explanations.\n"
    "If the input already contains Chinese, keep it but still provide a natural overall translation.\n"
)


async def translate_to_zh(text: str, *, config: TranslatorConfig) -> str:
    text = text.strip()
    if not text:
        return ""

    url = config.base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {config.api_key}"}
    payload = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "temperature": 0.2,
    }

    async with httpx.AsyncClient(timeout=config.timeout_s) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    try:
        out = data["choices"][0]["message"]["content"]
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Unexpected LLM response shape: {data}") from e

    return (out or "").strip()
