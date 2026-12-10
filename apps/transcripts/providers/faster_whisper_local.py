from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from django.conf import settings

from .base import ProviderResult, ProviderSegment

logger = logging.getLogger(__name__)

# Conservative default for unknown/CPU-only machines.
DEFAULT_LOCAL_MODEL = "base"
DEFAULT_LOCAL_DEVICE = "cpu"
DEFAULT_LOCAL_COMPUTE_TYPE = "int8"

# Common human-readable names -> Whisper language codes.
_LANGUAGE_NAME_TO_CODE = {
    "english": "en",
    "french": "fr",
    "swahili": "sw",
    "spanish": "es",
    "german": "de",
    "portuguese": "pt",
    "arabic": "ar",
    "chinese": "zh",
    "japanese": "ja",
    "korean": "ko",
}
_AUTO_LANGUAGE_VALUES = {"", "auto", "automatic", "auto-detect", "autodetect", "detect", "detect language"}


def _supported_whisper_language_codes() -> set[str] | None:
    """Return faster-whisper supported language codes when available."""
    try:
        from faster_whisper.tokenizer import _LANGUAGE_CODES  # type: ignore

        return set(_LANGUAGE_CODES)
    except Exception:
        # Fallback: allow codes we explicitly know; unknown codes are validated below.
        return None


def normalize_whisper_language(language: str | None) -> str | None:
    """Normalize user input to a faster-whisper language code or None for auto-detect.

    - Empty / auto values => None (automatic detection)
    - Human-readable names => ISO code (e.g. English -> en)
    - ISO codes => validated against faster-whisper supported codes
    - Unsupported codes/names => ValueError with a clear message
    """
    raw = (language or "").strip()
    if raw.lower() in _AUTO_LANGUAGE_VALUES:
        return None

    lowered = raw.lower()
    code = _LANGUAGE_NAME_TO_CODE.get(lowered, lowered)

    # Guard against accidental non-code values.
    if not code or any(ch.isspace() for ch in code):
        raise ValueError(
            f"Unsupported transcription language '{raw}'. "
            "Use a supported language code/name (e.g. English/en) or leave blank for auto-detect."
        )

    supported = _supported_whisper_language_codes()
    if supported is not None and code not in supported:
        raise ValueError(
            f"Language '{raw}' is not supported by the local Whisper model. "
            "Leave language blank for automatic detection, or choose a supported language "
            "(e.g. English, French, Swahili, Spanish, German, Portuguese, Arabic, Chinese, Japanese, Korean)."
        )

    # If tokenizer list is unavailable, allow only explicitly known-safe codes.
    # This avoids passing unsupported codes (e.g. rw) when we cannot verify.
    if supported is None and code not in _LANGUAGE_NAME_TO_CODE.values():
        raise ValueError(
            f"Language '{raw}' is not supported by the local Whisper model. "
            "Leave language blank for automatic detection, or choose a supported language "
            "(e.g. English, French, Swahili, Spanish, German, Portuguese, Arabic, Chinese, Japanese, Korean)."
        )

    return code


