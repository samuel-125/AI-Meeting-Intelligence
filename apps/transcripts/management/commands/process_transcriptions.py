from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from apps.transcripts.models import TranscriptionJob
from apps.transcripts.services import process_transcription_job


class Command(BaseCommand):
    help = "Process pending transcription jobs (Phase 4 background worker)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process available jobs once and exit.")
        parser.add_argument("--loop", action="store_true", help="Keep polling for pending jobs.")
        parser.add_argument("--interval", type=int, default=5, help="Polling interval seconds for --loop.")
        parser.add_argument("--limit", type=int, default=10, help="Max jobs to process per batch.")
        parser.add_argument("--job-id", type=str, help="Process a specific job ID.")
        parser.add_argument("--stale-minutes", type=int, default=30, help="Mark stale PROCESSING jobs as FAILED.")

    def handle(self, *args, **options):
        once = options["once"]
        loop = options["loop"]
        interval = max(1, options["interval"])
        limit = max(1, options["limit"])
        job_id = options.get("job_id")
        stale_minutes = max(1, options["stale_minutes"])

        if job_id:
            job = process_transcription_job(job_id)
            self.stdout.write(self.style.SUCCESS(f"Job {job.id}: {job.status}"))
            return

        if not once and not loop:
            once = True

        while True:
            self._recover_stale_jobs(stale_minutes)
            job_ids = list(
                TranscriptionJob.objects.filter(status=TranscriptionJob.Status.PENDING)
                .order_by("created_at")
                .values_list("id", flat=True)[:limit]
            )
            if not job_ids:
                self.stdout.write("No pending transcription jobs.")
            for jid in job_ids:
                self.stdout.write(f"Processing job {jid}...")
                job = process_transcription_job(jid)
                self.stdout.write(self.style.SUCCESS(f"Job {job.id}: {job.status}"))
                if job.status == TranscriptionJob.Status.FAILED:
                    self.stdout.write(self.style.WARNING(f"  Error: {job.error_message}"))

            if once and not loop:
                break
            if not loop:
                break
            time.sleep(interval)

    def _recover_stale_jobs(self, stale_minutes: int):
        cutoff = timezone.now() - timezone.timedelta(minutes=stale_minutes)
        stale = TranscriptionJob.objects.filter(status=TranscriptionJob.Status.PROCESSING, updated_at__lt=cutoff)
        count = stale.update(
            status=TranscriptionJob.Status.FAILED,
            error_message="Processing timed out or worker was interrupted. Please retry.",
            completed_at=timezone.now(),
        )
        if count:
            self.stdout.write(self.style.WARNING(f"Recovered {count} stale processing job(s)."))
