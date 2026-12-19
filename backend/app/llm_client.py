"""Dual LLM adapter supporting MiniMax and Gemini with strict timeout & offline fallback."""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

import httpx


class LLMClient:
    """Async adapter for MiniMax (OpenAI-compatible) and Gemini REST APIs."""

    def __init__(
        self,
        provider: str | None = None,
        *,
        timeout_ms: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        raw_provider = (provider or os.getenv("LLM_PROVIDER", "minimax")).strip().lower()
        self.provider = raw_provider if raw_provider in {"minimax", "gemini"} else "minimax"
        env_timeout = int(os.getenv("EXTERNAL_TIMEOUT_MS", "10000"))
        self.timeout_ms = timeout_ms if timeout_ms is not None else env_timeout
        self.timeout_s = max(self.timeout_ms / 1000.0, 0.01)
        self._transport = transport

        self.minimax_api_key = os.getenv("MINIMAX_API_KEY", "").strip()
        self.minimax_base_url = (
            os.getenv("MINIMAX_BASE_URL", "https://api.minimax.io/v1").strip().rstrip("/")
        )
        self.minimax_model = os.getenv("MINIMAX_MODEL", "MiniMax-M4").strip()

        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()

    def _model_for(self, prov: str) -> str:
        return self.minimax_model if prov == "minimax" else self.gemini_model

    def _offline_result(self, prov: str, latency_ms: int, error: str) -> dict[str, Any]:
        return {
            "ok": False,
            "text": "",
            "model": self._model_for(prov),
            "provider": prov,
            "usage": {"input_tokens": 0, "output_tokens": 0},
            "latencyMs": latency_ms,
            "fallbackUsed": True,
            "error": error,
        }

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        max_tokens: int = 256,
        temperature: float = 0.2,
        provider: str | None = None,
    ) -> dict[str, Any]:
        prov = (provider or self.provider).strip().lower()
        if prov not in {"minimax", "gemini"}:
            return self._offline_result(prov, 0, f"Unsupported LLM provider: {prov}")

        t0 = time.perf_counter()
        if prov == "minimax":
            if not self.minimax_api_key:
                return self._offline_result(prov, 0, "MINIMAX_API_KEY is not configured")
            try:
                return await asyncio.wait_for(
                    self._call_minimax(prompt, system_prompt, max_tokens, temperature, t0),
                    timeout=self.timeout_s,
                )
            except Exception as exc:
                latency_ms = int(round((time.perf_counter() - t0) * 1000))
                return self._offline_result(
                    prov, latency_ms, f"{type(exc).__name__}: {str(exc)[:200]}"
                )

        if not self.gemini_api_key:
            return self._offline_result(prov, 0, "GEMINI_API_KEY is not configured")
        try:
            return await asyncio.wait_for(
                self._call_gemini(prompt, system_prompt, max_tokens, temperature, t0),
                timeout=self.timeout_s,
            )
        except Exception as exc:
            latency_ms = int(round((time.perf_counter() - t0) * 1000))
            return self._offline_result(prov, latency_ms, f"{type(exc).__name__}: {str(exc)[:200]}")

    async def _call_minimax(
        self,
        prompt: str,
        system_prompt: str | None,
        max_tokens: int,
        temperature: float,
        t0: float,
    ) -> dict[str, Any]:
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        url = f"{self.minimax_base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.minimax_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.minimax_model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        async with httpx.AsyncClient(transport=self._transport) as client:
            resp = await client.post(url, headers=headers, json=payload, timeout=self.timeout_s)
        latency_ms = int(round((time.perf_counter() - t0) * 1000))

        if resp.status_code >= 400:
            return self._offline_result(
                "minimax", latency_ms, f"HTTP {resp.status_code}: {resp.text[:200]}"
            )

        data = resp.json()
        choices = data.get("choices") or []
        text = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            text = (msg.get("content") or msg.get("reasoning_content") or "").strip()

        usage_raw = data.get("usage") or {}
        input_tokens = int(usage_raw.get("prompt_tokens") or usage_raw.get("input_tokens") or 0)
        output_tokens = int(
            usage_raw.get("completion_tokens") or usage_raw.get("output_tokens") or 0
        )

        return {
            "ok": True,
            "text": text,
            "model": str(data.get("model") or self.minimax_model),
            "provider": "minimax",
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
            "latencyMs": latency_ms,
            "fallbackUsed": False,
            "error": None,
        }

    async def _call_gemini(
        self,
        prompt: str,
        system_prompt: str | None,
        max_tokens: int,
        temperature: float,
        t0: float,
    ) -> dict[str, Any]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent"
        headers = {
            "x-goog-api-key": self.gemini_api_key,
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": temperature,
            },
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        async with httpx.AsyncClient(transport=self._transport) as client:
            resp = await client.post(url, headers=headers, json=body, timeout=self.timeout_s)
        latency_ms = int(round((time.perf_counter() - t0) * 1000))

        if resp.status_code >= 400:
            return self._offline_result(
                "gemini", latency_ms, f"HTTP {resp.status_code}: {resp.text[:200]}"
            )

        data = resp.json()
        candidates = data.get("candidates") or []
        parts_text: list[str] = []
        if candidates and isinstance(candidates[0], dict):
            content = candidates[0].get("content") or {}
            for part in content.get("parts") or []:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    parts_text.append(part["text"])

        usage_raw = data.get("usageMetadata") or {}
        input_tokens = int(usage_raw.get("promptTokenCount") or 0)
        cand_tokens = int(usage_raw.get("candidatesTokenCount") or 0)
        thought_tokens = int(usage_raw.get("thoughtsTokenCount") or 0)
        output_tokens = cand_tokens + thought_tokens

        return {
            "ok": True,
            "text": "\n".join(parts_text).strip(),
            "model": self.gemini_model,
            "provider": "gemini",
            "usage": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "thought_tokens": thought_tokens,
            },
            "latencyMs": latency_ms,
            "fallbackUsed": False,
            "error": None,
        }