class FasterWhisperLocalProvider:
    """Local transcription provider using faster-whisper (no API key required)."""

    name = "local"

    def __init__(
        self,
        model: str | None = None,
        device: str | None = None,
        compute_type: str | None = None,
    ):
        configured_model = (model or getattr(settings, "STT_MODEL", "") or "").strip()
        # Avoid accidentally using the OpenAI default model name for local Whisper.
        if not configured_model or configured_model.lower() == "whisper-1":
            configured_model = DEFAULT_LOCAL_MODEL
        self.model = configured_model
        self.device = (device or getattr(settings, "STT_DEVICE", DEFAULT_LOCAL_DEVICE) or DEFAULT_LOCAL_DEVICE).strip().lower()
        self.compute_type = (
            compute_type or getattr(settings, "STT_COMPUTE_TYPE", DEFAULT_LOCAL_COMPUTE_TYPE) or DEFAULT_LOCAL_COMPUTE_TYPE
        ).strip().lower()

    def _load_model(self):
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:  # ImportError or runtime dependency issue
            raise RuntimeError(
                "Local transcription requires the 'faster-whisper' package. "
                "Install it in the project virtual environment (pip install faster-whisper) and retry."
            ) from exc

        device = self.device or DEFAULT_LOCAL_DEVICE
        compute_type = self.compute_type or DEFAULT_LOCAL_COMPUTE_TYPE

        try:
            return WhisperModel(self.model, device=device, compute_type=compute_type)
        except Exception as exc:
            # Safe CPU fallback when CUDA/device selection is unavailable.
            if device != "cpu":
                logger.warning(
                    "Faster-whisper failed to initialize on device '%s' (%s). Falling back to CPU/int8.",
                    device,
                    exc,
                )
                try:
                    self.device = "cpu"
                    self.compute_type = "int8"
                    return WhisperModel(self.model, device="cpu", compute_type="int8")
                except Exception as cpu_exc:
                    raise RuntimeError(self._friendly_init_error(cpu_exc)) from cpu_exc
            raise RuntimeError(self._friendly_init_error(exc)) from exc

    def _friendly_init_error(self, exc: Exception) -> str:
        msg = str(exc).strip()
        lower = msg.lower()
        if "cuda" in lower or "cublas" in lower or "cudnn" in lower:
            return (
                "Local transcription model could not start on CUDA. "
                "Set STT_DEVICE=cpu (and STT_COMPUTE_TYPE=int8) or install a compatible CUDA runtime. "
                f"Details: {msg[:500]}"
            )
        if "no space" in lower or "disk" in lower:
            return f"Local transcription model could not be downloaded/loaded due to storage limits: {msg[:500]}"
        if "internet" in lower or "connection" in lower or "resolve" in lower or "timed out" in lower or "download" in lower:
            return (
                "Local transcription model could not be downloaded. "
                "The first run requires internet access to download the model files. "
                f"Details: {msg[:500]}"
            )
        return f"Local transcription model could not be initialized: {msg[:500] or exc.__class__.__name__}"

    def transcribe(self, *, file_path: str, language: str = "") -> ProviderResult:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError("Audio file was not found in storage.")

        normalized_language = normalize_whisper_language(language)

        model = self._load_model()

        transcribe_kwargs: dict[str, Any] = {
            # Keep deterministic/safe defaults for CPU.
            "vad_filter": False,
        }
        if normalized_language:
            transcribe_kwargs["language"] = normalized_language

        try:
            segments_iter, info = model.transcribe(str(path), **transcribe_kwargs)
        except Exception as exc:
            raise RuntimeError(self._friendly_transcribe_error(exc)) from exc

        segments: list[ProviderSegment] = []
        text_parts: list[str] = []
        try:
            for seg in segments_iter:
                text = (getattr(seg, "text", "") or "").strip()
                if not text:
                    continue
                start = _to_float(getattr(seg, "start", None))
                end = _to_float(getattr(seg, "end", None))
                if start is not None and end is not None and end < start:
                    end = start
                segments.append(
                    ProviderSegment(
                        start=start,
                        end=end,
                        text=text,
                        speaker_label="",  # faster-whisper does not provide diarization
                        confidence=_to_float(getattr(seg, "avg_logprob", None)),
                    )
                )
                text_parts.append(text)
        except Exception as exc:
            raise RuntimeError(self._friendly_transcribe_error(exc)) from exc

        full_text = " ".join(text_parts).strip()
        if not segments and full_text:
            segments = [ProviderSegment(start=None, end=None, text=full_text, speaker_label="")]

        if not full_text:
            # Keep a clear failure so jobs don't silently become "successful empty transcripts".
            raise RuntimeError(
                "Local transcription produced no text. The audio may be silent, corrupted, or in an unsupported format."
            )

        detected_language = (getattr(info, "language", "") or normalized_language or "").strip()
        duration = _to_float(getattr(info, "duration", None))
        language_probability = _to_float(getattr(info, "language_probability", None))

        return ProviderResult(
            text=full_text,
            segments=segments,
            language=detected_language,
            duration_seconds=duration,
            provider=self.name,
            model_name=self.model,
            diarization_available=False,
            raw_metadata={
                "device": self.device,
                "compute_type": self.compute_type,
                "language_probability": language_probability,
            },
        )

    def _friendly_transcribe_error(self, exc: Exception) -> str:
        msg = str(exc).strip()
        lower = msg.lower()
        if "out of memory" in lower or "memory" in lower and "alloc" in lower:
            return (
                "Local transcription ran out of memory. Try a smaller STT_MODEL (tiny or base), "
                "use STT_DEVICE=cpu and STT_COMPUTE_TYPE=int8, or transcribe a shorter file. "
                f"Details: {msg[:500]}"
            )
        if "ffmpeg" in lower or "av" in lower or "decode" in lower or "invalid data" in lower:
            return (
                "Local transcription could not decode the audio file. "
                "Ensure the file is a valid audio format supported by the system (mp3/wav/m4a). "
                f"Details: {msg[:500]}"
            )
        if "no such file" in lower:
            return f"Audio file was not found in storage. Details: {msg[:500]}"
        return f"Local transcription failed: {msg[:500] or exc.__class__.__name__}"


def _to_float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
