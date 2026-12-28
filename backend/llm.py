"""Free-tier LLM client with Gemini 2.5 Flash primary and Ollama local fallback."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any

import httpx

logger = logging.getLogger("signal_stack.llm")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_FALLBACK_MODELS = [GEMINI_MODEL, "gemini-2.5-flash-lite", "gemini-2.0-flash"]
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:7b")


def get_active_provider() -> dict[str, str]:
    if GEMINI_API_KEY:
        return {"provider": "gemini_free_tier", "model": GEMINI_MODEL}
    return {"provider": "ollama_local", "model": OLLAMA_MODEL}


def _strip_json_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_json_block(text: str) -> Any:
    cleaned = _strip_json_fences(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # Try finding first { ... } or [ ... ]
    for start_char, end_char in [("{", "}"), ("[", "]")]:
        s = cleaned.find(start_char)
        e = cleaned.rfind(end_char)
        if s != -1 and e != -1 and e > s:
            try:
                return json.loads(cleaned[s : e + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError(f"Could not parse JSON from LLM output: {cleaned[:400]}")


async def _call_gemini(prompt: str, system: str = "", json_mode: bool = False, temperature: float = 0.2) -> str:
    body: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"

    headers = {"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"}
    last_err = ""
    async with httpx.AsyncClient(timeout=90.0) as client:
        for model in dict.fromkeys(GEMINI_FALLBACK_MODELS):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            for retry in range(2):
                resp = await client.post(url, headers=headers, json=body)
                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        return "".join(p.get("text", "") for p in parts)
                last_err = f"Gemini ({model}) HTTP {resp.status_code}: {resp.text[:220]}"
                if resp.status_code in (429, 503):
                    await asyncio.sleep(2 * (retry + 1))
                    continue
                break
    raise RuntimeError(last_err or "Gemini call failed")


async def _call_ollama(prompt: str, system: str = "", json_mode: bool = False, temperature: float = 0.2) -> str:
    url = f"{OLLAMA_URL.rstrip('/')}/api/chat"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    body: dict[str, Any] = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if json_mode:
        body["format"] = "json"
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(url, json=body)
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "")


async def generate_text(prompt: str, system: str = "", temperature: float = 0.2) -> str:
    if GEMINI_API_KEY:
        try:
            return await _call_gemini(prompt, system=system, json_mode=False, temperature=temperature)
        except Exception as exc:
            logger.warning("Gemini failed (%s); falling back to Ollama", exc)
    return await _call_ollama(prompt, system=system, json_mode=False, temperature=temperature)


async def generate_json(prompt: str, system: str = "", temperature: float = 0.2) -> Any:
    sys_msg = (
        (system + "\n\n" if system else "")
        + "Return ONLY valid JSON matching the requested schema. No markdown fences, no commentary."
    )
    last_err: Exception | None = None
    for attempt in range(2):
        try:
            if GEMINI_API_KEY:
                try:
                    raw = await _call_gemini(prompt, system=sys_msg, json_mode=True, temperature=temperature)
                except Exception as exc:
                    logger.warning("Gemini JSON call failed (%s); falling back to Ollama", exc)
                    raw = await _call_ollama(prompt, system=sys_msg, json_mode=True, temperature=temperature)
            else:
                raw = await _call_ollama(prompt, system=sys_msg, json_mode=True, temperature=temperature)
            return _extract_json_block(raw)
        except Exception as exc:
            last_err = exc
            logger.warning("JSON parse attempt %d failed: %s", attempt + 1, exc)
    raise RuntimeError(f"LLM JSON generation failed after retries: {last_err}")
