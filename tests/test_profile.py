import os
import tempfile
import unittest
from datetime import date, timedelta
from unittest.mock import patch

from sqlalchemy.exc import SQLAlchemyError

from backend import create_app, db
from backend.models import CalendarEvent, Feedback, Notification, Task, User
from backend.services.auth_service import VALID_AVATARS
from backend.services.profile_service import clear_idempotency_cache


class ProfileAndDeletionTestCase(unittest.TestCase):
    def setUp(self):
        clear_idempotency_cache()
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
        clear_idempotency_cache()
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def register_and_login(
        self,
        full_name='Deep Raj Gupta',
        username='deepraj',
        email='deep@example.com',
        password='secret',
    ):
        reg = self.client.post('/api/auth/register', json={
            'full_name': full_name,
            'username': username,
            'email': email,
            'password': password,
        })
        self.assertEqual(reg.status_code, 201)
        login = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(login.status_code, 200)
        return reg.get_json()['user']

    def test_1_to_4_profile_updates_return_specific_success_messages(self):
        self.register_and_login()

        # 1. Update full name
        r1 = self.client.patch('/api/profile/', json={'full_name': 'Deep R. Gupta'})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.get_json()['message'], 'Profile updated successfully!')
        self.assertEqual(r1.get_json()['user']['full_name'], 'Deep R. Gupta')

        # 2. Update username
        r2 = self.client.patch('/api/profile/', json={'username': 'deep_updated'})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()['message'], 'Username changed successfully!')
        self.assertEqual(r2.get_json()['user']['username'], 'deep_updated')

        # 3. Update email
        r3 = self.client.patch('/api/profile/', json={'email': 'deep.new@example.com'})
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r3.get_json()['message'], 'Email updated successfully!')
        self.assertEqual(r3.get_json()['user']['email'], 'deep.new@example.com')

        # 4. Update date of birth
        r4 = self.client.patch('/api/profile/', json={'date_of_birth': '2001-05-15'})
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(r4.get_json()['message'], 'Date of birth updated successfully!')
        self.assertEqual(r4.get_json()['user']['date_of_birth'], '2001-05-15')

    def test_5_invalid_profile_updates_return_errors_without_mutating_db(self):
        self.register_and_login(username='otheruser', email='other@example.com')
        self.client.get('/api/auth/logout')
        self.register_and_login(username='primary', email='primary@example.com')

        # Blank full name
        bad_name = self.client.patch('/api/profile/', json={'full_name': '   '})
        self.assertEqual(bad_name.status_code, 400)

        # Duplicate username
        dup_user = self.client.patch('/api/profile/', json={'username': 'otheruser'})
        self.assertEqual(dup_user.status_code, 409)
        self.assertEqual(dup_user.get_json()['error'], 'This username is already taken.')

        # Duplicate email
        dup_email = self.client.patch('/api/profile/', json={'email': 'other@example.com'})
        self.assertEqual(dup_email.status_code, 409)
        self.assertEqual(dup_email.get_json()['error'], 'This email address is already registered.')

        # Invalid & future date of birth
        bad_dob = self.client.patch('/api/profile/', json={'date_of_birth': 'not-a-date'})
        self.assertEqual(bad_dob.status_code, 400)
        self.assertEqual(bad_dob.get_json()['error'], 'Please enter a valid date of birth.')

        future_dob = self.client.patch('/api/profile/', json={
            'date_of_birth': (date.today() + timedelta(days=10)).isoformat(),
        })
        self.assertEqual(future_dob.status_code, 400)
        self.assertEqual(future_dob.get_json()['error'], 'Please enter a valid date of birth.')

        # Original values preserved
        current = self.client.get('/api/profile/').get_json()
        self.assertEqual(current['username'], 'primary')
        self.assertEqual(current['email'], 'primary@example.com')
        self.assertIsNone(current['date_of_birth'])

    def test_6_and_7_profile_page_renders_confirmation_modal_and_cancel_preserves_account(self):
        self.register_and_login()
        page = self.client.get('/profile')
        self.assertEqual(page.status_code, 200)
        html = page.data.decode('utf-8')
        self.assertIn('Delete Your Account?', html)
        self.assertIn('Are you sure you want to delete your Planova account?', html)
        self.assertIn('Yes, Delete My Account', html)
        self.assertIn('Cancel', html)

        # Opening profile / cancelling modal never deletes the account
        self.assertEqual(self.client.get('/api/profile/').status_code, 200)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 1)

    def test_8_and_12_confirm_account_deletion_deletes_data_and_logs_out(self):
        user_data = self.register_and_login(password='mypass123')

        # Create user-owned task, calendar event, notification, and feedback
        self.client.post('/api/tasks/', json={'title': 'Owned Task', 'deadline': date.today().isoformat()})
        self.client.post('/api/calendar/events', json={
            'title': 'Owned Event',
            'start': f'{date.today()}T10:00:00',
            'end': f'{date.today()}T11:00:00',
        })
        self.client.post('/api/feedback/', json={
            'overall_rating': 5,
            'ease_of_use_rating': 5,
            'features_rating': 4,
            'performance_rating': 5,
            'recommendation': 'Yes',
            'is_anonymous': False,
        })
        self.client.get('/api/notifications/')

        del_resp = self.client.delete('/api/profile/', json={
            'password': 'mypass123',
            'idempotency_key': 'del-key-1',
        })
        self.assertEqual(del_resp.status_code, 200)
        body = del_resp.get_json()
        self.assertEqual(body['title'], 'Account Deleted')
        self.assertEqual(
            body['message'],
            'Your Planova account has been successfully deleted. Thank you for being part of Planova.',
        )

        # 12. Active session invalidated -> protected routes reject/redirect
        self.assertEqual(self.client.get('/api/profile/').status_code, 401)
        self.assertEqual(self.client.get('/summary').status_code, 401)
        self.assertEqual(self.client.get('/profile').status_code, 302)
        self.assertEqual(self.client.get('/').status_code, 302)

        with self.app.app_context():
            self.assertIsNone(db.session.get(User, user_data['id']))
            self.assertEqual(Task.query.count(), 0)
            self.assertEqual(CalendarEvent.query.count(), 0)
            self.assertEqual(Notification.query.count(), 0)
            # Feedback remains anonymized without dangling user_id
            fb = Feedback.query.first()
            self.assertIsNotNone(fb)
            self.assertIsNone(fb.user_id)
            self.assertTrue(fb.is_anonymous)

    def test_9_incorrect_password_rejected_and_session_stays_active(self):
        self.register_and_login(password='correctpass')
        resp = self.client.delete('/api/profile/', json={'password': 'wrongpassword'})
        self.assertEqual(resp.status_code, 403)
        self.assertIn('Incorrect password', resp.get_json()['error'])
        # Session remains active
        self.assertEqual(self.client.get('/api/profile/').status_code, 200)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 1)

    def test_10_and_11_database_deletion_failure_keeps_session_and_no_success_message(self):
        self.register_and_login(password='correctpass')

        with patch('backend.services.profile_service.db.session.commit', side_effect=SQLAlchemyError('DB down')):
            resp = self.client.delete('/api/profile/', json={
                'password': 'correctpass',
                'idempotency_key': 'fail-retry-key',
            })

        self.assertEqual(resp.status_code, 500)
        data = resp.get_json()
        self.assertEqual(data['details']['title'], 'Account Deletion Failed')
        self.assertEqual(data['error'], "We couldn't delete your account. Please try again or contact support.")
        self.assertNotIn('Account Deleted', str(data))

        # Session stays active and user can retry successfully
        self.assertEqual(self.client.get('/api/profile/').status_code, 200)
        retry = self.client.delete('/api/profile/', json={
            'password': 'correctpass',
            'idempotency_key': 'fail-retry-key',
        })
        self.assertEqual(retry.status_code, 200)

    def test_13_duplicate_update_and_deletion_requests_prevented(self):
        self.register_and_login(password='secret')

        first = self.client.patch('/api/profile/', json={
            'full_name': 'Updated Once',
            'idempotency_key': 'dup-upd-1',
        })
        self.assertEqual(first.status_code, 200)

        duplicate_upd = self.client.patch('/api/profile/', json={
            'full_name': 'Updated Twice',
            'idempotency_key': 'dup-upd-1',
        })
        self.assertEqual(duplicate_upd.status_code, 409)
        self.assertEqual(self.client.get('/api/profile/').get_json()['full_name'], 'Updated Once')

        # Duplicate concurrent deletion key blocked at service level
        from backend.errors import AppError
        from backend.services.profile_service import _claim_idempotency_key

        with self.app.app_context():
            user = User.query.first()
            self.assertTrue(_claim_idempotency_key(user.id, 'account_delete', 'inflight-del-key'))
            from backend.services.profile_service import delete_account
            with self.assertRaises(AppError) as ctx:
                delete_account(user.id, {'password': 'secret', 'idempotency_key': 'inflight-del-key'})
            self.assertEqual(ctx.exception.status_code, 409)

    def test_14_random_avatar_on_registration_and_profile_avatar_change(self):
        # Register multiple accounts and verify random valid avatar assignment
        assigned = set()
        for idx in range(5):
            reg = self.client.post('/api/auth/register', json={
                'full_name': f'User {idx}',
                'username': f'randuser{idx}',
                'email': f'rand{idx}@example.com',
                'password': 'secret',
            })
            self.assertEqual(reg.status_code, 201)
            av = reg.get_json()['user']['avatar']
            self.assertIn(av, VALID_AVATARS)
            assigned.add(av)

        # Login as last registered user and verify avatar SVG serves 200
        self.client.post('/api/auth/login', json={'username': 'randuser4', 'password': 'secret'})
        prof = self.client.get('/api/profile/').get_json()
        svg_resp = self.client.get(prof['avatar_url'])
        self.assertEqual(svg_resp.status_code, 200)
        svg_resp.close()

        # Change avatar via profile endpoint
        target_av = 'avatar-07' if prof['avatar'] != 'avatar-07' else 'avatar-08'
        upd = self.client.patch('/api/profile/', json={'avatar': target_av})
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.get_json()['message'], 'Profile picture updated successfully!')
        self.assertEqual(upd.get_json()['user']['avatar'], target_av)
        self.assertEqual(upd.get_json()['user']['avatar_url'], f'/static/img/avatars/{target_av}.svg')

        # Invalid avatar rejected
        bad = self.client.patch('/api/profile/', json={'avatar': 'avatar-99'})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.client.get('/api/profile/').get_json()['avatar'], target_av)


if __name__ == '__main__':
    unittest.main()
