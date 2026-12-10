from __future__ import annotations

from django.conf import settings

from .base import TranscriptionProvider
from .faster_whisper_local import FasterWhisperLocalProvider
from .mock import MockTranscriptionProvider
from .openai_whisper import OpenAIWhisperProvider


def get_transcription_provider(name: str | None = None) -> TranscriptionProvider:
    provider_name = (name or getattr(settings, "STT_PROVIDER", "openai") or "openai").strip().lower()
    if provider_name == "openai":
        return OpenAIWhisperProvider()
    if provider_name == "local":
        return FasterWhisperLocalProvider()
    if provider_name == "mock":
        return MockTranscriptionProvider()
    raise ValueError(
        f"Unsupported STT provider '{provider_name}'. Supported providers: local, openai, mock. "
        "Set STT_PROVIDER in the environment (use 'local' for free local transcription)."
    )
