import os
import tempfile
import unittest
from datetime import datetime, timedelta

from backend import create_app, db
from backend.models import Notification, User
from backend.services.notification_service import (
    notify_connection_request_accepted,
    notify_connection_request_cancelled,
    notify_connection_request_declined,
    notify_connection_request_received,
    notify_new_connection,
    run_scheduled_notification_sync,
)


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

    def test_task_completion_weekly_milestones_recurring_and_preferences(self):
        self.register_and_login(username='mileuser', email='mile@example.com')

        # Undated task must NOT trigger overdue notifications
        self.client.post('/api/tasks/', json={'title': 'Undated Task', 'priority': 'Critical', 'deadline': None})
        self.assertEqual(self.client.get('/api/notifications/').get_json()['unread_count'], 0)

        # Complete 5 tasks -> verifies task completion notifications, milestone 1, milestone 5, and weekly milestone
        for i in range(1, 6):
            created = self.client.post('/api/tasks/', json={'title': f'Sprint Task {i}', 'priority': 'High'}).get_json()
            self.client.patch(f"/api/tasks/{created['id']}", json={'status': 'Completed'})

        items = self.client.get('/api/notifications/?limit=30').get_json()['notifications']
        titles = [n['title'] for n in items]
        self.assertTrue(any('Milestone Reached: 1 Completed' in t for t in titles))
        self.assertTrue(any('Task Completed: Sprint Task 2' in t for t in titles))
        self.assertTrue(any('Task Completed: Sprint Task 5' in t for t in titles))
        self.assertTrue(any('Milestone Reached: 5 Completed' in t for t in titles))
        self.assertTrue(any('Weekly Milestone: 5 Tasks Completed This Week' in t for t in titles))

        # Recurring task notification: create recurring task due within 24h -> deadline reminder includes Recurring context
        now_dt = datetime.now()
        due_soon_dt = (now_dt + timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M:%S')
        self.client.post('/api/tasks/', json={
            'title': 'Daily Medication',
            'deadline': due_soon_dt,
            'recurrence_rule': 'daily',
        })
        after_rec = self.client.get('/api/notifications/?limit=30').get_json()['notifications']
        rec_notif = next(n for n in after_rec if 'Daily Medication' in n['title'])
        self.assertIn('Recurring (Daily)', rec_notif['description'])

        # Preferences: disable task_completions and overdue_alerts -> persists and suppresses disabled categories
        pref_resp = self.client.patch('/api/notifications/preferences', json={
            'task_completions': False,
            'overdue_alerts': False,
        })
        self.assertEqual(pref_resp.status_code, 200)
        self.assertFalse(pref_resp.get_json()['task_completions'])
        self.assertFalse(pref_resp.get_json()['overdue_alerts'])

        t_sup = self.client.post('/api/tasks/', json={
            'title': 'Suppressed Completion Alert',
            'deadline': (now_dt - timedelta(days=2)).strftime('%Y-%m-%d'),
        }).get_json()
        # Overdue suppressed when syncing
        over_titles = [n['title'] for n in self.client.get('/api/notifications/?limit=30').get_json()['notifications']]
        self.assertFalse(any('Suppressed Completion Alert' in t for t in over_titles))
        # Task completion suppressed when completed
        self.client.patch(f"/api/tasks/{t_sup['id']}", json={'status': 'Completed'})
        comp_titles = [n['title'] for n in self.client.get('/api/notifications/?limit=30').get_json()['notifications']]
        self.assertFalse(any('Suppressed Completion Alert' in t for t in comp_titles))

    def test_connection_notifications_cron_sync_and_cli(self):
        self.register_and_login(username='alice', email='alice@example.com')
        self.client.get('/api/auth/logout')
        self.register_and_login(username='bob', email='bob@example.com')

        with self.app.app_context():
            alice = User.query.filter_by(username='alice').first()
            bob = User.query.filter_by(username='bob').first()
            alice_id, bob_id = alice.id, bob.id

            # Generate all connection notification types with dedupe checks
            n1 = notify_connection_request_received(alice_id, bob_id, 'Bob', request_id=101)
            dup = notify_connection_request_received(alice_id, bob_id, 'Bob', request_id=101)
            self.assertIsNotNone(n1)
            self.assertIsNone(dup)

            notify_connection_request_accepted(bob_id, alice_id, 'Alice', request_id=101)
            notify_new_connection(bob_id, alice_id, 'Alice', connection_id=55)
            notify_connection_request_declined(bob_id, alice_id, 'Alice', request_id=102)
            notify_connection_request_cancelled(alice_id, bob_id, 'Bob', request_id=103)

        # Bob sees only his connection notifications (isolated from Alice's)
        bob_notifs = self.client.get('/api/notifications/').get_json()['notifications']
        bob_titles = [n['title'] for n in bob_notifs]
        self.assertEqual(len(bob_titles), 3)
        self.assertTrue(all(n['category'] == 'connection' for n in bob_notifs))
        self.assertTrue(any('Accepted Your Connection Request' in t for t in bob_titles))
        self.assertTrue(any('Connected with Alice' in t for t in bob_titles))
        self.assertTrue(any('Connection Request Declined' in t for t in bob_titles))

        # Disable connections preference -> suppresses new connection notifications
        self.client.patch('/api/notifications/preferences', json={'connections': False})
        with self.app.app_context():
            self.assertIsNone(notify_new_connection(bob_id, 999, 'Charlie', connection_id=99))

        # Background scheduled sync & cron endpoint authorization
        self.assertEqual(self.client.get('/api/notifications/cron').status_code, 403)
        with self.app.app_context():
            summary = run_scheduled_notification_sync()
            self.assertEqual(summary['users_synced'], 2)

        prev_cron = os.environ.get('CRON_SECRET')
        os.environ['CRON_SECRET'] = 'test-cron-secret'
        try:
            self.client.get('/api/auth/logout')
            self.assertEqual(self.client.get('/api/notifications/cron').status_code, 401)
            cron_ok = self.client.get('/api/notifications/cron', headers={'Authorization': 'Bearer test-cron-secret'})
            self.assertEqual(cron_ok.status_code, 200)
            self.assertEqual(cron_ok.get_json()['users_synced'], 2)
        finally:
            if prev_cron is None:
                os.environ.pop('CRON_SECRET', None)
            else:
                os.environ['CRON_SECRET'] = prev_cron

        # CLI sync-notifications command runs cleanly
        runner = self.app.test_cli_runner()
        cli_res = runner.invoke(args=['sync-notifications'])
        self.assertEqual(cli_res.exit_code, 0)
        self.assertIn('Synced 2 users', cli_res.output)


if __name__ == '__main__':
    unittest.main()
