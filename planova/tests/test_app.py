import os
import tempfile
import unittest
from datetime import datetime, timedelta

from planova.planova import create_app, db
from planova.planova.models import CalendarEvent


class PlanovaTestCase(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix='.db')
        self.app = create_app()
        self.app.config.update({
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

    def register_and_login(self, full_name='Deep Raj Gupta', username='deep', email='deep@example.com', password='secret'):
        reg = self.client.post('/api/auth/register', json={
            'full_name': full_name,
            'username': username,
            'email': email,
            'password': password,
        })
        self.assertEqual(reg.status_code, 201)
        login = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(login.status_code, 200)

    def test_register_name_welcome_and_logo(self):
        login_page = self.client.get('/api/auth/login')
        self.assertEqual(login_page.status_code, 200)
        self.assertIn(b'name="full_name"', login_page.data)
        self.assertIn(b'planova-logo.svg', login_page.data)

        logo = self.client.get('/static/img/planova-logo.svg')
        self.assertEqual(logo.status_code, 200)
        self.assertIn(b'Planova Logo', logo.data)

        self.register_and_login(full_name='Deep Raj Gupta')
        dash = self.client.get('/')
        self.assertEqual(dash.status_code, 200)
        self.assertIn('Welcome — Deep Raj Gupta'.encode('utf-8'), dash.data)
        self.assertIn(b"Today's Focus", dash.data)
        self.assertIn(b'Upcoming Deadlines', dash.data)
        self.assertIn(b'Priority Overview', dash.data)

    def test_priorities_categories_smart_sorting_and_validation(self):
        self.register_and_login()
        today = datetime.now().date()
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)
        next_week = today + timedelta(days=7)

        # Invalid priority rejected
        bad = self.client.post('/api/tasks/', json={'title': 'Invalid', 'priority': 'Urgent'})
        self.assertEqual(bad.status_code, 400)

        # Deadline before start_date rejected
        bad_dates = self.client.post('/api/tasks/', json={
            'title': 'Backwards Dates',
            'start_date': str(tomorrow),
            'deadline': str(today),
        })
        self.assertEqual(bad_dates.status_code, 400)

        # Default priority is Medium and default category is Other
        default_task = self.client.post('/api/tasks/', json={'title': 'No Dates Task'}).get_json()
        self.assertEqual(default_task['priority'], 'Medium')
        self.assertEqual(default_task['priority_code'], 'P3')
        self.assertEqual(default_task['category'], 'Other')

        # Create tasks across all 4 priorities and categories (including custom)
        tasks_to_create = [
            {'title': 'Critical Future', 'priority': 'Critical', 'category': 'Academics', 'deadline': str(next_week)},
            {'title': 'High Overdue', 'priority': 'High', 'category': 'Work', 'deadline': str(yesterday)},
            {'title': 'Low Today', 'priority': 'Low', 'category': 'Health', 'deadline': str(today)},
            {'title': 'Custom Cat Task', 'priority': 'Medium', 'category': 'Capstone', 'deadline': str(tomorrow)},
        ]
        created = []
        for payload in tasks_to_create:
            resp = self.client.post('/api/tasks/', json=payload)
            self.assertEqual(resp.status_code, 201)
            created.append(resp.get_json())

        # Categories endpoint includes defaults + custom 'Capstone'
        cats = self.client.get('/api/tasks/categories').get_json()
        self.assertIn('Academics', cats)
        self.assertIn('Capstone', cats)

        # Category filter works
        work_tasks = self.client.get('/api/tasks/?category=Work').get_json()
        self.assertEqual([t['title'] for t in work_tasks], ['High Overdue'])

        # Highest & Lowest priority sorting
        hi_first = [t['priority'] for t in self.client.get('/api/tasks/?sort=priority&dir=asc').get_json()]
        self.assertEqual(hi_first, ['Critical', 'High', 'Medium', 'Medium', 'Low'])
        lo_first = [t['priority'] for t in self.client.get('/api/tasks/?sort=priority&dir=desc').get_json()]
        self.assertEqual(lo_first, ['Low', 'Medium', 'Medium', 'High', 'Critical'])

        # Nearest deadline puts NULL deadline last
        nearest = [t['title'] for t in self.client.get('/api/tasks/?sort=deadline&dir=asc').get_json()]
        self.assertEqual(nearest[-1], 'No Dates Task')
        self.assertEqual(nearest[0], 'High Overdue')

        # Most Urgent First ranks High Overdue (300+350=650) above Critical Future (400+75=475)
        urgent = [t['title'] for t in self.client.get('/api/tasks/?sort=urgency&dir=desc').get_json()]
        self.assertEqual(urgent[0], 'High Overdue')
        self.assertEqual(urgent[1], 'Critical Future')

        # Recently Updated reflects last edited task first
        self.client.patch(f"/api/tasks/{default_task['id']}", json={'category': 'Personal'})
        rec_updated = [t['title'] for t in self.client.get('/api/tasks/?sort=updated_at&dir=desc').get_json()]
        self.assertEqual(rec_updated[0], 'No Dates Task')

    def test_dashboard_phase1_widgets_and_weekly_completion(self):
        self.register_and_login()
        today = datetime.now().date()
        tomorrow = today + timedelta(days=1)
        next_week = today + timedelta(days=7)

        t1 = self.client.post('/api/tasks/', json={
            'title': 'Critical Exam Prep', 'priority': 'Critical', 'category': 'Academics', 'deadline': str(next_week)
        }).get_json()
        t2 = self.client.post('/api/tasks/', json={
            'title': 'High Client Call', 'priority': 'High', 'category': 'Work', 'deadline': str(tomorrow)
        }).get_json()
        t3 = self.client.post('/api/tasks/', json={
            'title': 'Low Errand', 'priority': 'Low', 'category': 'Personal', 'deadline': str(today)
        }).get_json()

        # Before completing any task, weekly completed count is 0
        summary1 = self.client.get('/summary').get_json()
        self.assertEqual(summary1['total_tasks'], 3)
        self.assertEqual(summary1['critical_tasks'], 1)
        self.assertEqual(summary1['high_tasks'], 1)
        self.assertEqual(summary1['priority_distribution']['Critical']['total'], 1)
        self.assertEqual(summary1['priority_distribution']['High']['total'], 1)
        self.assertEqual(summary1['priority_distribution']['Low']['total'], 1)
        self.assertEqual(summary1['weekly']['total_completed_last_7_days'], 0)
        # Upcoming deadlines ordered by nearest deadline
        self.assertEqual([t['title'] for t in summary1['upcoming_deadlines']], ['Low Errand', 'High Client Call', 'Critical Exam Prep'])
        # Today's Focus ordered by urgency descending (High tomorrow: 300+250=550, Critical 7d: 400+75=475, Low today: 100+250=350)
        self.assertEqual([t['title'] for t in summary1['todays_focus']], ['High Client Call', 'Critical Exam Prep', 'Low Errand'])

        # Complete High Client Call -> excluded from upcoming_deadlines & todays_focus, reflected in weekly trend today
        self.client.patch(f"/api/tasks/{t2['id']}", json={'status': 'Completed'})
        summary2 = self.client.get('/summary').get_json()
        self.assertEqual(summary2['completed_tasks'], 1)
        self.assertEqual(summary2['high_tasks'], 0)
        self.assertEqual(summary2['weekly']['total_completed_last_7_days'], 1)
        self.assertEqual(summary2['weekly']['data'][-1], 1)
        self.assertNotIn('High Client Call', [t['title'] for t in summary2['upcoming_deadlines']])
        self.assertNotIn('High Client Call', [t['title'] for t in summary2['todays_focus']])

    def test_calendar_priority_colors_events_and_task_sync(self):
        self.register_and_login()
        cal_page = self.client.get('/calendar')
        self.assertEqual(cal_page.status_code, 200)
        self.assertIn(b'Task Priority Colors', cal_page.data)

        today = datetime.now().date()
        tomorrow = today + timedelta(days=1)

        task_resp = self.client.post('/api/tasks/', json={
            'title': 'Submit MCA Report',
            'priority': 'High',
            'category': 'Academics',
            'deadline': str(today),
        })
        self.assertEqual(task_resp.status_code, 201)
        task_id = task_resp.get_json()['id']

        ev_resp = self.client.post('/api/calendar/events', json={
            'title': 'Project Review Meeting',
            'start': f'{today}T14:00:00',
            'end': f'{today}T15:00:00',
            'category': 'Meeting',
            'color': '#4f46e5',
        })
        self.assertEqual(ev_resp.status_code, 201)
        ev_id = ev_resp.get_json()['id']

        cal_items = self.client.get(f'/api/calendar/events?start={today}&end={tomorrow}').get_json()
        self.assertEqual(len(cal_items), 2)
        task_item = next(i for i in cal_items if i['source'] == 'task')
        self.assertEqual(task_item['color'], '#ea580c')  # High priority orange
        self.assertEqual(task_item['category'], 'Academics')

        with self.app.app_context():
            self.assertEqual(CalendarEvent.query.count(), 1)

        # Updating task deadline updates its calendar representation automatically
        self.client.patch(f'/api/tasks/{task_id}', json={'deadline': str(tomorrow), 'priority': 'Low'})
        tomorrow_only = self.client.get(f'/api/calendar/events?start={tomorrow}&end={tomorrow}').get_json()
        self.assertEqual(len(tomorrow_only), 1)
        self.assertEqual(tomorrow_only[0]['color'], '#16a34a')  # Low priority green

        # Edit and delete standalone event
        upd_ev = self.client.patch(f'/api/calendar/events/{ev_id}', json={'title': 'Updated Review'})
        self.assertEqual(upd_ev.status_code, 200)
        self.assertEqual(self.client.delete(f'/api/calendar/events/{ev_id}').status_code, 200)

        # Second user cannot see first user's data
        self.client.get('/api/auth/logout')
        self.register_and_login(full_name='Other User', username='other', email='other@example.com', password='pw')
        self.assertEqual(self.client.get('/api/tasks/').get_json(), [])
        self.assertEqual(self.client.get('/api/calendar/events').get_json(), [])


if __name__ == '__main__':
    unittest.main()
