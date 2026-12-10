from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings

from .base import ProviderResult, ProviderSegment


class OpenAIWhisperProvider:
    name = "openai"

    def __init__(self, api_key: str | None = None, model: str | None = None, timeout: float = 300.0):
        self.api_key = (api_key or getattr(settings, "STT_API_KEY", "") or "").strip()
        self.model = (model or getattr(settings, "STT_MODEL", "whisper-1") or "whisper-1").strip()
        self.timeout = timeout

    def transcribe(self, *, file_path: str, language: str = "") -> ProviderResult:
        if not self.api_key:
            raise ValueError("STT_API_KEY is not configured. Set it in the environment before starting transcription.")

        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError("Audio file was not found in storage.")

        # Import lazily so tests can mock without requiring network calls.
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key, timeout=self.timeout)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "response_format": "verbose_json",
            "timestamp_granularities": ["segment"],
        }
        if language:
            kwargs["language"] = language

        with path.open("rb") as audio_file:
            response = client.audio.transcriptions.create(file=audio_file, **kwargs)

        # Response may be SDK object or dict-like.
        data = _to_dict(response)
        text = (data.get("text") or "").strip()
        segments = []
        for idx, seg in enumerate(data.get("segments") or []):
            seg = _to_dict(seg)
            segments.append(
                ProviderSegment(
                    start=_to_float(seg.get("start")),
                    end=_to_float(seg.get("end")),
                    text=(seg.get("text") or "").strip(),
                    speaker_label="",  # Whisper API does not provide diarization
                    confidence=None,
                )
            )

        # Fallback: if provider returned no segments, create one segment with full text.
        if not segments and text:
            segments = [ProviderSegment(start=None, end=None, text=text, speaker_label="")]

        duration = _to_float(data.get("duration"))
        detected_language = (data.get("language") or language or "").strip()

        return ProviderResult(
            text=text,
            segments=segments,
            language=detected_language,
            duration_seconds=duration,
            provider=self.name,
            model_name=self.model,
            diarization_available=False,
            raw_metadata={"response_format": "verbose_json"},
        )


def _to_dict(obj: Any) -> dict:
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return obj
    for attr in ("model_dump", "to_dict", "dict"):
        fn = getattr(obj, attr, None)
        if callable(fn):
            try:
                result = fn()
                if isinstance(result, dict):
                    return result
            except Exception:
                pass
    # Last resort: inspect attributes
    data = {}
    for key in ("text", "segments", "language", "duration", "start", "end"):
        if hasattr(obj, key):
            data[key] = getattr(obj, key)
    return data


def _to_float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
