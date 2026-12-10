# Deployment Guide (Meeting Intelligence)

This document describes a **production-oriented** deployment checklist for the current Django project. It does **not** claim the system is production-ready without real deployment, HTTPS, secret management, backup, and security verification in the target environment.

## 1. Prerequisites
- Python 3.12+ (project currently tested on Python 3.14 in local dev)
- PostgreSQL 14+ (recommended)
- A reverse proxy that terminates HTTPS (Nginx/Caddy/Apache) for production
- Persistent storage for media/ uploads (meeting audio/documents)
- A process manager for background workers (systemd, supervisord, Docker, etc.)

## 2. Environment variables
Copy .env.example to .env and set real values. **Never commit .env.**

Required/important:
- SECRET_KEY: long random secret (required in production)
- DEBUG=False in production
- ALLOWED_HOSTS: your domain(s)
- CSRF_TRUSTED_ORIGINS: full origins, e.g. https://example.com
- DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT
- AI_API_KEY / STT_API_KEY only if real providers are enabled (keep empty if unused)

Security (production, HTTPS only):
- SECURE_SSL_REDIRECT=True
- SESSION_COOKIE_SECURE/CSRF_COOKIE_SECURE are enabled automatically when DEBUG=False
- Configure HSTS only after HTTPS is confirmed (SECURE_HSTS_SECONDS, preload options)
- USE_X_FORWARDED_PROTO=True only when behind a trusted proxy that sets X-Forwarded-Proto

## 3. Install dependencies
`powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
# For production WSGI serving on Windows/Linux as appropriate:
pip install gunicorn  # Linux
# or use waitress on Windows: pip install waitress
`

## 4. Database setup (PostgreSQL)
Create DB/user (example):
`sql
CREATE DATABASE meeting_intelligence;
CREATE USER meeting_user WITH PASSWORD 'strong-password';
GRANT ALL PRIVILEGES ON DATABASE meeting_intelligence TO meeting_user;
`
Set DB env vars accordingly.

## 5. Apply migrations and collect static
`powershell
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
`

## 6. Run the application
Local/dev:
`powershell
python manage.py runserver
`

Production (Linux example with gunicorn):
`ash
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 120
`

Windows production example (waitress):
`powershell
waitress-serve --listen=0.0.0.0:8000 config.wsgi:application
`

Put Nginx/Caddy in front for HTTPS, static/media serving, and request limits.

## 7. Background workers / reminders / real-time

### Notification reminder worker
The notification reminder processor is a management command:
`powershell
python manage.py process_notifications --once
# or long-running:
python manage.py process_notifications --loop --interval 300
`
Run it under a process manager (systemd/supervisor). The command is safe to run repeatedly (dedupe keys/constraints prevent duplicate reminders).

No external queue (Celery/Redis) is required for this phase. If you add one later, configure it separately.

### Real-time notifications (Channels / ASGI)
Real-time in-app notifications use Django Channels WebSockets (/ws/notifications/).

- **Development (no Redis):** leave REDIS_URL empty. The app uses in-memory channel layer (safe for local dev/tests; not multi-process).
- **Production:** set REDIS_URL=redis://<host>:6379/0 (or managed Redis URL) and run an ASGI server.

Install dependencies (already in requirements): channels, channels-redis.

Run ASGI server (example):
`ash
pip install daphne
daphne -b 0.0.0.0 -p 8000 config.asgi:application
`

Or with uvicorn:
`ash
pip install uvicorn
uvicorn config.asgi:application --host 0.0.0.0 --port 8000
`

WebSocket auth uses Django session auth (AuthMiddlewareStack); only authenticated users connect and each user receives only their own notification group events.

### Background processing
- Transcription/AI analysis: run via existing management commands/workflows as configured in project (process_transcriptions/analysis workflows where applicable).
- Reminder worker: process_notifications (above).

## 8. Media files
- MEDIA_ROOT stores uploaded audio/documents. Use durable storage and backups.
- Serve media through authorized Django views where applicable; do not expose private uploads via public static hosting without authorization checks.
- Current app validates file extensions/size in forms; keep reverse-proxy request size limits aligned (MAX_AUDIO_UPLOAD_SIZE, MAX_TRANSCRIPT_UPLOAD_SIZE).

## 9. HTTPS / reverse proxy
- Terminate TLS at the proxy.
- Forward X-Forwarded-Proto: https only from trusted proxies.
- Set ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS correctly.
- Do not enable HSTS until HTTPS works correctly.

## 10. Backups and monitoring
- Schedule PostgreSQL backups (pg_dump) and test restores.
- Back up media/.
- Monitor application logs and worker logs.
- Logging is configured to console by default; configure file/centralized logging in production.
- Do not log secrets, API keys, passwords, or full confidential transcript content.

## 11. Security checklist (manual verification required)
- [ ] DEBUG is off
- [ ] Strong SECRET_KEY set from environment
- [ ] ALLOWED_HOSTS/CSRF_TRUSTED_ORIGINS configured
- [ ] HTTPS enforced at proxy and Django settings
- [ ] DB credentials rotated and stored securely
- [ ] Media permissions/authorization verified
- [ ] Admin access restricted
- [ ] Backups and restore tested
- [ ] Dependency vulnerability scan performed
- [ ] Real deployment smoke test completed

## 12. Notes / limitations
- External email/SMS/WhatsApp notifications are not implemented (in-app only).
- AI/STT features depend on configured providers/keys and may incur cost.
- This repository does not include Docker/Kubernetes manifests or CI deployment pipelines.
