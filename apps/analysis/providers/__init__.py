from __future__ import annotations

from django.conf import settings

from .base import MeetingAnalysisProvider
from .ollama_provider import OllamaAnalysisProvider
from .openai_provider import OpenAIAnalysisProvider


def get_analysis_provider(name: str | None = None) -> MeetingAnalysisProvider:
    provider_name = (name or getattr(settings, 'AI_PROVIDER', 'openai') or 'openai').strip().lower()
    if provider_name == 'openai':
        return OpenAIAnalysisProvider()
    if provider_name == 'ollama':
        return OllamaAnalysisProvider()
    raise ValueError(
        f"Unsupported AI provider '{provider_name}'. Supported providers: openai, ollama. "
        "Set AI_PROVIDER to a supported value."
    )
