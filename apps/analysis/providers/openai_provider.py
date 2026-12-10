from __future__ import annotations

import json
from typing import Any

from django.conf import settings

from .base import AnalysisProviderResult


class OpenAIAnalysisProvider:
    name = 'openai'

    def __init__(self, api_key: str | None = None, model: str | None = None, timeout: float = 120.0):
        self.api_key = (api_key or getattr(settings, 'AI_API_KEY', '') or '').strip()
        self.model = (model or getattr(settings, 'AI_MODEL', 'gpt-4o-mini') or 'gpt-4o-mini').strip()
        self.timeout = timeout

    def analyze(self, *, prompt: str, schema: dict[str, Any]) -> AnalysisProviderResult:
        if not self.api_key:
            raise ValueError('AI_API_KEY is not configured. Set it in the environment before starting analysis.')

        from openai import OpenAI
        client = OpenAI(api_key=self.api_key, timeout=self.timeout)

        # Use Responses API JSON schema when available; fallback to chat completions style.
        try:
            response = client.responses.create(
                model=self.model,
                input=[
                    {
                        'role': 'system',
                        'content': 'You extract structured meeting intelligence from transcripts. Return only valid JSON matching the provided schema. Do not invent facts, owners, deadlines, or decisions.'
                    },
                    {'role': 'user', 'content': prompt},
                ],
                text={
                    'format': {
                        'type': 'json_schema',
                        'name': 'meeting_analysis',
                        'schema': schema,
                        'strict': True,
                    }
                },
            )
            raw_text = getattr(response, 'output_text', '') or ''
        except Exception:
            # Fallback for older SDK/model compatibility.
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {'role': 'system', 'content': 'You extract structured meeting intelligence from transcripts. Return only valid JSON. Do not invent facts.'},
                    {'role': 'user', 'content': prompt + '\n\nReturn JSON only.'},
                ],
                response_format={'type': 'json_object'},
            )
            raw_text = response.choices[0].message.content or ''

        raw_text = (raw_text or '').strip()
        parsed = None
        try:
            parsed = json.loads(raw_text)
        except Exception:
            # attempt to extract JSON object
            start = raw_text.find('{')
            end = raw_text.rfind('}')
            if start != -1 and end != -1 and end > start:
                parsed = json.loads(raw_text[start:end+1])
            else:
                raise
        if not isinstance(parsed, dict):
            raise ValueError('Provider returned JSON that is not an object.')

        return AnalysisProviderResult(raw_text=raw_text, parsed_json=parsed, provider=self.name, model_name=self.model, raw_metadata={'format': 'json'})
