# Meeting Intelligence

Meeting Intelligence is an AI-powered Django web application for processing meeting audio and transcripts into structured summaries, decisions, and action items.

## Phase 1 status (foundation)

This repository currently contains the Phase 1 project foundation:

- Django project configuration (`config/`)
- Environment-variable based settings (`.env.example`)
- PostgreSQL database configuration
- Modular app skeletons for the planned system
- Initial custom user/organization models (foundation for authentication)
- Base static/template directory structure

Business features (upload, transcription, AI extraction, dashboards, exports, notifications) are implemented in later phases.

## Tech stack

- Python / Django / Django REST Framework
- PostgreSQL
- Bootstrap 5 (UI, later phases)
- LLM + Speech-to-Text integrations (later phases)

## Project structure

```text
meeting_intelligence/
├── manage.py
├── requirements.txt
├── .env.example
├── config/                 # Django project settings/URLs/WSGI/ASGI
├── apps/
│   ├── accounts/           # Authentication, users, organizations
│   ├── dashboard/          # Analytics dashboard
│   ├── meetings/           # Meetings, participants, summaries
│   ├── transcripts/        # Uploads, transcripts, segments, speakers
│   ├── analysis/           # AI analysis orchestration/services
│   ├── tasks/              # Action items / task management
│   ├── decisions/          # Decision tracking
│   ├── reports/            # PDF/DOCX exports
│   └── notifications/      # In-app notifications
├── templates/
└── static/
```

## Local setup (Windows / PowerShell)

1. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Create your environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

   Then edit `.env` with your PostgreSQL credentials and a secure `SECRET_KEY`.

4. Create the PostgreSQL database (example):

   ```sql
   CREATE DATABASE meeting_intelligence;
   ```

5. Run migrations:

   ```powershell
   python manage.py makemigrations
   python manage.py migrate
   ```

6. Create an admin user:

   ```powershell
   python manage.py createsuperuser
   ```

7. Start the development server:

   ```powershell
   python manage.py runserver
   ```

## Environment variables

See `.env.example` for the full list. Key values:

- `SECRET_KEY` - Django secret key (required outside local dev)
- `DEBUG` - `True`/`False`
- `ALLOWED_HOSTS` - comma-separated hosts
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` - PostgreSQL settings
- `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL` - AI extraction provider config
- `STT_PROVIDER`, `STT_API_KEY`, `STT_MODEL` - speech-to-text config

## Security notes

- Do not hardcode secrets or API keys.
- Keep `.env` out of version control.
- Uploaded files must be validated by type and size before processing.
- AI-generated decisions/tasks/owners/deadlines must be reviewed by users before approval.
