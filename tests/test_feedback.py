import os
import tempfile
import unittest

from backend import create_app, db
from backend.models import Feedback, User


class FeedbackTestCase(unittest.TestCase):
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

    def register_and_login(self, username='tester', email='tester@example.com', password='secret'):
        self.client.post('/api/auth/register', json={
            'full_name': 'Test User',
            'username': username,
            'email': email,
            'password': password,
        })
        self.client.post('/api/auth/login', json={'username': username, 'password': password})

    def valid_payload(self, **overrides):
        base = {
            'overall_rating': 5,
            'ease_of_use_rating': 4,
            'features_rating': 5,
            'performance_rating': 4,
            'liked_features': ["Dashboard & Today's Focus", 'Priority System (P1–P4)'],
            'improvement_areas': ['Mobile Experience'],
            'suggestions': 'Add keyboard shortcuts for quick task entry.',
            'recommendation': 'Yes',
            'is_anonymous': False,
        }
        base.update(overrides)
        return base

    def test_1_submit_feedback_with_all_valid_ratings(self):
        self.register_and_login()
        resp = self.client.post('/api/feedback/', json=self.valid_payload())
        self.assertEqual(resp.status_code, 201)
        body = resp.get_json()['feedback']
        self.assertEqual(body['overall_rating'], 5)
        self.assertEqual(body['ease_of_use_rating'], 4)
        self.assertEqual(body['features_rating'], 5)
        self.assertEqual(body['performance_rating'], 4)

    def test_2_missing_overall_experience_rating(self):
        self.register_and_login()
        payload = self.valid_payload()
        del payload['overall_rating']
        resp = self.client.post('/api/feedback/', json=payload)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Overall Experience', resp.get_json()['error'])

    def test_3_missing_ease_of_use_rating(self):
        self.register_and_login()
        payload = self.valid_payload()
        del payload['ease_of_use_rating']
        resp = self.client.post('/api/feedback/', json=payload)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Ease of Use', resp.get_json()['error'])

    def test_4_missing_features_rating(self):
        self.register_and_login()
        payload = self.valid_payload()
        del payload['features_rating']
        resp = self.client.post('/api/feedback/', json=payload)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Features', resp.get_json()['error'])

    def test_5_missing_performance_rating(self):
        self.register_and_login()
        payload = self.valid_payload()
        del payload['performance_rating']
        resp = self.client.post('/api/feedback/', json=payload)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Performance', resp.get_json()['error'])

    def test_6_invalid_star_values_zero_and_six(self):
        self.register_and_login()
        for field in ('overall_rating', 'ease_of_use_rating', 'features_rating', 'performance_rating'):
            for invalid in (0, 6, -1, 'abc', True):
                resp = self.client.post('/api/feedback/', json=self.valid_payload(**{field: invalid}))
                self.assertEqual(resp.status_code, 400, f'Expected 400 for {field}={invalid}')

    def test_7_and_8_anonymous_vs_non_anonymous_feedback(self):
        self.register_and_login(username='alice', email='alice@example.com')

        anon_resp = self.client.post('/api/feedback/', json=self.valid_payload(
            is_anonymous=True,
            suggestions='Anonymous insight',
        ))
        self.assertEqual(anon_resp.status_code, 201)

        named_resp = self.client.post('/api/feedback/', json=self.valid_payload(
            is_anonymous=False,
            suggestions='Named insight',
        ))
        self.assertEqual(named_resp.status_code, 201)

        with self.app.app_context():
            alice = User.query.filter_by(username='alice').first()
            anon_row = Feedback.query.filter_by(suggestions='Anonymous insight').first()
            named_row = Feedback.query.filter_by(suggestions='Named insight').first()
            self.assertIsNone(anon_row.user_id)
            self.assertTrue(anon_row.is_anonymous)
            self.assertEqual(named_row.user_id, alice.id)
            self.assertFalse(named_row.is_anonymous)

    def test_9_10_11_12_multiselect_suggestions_and_recommendations(self):
        self.register_and_login()
        liked = ["Dashboard & Today's Focus", 'Calendar & Deadline Sync', 'Other']
        improvements = ['Notifications & Reminders', 'Speed & Performance', 'Other']

        for idx, rec in enumerate(('Yes', 'Maybe', 'No')):
            resp = self.client.post('/api/feedback/', json=self.valid_payload(
                liked_features=liked,
                liked_other='Custom dark mode',
                improvement_areas=improvements,
                improvement_other='Recurring tasks',
                suggestions=f'Suggestion text #{idx}',
                recommendation=rec,
            ))
            self.assertEqual(resp.status_code, 201)
            data = resp.get_json()['feedback']
            self.assertEqual(data['liked_features'], liked)
            self.assertEqual(data['improvement_areas'], improvements)
            self.assertEqual(data['recommendation'], rec)

        # Invalid recommendation rejected
        bad_rec = self.client.post('/api/feedback/', json=self.valid_payload(recommendation='Always'))
        self.assertEqual(bad_rec.status_code, 400)

        # Overly long suggestion rejected
        long_text = 'x' * 2001
        bad_len = self.client.post('/api/feedback/', json=self.valid_payload(suggestions=long_text))
        self.assertEqual(bad_len.status_code, 400)

    def test_13_accidental_duplicate_submission_prevented(self):
        self.register_and_login()
        # Same idempotency_key -> 409 Conflict
        p1 = self.valid_payload(idempotency_key='key-12345')
        self.assertEqual(self.client.post('/api/feedback/', json=p1).status_code, 201)
        dup1 = self.client.post('/api/feedback/', json=p1)
        self.assertEqual(dup1.status_code, 409)

        # Rapid identical repeat without idempotency_key -> 409 Conflict
        p2 = self.valid_payload(suggestions='Rapid double click test')
        self.assertEqual(self.client.post('/api/feedback/', json=p2).status_code, 201)
        dup2 = self.client.post('/api/feedback/', json=p2)
        self.assertEqual(dup2.status_code, 409)

        with self.app.app_context():
            self.assertEqual(Feedback.query.count(), 2)


if __name__ == '__main__':
    unittest.main()
