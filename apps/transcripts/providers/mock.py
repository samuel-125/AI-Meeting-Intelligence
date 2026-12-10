from __future__ import annotations

from pathlib import Path

from .base import ProviderResult, ProviderSegment


class MockTranscriptionProvider:
    """Local mock STT provider for development/testing (no external API)."""

    name = "mock"

    def __init__(self, model: str | None = None):
        self.model = (model or "mock-stt-v1").strip()

    def transcribe(self, *, file_path: str, language: str = "") -> ProviderResult:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError("Audio file was not found in storage.")

        file_name = path.name
        text = (
            f"[Mock transcript] Audio file '{file_name}' was received successfully. "
            "This is placeholder text generated because STT_PROVIDER=mock is enabled. "
            "Configure a real STT provider and API key for actual transcription."
        )
        return ProviderResult(
            text=text,
            segments=[ProviderSegment(start=None, end=None, text=text, speaker_label="")],
            language=(language or "en"),
            duration_seconds=None,
            provider=self.name,
            model_name=self.model,
            diarization_available=False,
            raw_metadata={"mock": True, "file_name": file_name},
        )
