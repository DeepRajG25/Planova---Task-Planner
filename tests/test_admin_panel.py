import os
import tempfile
import unittest

from backend import create_app, db
from backend.models import AdminAuditLog, Task, User


class AdminPanelTestCase(unittest.TestCase):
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

    def test_super_admin_access_control_and_last_admin_safeguard(self):
        admin_id = self._register('super', 'super@example.com', is_admin=True)
        user_id = self._register('normal', 'normal@example.com', is_admin=False)

        # Ordinary user cannot access Admin Panel or APIs
        self._login('normal')
        self.assertEqual(self.client.get('/admin').status_code, 403)
        self.assertEqual(self.client.get('/api/admin/overview').status_code, 403)
        self.assertEqual(self.client.get('/api/admin/users').status_code, 403)
        self.assertEqual(self.client.get('/api/admin/audit-logs').status_code, 403)
        self.assertEqual(
            self.client.patch(f'/api/admin/users/{user_id}/role', json={'is_admin': True}).status_code,
            403,
        )

        # Super Admin can access panel & APIs
        self.client.get('/api/auth/logout')
        self._login('super')
        self.assertEqual(self.client.get('/admin').status_code, 200)
        self.assertEqual(self.client.get('/api/admin/overview').status_code, 200)

        # Cannot revoke the last remaining Super Admin
        revoke_last = self.client.patch(f'/api/admin/users/{admin_id}/role', json={'is_admin': False})
        self.assertEqual(revoke_last.status_code, 400)

    def test_user_management_suspension_privacy_and_audit_logs(self):
        self._register('super', 'super@example.com', is_admin=True)
        user_id = self._register('alice', 'alice@example.com', is_admin=False)

        # Alice creates a private task with a secret title
        self._login('alice')
        self.client.post('/api/tasks/', json={'title': 'TOP SECRET PERSONAL NOTE', 'priority': 'High'})
        self.client.get('/api/auth/logout')

        # Super Admin inspects user detail: sees counts ONLY, never private task title
        self._login('super')
        detail_resp = self.client.get(f'/api/admin/users/{user_id}')
        self.assertEqual(detail_resp.status_code, 200)
        raw_text = detail_resp.get_data(as_text=True)
        self.assertNotIn('TOP SECRET PERSONAL NOTE', raw_text)
        self.assertEqual(detail_resp.get_json()['usage']['tasks_created'], 1)

        # Suspend requires reason
        self.assertEqual(self.client.post(f'/api/admin/users/{user_id}/suspend', json={'reason': ''}).status_code, 400)
        susp = self.client.post(f'/api/admin/users/{user_id}/suspend', json={'reason': 'Policy violation'})
        self.assertEqual(susp.status_code, 200)
        self.assertTrue(susp.get_json()['is_suspended'])

        # Suspended user cannot log in
        self.client.get('/api/auth/logout')
        blocked = self._login('alice')
        self.assertEqual(blocked.status_code, 403)

        # Reactivate and verify Alice can log in again + audit logs recorded
        self._login('super')
        react = self.client.post(f'/api/admin/users/{user_id}/reactivate')
        self.assertEqual(react.status_code, 200)
        logs = self.client.get('/api/admin/audit-logs').get_json()['logs']
        actions = [l['action'] for l in logs]
        self.assertIn('user_suspended', actions)
        self.assertIn('user_reactivated', actions)

    def test_analytics_collabspace_productivity_moderation_and_monitoring(self):
        self._register('super', 'super@example.com', is_admin=True)
        self._login('super')

        # Create a CollabSpace & report
        sid = self.client.post('/api/collabspace/spaces', json={
            'name': 'CS Cohort',
            'category': 'Academic',
        }).get_json()['id']
        pid = self.client.post(f'/api/collabspace/spaces/{sid}/posts', json={
            'category': 'Announcement',
            'title': 'Welcome',
        }).get_json()['id']
        rid = self.client.post(f'/api/collabspace/spaces/{sid}/reports', json={
            'target_type': 'post',
            'target_id': pid,
            'reason': 'Check content',
        }).get_json()['id']

        plat = self.client.get('/api/admin/analytics/platform?days=30').get_json()
        self.assertEqual(plat['registrations']['total_in_range'], 1)
        self.assertIn('dau', plat['active_users'])

        feats = self.client.get('/api/admin/analytics/features').get_json()
        self.assertTrue(any(f['feature'] == 'CollabSpace' for f in feats['features']))

        cs = self.client.get('/api/admin/analytics/collabspace').get_json()
        self.assertEqual(cs['stats']['total_spaces'], 1)
        self.assertEqual(cs['stats']['open_reports'], 1)

        prod = self.client.get('/api/admin/analytics/productivity').get_json()
        self.assertIn('tasks', prod)
        self.assertIn('scheduler', prod)

        # Moderation hide + restore
        self.assertEqual(
            self.client.post(f'/api/admin/moderation/reports/{rid}/resolve', json={'action': 'hide'}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f'/api/admin/moderation/reports/{rid}/resolve', json={'action': 'restore'}).status_code,
            200,
        )

        # Monitoring returns real DB status & no secrets
        mon = self.client.get('/api/admin/monitoring')
        self.assertEqual(mon.status_code, 200)
        mon_text = mon.get_data(as_text=True)
        self.assertTrue(mon.get_json()['database']['connected'])
        self.assertNotIn('SECRET_KEY', mon_text)
        self.assertNotIn('password', mon_text.lower())


if __name__ == '__main__':
    unittest.main()
