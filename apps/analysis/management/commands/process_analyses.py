from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.analysis.models import MeetingAnalysis
from apps.analysis.services import process_analysis_job


class Command(BaseCommand):
    help = 'Process pending AI meeting analysis jobs (Phase 5 background worker).'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')
        parser.add_argument('--loop', action='store_true')
        parser.add_argument('--interval', type=int, default=5)
        parser.add_argument('--limit', type=int, default=10)
        parser.add_argument('--job-id', type=str)
        parser.add_argument('--stale-minutes', type=int, default=30)

    def handle(self, *args, **options):
        once = options['once']
        loop = options['loop']
        interval = max(1, options['interval'])
        limit = max(1, options['limit'])
        job_id = options.get('job_id')
        stale_minutes = max(1, options['stale_minutes'])
        if job_id:
            job = process_analysis_job(job_id)
            self.stdout.write(self.style.SUCCESS(f'Job {job.id}: {job.status}'))
            return
        if not once and not loop:
            once = True
        while True:
            cutoff = timezone.now() - timezone.timedelta(minutes=stale_minutes)
            stale = MeetingAnalysis.objects.filter(status=MeetingAnalysis.Status.PROCESSING, updated_at__lt=cutoff)
            count = stale.update(status=MeetingAnalysis.Status.FAILED, error_message='Processing timed out or worker was interrupted. Please retry.', completed_at=timezone.now())
            if count:
                self.stdout.write(self.style.WARNING(f'Recovered {count} stale processing job(s).'))
            ids = list(MeetingAnalysis.objects.filter(status=MeetingAnalysis.Status.PENDING).order_by('created_at').values_list('id', flat=True)[:limit])
            if not ids:
                self.stdout.write('No pending analysis jobs.')
            for jid in ids:
                self.stdout.write(f'Processing analysis job {jid}...')
                job = process_analysis_job(jid)
                self.stdout.write(self.style.SUCCESS(f'Job {job.id}: {job.status}'))
                if job.status == MeetingAnalysis.Status.FAILED:
                    self.stdout.write(self.style.WARNING(f'  Error: {job.error_message}'))
            if once and not loop:
                break
            if not loop:
                break
            time.sleep(interval)
