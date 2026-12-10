from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class AnalysisProviderResult:
    raw_text: str
    parsed_json: dict[str, Any] | None = None
    provider: str = ''
    model_name: str = ''
    raw_metadata: dict[str, Any] = field(default_factory=dict)


class MeetingAnalysisProvider(Protocol):
    name: str

    def analyze(self, *, prompt: str, schema: dict[str, Any]) -> AnalysisProviderResult:
        ...
