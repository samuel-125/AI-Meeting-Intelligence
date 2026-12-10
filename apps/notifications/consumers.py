from __future__ import annotations

import json

from channels.generic.websocket import AsyncJsonWebsocketConsumer


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get('user')
        if not user or user.is_anonymous:
            await self.close(code=4401)
            return
        self.group_name = f'user_notifications_{user.id}'
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send_json({'type': 'connected', 'unread_count': None})

    async def disconnect(self, close_code):
        group = getattr(self, 'group_name', None)
        if group:
            await self.channel_layer.group_discard(group, self.channel_name)

    async def receive_json(self, content, **kwargs):
        # No client-to-server actions required; ignore safely.
        if content.get('type') == 'ping':
            await self.send_json({'type': 'pong'})

    async def notification_created(self, event):
        # Only forward safe fields
        await self.send_json({
            'type': 'notification.created',
            'notification': {
                'id': event.get('id'),
                'title': event.get('title', ''),
                'message': event.get('message', ''),
                'notification_type': event.get('notification_type', ''),
                'is_read': False,
                'created_at': event.get('created_at'),
                'meeting_id': event.get('meeting_id'),
                'task_id': event.get('task_id'),
                'url': event.get('url', ''),
            },
            'unread_count': event.get('unread_count'),
        })
