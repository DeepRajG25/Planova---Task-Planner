import os
import tempfile
import unittest
from datetime import timedelta

from backend import create_app, db
from backend.models import Notification, NotificationBroadcast, User, utcnow_naive
from backend.services.broadcast_service import dispatch_due_broadcasts


class BroadcastNotificationTestCase(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix='.db')
        self.app = create_app({
            'TESTING': True,
            'SQLALCHEMY_DATABASE_URI': f'sqlite:///{self.db_path}',
        })
        with self.app.app_context():
            db.drop_all()
            db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def _register(self, username, email, is_admin=False):
        self.client.post('/api/auth/register', json={
            'full_name': username.title(),
            'username': username,
            'email': email,
            'password': 'secret',
        })
        with self.app.app_context():
            u = User.query.filter_by(username=username).one()
            if is_admin:
                u.is_admin = True
                db.session.commit()
            return u.id

    def _login(self, username):
        return self.client.post('/api/auth/login', json={'username': username, 'password': 'secret'})

    def test_send_broadcast_multiple_users_read_count_and_security(self):
        self._register('super', 'super@example.com', is_admin=True)
        u1 = self._register('alice', 'alice@example.com')
        self._register('bob', 'bob@example.com')

        # Ordinary user blocked
        self._login('alice')
        self.assertEqual(self.client.get('/api/admin/notifications/broadcasts').status_code, 403)
        self.assertEqual(
            self.client.post('/api/admin/notifications/broadcasts', json={'title': 'X', 'message': 'Y'}).status_code,
            403,
        )
        self.client.get('/api/auth/logout')

        # Super Admin rejected on javascript: URL
        self._login('super')
        bad_url = self.client.post('/api/admin/notifications/broadcasts', json={
            'title': 'Bad',
            'message': 'Nope',
            'action_url': 'javascript:alert(1)',
        })
        self.assertEqual(bad_url.status_code, 400)

        # Send to all 3 users
        sent = self.client.post('/api/admin/notifications/broadcasts', json={
            'title': 'Planned Downtime',
            'message': 'Maintenance at 02:00 UTC.',
            'notification_type': 'Maintenance',
            'priority': 'High',
            'audience_type': 'all',
            'action_url': '/scheduler',
        })
        self.assertEqual(sent.status_code, 201)
        bc = sent.get_json()
        self.assertEqual(bc['status'], 'Sent')
        self.assertEqual(bc['recipient_count'], 3)
        self.assertEqual(bc['read_count'], 0)

        # Alice reads it through existing notification bell API
        self.client.get('/api/auth/logout')
        self._login('alice')
        bell = self.client.get('/api/notifications/').get_json()
        matching = [n for n in bell['notifications'] if n['category'] == 'announcement']
        self.assertEqual(len(matching), 1)
        self.client.post(f"/api/notifications/{matching[0]['id']}/read")

        # Verify live read count updated to 1
        self.client.get('/api/auth/logout')
        self._login('super')
        detail = self.client.get(f"/api/admin/notifications/broadcasts/{bc['id']}").get_json()
        self.assertEqual(detail['read_count'], 1)

        # Empty audience handled cleanly
        empty_bc = self.client.post('/api/admin/notifications/broadcasts', json={
            'title': 'Empty Test',
            'message': 'No users selected.',
            'audience_type': 'selected',
            'target_user_ids': [99999],
        })
        self.assertEqual(empty_bc.status_code, 201)
        self.assertEqual(empty_bc.get_json()['status'], 'Empty')
        self.assertEqual(empty_bc.get_json()['recipient_count'], 0)

    def test_scheduled_broadcast_dispatch_dedupe_and_cancel(self):
        self._register('super', 'super@example.com', is_admin=True)
        self._register('alice', 'alice@example.com')
        self._login('super')

        future = (utcnow_naive() + timedelta(hours=2)).isoformat()
        sched = self.client.post('/api/admin/notifications/broadcasts', json={
            'title': 'Upcoming Feature',
            'message': 'Check it out soon.',
            'audience_type': 'all',
            'scheduled_at': future,
        })
        self.assertEqual(sched.status_code, 201)
        bid = sched.get_json()['id']
        self.assertEqual(sched.get_json()['status'], 'Scheduled')

        # Simulate time passing -> dispatch delivers exactly once
        with self.app.app_context():
            b = db.session.get(NotificationBroadcast, bid)
            b.scheduled_at = utcnow_naive() - timedelta(minutes=1)
            db.session.commit()
            first = dispatch_due_broadcasts()
            second = dispatch_due_broadcasts()
            self.assertEqual(first, 2)
            self.assertEqual(second, 0)
            self.assertEqual(Notification.query.filter(Notification.dedupe_key.like(f'broadcast-{bid}-u%')).count(), 2)

        # Cancel a separate scheduled broadcast
        sched2 = self.client.post('/api/admin/notifications/broadcasts', json={
            'title': 'Cancel Me',
            'message': 'Not sending.',
            'audience_type': 'all',
            'scheduled_at': future,
        }).get_json()
        cancelled = self.client.post(f"/api/admin/notifications/broadcasts/{sched2['id']}/cancel")
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.get_json()['status'], 'Cancelled')


if __name__ == '__main__':
    unittest.main()
