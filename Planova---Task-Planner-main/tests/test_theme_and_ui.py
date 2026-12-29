import os
import tempfile
import unittest
from datetime import datetime, timedelta

from backend import create_app, db
from backend.models import User


class ThemeDashboardFeedbackAndDeadlineTestCase(unittest.TestCase):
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

    def register_and_login(self, username='u1', email='u1@example.com', password='secret', is_admin=False):
        reg = self.client.post('/api/auth/register', json={
            'full_name': 'Alex Johnson',
            'username': username,
            'email': email,
            'password': password,
        })
        self.assertEqual(reg.status_code, 201)
        if is_admin:
            with self.app.app_context():
                u = User.query.filter_by(username=username).first()
                u.is_admin = True
                db.session.commit()
        login = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(login.status_code, 200)
        return login.get_json()

    def test_theme_toggle_persists_light_and_dark_preferences(self):
        self.assertEqual(self.register_and_login(is_admin=True)['theme'], 'light')
        with self.app.app_context():
            user = User.query.filter_by(username='u1').one()
            self.assertEqual(user.theme, 'light')
            user.theme = 'dark'
            db.session.commit()

        pages = ('/', '/tasks', '/calendar', '/connections', '/feedback', '/profile', '/admin/feedback')
        for path in pages:
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn('data-theme="dark"', html)
            self.assertIn('id="theme-toggle-btn"', html)

        self.assertEqual(self.client.patch('/api/profile/', json={'theme': 'neon'}).status_code, 400)
        updated_dark = self.client.patch('/api/profile/', json={'theme': 'dark'})
        self.assertEqual(updated_dark.status_code, 200)
        self.assertEqual(updated_dark.get_json()['user']['theme'], 'dark')

        updated_light = self.client.patch('/api/profile/', json={'theme': 'light'})
        self.assertEqual(updated_light.status_code, 200)
        self.assertEqual(updated_light.get_json()['user']['theme'], 'light')

        self.client.get('/api/auth/logout')
        login_html = self.client.get('/api/auth/login').get_data(as_text=True)
        self.assertIn('data-theme="light"', login_html)
        self.assertIn('id="theme-toggle-btn"', login_html)

        relogin = self.client.post('/api/auth/login', json={'username': 'u1', 'password': 'secret'})
        self.assertEqual(relogin.status_code, 200)
        self.assertEqual(relogin.get_json()['theme'], 'light')
        self.assertIn('data-theme="light"', self.client.get('/').get_data(as_text=True))

    def test_dashboard_bottom_feedback_section_and_nav_repositioning(self):
        self.register_and_login()
        dash_html = self.client.get('/').data.decode('utf-8')

        # Retain the redesigned navigation rail and its standalone Feedback link.
        nav_block = dash_html.split('<aside id="left-rail"', 1)[1].split('</aside>', 1)[0]
        self.assertIn('href="/feedback"', nav_block)

        # Dashboard bottom feedback card is rendered with exact heading/description & button
        self.assertIn('id="dashboard-feedback-card"', dash_html)
        self.assertIn('Help Us Make Planova Better!', dash_html)
        self.assertIn('Your feedback helps us improve Planova and build a better productivity experience.', dash_html)
        self.assertIn('id="dash-feedback-toggle-btn"', dash_html)
        self.assertIn('id="dash-feedback-form"', dash_html)

        # Existing /feedback route remains accessible
        self.assertEqual(self.client.get('/feedback').status_code, 200)

    def test_task_deadline_optional_and_time_without_date_validation(self):
        self.register_and_login()

        # Tasks page labels Deadline Date (Optional)
        tasks_html = self.client.get('/tasks').data.decode('utf-8')
        self.assertIn('Deadline Date (Optional)', tasks_html)

        future_day = (datetime.now().date() + timedelta(days=3)).isoformat()

        # 1. Both deadline date and time
        t_both = self.client.post('/api/tasks/', json={
            'title': 'Date and Time Task',
            'deadline': f'{future_day}T15:45:00',
        })
        self.assertEqual(t_both.status_code, 201)
        self.assertEqual(t_both.get_json()['deadline'], f'{future_day}T15:45:00')

        # 2. Deadline date only
        t_date = self.client.post('/api/tasks/', json={
            'title': 'Date Only Task',
            'deadline': future_day,
        })
        self.assertEqual(t_date.status_code, 201)
        self.assertEqual(t_date.get_json()['deadline'], f'{future_day}T23:59:59')

        # 3. No deadline -> succeeds, not overdue, no overdue notification, safe sorting/calendar
        t_none = self.client.post('/api/tasks/', json={
            'title': 'Undated Task',
            'priority': 'Critical',
            'deadline': None,
        })
        self.assertEqual(t_none.status_code, 201)
        t_none_data = t_none.get_json()
        self.assertIsNone(t_none_data['deadline'])
        self.assertFalse(t_none_data['is_overdue'])

        overdue_list = self.client.get('/api/tasks/?filter=overdue').get_json()
        self.assertEqual(overdue_list, [])

        notifs = self.client.get('/api/notifications/').get_json()
        self.assertEqual(notifs['unread_count'], 0)

        cal_items = self.client.get('/api/calendar/events').get_json()
        self.assertEqual({i['title'] for i in cal_items}, {'Date and Time Task', 'Date Only Task'})

        sorted_dl = self.client.get('/api/tasks/?sort=deadline&dir=asc').get_json()
        self.assertEqual(sorted_dl[-1]['title'], 'Undated Task')

        # 4. Invalid deadline time without deadline date
        bad1 = self.client.post('/api/tasks/', json={
            'title': 'Time Only Key',
            'deadline': None,
            'deadline_time': '14:30',
        })
        self.assertEqual(bad1.status_code, 400)
        self.assertIn('deadline date', bad1.get_json()['error'].lower())

        bad2 = self.client.post('/api/tasks/', json={
            'title': 'Time String Only',
            'deadline': '14:30',
        })
        self.assertEqual(bad2.status_code, 400)
        self.assertIn('deadline date', bad2.get_json()['error'].lower())

        bad_patch = self.client.patch(f"/api/tasks/{t_none_data['id']}", json={
            'deadline_time': '09:00',
        })
        self.assertEqual(bad_patch.status_code, 400)


if __name__ == '__main__':
    unittest.main()
