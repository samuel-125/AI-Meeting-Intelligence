# Deployment Checklist - Meeting Intelligence

## Pre-deployment (must complete)
- [ ] Confirm full automated test suite passes on the deployment candidate (`python manage.py test --keepdb`).
- [ ] Back up PostgreSQL database and media files before any deployment/migration.
- [ ] Ensure `.env` is not committed; secrets stored in secure secret manager / host env.
- [ ] Set `DEBUG=False`.
- [ ] Set strong random `SECRET_KEY`.
- [ ] Set `ALLOWED_HOSTS` to production domains.
- [ ] Set `CSRF_TRUSTED_ORIGINS` to HTTPS origins.
- [ ] Configure PostgreSQL (`DB_NAME/USER/PASSWORD/HOST/PORT`) with least-privilege DB user.
- [ ] Run `python manage.py check --deploy` (review warnings).
- [ ] Run `python manage.py migrate` (additive only; after backup).
- [ ] Run `python manage.py collectstatic --noinput`.

## Security
- [ ] HTTPS enabled end-to-end; TLS cert valid.
- [ ] `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`.
- [ ] HSTS configured (`SECURE_HSTS_SECONDS`, include subdomains/preload as appropriate).
- [ ] `USE_X_FORWARDED_PROTO=True` (or equivalent) only when behind trusted proxy.
- [ ] Reverse proxy forwards `X-Forwarded-Proto` correctly.
- [ ] Admin access restricted; strong passwords enforced.
- [ ] File upload limits set (`MAX_AUDIO_UPLOAD_SIZE`, `MAX_TRANSCRIPT_UPLOAD_SIZE`).
- [ ] Media files served with authorization (do not expose private media via public web root).
- [ ] Logs do not contain secrets or private meeting content.

## Real-time / Workers
- [ ] Redis available and `REDIS_URL` configured for Channels.
- [ ] ASGI server running (`daphne`/`uvicorn`) for HTTP+WebSocket.
- [ ] Worker running: `python manage.py process_transcriptions --loop --interval 10`.
- [ ] Worker running: `python manage.py process_ai_analysis --loop --interval 10`.
- [ ] Worker running: `python manage.py process_notifications --loop --interval 60`.
- [ ] Process manager restarts workers/ASGI on failure (systemd/NSSM/supervisor).

## Email / Providers
- [ ] SMTP configured and test email sent (`EMAIL_*`).
- [ ] AI/STT keys configured only in env/secret store; no real paid test calls without authorization.
- [ ] Provider timeouts/failures monitored.

## Backups / Recovery
- [ ] Nightly `pg_dump` backup scheduled and tested.
- [ ] Media backup scheduled.
- [ ] Restore drill completed on staging (DB + media).
- [ ] Retention policy documented and approved.

## Post-deployment smoke test
- [ ] Login/logout/password reset.
- [ ] Create meeting, upload file, download authorized file.
- [ ] Transcription job queued/processed (mock or authorized real provider).
- [ ] AI analysis job queued/processed; review flow works.
- [ ] Approved action item converts to task once.
- [ ] Notification appears in list and real-time bell updates.
- [ ] PDF/DOCX report downloads.
- [ ] Unauthorized cross-org access denied.
