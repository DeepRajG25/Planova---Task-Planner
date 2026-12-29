import json
import os
import re
import tempfile
import unittest
from html.parser import HTMLParser

from backend import create_app, db
from backend.models import User


class IdCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k == 'id' and v:
                self.ids.append(v)


class FrontendAndIntegrityTestCase(unittest.TestCase):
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

    def login_as(self, is_admin=False):
        self.client.post('/api/auth/register', json={
            'full_name': 'Audit User',
            'username': 'auditor',
            'email': 'auditor@example.com',
            'password': 'secret',
        })
        if is_admin:
            with self.app.app_context():
                u = User.query.filter_by(username='auditor').first()
                u.is_admin = True
                db.session.commit()
        self.client.post('/api/auth/login', json={'username': 'auditor', 'password': 'secret'})

    def _collect_ids(self, html_bytes: bytes) -> list[str]:
        parser = IdCollector()
        parser.feed(html_bytes.decode('utf-8'))
        return parser.ids

    def test_dashboard_navigation_labels_and_mobile_menu(self):
        self.login_as(is_admin=True)
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn('id="menu-toggle-btn"', html)
        self.assertIn('/static/css/navigation.css', html)
        self.assertIn('id="mobile-more-btn"', html)
        self.assertIn('aria-controls="mobile-drawer-nav"', html)
        self.assertIn('id="mobile-drawer-nav" hidden', html)
        for label in ('Dashboard', 'Tasks', 'Calendar', 'Feedback', 'Profile', 'Admin', 'Logout'):
            self.assertIn(f'class="rail-label">{label}</span>', html)
        self.assertNotIn('class="rail-label">Deadlines</span>', html)

    def test_hover_labels_share_dashboard_styles_on_every_page(self):
        self.login_as(is_admin=True)
        css = self.client.get('/static/css/navigation.css')
        self.assertEqual(css.status_code, 200)
        stylesheet = css.get_data(as_text=True)
        self.assertIn('.rail-item:hover .rail-label', stylesheet)
        self.assertIn('.rail-item:focus-visible .rail-label', stylesheet)
        self.assertIn('.rail-item[aria-current="page"] .rail-label', stylesheet)
        css.close()
        for path in ('/', '/tasks', '/calendar', '/feedback', '/profile', '/admin/feedback'):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertIn('/static/css/navigation.css', html)
                self.assertNotIn('id="menu-toggle"', html)
                self.assertNotIn('id="menu-toggle-btn"', html)
                self.assertNotIn('aria-label="Open Calendar"', html)
                for label in ('Dashboard', 'Tasks', 'Calendar', 'Connections', 'Feedback', 'Profile', 'Logout'):
                    self.assertIn(f'class="rail-label">{label}</span>', html)

    def test_all_pages_render_with_unique_ids_and_required_elements(self):
        self.login_as(is_admin=True)

        pages = {
            '/': [
                'notif-wrapper', 'notif-bell-btn', 'notif-unread-badge', 'notif-dropdown',
                'notif-mark-all-btn', 'notif-list', 'logout-btn',
                'total-tasks', 'completed-tasks', 'pending-tasks', 'overdue-tasks',
                'critical-tasks', 'high-tasks', 'todays-focus-list', 'upcoming-deadlines-list',
                'priority-overview', 'weeklyChart', 'dash-task-modal', 'dash-task-form',
                'dashboard-feedback-card', 'dash-feedback-toggle-btn', 'dash-full-feedback-link',
                'dash-feedback-panel', 'dash-feedback-form',
            ],
            '/tasks': [
                'new-task-form', 'new-category', 'new-custom-category', 'new-recurrence', 'filter-tabs',
                'search-input', 'priority-filter', 'category-filter', 'from-date', 'to-date',
                'clear-dates-btn', 'sort-select', 'task-list', 'edit-modal', 'edit-task-form',
                'edit-recurrence',
            ],
            '/calendar': [
                'cal-prev', 'cal-today', 'cal-next', 'cal-period-label', 'calendar-view',
                'upcoming-list', 'add-event-btn', 'add-birthday-btn', 'event-modal', 'event-form',
                'delete-event-btn', 'cal-task-modal', 'cal-task-complete-btn',
                'birthday-modal', 'birthday-form', 'bday-person-name', 'bday-dob',
                'bday-reminders-group', 'bday-notes', 'save-birthday-btn',
                'birthday-view-modal', 'bday-view-title', 'bday-view-edit-btn', 'bday-view-delete-btn',
            ],
            '/connections': [
                'find-people-section', 'people-search-input', 'people-results-grid',
                'connection-requests-section', 'incoming-requests-list', 'outgoing-requests-list',
                'my-connections-section', 'connections-search-input', 'my-connections-grid',
                'public-profile-modal', 'pub-profile-name',
            ],
            '/feedback': [
                'feedback-form', 'overall-rating-group', 'ease_of_use_rating-group',
                'features_rating-group', 'performance_rating-group', 'liked-features-group',
                'improvement-areas-group', 'feedback-suggestions', 'recommendation-group',
                'feedback-anonymous', 'submit-feedback-btn',
            ],
            '/profile': [
                'profile-avatar-card', 'profile-avatar-preview', 'profile-photo-form',
                'profile-photo-file', 'choose-photo-btn', 'remove-custom-avatar-btn',
                'profile-photo-status', 'save-photo-btn', 'cancel-photo-btn',
                'avatar-picker-grid', 'profile-summary-avatar',
                'profile-display-name', 'profile-display-username', 'profile-display-email',
                'profile-display-dob', 'profile-form', 'profile-full-name', 'profile-username',
                'profile-email', 'profile-dob', 'save-profile-btn', 'notification-preferences-section',
                'notif-prefs-grid', 'delete-account-btn',
                'delete-account-modal', 'delete-modal-title', 'delete-modal-message',
                'delete-confirm-password', 'cancel-delete-modal-btn', 'confirm-delete-account-btn',
                'account-deleted-modal', 'deleted-success-title', 'deleted-success-message',
            ],
            '/admin/feedback': [
                'trend-granularity', 'refresh-analytics-btn', 'metric-overall-avg',
                'metric-total-responses', 'metric-ease-avg', 'metric-features-avg',
                'metric-performance-avg', 'starDistChart', 'trendsChart',
                'likedFeaturesChart', 'improvementsChart', 'recent-feedback-list',
            ],
        }

        for path, required_ids in pages.items():
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, f'Page {path} failed')
            ids = self._collect_ids(resp.data)
            self.assertEqual(len(ids), len(set(ids)), f'Duplicate IDs found on {path}: {ids}')
            for req_id in required_ids:
                self.assertIn(req_id, ids, f'Missing #{req_id} on {path}')
            # Header must not display old user-pill beside Logout
            self.assertNotIn(b'class="user-pill"', resp.data)
            # Footer displays ownership & contact links
            self.assertIn(b'Deep Raj Gupta', resp.data)
            self.assertIn(b'deeprajgp25@gmail.com', resp.data)
            self.assertNotIn(b'https://github.com/DeepRajG25', resp.data)
            self.assertIn(b'https://www.linkedin.com/in/deep-raj-gupta/', resp.data)

        # Verify feedback page has EXACTLY 3 individual rating criteria + Overall Experience
        fb_html = self.client.get('/feedback').data.decode('utf-8')
        star_groups = re.findall(r'class="star-rating-group"', fb_html)
        self.assertEqual(len(star_groups), 4)
        self.assertIn('Ease of Use', fb_html)
        self.assertIn('Features', fb_html)
        self.assertIn('Performance', fb_html)
        self.assertIn('Overall Experience', fb_html)

    def test_bug_fixes_validation_and_error_handling(self):
        self.login_as(is_admin=False)

        # Health endpoint
        health = self.client.get('/api/health')
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json(), {'status': 'ok'})

        # Non-existent JSON endpoint returns clean 404 JSON
        missing = self.client.get('/api/does-not-exist')
        self.assertEqual(missing.status_code, 404)
        self.assertIn('error', missing.get_json())

        # Calendar PATCH with null start/end returns 400 instead of 500
        ev = self.client.post('/api/calendar/events', json={
            'title': 'Planning Sync',
            'start': '2026-12-07T10:00:00',
            'end': '2026-12-07T11:00:00',
        }).get_json()
        bad_patch = self.client.patch(f"/api/calendar/events/{ev['id']}", json={'start': None})
        self.assertEqual(bad_patch.status_code, 400)

        # Invalid hex color rejected
        bad_color = self.client.post('/api/calendar/events', json={
            'title': 'Bad Color',
            'start': '2026-12-07T10:00:00',
            'color': 'red;position:fixed',
        })
        self.assertEqual(bad_color.status_code, 400)

        # Foreign/invalid goal_id rejected
        bad_goal = self.client.post('/api/tasks/', json={'title': 'Goal Check', 'goal_id': 9999})
        self.assertEqual(bad_goal.status_code, 400)

    def test_vercel_config_and_wsgi_entrypoint(self):
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        vercel_path = os.path.join(repo_root, 'vercel.json')
        self.assertTrue(os.path.exists(vercel_path))
        self.assertTrue(os.path.exists(os.path.join(repo_root, '.vercelignore')))
        self.assertTrue(os.path.exists(os.path.join(repo_root, 'requirements.txt')))
        with open(vercel_path, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        self.assertEqual(cfg['version'], 2)
        self.assertTrue(any(b['src'] == 'api/index.py' for b in cfg['builds']))
        self.assertTrue(any(b['src'] == 'frontend/static/**' for b in cfg['builds']))
        self.assertTrue(any(r['src'] == '/static/(.*)' for r in cfg['routes']))
        self.assertTrue(any(r['src'] == '/favicon.ico' for r in cfg['routes']))

        # Vercel production guard: reject SQLite when VERCEL=1 without test_config
        prev_vercel = os.environ.get('VERCEL')
        os.environ['VERCEL'] = '1'
        try:
            with self.assertRaises(RuntimeError):
                create_app()
        finally:
            if prev_vercel is None:
                os.environ.pop('VERCEL', None)
            else:
                os.environ['VERCEL'] = prev_vercel

        import api.index as vercel_entry
        self.assertTrue(callable(vercel_entry.app))


if __name__ == '__main__':
    unittest.main()
