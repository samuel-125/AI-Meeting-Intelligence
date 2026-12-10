from __future__ import annotations

import json
import shutil, tempfile
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import Organization
from apps.meetings.models import Meeting, MeetingFile
from apps.transcripts.models import Transcript, TranscriptSegment, TranscriptionJob
from apps.analysis.models import MeetingAnalysis, MeetingDecision, MeetingActionItem
from apps.analysis.schemas import SchemaValidationError, validate_analysis_payload
from apps.analysis.services import AnalysisError, create_analysis_job, process_analysis_job

User = get_user_model()


class AnalysisBase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media = tempfile.mkdtemp(prefix='analysis_media_')
        cls._override = override_settings(MEDIA_ROOT=cls._media)
        cls._override.enable()
    @classmethod
    def tearDownClass(cls):
        cls._override.disable(); shutil.rmtree(cls._media, ignore_errors=True); super().tearDownClass()

    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.admin = User.objects.create_user(username='admin', email='a@a.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org)
        self.member = User.objects.create_user(username='member', email='m@a.com', password='StrongPass!234', role=User.Role.MEMBER, organization=self.org)
        self.other = User.objects.create_user(username='other', email='o@b.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org_b)
        self.meeting = Meeting.objects.create(organization=self.org, title='Weekly', meeting_date='2026-12-05', start_time='10:00:00', created_by=self.admin)
        self.audio = MeetingFile.objects.create(meeting=self.meeting, organization=self.org, uploaded_by=self.admin, file=SimpleUploadedFile('a.mp3', b'ID3'+b'0'*10, content_type='audio/mpeg'), original_name='a.mp3', file_type=MeetingFile.FileType.AUDIO, content_type='audio/mpeg', size_bytes=13)
        self.job = TranscriptionJob.objects.create(organization=self.org, meeting=self.meeting, audio_file=self.audio, requested_by=self.admin, status=TranscriptionJob.Status.COMPLETED, provider='openai', model_name='whisper-1')
        self.transcript = Transcript.objects.create(job=self.job, organization=self.org, meeting=self.meeting, audio_file=self.audio, full_text='Hello. We decided to ship. John will prepare report next Friday.', original_full_text='Hello. We decided to ship. John will prepare report next Friday.', language='en')
        self.seg1 = TranscriptSegment.objects.create(transcript=self.transcript, index=0, start_time=0.0, end_time=1.0, text='We decided to ship.', original_text='We decided to ship.')
        self.seg2 = TranscriptSegment.objects.create(transcript=self.transcript, index=1, start_time=1.0, end_time=2.0, text='John will prepare report next Friday.', original_text='John will prepare report next Friday.')

    def valid_payload(self):
        return {
            'summary': {
                'executive_summary': 'Team agreed to ship and assigned report prep.',
                'topics': ['Shipping'],
                'key_points': ['Ship decision discussed'],
                'decisions_overview': 'One confirmed decision.',
                'action_items_overview': 'One action item.',
                'unresolved_questions': []
            },
            'decisions': [{
                'title': 'Ship product', 'description': 'Team confirmed shipping.', 'status': 'CONFIRMED',
                'responsible_person': '', 'speaker_label': 'SPEAKER_00', 'confidence': 0.9,
                'evidence_segment_ids': [str(self.seg1.id)]
            }],
            'action_items': [{
                'title': 'Prepare report', 'description': 'John will prepare report.', 'owner_name': 'John',
                'owner_uncertain': False, 'due_date': None, 'due_date_text': 'next Friday',
                'priority': 'HIGH', 'status': 'PENDING_REVIEW', 'speaker_label': 'SPEAKER_01', 'confidence': 0.8,
                'evidence_segment_ids': [str(self.seg2.id)]
            }]
        }


class SchemaValidationTests(AnalysisBase):
    def test_valid_payload_passes(self):
        cleaned = validate_analysis_payload(self.valid_payload(), valid_segment_ids={str(self.seg1.id), str(self.seg2.id)})
        self.assertEqual(cleaned['decisions'][0]['status'], 'CONFIRMED')

    def test_invalid_segment_reference_rejected(self):
        payload = self.valid_payload()
        payload['decisions'][0]['evidence_segment_ids'] = ['00000000-0000-0000-0000-000000000000']
        with self.assertRaises(SchemaValidationError):
            validate_analysis_payload(payload, valid_segment_ids={str(self.seg1.id), str(self.seg2.id)})

    def test_malformed_status_rejected(self):
        payload = self.valid_payload()
        payload['decisions'][0]['status'] = 'MAYBE'
        with self.assertRaises(SchemaValidationError):
            validate_analysis_payload(payload, valid_segment_ids={str(self.seg1.id), str(self.seg2.id)})


class AnalysisServiceTests(AnalysisBase):
    def test_create_job_and_prevent_duplicate_active(self):
        j1 = create_analysis_job(transcript=self.transcript, requested_by=self.admin)
        j2 = create_analysis_job(transcript=self.transcript, requested_by=self.admin)
        self.assertEqual(j1.id, j2.id)

    @patch('apps.analysis.services.get_analysis_provider')
    def test_process_job_success_stores_evidence(self, mock_provider):
        class FakeProvider:
            name='openai'
            def analyze(self, *, prompt, schema):
                from apps.analysis.providers.base import AnalysisProviderResult
                return AnalysisProviderResult(raw_text='{}', parsed_json=self.payload, provider='openai', model_name='gpt-test')
        p = FakeProvider(); p.payload = self.valid_payload()
        mock_provider.return_value = p
        job = create_analysis_job(transcript=self.transcript, requested_by=self.admin)
        process_analysis_job(job.id)
        job.refresh_from_db()
        self.assertEqual(job.status, MeetingAnalysis.Status.COMPLETED)
        self.assertTrue(hasattr(job, 'summary'))
        decision = job.decisions.get()
        action = job.action_items.get()
        self.assertEqual(decision.status, MeetingDecision.Status.CONFIRMED)
        self.assertEqual(action.status, MeetingActionItem.Status.PENDING_REVIEW)
        self.assertEqual(action.owner_name, 'John')
        self.assertEqual(action.due_date_text, 'next Friday')
        self.assertIsNone(action.due_date)
        self.assertEqual(decision.evidence.count(), 1)
        self.assertEqual(action.evidence.count(), 1)

    @patch('apps.analysis.services.get_analysis_provider')
    def test_unassigned_owner_and_unconfirmed_decision(self, mock_provider):
        payload = self.valid_payload()
        payload['decisions'][0]['status'] = 'PROPOSED'
        payload['action_items'][0]['owner_name'] = ''
        payload['action_items'][0]['owner_uncertain'] = True
        payload['action_items'][0]['priority'] = 'UNSPECIFIED'
        class FakeProvider:
            name='openai'
            def analyze(self, *, prompt, schema):
                from apps.analysis.providers.base import AnalysisProviderResult
                return AnalysisProviderResult(raw_text='{}', parsed_json=payload, provider='openai', model_name='gpt-test')
        mock_provider.return_value = FakeProvider()
        job = create_analysis_job(transcript=self.transcript, requested_by=self.admin)
        process_analysis_job(job.id)
        decision = MeetingDecision.objects.get(analysis=job)
        action = MeetingActionItem.objects.get(analysis=job)
        self.assertEqual(decision.status, 'proposed')
        self.assertEqual(decision.review_status, 'pending_review')
        self.assertEqual(action.owner_name, '')
        self.assertTrue(action.owner_uncertain)
        self.assertEqual(action.owner_display, 'Unassigned')

    @patch('apps.analysis.services.get_analysis_provider')
    def test_failed_provider_marks_job_failed(self, mock_provider):
        class Bad:
            name='openai'
            def analyze(self, *, prompt, schema):
                raise RuntimeError('timeout')
        mock_provider.return_value = Bad()
        job = create_analysis_job(transcript=self.transcript, requested_by=self.admin)
        process_analysis_job(job.id)
        job.refresh_from_db()
        self.assertEqual(job.status, MeetingAnalysis.Status.FAILED)
        self.assertIn('timeout', job.error_message)


class AnalysisViewApiTests(AnalysisBase):
    @patch('apps.analysis.views._kickoff')
    def test_start_analysis_requires_manage_permission(self, mock_kickoff):
        self.client.force_login(self.member)
        resp = self.client.post(reverse('analysis:transcript_analysis', args=[self.transcript.pk]))
        self.assertEqual(resp.status_code, 403)
        mock_kickoff.assert_not_called()

    @patch('apps.analysis.views._kickoff')
    def test_start_analysis_and_view_summary(self, mock_kickoff):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse('analysis:transcript_analysis', args=[self.transcript.pk]))
        self.assertEqual(resp.status_code, 302)
        job = MeetingAnalysis.objects.get(transcript=self.transcript)
        # simulate completed result
        job.status = MeetingAnalysis.Status.COMPLETED
        job.save()
        from apps.analysis.models import MeetingSummary
        MeetingSummary.objects.create(analysis=job, organization=self.org, meeting=self.meeting, transcript=self.transcript, executive_summary='Summary', topics=['T'], key_points=['K'], decisions_overview='D', action_items_overview='A', unresolved_questions=[])
        r = self.client.get(reverse('analysis:summary', args=[job.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Summary')

    def test_org_isolation_api(self):
        job = MeetingAnalysis.objects.create(organization=self.org, meeting=self.meeting, transcript=self.transcript, status=MeetingAnalysis.Status.COMPLETED)
        from apps.analysis.models import MeetingSummary
        MeetingSummary.objects.create(analysis=job, organization=self.org, meeting=self.meeting, transcript=self.transcript, executive_summary='Secret', topics=[], key_points=[], decisions_overview='', action_items_overview='', unresolved_questions=[])
        self.client.force_login(self.other)
        r = self.client.get(reverse('analysis:api_summary', args=[job.pk]))
        self.assertEqual(r.status_code, 404)

    @patch('apps.analysis.views._kickoff')
    def test_api_start_and_retry(self, mock_kickoff):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('analysis:api_start', args=[self.transcript.pk]))
        self.assertEqual(r.status_code, 201)
        job = MeetingAnalysis.objects.get()
        job.status = MeetingAnalysis.Status.FAILED
        job.error_message = 'fail'
        job.save()
        r2 = self.client.post(reverse('analysis:api_job_retry', args=[job.pk]))
        self.assertEqual(r2.status_code, 201)

class OllamaProviderTests(AnalysisBase):
    def _mock_response(self, *, status_code=200, json_data=None, text='', json_raises=False):
        resp = MagicMock()
        resp.status_code = status_code
        resp.text = text
        if json_raises:
            resp.json.side_effect = ValueError('bad json')
        else:
            resp.json.return_value = json_data
        return resp

    def test_factory_registers_ollama_provider(self):
        from apps.analysis.providers import get_analysis_provider
        from apps.analysis.providers.ollama_provider import OllamaAnalysisProvider
        with override_settings(AI_PROVIDER='ollama', OLLAMA_BASE_URL='http://localhost:11434', OLLAMA_MODEL='qwen2.5:3b'):
            provider = get_analysis_provider()
        self.assertIsInstance(provider, OllamaAnalysisProvider)
        self.assertEqual(provider.name, 'ollama')

    def test_factory_keeps_openai_provider(self):
        from apps.analysis.providers import get_analysis_provider
        from apps.analysis.providers.openai_provider import OpenAIAnalysisProvider
        provider = get_analysis_provider('openai')
        self.assertIsInstance(provider, OpenAIAnalysisProvider)
        self.assertEqual(provider.name, 'openai')

    def test_unsupported_provider_raises(self):
        from apps.analysis.providers import get_analysis_provider
        with self.assertRaises(ValueError):
            get_analysis_provider('nope')

    @patch('requests.post')
    def test_ollama_successful_valid_json(self, mock_post):
        payload = self.valid_payload()
        mock_post.return_value = self._mock_response(json_data={'message': {'content': json.dumps(payload)}})
        from apps.analysis.providers.ollama_provider import OllamaAnalysisProvider
        provider = OllamaAnalysisProvider(base_url='http://localhost:11434', model='qwen2.5:3b')
        result = provider.analyze(prompt='test prompt', schema={'type': 'object'})
        self.assertEqual(result.provider, 'ollama')
        self.assertEqual(result.model_name, 'qwen2.5:3b')
        self.assertEqual(result.parsed_json['summary']['executive_summary'], payload['summary']['executive_summary'])
        # Ensure request went to local Ollama endpoint
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], 'http://localhost:11434/api/chat')
        self.assertEqual(kwargs['json']['model'], 'qwen2.5:3b')
        self.assertFalse(kwargs['json']['stream'])

    @patch('requests.post')
    def test_ollama_invalid_json_response(self, mock_post):
        mock_post.return_value = self._mock_response(json_data={'message': {'content': 'not json at all'}})
        from apps.analysis.providers.ollama_provider import OllamaAnalysisProvider
        provider = OllamaAnalysisProvider(base_url='http://localhost:11434', model='qwen2.5:3b')
        with self.assertRaises(ValueError) as ctx:
            provider.analyze(prompt='test prompt', schema={'type': 'object'})
        self.assertIn('malformed json', str(ctx.exception).lower())

    @patch('requests.post')
    def test_ollama_missing_required_fields_fails_schema_validation(self, mock_post):
        # Provider returns parsed JSON; schema validation happens in service layer.
        bad_payload = {'summary': {'executive_summary': 'x'}}  # missing required keys
        mock_post.return_value = self._mock_response(json_data={'message': {'content': json.dumps(bad_payload)}})
        from apps.analysis.providers.ollama_provider import OllamaAnalysisProvider
        from apps.analysis.schemas import validate_analysis_payload, SchemaValidationError
        provider = OllamaAnalysisProvider(base_url='http://localhost:11434', model='qwen2.5:3b')
        result = provider.analyze(prompt='test prompt', schema={'type': 'object'})
        with self.assertRaises(SchemaValidationError):
            validate_analysis_payload(result.parsed_json, valid_segment_ids=set())

    @patch('requests.post')
    def test_ollama_unavailable_connection_error(self, mock_post):
        import requests
        mock_post.side_effect = requests.exceptions.ConnectionError('connection refused')
        from apps.analysis.providers.ollama_provider import OllamaAnalysisProvider
        provider = OllamaAnalysisProvider(base_url='http://localhost:11434', model='qwen2.5:3b')
        with self.assertRaises(RuntimeError) as ctx:
            provider.analyze(prompt='test prompt', schema={'type': 'object'})
        self.assertIn('could not connect to ollama', str(ctx.exception).lower())

    @patch('requests.post')
    def test_ollama_model_not_found(self, mock_post):
        mock_post.return_value = self._mock_response(status_code=404, json_data={'error': "model 'qwen2.5:3b' not found"})
        from apps.analysis.providers.ollama_provider import OllamaAnalysisProvider
        provider = OllamaAnalysisProvider(base_url='http://localhost:11434', model='qwen2.5:3b')
        with self.assertRaises(RuntimeError) as ctx:
            provider.analyze(prompt='test prompt', schema={'type': 'object'})
        self.assertIn('not found', str(ctx.exception).lower())
        self.assertIn('ollama pull', str(ctx.exception).lower())

    def test_empty_transcript_rejected(self):
        empty_job = TranscriptionJob.objects.create(
            organization=self.org,
            meeting=self.meeting,
            audio_file=self.audio,
            requested_by=self.admin,
            status=TranscriptionJob.Status.COMPLETED,
            provider='openai',
            model_name='whisper-1',
        )
        empty = Transcript.objects.create(
            job=empty_job,
            organization=self.org,
            meeting=self.meeting,
            audio_file=self.audio,
            full_text='   ',
            original_full_text='   ',
            language='en',
        )
        with self.assertRaises(AnalysisError):
            create_analysis_job(transcript=empty, requested_by=self.admin)

    @patch('apps.analysis.services.get_analysis_provider')
    def test_process_analysis_job_with_ollama_provider(self, mock_get_provider):
        class FakeOllama:
            name = 'ollama'
            def analyze(self, *, prompt, schema):
                from apps.analysis.providers.base import AnalysisProviderResult
                return AnalysisProviderResult(raw_text='{}', parsed_json=self.payload, provider='ollama', model_name='qwen2.5:3b')
        fake = FakeOllama(); fake.payload = self.valid_payload()
        mock_get_provider.return_value = fake
        job = create_analysis_job(transcript=self.transcript, requested_by=self.admin)
        process_analysis_job(job.id)
        job.refresh_from_db()
        self.assertEqual(job.status, MeetingAnalysis.Status.COMPLETED)
        self.assertEqual(job.provider, 'ollama')
        self.assertTrue(hasattr(job, 'summary'))

    def test_existing_openai_provider_still_functional_mocked(self):
        # Ensure OpenAI provider class remains usable (mocked SDK path) and factory returns it.
        from apps.analysis.providers import get_analysis_provider
        from apps.analysis.providers.openai_provider import OpenAIAnalysisProvider
        provider = get_analysis_provider('openai')
        self.assertIsInstance(provider, OpenAIAnalysisProvider)
        # Mock the OpenAI client used inside provider (provider imports OpenAI lazily).
        mock_openai_module = MagicMock()
        mock_client = MagicMock()
        mock_openai_module.OpenAI.return_value = mock_client
        mock_response = MagicMock()
        mock_response.output_text = json.dumps(self.valid_payload())
        mock_client.responses.create.return_value = mock_response
        with patch.dict('sys.modules', {'openai': mock_openai_module}):
            p = OpenAIAnalysisProvider(api_key='test-key', model='gpt-test')
            result = p.analyze(prompt='p', schema={'type': 'object'})
        self.assertEqual(result.provider, 'openai')
        self.assertIsNotNone(result.parsed_json)
