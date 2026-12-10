from __future__ import annotations

import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError

AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".webm"}
TRANSCRIPT_EXTENSIONS = {".txt", ".pdf", ".docx"}

AUDIO_MIME_TYPES = {
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/wave",
    "audio/mp4", "audio/x-m4a", "audio/aac", "audio/ogg", "audio/webm",
    "video/webm",  # some browsers report webm audio containers this way
    "application/octet-stream",
}
TRANSCRIPT_MIME_TYPES = {
    "text/plain",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",
}


def _validate_file(uploaded_file, *, allowed_extensions: set[str], allowed_mimes: set[str], max_size: int, label: str):
    if not uploaded_file:
        raise ValidationError(f"{label} file is required.")

    ext = Path(uploaded_file.name or "").suffix.lower()
    if ext not in allowed_extensions:
        raise ValidationError(
            f"Unsupported {label.lower()} file type '{ext or '(none)'}'. Allowed: {', '.join(sorted(allowed_extensions))}."
        )

    size = getattr(uploaded_file, "size", None)
    if size is None:
        raise ValidationError("Could not determine file size.")
    if size <= 0:
        raise ValidationError("Uploaded file is empty.")
    if size > max_size:
        max_mb = max_size / (1024 * 1024)
        raise ValidationError(f"File is too large. Maximum allowed size is {max_mb:.0f} MB.")

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower().strip()
    guessed, _ = mimetypes.guess_type(uploaded_file.name or "")
    guessed = (guessed or "").lower()
    # Allow known mime, or guessed mime that matches, or octet-stream fallback when extension is allowed.
    if content_type and content_type not in allowed_mimes and (not guessed or guessed not in allowed_mimes):
        # If browser gave a clearly wrong specific type (not octet-stream) reject.
        if content_type != "application/octet-stream":
            raise ValidationError(f"Unsupported MIME type '{content_type}' for {label.lower()} file.")

    # Basic signature checks for common formats.
    head = uploaded_file.read(16)
    uploaded_file.seek(0)
    if ext == ".pdf" and not head.startswith(b"%PDF"):
        raise ValidationError("The uploaded PDF file is not a valid PDF document.")
    if ext == ".docx" and not head.startswith(b"PK"):
        raise ValidationError("The uploaded DOCX file is not a valid DOCX document.")
    if ext == ".mp3":
        # MP3 may start with ID3 or frame sync.
        if not (head.startswith(b"ID3") or (len(head) >= 2 and head[0] == 0xFF and head[1] in (0xFB, 0xF3, 0xF2, 0xFA))):
            # Some mp3 files may have other headers; allow if mime was audio-ish.
            if content_type not in {"audio/mpeg", "audio/mp3", "application/octet-stream"}:
                raise ValidationError("The uploaded MP3 file does not appear to be valid.")
    if ext == ".wav" and head[:4] not in (b"RIFF", b""):
        # WAV typically starts with RIFF....WAVE
        if head and not head.startswith(b"RIFF"):
            raise ValidationError("The uploaded WAV file does not appear to be valid.")

    return ext


def validate_audio_upload(uploaded_file):
    max_size = int(getattr(settings, "MAX_AUDIO_UPLOAD_SIZE", 25 * 1024 * 1024))
    allowed_exts = set(getattr(settings, "ALLOWED_AUDIO_EXTENSIONS", AUDIO_EXTENSIONS)) | AUDIO_EXTENSIONS
    # Normalize configured extensions (settings has .mp3,.wav,.m4a) and allow a few more safe audio types.
    return _validate_file(
        uploaded_file,
        allowed_extensions=allowed_exts,
        allowed_mimes=AUDIO_MIME_TYPES,
        max_size=max_size,
        label="Audio",
    )


def validate_transcript_upload(uploaded_file):
    max_size = int(getattr(settings, "MAX_TRANSCRIPT_UPLOAD_SIZE", 10 * 1024 * 1024))
    allowed_exts = set(getattr(settings, "ALLOWED_TRANSCRIPT_EXTENSIONS", TRANSCRIPT_EXTENSIONS))
    return _validate_file(
        uploaded_file,
        allowed_extensions=allowed_exts,
        allowed_mimes=TRANSCRIPT_MIME_TYPES,
        max_size=max_size,
        label="Transcript",
    )
