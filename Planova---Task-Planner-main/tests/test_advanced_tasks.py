import calendar as py_calendar
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

from backend import create_app, db
from backend.models import User
from backend.services.calendar_service import get_user_today
from backend.services.task_service import next_recurrence_date


class AdvancedTaskManagementTestCase(unittest.TestCase):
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

    def register_and_login(self, username='u1', email='u1@example.com', password='secret', timezone='UTC'):
        reg = self.client.post('/api/auth/register', json={
            'full_name': username.title(),
            'username': username,
            'email': email,
            'password': password,
        })
        self.assertEqual(reg.status_code, 201)
        if timezone != 'UTC':
            with self.app.app_context():
                user = User.query.filter_by(username=username).first()
                user.timezone = timezone
                db.session.commit()
        login = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(login.status_code, 200)
        return login.get_json()

    def test_tasks_ui_contains_new_filters_and_repeat_controls(self):
        self.register_and_login()
        html = self.client.get('/tasks').data.decode('utf-8')
        self.assertIn('data-filter="tomorrow"', html)
        self.assertIn('data-filter="this_week"', html)
        self.assertIn('data-filter="this_month"', html)
        self.assertIn('id="new-recurrence"', html)
        self.assertIn('id="edit-recurrence"', html)
        self.assertIn('Does not repeat', html)

    def test_tomorrow_this_week_this_month_filters_and_combinations(self):
        self.register_and_login(timezone='Asia/Kolkata')

        # Freeze user local date to Wednesday 2026-12-09 to test Mon-Sun & month bounds deterministically
        wed_today = datetime(2026, 12, 9, 10, 30, 0)
        with patch('backend.services.task_service.get_user_now', return_value=wed_today):
            # Inside this week (Mon Dec 7 - Sun Dec 13) and this month (Dec 1 - Dec 31)
            self.client.post('/api/tasks/', json={
                'title': 'Monday Task', 'priority': 'High', 'category': 'Work', 'deadline': '2026-12-07',
            })
            self.client.post('/api/tasks/', json={
                'title': 'Tomorrow Task', 'priority': 'Critical', 'category': 'Work', 'deadline': '2026-12-10T14:00:00',
            })
            self.client.post('/api/tasks/', json={
                'title': 'Completed Tomorrow', 'priority': 'Medium', 'status': 'Completed', 'deadline': '2026-12-10',
            })
            self.client.post('/api/tasks/', json={
                'title': 'Sunday Task', 'priority': 'Low', 'category': 'Personal', 'deadline': '2026-12-13',
            })
            # Next week (Mon Dec 14) -> NOT in this_week, IS in this_month
            self.client.post('/api/tasks/', json={
                'title': 'Next Week Dec Task', 'priority': 'High', 'category': 'Projects', 'deadline': '2026-12-14',
            })
            # Next month -> NOT in this_week, NOT in this_month
            self.client.post('/api/tasks/', json={
                'title': 'January Task', 'priority': 'Medium', 'deadline': '2027-01-05',
            })
            # Undated task -> excluded from date preset filters
            self.client.post('/api/tasks/', json={
                'title': 'Undated Task', 'priority': 'High', 'deadline': None,
            })

            tmr_titles = [t['title'] for t in self.client.get('/api/tasks/?filter=tomorrow').get_json()]
            self.assertEqual(tmr_titles, ['Tomorrow Task'])

            week_titles = {t['title'] for t in self.client.get('/api/tasks/?filter=this_week').get_json()}
            self.assertEqual(week_titles, {'Monday Task', 'Tomorrow Task', 'Sunday Task'})

            month_titles = {t['title'] for t in self.client.get('/api/tasks/?filter=this_month').get_json()}
            self.assertEqual(month_titles, {'Monday Task', 'Tomorrow Task', 'Sunday Task', 'Next Week Dec Task'})

            # Combine preset with priority & category
            combo = [t['title'] for t in self.client.get('/api/tasks/?filter=this_month&priority=High').get_json()]
            self.assertEqual(set(combo), {'Monday Task', 'Next Week Dec Task'})

            # Combine with search yielding empty
            empty = self.client.get('/api/tasks/?filter=tomorrow&search=nonexistent').get_json()
            self.assertEqual(empty, [])

    def test_timezone_affects_tomorrow_filter(self):
        self.register_and_login(username='nzuser', email='nz@example.com', timezone='Pacific/Auckland')
        with self.app.app_context():
            u = User.query.filter_by(username='nzuser').first()
            nz_today = get_user_today(u.id)
        nz_tomorrow = nz_today + timedelta(days=1)

        self.client.post('/api/tasks/', json={'title': 'NZ Tomorrow', 'deadline': nz_tomorrow.isoformat()})
        self.client.post('/api/tasks/', json={'title': 'NZ Today', 'deadline': nz_today.isoformat()})

        res = self.client.get('/api/tasks/?filter=tomorrow').get_json()
        self.assertEqual([t['title'] for t in res], ['NZ Tomorrow'])

    def test_daily_weekly_monthly_completion_history_and_duplicate_prevention(self):
        self.register_and_login(timezone='UTC')

        # Invalid recurrence rejected
        bad = self.client.post('/api/tasks/', json={'title': 'Bad', 'recurrence_rule': 'hourly'})
        self.assertEqual(bad.status_code, 400)

        # Pure date helper checks including month-end 31st and leap year Feb 29
        anchor_31 = date(2026, 1, 31)
        feb_26 = next_recurrence_date(anchor_31, anchor_31, 'monthly')
        self.assertEqual(feb_26, date(2026, 2, 28))
        mar_26 = next_recurrence_date(feb_26, anchor_31, 'monthly')
        self.assertEqual(mar_26, date(2026, 3, 31))
        apr_26 = next_recurrence_date(mar_26, anchor_31, 'monthly')
        self.assertEqual(apr_26, date(2026, 4, 30))

        leap_anchor = date(2024, 1, 31)
        self.assertEqual(next_recurrence_date(leap_anchor, leap_anchor, 'monthly'), date(2024, 2, 29))

        fixed_now = datetime(2026, 1, 31, 9, 0, 0)
        with patch('backend.services.task_service.get_user_now', return_value=fixed_now):
            # 1. Daily task completion -> spawns tomorrow once, preserves completed record
            daily_resp = self.client.post('/api/tasks/', json={
                'title': 'Daily Standup',
                'priority': 'High',
                'deadline': '2026-01-31T09:30:00',
                'recurrence_rule': 'daily',
            })
            self.assertEqual(daily_resp.status_code, 201)
            d1 = daily_resp.get_json()
            self.assertEqual(d1['recurrence_rule'], 'daily')
            self.assertEqual(d1['recurrence_label'], 'Daily')

            done_d1 = self.client.patch(f"/api/tasks/{d1['id']}", json={'status': 'Completed'})
            self.assertEqual(done_d1.status_code, 200)
            done_data = done_d1.get_json()
            self.assertEqual(done_data['status'], 'Completed')
            self.assertEqual(done_data['deadline'], '2026-01-31T09:30:00')
            self.assertIn('next_occurrence', done_data)
            d2 = done_data['next_occurrence']
            self.assertEqual(d2['status'], 'Pending')
            self.assertEqual(d2['deadline'], '2026-02-01T09:30:00')
            self.assertEqual(d2['recurrence_series_id'], d1['recurrence_series_id'])

            # Un-completing and re-completing d1 must NOT duplicate d2
            self.client.patch(f"/api/tasks/{d1['id']}", json={'status': 'Pending'})
            re_done = self.client.patch(f"/api/tasks/{d1['id']}", json={'status': 'Completed'}).get_json()
            self.assertNotIn('next_occurrence', re_done)
            series_rows = [
                t for t in self.client.get('/api/tasks/').get_json()
                if t['recurrence_series_id'] == d1['recurrence_series_id']
            ]
            self.assertEqual(len(series_rows), 2)

            # 2. Weekly task -> preserves weekday and start/deadline span
            w1 = self.client.post('/api/tasks/', json={
                'title': 'Weekly Sync',
                'start_date': '2026-01-30T08:00:00',
                'deadline': '2026-01-31T17:00:00',
                'recurrence_rule': 'weekly',
            }).get_json()
            w_done = self.client.patch(f"/api/tasks/{w1['id']}", json={'status': 'Completed'}).get_json()
            w2 = w_done['next_occurrence']
            self.assertEqual(w2['deadline'], '2026-02-07T17:00:00')
            self.assertEqual(w2['start_date'], '2026-02-06T08:00:00')

            # 3. Monthly 31st API roundtrip: Jan 31 -> Feb 28 -> Mar 31
            m1 = self.client.post('/api/tasks/', json={
                'title': 'Month End Report',
                'deadline': '2026-01-31',
                'recurrence_rule': 'monthly',
            }).get_json()
            m2 = self.client.patch(f"/api/tasks/{m1['id']}", json={'status': 'Completed'}).get_json()['next_occurrence']
            self.assertTrue(m2['deadline'].startswith('2026-02-28'))

        # Advance mocked today to Feb 28 and complete m2 -> spawns Mar 31!
        with patch('backend.services.task_service.get_user_now', return_value=datetime(2026, 2, 28, 12, 0, 0)):
            m3 = self.client.patch(f"/api/tasks/{m2['id']}", json={'status': 'Completed'}).get_json()['next_occurrence']
            self.assertTrue(m3['deadline'].startswith('2026-03-31'))

    def test_missed_occurrences_inactivity_edit_stop_and_delete_preserves_history(self):
        self.register_and_login(timezone='UTC')

        # Simulate a stale incomplete daily task from 25 days ago and weekly from 21 days ago
        day_one = datetime(2026, 11, 1, 9, 0, 0)
        with patch('backend.services.task_service.get_user_now', return_value=day_one):
            daily = self.client.post('/api/tasks/', json={
                'title': 'Missed Daily Habit',
                'deadline': '2026-11-01T10:00:00',
                'recurrence_rule': 'daily',
            }).get_json()
            weekly = self.client.post('/api/tasks/', json={
                'title': 'Missed Weekly Review',
                'deadline': '2026-11-01T16:00:00',
                'recurrence_rule': 'weekly',
            }).get_json()

        # User returns 25 days later (2026-11-26) -> reassigned cleanly to single current tasks, zero flood
        day_return = datetime(2026, 11, 26, 11, 0, 0)
        with patch('backend.services.task_service.get_user_now', return_value=day_return):
            tasks = self.client.get('/api/tasks/').get_json()
            self.assertEqual(len(tasks), 2)
            by_title = {t['title']: t for t in tasks}
            self.assertEqual(by_title['Missed Daily Habit']['deadline'], '2026-11-26T10:00:00')
            # Weekly on Nov 1 (Sunday): latest Sunday <= Nov 26 is Nov 22 (3 weeks later)
            self.assertEqual(by_title['Missed Weekly Review']['deadline'], '2026-11-22T16:00:00')

            # Complete Daily -> preserves Nov 26 completed history & spawns Nov 27 Pending
            comp = self.client.patch(f"/api/tasks/{daily['id']}", json={'status': 'Completed'}).get_json()
            next_daily = comp['next_occurrence']
            self.assertEqual(next_daily['deadline'], '2026-11-27T10:00:00')

            # Edit recurrence from daily -> weekly on the new occurrence
            edited = self.client.patch(f"/api/tasks/{next_daily['id']}", json={'recurrence_rule': 'weekly'})
            self.assertEqual(edited.status_code, 200)
            self.assertEqual(edited.get_json()['recurrence_rule'], 'weekly')

            # Stop recurrence -> sets None, completing does NOT spawn another, completed history kept
            stopped = self.client.patch(f"/api/tasks/{next_daily['id']}", json={'recurrence_rule': None})
            self.assertEqual(stopped.status_code, 200)
            self.assertIsNone(stopped.get_json()['recurrence_rule'])

            final_done = self.client.patch(f"/api/tasks/{next_daily['id']}", json={'status': 'Completed'}).get_json()
            self.assertNotIn('next_occurrence', final_done)

            # Deleting an active occurrence preserves earlier completed occurrences
            self.client.delete(f"/api/tasks/{weekly['id']}")
            completed_history = self.client.get('/api/tasks/?filter=completed').get_json()
            self.assertEqual(len(completed_history), 2)

            # Double-check monthly end-of-month clamping invariant across 12 months
            jan = date(2025, 1, 31)
            cur = jan
            for m in range(2, 13):
                cur = next_recurrence_date(cur, jan, 'monthly')
                expected_day = min(31, py_calendar.monthrange(2025, m)[1])
                self.assertEqual(cur, date(2025, m, expected_day))


if __name__ == '__main__':
    unittest.main()
