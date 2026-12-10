
from __future__ import annotations

import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import Organization
from apps.meetings.models import Meeting, MeetingFile, MeetingParticipant

User = get_user_model()


class MeetingBaseTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media_root = tempfile.mkdtemp(prefix='meetingtest_media_')
        cls._override = override_settings(MEDIA_ROOT=cls._media_root)
        cls._override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._override.disable()
        shutil.rmtree(cls._media_root, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.org_a = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')

        self.super_admin = User.objects.create_user(
            username='super', email='super@example.com', password='StrongPass!234',
            role=User.Role.SUPER_ADMIN, is_superuser=True, is_staff=True, organization=self.org_a,
        )
        self.org_admin = User.objects.create_user(
            username='orgadmin', email='orgadmin@example.com', password='StrongPass!234',
            role=User.Role.ORGANIZATION_ADMIN, organization=self.org_a,
        )
        self.manager = User.objects.create_user(
            username='manager', email='manager@example.com', password='StrongPass!234',
            role=User.Role.MANAGER, organization=self.org_a,
        )
        self.member = User.objects.create_user(
            username='member', email='member@example.com', password='StrongPass!234',
            role=User.Role.MEMBER, organization=self.org_a,
        )
        self.other_user = User.objects.create_user(
            username='other', email='other@example.com', password='StrongPass!234',
            role=User.Role.ORGANIZATION_ADMIN, organization=self.org_b,
        )

        self.meeting_a = Meeting.objects.create(
            organization=self.org_a,
            title='Weekly Sync',
            description='Team sync',
            meeting_date='2026-12-05',
            start_time='10:00:00',
            end_time='11:00:00',
            location='Zoom',
            status=Meeting.Status.SCHEDULED,
            created_by=self.org_admin,
        )
        self.meeting_b = Meeting.objects.create(
            organization=self.org_b,
            title='Other Org Meeting',
            description='Secret',
            meeting_date='2026-12-06',
            start_time='09:00:00',
            location='Room 1',
            status=Meeting.Status.SCHEDULED,
            created_by=self.other_user,
        )

    def _audio_file(self, name='audio.mp3', size=128, content_type='audio/mpeg'):
        # minimal mp3-like header + payload
        payload = b'ID3' + b'0' * max(0, size - 3)
        return SimpleUploadedFile(name, payload, content_type=content_type)

    def _wav_file(self, name='sound.wav'):
        payload = b'RIFF' + b'0' * 100
        return SimpleUploadedFile(name, payload, content_type='audio/wav')

    def _txt_file(self, name='notes.txt', content=b'hello transcript', content_type='text/plain'):
        return SimpleUploadedFile(name, content, content_type=content_type)

    def _pdf_file(self, name='notes.pdf'):
        return SimpleUploadedFile(name, b'%PDF-1.4 fake pdf content', content_type='application/pdf')

    def _docx_file(self, name='notes.docx'):
        # DOCX is a zip container; PK header is enough for our signature check
        return SimpleUploadedFile(name, b'PK\x03\x04 fake docx content', content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')


class MeetingViewTests(MeetingBaseTestCase):
    def test_meeting_list_requires_login(self):
        response = self.client.get(reverse('meetings:meeting_list'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)

    def test_meeting_list_shows_only_own_org_meetings(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:meeting_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Weekly Sync')
        self.assertNotContains(response, 'Other Org Meeting')

    def test_meeting_list_search_and_filter(self):
        Meeting.objects.create(
            organization=self.org_a, title='Budget Review', description='',
            meeting_date='2026-12-10', start_time='14:00:00', status=Meeting.Status.COMPLETED,
            created_by=self.org_admin,
        )
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:meeting_list'), {'q': 'Budget'})
        self.assertContains(response, 'Budget Review')
        self.assertNotContains(response, 'Weekly Sync')

        response = self.client.get(reverse('meetings:meeting_list'), {'status': Meeting.Status.COMPLETED})
        self.assertContains(response, 'Budget Review')
        self.assertNotContains(response, 'Weekly Sync')

        response = self.client.get(reverse('meetings:meeting_list'), {'date_from': '2026-12-09'})
        self.assertContains(response, 'Budget Review')
        self.assertNotContains(response, 'Weekly Sync')

    def test_create_meeting(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse('meetings:meeting_create'), {
            'title': 'Planning',
            'description': 'Plan sprint',
            'meeting_date': '2026-12-20',
            'start_time': '09:30',
            'end_time': '10:30',
            'location': 'Meet',
            'status': Meeting.Status.SCHEDULED,
        })
        self.assertEqual(response.status_code, 302)
        meeting = Meeting.objects.get(title='Planning')
        self.assertEqual(meeting.organization, self.org_a)
        self.assertEqual(meeting.created_by, self.member)

    def test_meeting_detail_view(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:meeting_detail', args=[self.meeting_a.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Weekly Sync')
        self.assertContains(response, 'Zoom')

    def test_edit_meeting_as_manager(self):
        self.client.force_login(self.manager)
        response = self.client.post(reverse('meetings:meeting_edit', args=[self.meeting_a.pk]), {
            'title': 'Weekly Sync Updated',
            'description': 'Updated',
            'meeting_date': '2026-12-05',
            'start_time': '10:00',
            'end_time': '11:15',
            'location': 'Teams',
            'status': Meeting.Status.IN_PROGRESS,
        })
        self.assertRedirects(response, reverse('meetings:meeting_detail', args=[self.meeting_a.pk]))
        self.meeting_a.refresh_from_db()
        self.assertEqual(self.meeting_a.title, 'Weekly Sync Updated')
        self.assertEqual(self.meeting_a.status, Meeting.Status.IN_PROGRESS)

    def test_member_cannot_edit_others_meeting(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:meeting_edit', args=[self.meeting_a.pk]))
        self.assertEqual(response.status_code, 403)

    def test_creator_can_edit_own_meeting(self):
        own = Meeting.objects.create(
            organization=self.org_a, title='Mine', description='',
            meeting_date='2026-12-07', start_time='12:00:00', status=Meeting.Status.SCHEDULED,
            created_by=self.member,
        )
        self.client.force_login(self.member)
        response = self.client.post(reverse('meetings:meeting_edit', args=[own.pk]), {
            'title': 'Mine Updated',
            'description': '',
            'meeting_date': '2026-12-07',
            'start_time': '12:00',
            'end_time': '',
            'location': '',
            'status': Meeting.Status.SCHEDULED,
        })
        self.assertRedirects(response, reverse('meetings:meeting_detail', args=[own.pk]))
        own.refresh_from_db()
        self.assertEqual(own.title, 'Mine Updated')

    def test_delete_meeting(self):
        self.client.force_login(self.org_admin)
        response = self.client.post(reverse('meetings:meeting_delete', args=[self.meeting_a.pk]))
        self.assertRedirects(response, reverse('meetings:meeting_list'))
        self.assertFalse(Meeting.objects.filter(pk=self.meeting_a.pk).exists())

    def test_member_cannot_delete_meeting(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse('meetings:meeting_delete', args=[self.meeting_a.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Meeting.objects.filter(pk=self.meeting_a.pk).exists())


class MeetingIsolationTests(MeetingBaseTestCase):
    def test_cannot_view_other_org_meeting(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:meeting_detail', args=[self.meeting_b.pk]))
        self.assertEqual(response.status_code, 404)

    def test_cannot_edit_other_org_meeting(self):
        self.client.force_login(self.org_admin)
        response = self.client.post(reverse('meetings:meeting_edit', args=[self.meeting_b.pk]), {
            'title': 'Hack', 'description': '', 'meeting_date': '2026-12-06',
            'start_time': '09:00', 'end_time': '', 'location': '', 'status': Meeting.Status.SCHEDULED,
        })
        self.assertEqual(response.status_code, 404)
        self.meeting_b.refresh_from_db()
        self.assertEqual(self.meeting_b.title, 'Other Org Meeting')

    def test_cannot_download_other_org_file(self):
        f = MeetingFile.objects.create(
            meeting=self.meeting_b, organization=self.org_b, uploaded_by=self.other_user,
            file=self._txt_file('secret.txt', b'secret'), original_name='secret.txt',
            file_type=MeetingFile.FileType.TRANSCRIPT, content_type='text/plain', size_bytes=6,
        )
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:file_download', args=[self.meeting_b.pk, f.pk]))
        self.assertEqual(response.status_code, 404)

    def test_cannot_upload_to_other_org_meeting(self):
        self.client.force_login(self.org_admin)
        response = self.client.post(
            reverse('meetings:file_upload', args=[self.meeting_b.pk]),
            {'file_type': MeetingFile.FileType.TRANSCRIPT, 'file': self._txt_file()},
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(MeetingFile.objects.filter(meeting=self.meeting_b).exists())


class ParticipantTests(MeetingBaseTestCase):
    def test_add_participant(self):
        self.client.force_login(self.manager)
        response = self.client.post(reverse('meetings:participant_add', args=[self.meeting_a.pk]), {
            'name': 'Jane Doe',
            'email': 'jane@example.com',
            'role_title': 'Engineer',
        })
        self.assertRedirects(response, reverse('meetings:meeting_detail', args=[self.meeting_a.pk]))
        self.assertTrue(MeetingParticipant.objects.filter(meeting=self.meeting_a, email='jane@example.com').exists())

    def test_duplicate_participant_email_blocked(self):
        MeetingParticipant.objects.create(meeting=self.meeting_a, name='Jane', email='jane@example.com')
        self.client.force_login(self.manager)
        response = self.client.post(reverse('meetings:participant_add', args=[self.meeting_a.pk]), {
            'name': 'Jane Duplicate', 'email': 'jane@example.com', 'role_title': '',
        })
        self.assertRedirects(response, reverse('meetings:meeting_detail', args=[self.meeting_a.pk]))
        self.assertEqual(MeetingParticipant.objects.filter(meeting=self.meeting_a, email='jane@example.com').count(), 1)

    def test_remove_participant(self):
        p = MeetingParticipant.objects.create(meeting=self.meeting_a, name='Jane', email='jane@example.com')
        self.client.force_login(self.manager)
        response = self.client.post(reverse('meetings:participant_remove', args=[self.meeting_a.pk, p.pk]))
        self.assertRedirects(response, reverse('meetings:meeting_detail', args=[self.meeting_a.pk]))
        self.assertFalse(MeetingParticipant.objects.filter(pk=p.pk).exists())

    def test_member_cannot_manage_participants_for_others_meeting(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse('meetings:participant_add', args=[self.meeting_a.pk]), {
            'name': 'Jane', 'email': 'jane@example.com', 'role_title': '',
        })
        self.assertEqual(response.status_code, 403)


class FileUploadTests(MeetingBaseTestCase):
    def test_upload_audio_file(self):
        self.client.force_login(self.manager)
        response = self.client.post(reverse('meetings:file_upload', args=[self.meeting_a.pk]), {
            'file_type': MeetingFile.FileType.AUDIO,
            'file': self._audio_file(),
        })
        self.assertRedirects(response, reverse('meetings:meeting_detail', args=[self.meeting_a.pk]))
        f = MeetingFile.objects.get(meeting=self.meeting_a)
        self.assertEqual(f.file_type, MeetingFile.FileType.AUDIO)
        self.assertEqual(f.organization, self.org_a)
        self.assertEqual(f.uploaded_by, self.manager)
        self.assertTrue(f.file.name.startswith(f'meeting_files/{self.meeting_a.id}/'))

    def test_upload_transcript_txt_pdf_docx(self):
        self.client.force_login(self.manager)
        for uploaded in [self._txt_file(), self._pdf_file(), self._docx_file()]:
            response = self.client.post(reverse('meetings:file_upload', args=[self.meeting_a.pk]), {
                'file_type': MeetingFile.FileType.TRANSCRIPT,
                'file': uploaded,
            })
            self.assertEqual(response.status_code, 302)
        self.assertEqual(MeetingFile.objects.filter(meeting=self.meeting_a, file_type=MeetingFile.FileType.TRANSCRIPT).count(), 3)

    def test_invalid_file_extension_rejected(self):
        self.client.force_login(self.manager)
        bad = SimpleUploadedFile('malware.exe', b'MZ fake', content_type='application/octet-stream')
        response = self.client.post(reverse('meetings:file_upload', args=[self.meeting_a.pk]), {
            'file_type': MeetingFile.FileType.AUDIO,
            'file': bad,
        })
        self.assertRedirects(response, reverse('meetings:meeting_detail', args=[self.meeting_a.pk]))
        self.assertEqual(MeetingFile.objects.filter(meeting=self.meeting_a).count(), 0)

    def test_invalid_transcript_mime_rejected(self):
        self.client.force_login(self.manager)
        bad = SimpleUploadedFile('notes.pdf', b'not really a pdf', content_type='application/pdf')
        response = self.client.post(reverse('meetings:file_upload', args=[self.meeting_a.pk]), {
            'file_type': MeetingFile.FileType.TRANSCRIPT,
            'file': bad,
        })
        self.assertEqual(MeetingFile.objects.filter(meeting=self.meeting_a).count(), 0)

    @override_settings(MAX_AUDIO_UPLOAD_SIZE=10)
    def test_file_size_limit_enforced(self):
        self.client.force_login(self.manager)
        big = self._audio_file(name='big.mp3', size=100)
        response = self.client.post(reverse('meetings:file_upload', args=[self.meeting_a.pk]), {
            'file_type': MeetingFile.FileType.AUDIO,
            'file': big,
        })
        self.assertEqual(MeetingFile.objects.filter(meeting=self.meeting_a).count(), 0)

    def test_download_file_authorized(self):
        meeting_file = MeetingFile.objects.create(
            meeting=self.meeting_a, organization=self.org_a, uploaded_by=self.manager,
            file=self._txt_file('download.txt', b'download me'), original_name='download.txt',
            file_type=MeetingFile.FileType.TRANSCRIPT, content_type='text/plain', size_bytes=11,
        )
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:file_download', args=[self.meeting_a.pk, meeting_file.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get('Content-Disposition'), 'attachment; filename="download.txt"')

    def test_delete_file(self):
        meeting_file = MeetingFile.objects.create(
            meeting=self.meeting_a, organization=self.org_a, uploaded_by=self.manager,
            file=self._txt_file('todelete.txt', b'bye'), original_name='todelete.txt',
            file_type=MeetingFile.FileType.TRANSCRIPT, content_type='text/plain', size_bytes=3,
        )
        self.client.force_login(self.manager)
        response = self.client.post(reverse('meetings:file_delete', args=[self.meeting_a.pk, meeting_file.pk]))
        self.assertRedirects(response, reverse('meetings:meeting_detail', args=[self.meeting_a.pk]))
        self.assertFalse(MeetingFile.objects.filter(pk=meeting_file.pk).exists())


class MeetingApiTests(MeetingBaseTestCase):
    def test_api_requires_authentication(self):
        response = self.client.get(reverse('meetings:api_meeting_list_create'))
        self.assertEqual(response.status_code, 403)

    def test_api_meeting_list_scoped_to_org(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:api_meeting_list_create'))
        self.assertEqual(response.status_code, 200)
        titles = [item['title'] for item in response.json()['results']]
        self.assertIn('Weekly Sync', titles)
        self.assertNotIn('Other Org Meeting', titles)

    def test_api_create_meeting(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse('meetings:api_meeting_list_create'), {
            'title': 'API Meeting',
            'description': 'Created via API',
            'meeting_date': '2026-12-22',
            'start_time': '13:00:00',
            'end_time': '13:30:00',
            'location': 'Zoom',
            'status': Meeting.Status.SCHEDULED,
        })
        self.assertEqual(response.status_code, 201)
        meeting = Meeting.objects.get(title='API Meeting')
        self.assertEqual(meeting.organization, self.org_a)
        self.assertEqual(meeting.created_by, self.member)

    def test_api_meeting_detail_and_update_permission(self):
        self.client.force_login(self.member)
        detail = self.client.get(reverse('meetings:api_meeting_detail', args=[self.meeting_a.pk]))
        self.assertEqual(detail.status_code, 200)

        # member cannot update someone else's meeting
        patch = self.client.patch(
            reverse('meetings:api_meeting_detail', args=[self.meeting_a.pk]),
            data='{"title":"Nope"}',
            content_type='application/json',
        )
        self.assertEqual(patch.status_code, 403)

    def test_api_participant_add_and_duplicate_rejected(self):
        self.client.force_login(self.manager)
        url = reverse('meetings:api_participants', args=[self.meeting_a.pk])
        r1 = self.client.post(url, {'name': 'API Person', 'email': 'api@example.com', 'role_title': 'Dev'})
        self.assertEqual(r1.status_code, 201)
        r2 = self.client.post(url, {'name': 'API Person 2', 'email': 'api@example.com', 'role_title': ''})
        self.assertEqual(r2.status_code, 400)

    def test_api_file_upload_and_download(self):
        self.client.force_login(self.manager)
        upload_url = reverse('meetings:api_files', args=[self.meeting_a.pk])
        response = self.client.post(upload_url, {
            'file_type': MeetingFile.FileType.TRANSCRIPT,
            'file': self._txt_file('api.txt', b'api content'),
        })
        self.assertEqual(response.status_code, 201)
        file_id = response.json()['id']

        self.client.force_login(self.member)
        download = self.client.get(reverse('meetings:api_file_download', args=[self.meeting_a.pk, file_id]))
        self.assertEqual(download.status_code, 200)

    def test_api_cannot_access_other_org_meeting(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse('meetings:api_meeting_detail', args=[self.meeting_b.pk]))
        self.assertEqual(response.status_code, 404)
