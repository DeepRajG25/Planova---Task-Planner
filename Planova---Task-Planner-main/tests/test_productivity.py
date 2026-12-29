import unittest
from datetime import datetime, timedelta

from backend import create_app, db
from backend.models import Task, User


class ProductivityTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:'})
        self.client = self.app.test_client()
        self.today = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
        with self.app.app_context():
            db.create_all()
            user = User(username='chart', email='chart@example.com', password_hash='unused')
            other = User(username='other', email='other@example.com', password_hash='unused')
            db.session.add_all([user, other])
            db.session.flush()
            self.user_id = user.id
            for day, owner in [(0, user), (6, user), (7, user), (13, user), (20, user), (0, other)]:
                db.session.add(Task(user_id=owner.id, title=f'Task {day}', status='Completed',
                                    completed_at=self.today - timedelta(days=day)))
            db.session.add(Task(user_id=user.id, title='Undated', status='Completed'))
            db.session.add(Task(user_id=user.id, title='Pending', status='Pending'))
            db.session.commit()
        with self.client.session_transaction() as session:
            session['user_id'] = self.user_id

    def get_range(self, query=''):
        response = self.client.get('/summary' + query)
        self.assertEqual(response.status_code, 200)
        return response.get_json()['productivity']

    def test_week_and_previous_week(self):
        data = self.get_range()
        self.assertEqual((data['total'], data['previous_total'], data['undated']), (2, 2, 1))
        self.assertEqual([bucket['count'] for bucket in data['buckets']], [1, 0, 0, 0, 0, 0, 1])

    def test_long_ranges(self):
        for days, groups in [(30, 5), (90, 13)]:
            data = self.get_range(f'?range={days}')
            self.assertEqual((data['total'], data['previous_total'], len(data['buckets'])), (5, 0, groups))
            self.assertEqual(sum(bucket['count'] for bucket in data['buckets']), 5)

    def test_demo_data_is_chart_only_and_reversible(self):
        demo_summary = self.client.get('/summary?range=7&demo=1').get_json()
        demo = demo_summary['productivity']
        self.assertTrue(demo['demo'])
        self.assertEqual((demo['total'], demo['previous_total']), (18, 10))
        self.assertIn(0, [bucket['count'] for bucket in demo['buckets']])
        real_summary = self.client.get('/summary').get_json()
        self.assertEqual(real_summary['total_tasks'], demo_summary['total_tasks'])
        self.assertEqual(real_summary['completed_tasks'], demo_summary['completed_tasks'])
        self.assertFalse(real_summary['productivity']['demo'])
        self.assertEqual(real_summary['productivity']['total'], 2)
        for days in (30, 90):
            chart = self.get_range(f'?range={days}&demo=1')
            self.assertGreater(chart['total'], 18)
            self.assertGreater(chart['previous_total'], 0)

    def test_custom_empty_range_and_validation(self):
        start = (self.today - timedelta(days=40)).date().isoformat()
        end = (self.today - timedelta(days=35)).date().isoformat()
        data = self.get_range(f'?range=custom&start={start}&end={end}')
        self.assertEqual((data['total'], data['previous_total']), (0, 0))
        self.assertTrue(all(bucket['count'] == 0 for bucket in data['buckets']))
        for query in ['?range=bad', '?range=custom', f'?range=custom&start={end}&end={start}',
                      '?range=custom&start=0001-01-01&end=0001-01-01']:
            self.assertEqual(self.client.get('/summary' + query).status_code, 400)
