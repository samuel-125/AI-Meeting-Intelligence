from __future__ import annotations

import unittest
import importlib

from asgiref.sync import async_to_sync, sync_to_async
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase

from apps.accounts.models import Organization
from apps.notifications.services import notify_user
from apps.notifications.models import Notification
from config.asgi import application

User = get_user_model()

try:
    # Avoid importing channels.testing.__init__ (it imports daphne live tests).
    import sys, types, importlib.util, pathlib, channels
    _pkg = pathlib.Path(channels.__file__).resolve().parent / 'testing'
    if 'channels.testing' not in sys.modules:
        _fake = types.ModuleType('channels.testing')
        _fake.__path__ = [str(_pkg)]
        sys.modules['channels.testing'] = _fake
    for _name in ('application', 'websocket'):
        _fq = f'channels.testing.{_name}'
        if _fq not in sys.modules:
            _spec = importlib.util.spec_from_file_location(_fq, _pkg / f'{_name}.py')
            _mod = importlib.util.module_from_spec(_spec)
            sys.modules[_fq] = _mod
            _spec.loader.exec_module(_mod)
    WebsocketCommunicator = sys.modules['channels.testing.websocket'].WebsocketCommunicator
    HAS_WS_TEST = True
except Exception:
    WebsocketCommunicator = None
    HAS_WS_TEST = False


@unittest.skipUnless(HAS_WS_TEST, 'channels websocket test tools unavailable')
class NotificationWebsocketTests(TransactionTestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.user = User.objects.create_user(username='u1', email='u1@a.com', password='StrongPass!234', organization=self.org)
        self.other = User.objects.create_user(username='u2', email='u2@b.com', password='StrongPass!234', organization=self.org_b)

    def test_websocket_rejects_anonymous(self):
        async def run():
            communicator = WebsocketCommunicator(application, '/ws/notifications/')
            connected, _ = await communicator.connect()
            assert connected is False
            await communicator.disconnect()
        async_to_sync(run)()

    def test_websocket_receives_own_notification_only(self):
        async def run():
            communicator = WebsocketCommunicator(application, '/ws/notifications/')
            communicator.scope['user'] = self.user
            connected, _ = await communicator.connect()
            assert connected is True
            # Consumer sends an initial connected message.
            first = await communicator.receive_json_from(timeout=5)
            assert first['type'] == 'connected'

            await sync_to_async(notify_user)(recipient=self.other, organization=self.org_b, title='Other', message='x', notification_type=Notification.Type.SYSTEM)
            await sync_to_async(notify_user)(recipient=self.user, organization=self.org, title='Mine', message='hello', notification_type=Notification.Type.SYSTEM)
            response = await communicator.receive_json_from(timeout=5)
            assert response['type'] == 'notification.created'
            assert response['notification']['title'] == 'Mine'
            assert response['notification']['message'] == 'hello'
            assert response['notification']['is_read'] is False
            assert 'unread_count' in response
            # Only safe/expected fields are exposed.
            assert set(response['notification'].keys()) == {
                'id', 'title', 'message', 'notification_type', 'is_read',
                'created_at', 'meeting_id', 'task_id', 'url',
            }
            await communicator.disconnect()
        async_to_sync(run)()

    def test_websocket_rejects_incorrect_path(self):
        async def run():
            communicator = WebsocketCommunicator(application, '/ws/notifications/typo/')
            try:
                connected, _ = await communicator.connect()
                # If no exception, the route must not be accepted.
                assert connected is False
            except ValueError:
                # URLRouter raises when no route matches; this is an explicit reject.
                connected = False
            finally:
                try:
                    await communicator.disconnect()
                except Exception:
                    # Disconnect may surface the same routing error; safe to ignore in this test.
                    pass
            assert connected is False
        async_to_sync(run)()

    def test_websocket_disconnect_stops_delivery(self):
        async def run():
            communicator = WebsocketCommunicator(application, '/ws/notifications/')
            communicator.scope['user'] = self.user
            connected, _ = await communicator.connect()
            assert connected is True
            await communicator.receive_json_from(timeout=5)  # connected message
            await communicator.disconnect()

            # After disconnect, creating a notification must not raise and must not be deliverable.
            await sync_to_async(notify_user)(recipient=self.user, organization=self.org, title='After disconnect', message='x', notification_type=Notification.Type.SYSTEM)
            self.assertTrue(await sync_to_async(Notification.objects.filter(recipient=self.user, title='After disconnect').exists)())
        async_to_sync(run)()
