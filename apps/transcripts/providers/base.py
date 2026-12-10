from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ProviderSegment:
    start: float | None = None
    end: float | None = None
    text: str = ""
    speaker_label: str = ""
    confidence: float | None = None


@dataclass
class ProviderResult:
    text: str
    segments: list[ProviderSegment] = field(default_factory=list)
    language: str = ""
    duration_seconds: float | None = None
    provider: str = ""
    model_name: str = ""
    diarization_available: bool = False
    raw_metadata: dict[str, Any] = field(default_factory=dict)


class TranscriptionProvider(Protocol):
    name: str

    def transcribe(self, *, file_path: str, language: str = "") -> ProviderResult:
        ...
