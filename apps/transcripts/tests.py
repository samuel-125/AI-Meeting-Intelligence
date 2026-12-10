
from __future__ import annotations

import shutil
import tempfile
import types
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import Organization
from apps.meetings.models import Meeting, MeetingFile
from apps.transcripts.models import Speaker, Transcript, TranscriptSegment, TranscriptionJob
from apps.transcripts.providers.base import ProviderResult, ProviderSegment
from apps.transcripts.services import TranscriptionError, create_transcription_job, process_transcription_job, retry_transcription_job

User = get_user_model()


class TranscriptionBase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media = tempfile.mkdtemp(prefix='transcript_media_')
        cls._override = override_settings(MEDIA_ROOT=cls._media)
        cls._override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.org_a = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.admin = User.objects.create_user(username='admin_a', email='a@example.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org_a)
        self.manager = User.objects.create_user(username='mgr_a', email='m@example.com', password='StrongPass!234', role=User.Role.MANAGER, organization=self.org_a)
        self.member = User.objects.create_user(username='mem_a', email='mem@example.com', password='StrongPass!234', role=User.Role.MEMBER, organization=self.org_a)
        self.other = User.objects.create_user(username='other_b', email='b@example.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org_b)

        self.meeting = Meeting.objects.create(organization=self.org_a, title='Weekly', description='', meeting_date='2026-12-05', start_time='10:00:00', status=Meeting.Status.SCHEDULED, created_by=self.admin)
        self.other_meeting = Meeting.objects.create(organization=self.org_b, title='Other', description='', meeting_date='2026-12-06', start_time='10:00:00', status=Meeting.Status.SCHEDULED, created_by=self.other)

        self.audio = MeetingFile.objects.create(
            meeting=self.meeting, organization=self.org_a, uploaded_by=self.admin,
            file=SimpleUploadedFile('audio.mp3', b'ID3' + b'0'*20, content_type='audio/mpeg'),
            original_name='audio.mp3', file_type=MeetingFile.FileType.AUDIO, content_type='audio/mpeg', size_bytes=23,
        )
        self.other_audio = MeetingFile.objects.create(
            meeting=self.other_meeting, organization=self.org_b, uploaded_by=self.other,
            file=SimpleUploadedFile('other.mp3', b'ID3' + b'0'*20, content_type='audio/mpeg'),
            original_name='other.mp3', file_type=MeetingFile.FileType.AUDIO, content_type='audio/mpeg', size_bytes=23,
        )

    def _fake_result(self, with_diarization=False):
        segments = [
            ProviderSegment(start=0.0, end=1.5, text='Hello team', speaker_label='SPEAKER_00' if with_diarization else ''),
            ProviderSegment(start=1.5, end=3.0, text='Project update', speaker_label='SPEAKER_01' if with_diarization else ''),
        ]
        return ProviderResult(text='Hello team Project update', segments=segments, language='en', duration_seconds=3.0, provider='openai', model_name='whisper-1', diarization_available=with_diarization)


class TranscriptionServiceTests(TranscriptionBase):
    def test_create_job_validates_audio_type(self):
        txt = MeetingFile.objects.create(
            meeting=self.meeting, organization=self.org_a, uploaded_by=self.admin,
            file=SimpleUploadedFile('notes.txt', b'hi', content_type='text/plain'),
            original_name='notes.txt', file_type=MeetingFile.FileType.TRANSCRIPT, content_type='text/plain', size_bytes=2,
        )
        with self.assertRaises(TranscriptionError):
            create_transcription_job(meeting=self.meeting, audio_file=txt, requested_by=self.admin)

    def test_create_job_and_prevent_duplicate_active(self):
        job1 = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        job2 = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        self.assertEqual(job1.id, job2.id)
        self.assertEqual(TranscriptionJob.objects.count(), 1)

    @patch('apps.transcripts.services.get_transcription_provider')
    def test_process_job_success(self, mock_get_provider):
        class FakeProvider:
            name = 'openai'
            def transcribe(self, *, file_path, language=''):
                return self._result
        p = FakeProvider(); p._result = self._fake_result(with_diarization=False)
        mock_get_provider.return_value = p

        job = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        processed = process_transcription_job(job.id)
        processed.refresh_from_db()
        self.assertEqual(processed.status, TranscriptionJob.Status.COMPLETED)
        transcript = Transcript.objects.get(job=processed)
        self.assertEqual(transcript.full_text, 'Hello team Project update')
        self.assertTrue(transcript.has_timestamps)
        self.assertFalse(transcript.has_speaker_labels)
        self.assertEqual(transcript.segments.count(), 2)

    @patch('apps.transcripts.services.get_transcription_provider')
    def test_process_job_with_diarization(self, mock_get_provider):
        class FakeProvider:
            name = 'openai'
            def transcribe(self, *, file_path, language=''):
                return self._result
        p = FakeProvider(); p._result = self._fake_result(with_diarization=True)
        mock_get_provider.return_value = p

        job = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        process_transcription_job(job.id)
        transcript = Transcript.objects.get(job=job)
        self.assertTrue(transcript.diarization_available)
        self.assertTrue(transcript.has_speaker_labels)
        self.assertEqual(transcript.speakers.count(), 2)
        seg = transcript.segments.order_by('index').first()
        self.assertIsNotNone(seg.speaker)
        self.assertEqual(seg.speaker.label, 'SPEAKER_00')

    @patch('apps.transcripts.services.get_transcription_provider')
    def test_process_job_failure_sets_failed_status(self, mock_get_provider):
        class BadProvider:
            name = 'openai'
            def transcribe(self, *, file_path, language=''):
                raise RuntimeError('provider timeout')
        mock_get_provider.return_value = BadProvider()
        job = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        processed = process_transcription_job(job.id)
        processed.refresh_from_db()
        self.assertEqual(processed.status, TranscriptionJob.Status.FAILED)
        self.assertIn('provider timeout', processed.error_message)

    @patch('apps.transcripts.services.get_transcription_provider')
    def test_retry_creates_new_job(self, mock_get_provider):
        class BadProvider:
            name = 'openai'
            def transcribe(self, *, file_path, language=''):
                raise RuntimeError('fail')
        mock_get_provider.return_value = BadProvider()
        job = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        process_transcription_job(job.id)
        job.refresh_from_db()
        new_job = retry_transcription_job(job, requested_by=self.admin)
        self.assertNotEqual(new_job.id, job.id)
        self.assertEqual(new_job.status, TranscriptionJob.Status.PENDING)


class TranscriptViewApiTests(TranscriptionBase):
    def _make_completed_transcript(self):
        job = TranscriptionJob.objects.create(organization=self.org_a, meeting=self.meeting, audio_file=self.audio, requested_by=self.admin, status=TranscriptionJob.Status.COMPLETED, provider='openai', model_name='whisper-1')
        transcript = Transcript.objects.create(job=job, organization=self.org_a, meeting=self.meeting, audio_file=self.audio, full_text='Hello team', original_full_text='Hello team', language='en', provider='openai', model_name='whisper-1', has_timestamps=True, has_speaker_labels=True, diarization_available=True)
        sp1 = Speaker.objects.create(transcript=transcript, label='SPEAKER_00')
        sp2 = Speaker.objects.create(transcript=transcript, label='SPEAKER_01')
        seg1 = TranscriptSegment.objects.create(transcript=transcript, speaker=sp1, speaker_label='SPEAKER_00', index=0, start_time=0.0, end_time=1.0, text='Hello team', original_text='Hello team')
        seg2 = TranscriptSegment.objects.create(transcript=transcript, speaker=sp2, speaker_label='SPEAKER_01', index=1, start_time=1.0, end_time=2.0, text='Update', original_text='Update')
        return job, transcript, sp1, sp2, seg1, seg2

    def test_meeting_transcription_page_requires_login(self):
        response = self.client.get(reverse('transcripts:meeting_transcription', args=[self.meeting.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)

    def test_meeting_transcription_page_org_isolation(self):
        self.client.force_login(self.other)
        response = self.client.get(reverse('transcripts:meeting_transcription', args=[self.meeting.pk]))
        self.assertEqual(response.status_code, 404)

    @patch('apps.transcripts.views._kickoff_worker')
    def test_start_transcription_view_creates_job(self, mock_kickoff):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('transcripts:meeting_transcription', args=[self.meeting.pk]), {
            'audio_file': str(self.audio.pk),
            'language': 'en',
        })
        self.assertEqual(response.status_code, 302)
        job = TranscriptionJob.objects.get(meeting=self.meeting)
        self.assertEqual(job.status, TranscriptionJob.Status.PENDING)
        mock_kickoff.assert_called_once()

    def test_transcript_detail_and_edit(self):
        _, transcript, _, _, seg1, _ = self._make_completed_transcript()
        self.client.force_login(self.admin)
        detail = self.client.get(reverse('transcripts:transcript_detail', args=[transcript.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'Hello team')

        edit = self.client.post(reverse('transcripts:transcript_edit', args=[transcript.pk]), {
            f'segment_{seg1.id}': 'Hello everyone',
            f'speaker_{seg1.id}': str(seg1.speaker_id),
        })
        self.assertEqual(edit.status_code, 302)
        seg1.refresh_from_db()
        self.assertEqual(seg1.text, 'Hello everyone')
        self.assertEqual(seg1.original_text, 'Hello team')

    def test_speaker_assignment_view(self):
        _, transcript, sp1, _, _, _ = self._make_completed_transcript()
        # create participant
        from apps.meetings.models import MeetingParticipant
        p = MeetingParticipant.objects.create(meeting=self.meeting, name='Alice', email='alice@example.com')
        self.client.force_login(self.admin)
        response = self.client.post(reverse('transcripts:speaker_assignment', args=[transcript.pk]), {
            f'speaker_{sp1.id}_display_name': 'Alice Speaker',
            f'speaker_{sp1.id}_participant': str(p.pk),
        })
        self.assertEqual(response.status_code, 302)
        sp1.refresh_from_db()
        self.assertEqual(sp1.display_name, 'Alice Speaker')
        self.assertEqual(sp1.participant_id, p.id)

    def test_member_cannot_start_transcription(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse('transcripts:meeting_transcription', args=[self.meeting.pk]), {
            'audio_file': str(self.audio.pk), 'language': ''
        })
        self.assertEqual(response.status_code, 403)
        self.assertEqual(TranscriptionJob.objects.count(), 0)

    def test_api_auth_and_org_isolation(self):
        _, transcript, _, _, _, _ = self._make_completed_transcript()
        # unauthenticated
        r = self.client.get(reverse('transcripts:api_transcript_detail', args=[transcript.pk]))
        self.assertEqual(r.status_code, 403)
        # other org
        self.client.force_login(self.other)
        r2 = self.client.get(reverse('transcripts:api_transcript_detail', args=[transcript.pk]))
        self.assertEqual(r2.status_code, 404)

    def test_api_job_status_and_retry(self):
        job, transcript, _, _, _, _ = self._make_completed_transcript()
        job.status = TranscriptionJob.Status.FAILED
        job.error_message = 'boom'
        job.save(update_fields=['status', 'error_message'])
        self.client.force_login(self.admin)
        status_resp = self.client.get(reverse('transcripts:api_job_detail', args=[job.pk]))
        self.assertEqual(status_resp.status_code, 200)
        self.assertEqual(status_resp.json()['status'], 'failed')

        with patch('apps.transcripts.views._kickoff_worker'):
            retry = self.client.post(reverse('transcripts:api_job_retry', args=[job.pk]))
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(retry.json()['status'], 'pending')

    def test_api_segment_edit_and_speaker_update(self):
        _, transcript, sp1, _, seg1, _ = self._make_completed_transcript()
        self.client.force_login(self.admin)
        r = self.client.patch(reverse('transcripts:api_segment_update', args=[seg1.pk]), data='{"text":"Edited text"}', content_type='application/json')
        self.assertEqual(r.status_code, 200)
        seg1.refresh_from_db()
        self.assertEqual(seg1.text, 'Edited text')
        self.assertEqual(seg1.original_text, 'Hello team')

        r2 = self.client.patch(reverse('transcripts:api_speaker_update', args=[sp1.pk]), data='{"display_name":"Facilitator"}', content_type='application/json')
        self.assertEqual(r2.status_code, 200)
        sp1.refresh_from_db()
        self.assertEqual(sp1.display_name, 'Facilitator')

    def test_timestamp_validation_constraint(self):
        job, transcript, sp1, _, _, _ = self._make_completed_transcript()
        from django.db import IntegrityError
        with self.assertRaises(Exception):
            TranscriptSegment.objects.create(transcript=transcript, speaker=sp1, index=9, start_time=5.0, end_time=1.0, text='bad', original_text='bad')

class LocalFasterWhisperProviderTests(TranscriptionBase):
    def _fake_whisper_modules(self, model_instance):
        # Provide a fake faster_whisper module with WhisperModel.
        fake_mod = types.ModuleType('faster_whisper')
        fake_mod.WhisperModel = MagicMock(return_value=model_instance)
        return fake_mod

    def test_factory_selects_local_provider(self):
        from apps.transcripts.providers import get_transcription_provider
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        with override_settings(STT_PROVIDER='local'):
            provider = get_transcription_provider()
        self.assertIsInstance(provider, FasterWhisperLocalProvider)
        self.assertEqual(provider.name, 'local')

    def test_factory_still_supports_openai_and_mock(self):
        from apps.transcripts.providers import get_transcription_provider
        from apps.transcripts.providers.openai_whisper import OpenAIWhisperProvider
        from apps.transcripts.providers.mock import MockTranscriptionProvider
        self.assertIsInstance(get_transcription_provider('openai'), OpenAIWhisperProvider)
        self.assertIsInstance(get_transcription_provider('mock'), MockTranscriptionProvider)

    def test_local_provider_defaults(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        with override_settings(STT_MODEL='whisper-1', STT_DEVICE='cpu', STT_COMPUTE_TYPE='int8'):
            p = FasterWhisperLocalProvider()
        self.assertEqual(p.model, 'base')  # whisper-1 is OpenAI default, not a local model
        self.assertEqual(p.device, 'cpu')
        self.assertEqual(p.compute_type, 'int8')

    def test_local_provider_transcribe_normalizes_segments(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        Seg = types.SimpleNamespace
        info = Seg(language='en', duration=3.5, language_probability=0.99)
        segments = [
            Seg(start=0.0, end=1.5, text=' Hello team ', avg_logprob=-0.2),
            Seg(start=1.5, end=3.5, text='Project update', avg_logprob=-0.3),
        ]
        model_instance = MagicMock()
        model_instance.transcribe.return_value = (segments, info)
        fake_mod = types.ModuleType('faster_whisper')
        fake_mod.WhisperModel = MagicMock(return_value=model_instance)

        with patch.dict('sys.modules', {'faster_whisper': fake_mod}):
            p = FasterWhisperLocalProvider(model='base', device='cpu', compute_type='int8')
            result = p.transcribe(file_path=self.audio.file.path, language='')

        self.assertEqual(result.provider, 'local')
        self.assertEqual(result.model_name, 'base')
        self.assertEqual(result.language, 'en')
        self.assertEqual(result.duration_seconds, 3.5)
        self.assertEqual(result.text, 'Hello team Project update')
        self.assertEqual(len(result.segments), 2)
        self.assertEqual(result.segments[0].start, 0.0)
        self.assertEqual(result.segments[0].end, 1.5)
        self.assertEqual(result.segments[0].text, 'Hello team')
        self.assertFalse(result.diarization_available)

    def test_local_provider_cpu_fallback_on_cuda_failure(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        Seg = types.SimpleNamespace
        info = Seg(language='en', duration=1.0, language_probability=0.9)
        segments = [Seg(start=0.0, end=1.0, text='Hi', avg_logprob=-0.1)]
        good_model = MagicMock()
        good_model.transcribe.return_value = (segments, info)

        def fake_whisper_model(model, device='cpu', compute_type='int8'):
            if device == 'cuda':
                raise RuntimeError('CUDA library not found')
            return good_model

        fake_mod = types.ModuleType('faster_whisper')
        fake_mod.WhisperModel = fake_whisper_model

        with patch.dict('sys.modules', {'faster_whisper': fake_mod}):
            p = FasterWhisperLocalProvider(model='base', device='cuda', compute_type='float16')
            result = p.transcribe(file_path=self.audio.file.path)

        self.assertEqual(result.text, 'Hi')
        self.assertEqual(p.device, 'cpu')
        self.assertEqual(p.compute_type, 'int8')

    def test_local_provider_missing_dependency(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        p = FasterWhisperLocalProvider(model='base')
        # Ensure import fails
        with patch.dict('sys.modules', {'faster_whisper': None}):
            with self.assertRaises(RuntimeError) as ctx:
                p.transcribe(file_path=self.audio.file.path)
        self.assertIn('faster-whisper', str(ctx.exception))

    def test_local_provider_empty_output_raises(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        Seg = types.SimpleNamespace
        info = Seg(language='en', duration=1.0, language_probability=0.5)
        model_instance = MagicMock()
        model_instance.transcribe.return_value = ([], info)
        fake_mod = types.ModuleType('faster_whisper')
        fake_mod.WhisperModel = MagicMock(return_value=model_instance)
        with patch.dict('sys.modules', {'faster_whisper': fake_mod}):
            p = FasterWhisperLocalProvider(model='base')
            with self.assertRaises(RuntimeError) as ctx:
                p.transcribe(file_path=self.audio.file.path)
        self.assertIn('no text', str(ctx.exception).lower())

    def test_local_provider_missing_file_raises(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        p = FasterWhisperLocalProvider(model='base')
        with self.assertRaises(FileNotFoundError):
            p.transcribe(file_path='C:/nope/missing.wav')

    def test_local_provider_model_init_failure(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        fake_mod = types.ModuleType('faster_whisper')
        fake_mod.WhisperModel = MagicMock(side_effect=RuntimeError('download failed: no internet'))
        with patch.dict('sys.modules', {'faster_whisper': fake_mod}):
            p = FasterWhisperLocalProvider(model='base', device='cpu', compute_type='int8')
            with self.assertRaises(RuntimeError) as ctx:
                p.transcribe(file_path=self.audio.file.path)
        self.assertIn('could not be', str(ctx.exception).lower())

    @patch('apps.transcripts.services.get_transcription_provider')
    def test_process_job_success_with_local_provider_result(self, mock_get_provider):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        class FakeLocal:
            name = 'local'
            def transcribe(self, *, file_path, language=''):
                return ProviderResult(
                    text='Hello from local', segments=[ProviderSegment(start=0.0,end=1.0,text='Hello from local')],
                    language='en', duration_seconds=1.0, provider='local', model_name='base', diarization_available=False,
                )
        mock_get_provider.return_value = FakeLocal()
        with override_settings(STT_PROVIDER='local'):
            job = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        self.assertEqual(job.provider, 'local')
        self.assertEqual(job.model_name, 'base')
        processed = process_transcription_job(job.id)
        processed.refresh_from_db()
        self.assertEqual(processed.status, TranscriptionJob.Status.COMPLETED)
        t = Transcript.objects.get(job=processed)
        self.assertEqual(t.provider, 'local')
        self.assertEqual(t.full_text, 'Hello from local')
        self.assertEqual(t.segments.count(), 1)

    @patch('apps.transcripts.services.get_transcription_provider')
    def test_local_job_failure_sets_failed_status(self, mock_get_provider):
        class BadLocal:
            name = 'local'
            def transcribe(self, *, file_path, language=''):
                raise RuntimeError('Local transcription failed: decode error')
        mock_get_provider.return_value = BadLocal()
        job = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        processed = process_transcription_job(job.id)
        processed.refresh_from_db()
        self.assertEqual(processed.status, TranscriptionJob.Status.FAILED)
        self.assertIn('decode error', processed.error_message)

    def test_create_job_defaults_to_local_provider(self):
        with override_settings(STT_PROVIDER='local', STT_MODEL='whisper-1'):
            job = create_transcription_job(meeting=self.meeting, audio_file=self.audio, requested_by=self.admin)
        self.assertEqual(job.provider, 'local')
        self.assertEqual(job.model_name, 'base')

class LocalFasterWhisperLanguageNormalizationTests(TranscriptionBase):
    def _run_with_fake_model(self, language_input):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        Seg = types.SimpleNamespace
        info = Seg(language='en', duration=1.0, language_probability=0.99)
        segments = [Seg(start=0.0, end=1.0, text='Hello', avg_logprob=-0.1)]
        model_instance = MagicMock()
        model_instance.transcribe.return_value = (segments, info)
        fake_mod = types.ModuleType('faster_whisper')
        fake_mod.WhisperModel = MagicMock(return_value=model_instance)
        with patch.dict('sys.modules', {'faster_whisper': fake_mod}):
            p = FasterWhisperLocalProvider(model='base', device='cpu', compute_type='int8')
            result = p.transcribe(file_path=self.audio.file.path, language=language_input)
        return model_instance, result

    def test_language_name_english_normalized_to_code(self):
        model_instance, _ = self._run_with_fake_model('English')
        _, kwargs = model_instance.transcribe.call_args
        self.assertEqual(kwargs.get('language'), 'en')

    def test_language_code_passed_through(self):
        model_instance, _ = self._run_with_fake_model('fr')
        _, kwargs = model_instance.transcribe.call_args
        self.assertEqual(kwargs.get('language'), 'fr')

    def test_common_language_names_normalized(self):
        cases = {
            'French': 'fr',
            'Swahili': 'sw',
            'Spanish': 'es',
            'German': 'de',
            'Portuguese': 'pt',
            'Arabic': 'ar',
            'Chinese': 'zh',
            'Japanese': 'ja',
            'Korean': 'ko',
            'english': 'en',
        }
        for name, expected in cases.items():
            model_instance, _ = self._run_with_fake_model(name)
            _, kwargs = model_instance.transcribe.call_args
            self.assertEqual(kwargs.get('language'), expected, name)

    def test_auto_detect_values_do_not_pass_language(self):
        for value in ['', 'auto', 'automatic', 'auto-detect', 'Auto', '  AUTO  ']:
            model_instance, _ = self._run_with_fake_model(value)
            _, kwargs = model_instance.transcribe.call_args
            self.assertNotIn('language', kwargs, value)

    def test_unsupported_code_rw_raises_clear_error(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        model_instance = MagicMock()
        fake_mod = types.ModuleType('faster_whisper')
        fake_mod.WhisperModel = MagicMock(return_value=model_instance)
        with patch.dict('sys.modules', {'faster_whisper': fake_mod}):
            p = FasterWhisperLocalProvider(model='base', device='cpu', compute_type='int8')
            with self.assertRaises(ValueError) as ctx:
                p.transcribe(file_path=self.audio.file.path, language='rw')
        self.assertIn('not supported', str(ctx.exception).lower())
        self.assertIn('rw', str(ctx.exception).lower())
        model_instance.transcribe.assert_not_called()

    def test_unsupported_name_kinyarwanda_raises_clear_error(self):
        from apps.transcripts.providers.faster_whisper_local import FasterWhisperLocalProvider
        model_instance = MagicMock()
        fake_mod = types.ModuleType('faster_whisper')
        fake_mod.WhisperModel = MagicMock(return_value=model_instance)
        with patch.dict('sys.modules', {'faster_whisper': fake_mod}):
            p = FasterWhisperLocalProvider(model='base', device='cpu', compute_type='int8')
            with self.assertRaises(ValueError) as ctx:
                p.transcribe(file_path=self.audio.file.path, language='Kinyarwanda')
        self.assertIn('not supported', str(ctx.exception).lower())
        model_instance.transcribe.assert_not_called()

    def test_normalize_helper(self):
        from apps.transcripts.providers.faster_whisper_local import normalize_whisper_language
        self.assertEqual(normalize_whisper_language('English'), 'en')
        self.assertEqual(normalize_whisper_language(' en '), 'en')
        self.assertIsNone(normalize_whisper_language(''))
        self.assertIsNone(normalize_whisper_language('auto'))
        self.assertIsNone(normalize_whisper_language('Auto-detect'))
        with self.assertRaises(ValueError):
            normalize_whisper_language('rw')
