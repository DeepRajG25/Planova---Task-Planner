import os
import tempfile
import unittest
from datetime import datetime, timedelta

from backend import create_app, db
from backend.models import Notification


class NotificationTestCase(unittest.TestCase):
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

    def register_and_login(self, username='alice', email='alice@example.com', password='secret'):
        self.client.post('/api/auth/register', json={
            'full_name': username.title(),
            'username': username,
            'email': email,
            'password': password,
        })
        self.client.post('/api/auth/login', json={'username': username, 'password': password})

    def test_unauthenticated_notification_endpoints_return_401(self):
        self.assertEqual(self.client.get('/api/notifications/').status_code, 401)
        self.assertEqual(self.client.patch('/api/notifications/1/read').status_code, 401)
        self.assertEqual(self.client.post('/api/notifications/mark-all-read').status_code, 401)

    def test_empty_notifications_then_real_deadline_and_milestone_events(self):
        self.register_and_login()

        # Empty state when user has no tasks/events
        empty_resp = self.client.get('/api/notifications/')
        self.assertEqual(empty_resp.status_code, 200)
        empty_data = empty_resp.get_json()
        self.assertEqual(empty_data['unread_count'], 0)
        self.assertEqual(empty_data['notifications'], [])

        # Create an overdue task and a due-soon task
        yesterday = (datetime.now() - timedelta(days=1)).date().isoformat()
        today = datetime.now().date().isoformat()
        t1 = self.client.post('/api/tasks/', json={
            'title': 'Overdue Audit',
            'priority': 'Critical',
            'deadline': yesterday,
        }).get_json()
        self.client.post('/api/tasks/', json={
            'title': 'Due Today Item',
            'priority': 'High',
            'deadline': today,
        })

        # Fetching notifications generates real deadline alerts without duplicates
        first_poll = self.client.get('/api/notifications/').get_json()
        self.assertEqual(first_poll['unread_count'], 2)
        titles = [n['title'] for n in first_poll['notifications']]
        self.assertTrue(any('Overdue Audit' in t for t in titles))
        self.assertTrue(any('Due Today Item' in t for t in titles))

        # Second poll must NOT create duplicate notifications
        second_poll = self.client.get('/api/notifications/').get_json()
        self.assertEqual(second_poll['unread_count'], 2)
        self.assertEqual(len(second_poll['notifications']), 2)

        # Completing a task creates a real completion milestone notification
        self.client.patch(f"/api/tasks/{t1['id']}", json={'status': 'Completed'})
        after_complete = self.client.get('/api/notifications/').get_json()
        self.assertEqual(after_complete['unread_count'], 3)
        self.assertTrue(any('Milestone Reached: 1 Completed' in n['title'] for n in after_complete['notifications']))

    def test_mark_single_read_mark_all_read_and_user_isolation(self):
        self.register_and_login(username='usera', email='usera@example.com')
        yesterday = (datetime.now() - timedelta(days=1)).date().isoformat()
        self.client.post('/api/tasks/', json={'title': 'Task 1', 'deadline': yesterday})
        self.client.post('/api/tasks/', json={'title': 'Task 2', 'deadline': yesterday})

        data = self.client.get('/api/notifications/').get_json()
        self.assertEqual(data['unread_count'], 2)
        first_id = data['notifications'][0]['id']
        second_id = data['notifications'][1]['id']

        # Mark first as read
        r1 = self.client.patch(f'/api/notifications/{first_id}/read')
        self.assertEqual(r1.status_code, 200)
        self.assertTrue(r1.get_json()['notification']['read'])
        self.assertEqual(r1.get_json()['unread_count'], 1)

        # User B cannot view or mark User A's notification
        self.client.get('/api/auth/logout')
        self.register_and_login(username='userb', email='userb@example.com')
        self.assertEqual(self.client.get('/api/notifications/').get_json()['notifications'], [])
        self.assertEqual(self.client.patch(f'/api/notifications/{second_id}/read').status_code, 404)

        # Switch back to User A and mark all as read
        self.client.get('/api/auth/logout')
        self.client.post('/api/auth/login', json={'username': 'usera', 'password': 'secret'})
        mark_all = self.client.post('/api/notifications/mark-all-read')
        self.assertEqual(mark_all.status_code, 200)
        self.assertEqual(mark_all.get_json()['unread_count'], 0)

        with self.app.app_context():
            unread_in_db = Notification.query.filter_by(read=False).count()
            self.assertEqual(unread_in_db, 0)


if __name__ == '__main__':
    unittest.main()
