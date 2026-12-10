from __future__ import annotations

import json
from typing import Any

from django.conf import settings

from .base import AnalysisProviderResult


class OllamaAnalysisProvider:
    name = "ollama"

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 120.0,
    ):
        self.base_url = ((base_url or getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434") or "http://localhost:11434").strip().rstrip("/"))
        self.model = ((model or getattr(settings, "OLLAMA_MODEL", "qwen2.5:3b") or "qwen2.5:3b").strip())
        self.timeout = timeout

    def analyze(self, *, prompt: str, schema: dict[str, Any]) -> AnalysisProviderResult:
        if not self.base_url:
            raise ValueError("OLLAMA_BASE_URL is not configured.")
        if not self.model:
            raise ValueError("OLLAMA_MODEL is not configured.")

        try:
            import requests
        except Exception as exc:  # pragma: no cover - requests is in project deps
            raise RuntimeError("The 'requests' package is required for the Ollama provider.") from exc

        url = f"{self.base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You extract structured meeting intelligence from transcripts. "
                        "Return only valid JSON matching the provided schema. "
                        "Do not invent facts, owners, deadlines, or decisions. "
                        "Use only information explicitly supported by the transcript."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            # Ollama supports JSON schema / JSON format; schema gives strongest guidance.
            "format": schema,
            "options": {
                "temperature": 0,
            },
        }

        try:
            response = requests.post(url, json=payload, timeout=self.timeout)
        except requests.exceptions.ConnectionError as exc:
            raise RuntimeError(
                f"Could not connect to Ollama at {self.base_url}. "
                "Make sure Ollama is installed and running (e.g. 'ollama serve')."
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise RuntimeError(
                f"Ollama request timed out after {self.timeout} seconds. "
                "Try a smaller model or a shorter transcript."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise RuntimeError(f"Ollama request failed: {str(exc)[:500]}") from exc

        if response.status_code == 404:
            # Could be missing endpoint or missing model depending on Ollama response.
            detail = _safe_error_detail(response)
            if "model" in detail.lower() and "not found" in detail.lower():
                raise RuntimeError(
                    f"Ollama model '{self.model}' was not found. "
                    f"Pull it first (e.g. 'ollama pull {self.model}')."
                )
            raise RuntimeError(
                f"Ollama endpoint not found at {url}. Check OLLAMA_BASE_URL and Ollama version. {detail}".strip()
            )

        if response.status_code >= 400:
            detail = _safe_error_detail(response)
            lower = detail.lower()
            if "model" in lower and ("not found" in lower or "does not exist" in lower):
                raise RuntimeError(
                    f"Ollama model '{self.model}' was not found. "
                    f"Pull it first (e.g. 'ollama pull {self.model}')."
                )
            raise RuntimeError(f"Ollama returned HTTP {response.status_code}: {detail[:500]}")

        try:
            data = response.json()
        except ValueError as exc:
            raise ValueError("Ollama returned an invalid JSON response.") from exc

        raw_text = _extract_content(data)
        if not raw_text:
            raise ValueError("Ollama returned an empty response.")

        parsed = _parse_json_object(raw_text)

        return AnalysisProviderResult(
            raw_text=raw_text,
            parsed_json=parsed,
            provider=self.name,
            model_name=self.model,
            raw_metadata={
                "base_url": self.base_url,
                "format": "json_schema",
            },
        )


def _extract_content(data: Any) -> str:
    if not isinstance(data, dict):
        return ""
    # /api/chat shape
    message = data.get("message")
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, str):
            return content.strip()
    # /api/generate shape fallback
    response = data.get("response")
    if isinstance(response, str):
        return response.strip()
    return ""


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    try:
        parsed = json.loads(text)
    except Exception:
        # Attempt to extract the first JSON object.
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
            except Exception as exc:
                raise ValueError("Ollama returned malformed JSON that could not be parsed.") from exc
        else:
            raise ValueError("Ollama returned malformed JSON that could not be parsed.")
    if not isinstance(parsed, dict):
        raise ValueError("Ollama returned JSON that is not an object.")
    return parsed


def _safe_error_detail(response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, str) and err.strip():
                return err.strip()
    except Exception:
        pass
    try:
        text = (response.text or "").strip()
        return text[:500]
    except Exception:
        return ""
