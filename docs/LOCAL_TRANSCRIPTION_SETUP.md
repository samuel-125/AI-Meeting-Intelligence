# Local Transcription Setup (faster-whisper)

This project supports **local audio transcription** using [`faster-whisper`](https://github.com/SYSTRAN/faster-whisper). Local transcription runs on your computer and does **not** require OpenAI API credits or an `STT_API_KEY`.

## What this means

- **Local transcription (this setup):** converts meeting audio into transcript text/segments locally using Whisper models via `faster-whisper`.
- **AI meeting analysis (separate feature):** generates summaries/decisions/action items from transcripts. The existing AI analysis provider/configuration is separate and may still require an external AI API key depending on your `AI_*` settings.

Using local transcription removes the paid STT API dependency; it does **not** automatically make AI analysis free.

## How it works in this project

- Provider selection: `STT_PROVIDER=local` (project setting/env var; default is now `local`).
- Transcription jobs are still created and processed asynchronously.
- Worker command (unchanged):

```powershell
.\.venv\Scripts\python.exe manage.py process_transcriptions --once
```

- The local provider stores transcript text, segments, timestamps, and detected language (when available).
- Speaker diarization is **not** provided by faster-whisper in this implementation. Existing manual speaker assignment/editing remains available.

## Requirements

- Python virtual environment for this project (`.venv`)
- `faster-whisper` Python package
- FFmpeg-compatible audio decoding support is provided through Python dependencies used by faster-whisper (`av`); if decoding fails, verify the audio file is valid.
- First model download requires internet access (model files are downloaded and cached locally by Hugging Face). After the model is cached, transcription can run offline.

## Install (Windows PowerShell)

From the project root:

```powershell
cd C:\Users\Dusa\Desktop\NLP\meeting
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Or install only the local STT package:

```powershell
.\.venv\Scripts\python.exe -m pip install faster-whisper
```

## Configuration

Configure via environment variables / settings (do **not** hardcode secrets). The project already reads these settings:

- `STT_PROVIDER=local` (local free transcription)
- `STT_MODEL=base` (recommended default for CPU)
- `STT_DEVICE=cpu` (safe default)
- `STT_COMPUTE_TYPE=int8` (recommended for CPU)

Optional (only if CUDA is already installed and working): set `STT_DEVICE=cuda` and an appropriate compute type (for example `float16`). If CUDA initialization fails, the provider falls back to CPU.

### Model size guidance (CPU-first)

| Model | Speed | Accuracy | Memory/CPU load | Recommendation |
|---|---|---|---|---|
| `tiny` | fastest | lowest | very low | use on very limited machines |
| `base` | fast | basic/good for tests | low | **default / recommended starting point** |
| `small` | medium | better | moderate | good next step if CPU/RAM allows |
| `medium` | slow | high | high | may be heavy on 8 GB RAM |
| `large-v3` | slowest | highest | very high | not recommended for unknown CPU-only machines |

This computer was inspected during implementation (Windows 11, Python 3.14, 8 GB RAM, no NVIDIA GPU detected). Use `base` (or `tiny`) first.

## Run local transcription

1. Start Django (normal app run).
2. Upload an audio file to a meeting (supported: `.mp3`, `.wav`, `.m4a`).
3. Start transcription from the meeting UI.
4. Process jobs:

```powershell
cd C:\Users\Dusa\Desktop\NLP\meeting
.\.venv\Scripts\python.exe manage.py process_transcriptions --once
```

For continuous local processing:

```powershell
.\.venv\Scripts\python.exe manage.py process_transcriptions --loop --interval 10
```

## Quick smoke test (manual)

1. Ensure `STT_PROVIDER=local` is active (default) and `faster-whisper` is installed.
2. Upload a short `.wav`/`.mp3` meeting audio file.
3. Click **Start Transcription**.
4. Run `process_transcriptions --once`.
5. Open the transcript page and confirm text/segments/timestamps.

Note: the first run may download the selected Whisper model.

## Common errors and fixes

- **"Local transcription requires the 'faster-whisper' package..."**
  - Install it: `.\.venv\Scripts\python.exe -m pip install faster-whisper`
- **Model download fails / no internet on first run**
  - Connect to the internet for the first model download, or pre-cache the model.
- **CUDA errors**
  - Use `STT_DEVICE=cpu` and `STT_COMPUTE_TYPE=int8`.
- **Out of memory / slow processing**
  - Use a smaller model (`tiny` or `base`), close other apps, use shorter audio.
- **Audio decode/invalid format**
  - Confirm file is a valid `.mp3`/`.wav`/`.m4a` and not corrupted.
- **No text produced**
  - Audio may be silent or too noisy; try a clearer recording.
- **Job stuck pending**
  - Run `python manage.py process_transcriptions --once` (or run worker loop).

## Limitations

- No speaker diarization/automatic speaker identity from local Whisper output (speaker labels are not invented).
- CPU transcription can be slow on large files/models.
- First model download needs internet and disk space.
- AI summaries/analysis are a separate pipeline and may still require an external AI API key.
- Real transcription quality depends on audio quality and selected model.
