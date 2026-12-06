import os
import tempfile
import unittest
from datetime import timedelta

from backend import create_app, db
from backend.models import Feedback, User, utcnow_naive


class AdminAnalyticsTestCase(unittest.TestCase):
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

    def create_user(self, full_name, username, email, password='secret', is_admin=False):
        self.client.post('/api/auth/register', json={
            'full_name': full_name,
            'username': username,
            'email': email,
            'password': password,
        })
        if is_admin:
            with self.app.app_context():
                u = User.query.filter_by(username=username).first()
                u.is_admin = True
                db.session.commit()

    def login(self, username, password='secret'):
        resp = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(resp.status_code, 200)

    def test_14_normal_user_cannot_access_admin_analytics(self):
        # Unauthenticated -> 401 on API, redirect on HTML
        self.assertEqual(self.client.get('/api/admin/feedback/analytics').status_code, 401)
        self.assertEqual(self.client.get('/admin/feedback').status_code, 302)

        # Authenticated non-admin -> 403 Forbidden
        self.create_user('Regular User', 'regular', 'regular@example.com', is_admin=False)
        self.login('regular')
        self.assertEqual(self.client.get('/api/admin/feedback/analytics').status_code, 403)
        self.assertEqual(self.client.get('/admin/feedback').status_code, 403)

    def test_15_empty_analytics_dataset_handled_cleanly(self):
        self.create_user('Admin User', 'admin', 'admin@example.com', is_admin=True)
        self.login('admin')

        resp = self.client.get('/api/admin/feedback/analytics')
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data['summary'], {
            'total_responses': 0,
            'overall_avg': 0.0,
            'ease_of_use_avg': 0.0,
            'features_avg': 0.0,
            'performance_avg': 0.0,
        })
        self.assertEqual(data['star_distribution'], {'1': 0, '2': 0, '3': 0, '4': 0, '5': 0})
        self.assertEqual(data['most_appreciated_features'], [])
        self.assertEqual(data['most_requested_improvements'], [])
        self.assertEqual(data['trends']['labels'], [])
        self.assertEqual(data['recent_feedback'], [])

    def test_16_17_18_dynamic_averages_distributions_trends_and_anonymity(self):
        self.create_user('Admin User', 'admin', 'admin@example.com', is_admin=True)
        self.create_user('Jane Doe', 'janedoe', 'jane@example.com', is_admin=False)

        # Submit two non-anonymous and one anonymous feedback via API
        self.login('janedoe')
        self.client.post('/api/feedback/', json={
            'overall_rating': 5,
            'ease_of_use_rating': 4,
            'features_rating': 5,
            'performance_rating': 3,
            'liked_features': ["Dashboard & Today's Focus", 'Priority System (P1–P4)'],
            'improvement_areas': ['Mobile Experience'],
            'suggestions': 'Great task prioritization!',
            'recommendation': 'Yes',
            'is_anonymous': False,
        })
        self.client.post('/api/feedback/', json={
            'overall_rating': 3,
            'ease_of_use_rating': 2,
            'features_rating': 4,
            'performance_rating': 5,
            'liked_features': ["Dashboard & Today's Focus"],
            'improvement_areas': ['Mobile Experience', 'Notifications & Reminders'],
            'suggestions': 'Secret anonymous review',
            'recommendation': 'Maybe',
            'is_anonymous': True,
        })

        # Add an older entry directly to test multi-day trend grouping
        with self.app.app_context():
            older_day = utcnow_naive() - timedelta(days=3)
            fb_old = Feedback(
                user_id=None,
                is_anonymous=True,
                overall_rating=4,
                ease_of_use_rating=3,
                features_rating=3,
                performance_rating=4,
                liked_features='["Calendar & Deadline Sync"]',
                improvement_areas='["Notifications & Reminders"]',
                suggestions='Earlier day comment',
                recommendation='Yes',
                created_at=older_day,
            )
            db.session.add(fb_old)
            db.session.commit()

        # Login as admin and verify analytics
        self.client.get('/api/auth/logout')
        self.login('admin')
        page_resp = self.client.get('/admin/feedback')
        self.assertEqual(page_resp.status_code, 200)

        data = self.client.get('/api/admin/feedback/analytics?granularity=day&page=1&per_page=2').get_json()

        # Verify known averages:
        # overall: (5 + 3 + 4) / 3 = 4.0
        # ease_of_use: (4 + 2 + 3) / 3 = 3.0
        # features: (5 + 4 + 3) / 3 = 4.0
        # performance: (3 + 5 + 4) / 3 = 4.0
        self.assertEqual(data['summary']['total_responses'], 3)
        self.assertEqual(data['summary']['overall_avg'], 4.0)
        self.assertEqual(data['summary']['ease_of_use_avg'], 3.0)
        self.assertEqual(data['summary']['features_avg'], 4.0)
        self.assertEqual(data['summary']['performance_avg'], 4.0)

        # Verify star distribution
        self.assertEqual(data['star_distribution'], {'1': 0, '2': 0, '3': 1, '4': 1, '5': 1})

        # Verify most appreciated & requested improvements aggregation
        self.assertEqual(data['most_appreciated_features'][0], {'label': "Dashboard & Today's Focus", 'count': 2})
        top_imps = {item['label']: item['count'] for item in data['most_requested_improvements']}
        self.assertEqual(top_imps['Mobile Experience'], 2)
        self.assertEqual(top_imps['Notifications & Reminders'], 2)

        # Verify trends over time (2 distinct dates)
        self.assertEqual(len(data['trends']['labels']), 2)
        self.assertEqual(sum(data['trends']['counts']), 3)

        # Verify pagination & anonymity protection
        self.assertEqual(data['pagination']['total_pages'], 2)
        self.assertEqual(len(data['recent_feedback']), 2)
        anon_item = next(i for i in data['recent_feedback'] if i['suggestions'] == 'Secret anonymous review')
        self.assertEqual(anon_item['author'], 'Anonymous')
        self.assertNotIn('user_id', anon_item)
        self.assertNotIn('email', anon_item)
        self.assertNotIn('janedoe', str(anon_item).lower())
        self.assertNotIn('jane@example.com', str(anon_item).lower())

        named_item = next(i for i in data['recent_feedback'] if i['suggestions'] == 'Great task prioritization!')
        self.assertEqual(named_item['author'], 'Jane Doe')
        self.assertNotIn('jane@example.com', str(named_item).lower())


if __name__ == '__main__':
    unittest.main()
