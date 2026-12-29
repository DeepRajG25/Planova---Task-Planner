import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from backend import create_app, db
from backend.models import Notification, Routine, RoutineOccurrence, Task
from backend.services.notification_service import sync_routine_notifications
from backend.services.scheduler_service import (
    ensure_user_occurrences,
    iter_routine_dates,
)


class SchedulerModuleTestCase(unittest.TestCase):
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

    def _register_and_login(self, username='alice', email='alice@example.com', password='secret'):
        self.client.post('/api/auth/register', json={
            'full_name': username.title(),
            'username': username,
            'email': email,
            'password': password,
        })
        resp = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(resp.status_code, 200)

    def test_weekly_routine_multiple_weekdays_and_idempotent_generation(self):
        self._register_and_login()
        today = date.today()
        resp = self.client.post('/api/scheduler/routines', json={
            'title': 'Gym Workout',
            'category': 'Health & Fitness',
            'recurrence_type': 'weekly',
            'recurrence_config': {'weekdays': [0, 2, 4], 'interval_weeks': 1},
            'start_time': '07:00',
            'end_time': '08:00',
            'start_date': today.isoformat(),
            'reminder_enabled': True,
            'reminder_minutes': 30,
        })
        self.assertEqual(resp.status_code, 201)
        data = resp.get_json()
        self.assertEqual(data['title'], 'Gym Workout')
        self.assertEqual(data['recurrence_summary'], 'Every Mon, Wed, Fri')

        with self.app.app_context():
            routine = Routine.query.get(data['id'])
            user_id = routine.user_id
            count_before = RoutineOccurrence.query.filter_by(routine_id=routine.id).count()
            self.assertGreater(count_before, 0)
            # Re-running occurrence generation must never create duplicates
            added = ensure_user_occurrences(user_id, today, today + timedelta(days=60))
            self.assertEqual(added, 0)
            count_after = RoutineOccurrence.query.filter_by(routine_id=routine.id).count()
            self.assertEqual(count_before, count_after)
            # Never creates Task duplicates
            self.assertEqual(Task.query.filter_by(user_id=user_id).count(), 0)

    def test_monthly_patterns_edge_cases_and_leap_year(self):
        with self.app.app_context():
            # Fixed day 31 clamps to Feb 28 (2026) and Feb 29 (2024 leap year)
            r_dom = Routine(
                user_id=1,
                title='Month End Review',
                recurrence_type='monthly',
                recurrence_config='{"mode": "day_of_month", "day": 31, "interval_months": 1}',
                start_date=date(2024, 1, 1),
            )
            dates_2024 = iter_routine_dates(r_dom, date(2024, 1, 1), date(2024, 4, 30))
            self.assertEqual(dates_2024, [date(2024, 1, 31), date(2024, 2, 29), date(2024, 3, 31), date(2024, 4, 30)])

            r_last = Routine(
                user_id=1,
                title='Last Day Planning',
                recurrence_type='monthly',
                recurrence_config='{"mode": "day_of_month", "day": "last", "interval_months": 1}',
                start_date=date(2026, 1, 1),
            )
            self.assertEqual(
                iter_routine_dates(r_last, date(2026, 1, 1), date(2026, 3, 31)),
                [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31)],
            )

            # First Monday of every month
            r_first_mon = Routine(
                user_id=1,
                title='First Monday Sync',
                recurrence_type='monthly',
                recurrence_config='{"mode": "nth_weekday", "week": 1, "weekday": 0, "interval_months": 1}',
                start_date=date(2026, 1, 1),
            )
            self.assertEqual(
                iter_routine_dates(r_first_mon, date(2026, 1, 1), date(2026, 3, 31)),
                [date(2026, 1, 5), date(2026, 2, 2), date(2026, 3, 2)],
            )

            # Last Sunday of every month
            r_last_sun = Routine(
                user_id=1,
                title='Deep Cleaning',
                recurrence_type='monthly',
                recurrence_config='{"mode": "nth_weekday", "week": -1, "weekday": 6, "interval_months": 1}',
                start_date=date(2026, 1, 1),
            )
            self.assertEqual(
                iter_routine_dates(r_last_sun, date(2026, 1, 1), date(2026, 3, 31)),
                [date(2026, 1, 25), date(2026, 2, 22), date(2026, 3, 29)],
            )

            # 5th Monday skipped in months without a 5th Monday (Feb 2026 has 4 Mondays)
            r_fifth = Routine(
                user_id=1,
                title='Fifth Monday Bonus',
                recurrence_type='monthly',
                recurrence_config='{"mode": "nth_weekday", "week": 5, "weekday": 0, "interval_months": 1}',
                start_date=date(2026, 1, 1),
            )
            self.assertEqual(
                iter_routine_dates(r_fifth, date(2026, 1, 1), date(2026, 3, 31)),
                [date(2026, 3, 30)],
            )

            # Every 2 months
            r_bimonthly = Routine(
                user_id=1,
                title='AC Filter Check',
                recurrence_type='monthly',
                recurrence_config='{"mode": "day_of_month", "day": 10, "interval_months": 2}',
                start_date=date(2026, 1, 1),
            )
            self.assertEqual(
                iter_routine_dates(r_bimonthly, date(2026, 1, 1), date(2026, 6, 30)),
                [date(2026, 1, 10), date(2026, 3, 10), date(2026, 5, 10)],
            )

    def test_complete_skip_pause_resume_edit_and_delete_routine(self):
        self._register_and_login()
        today = date.today()
        created = self.client.post('/api/scheduler/routines', json={
            'title': 'Evening Walk',
            'category': 'Health & Fitness',
            'recurrence_type': 'weekly',
            'recurrence_config': {'weekdays': [0, 1, 2, 3, 4, 5, 6], 'interval_weeks': 1},
            'start_time': '18:00',
            'start_date': today.isoformat(),
        }).get_json()
        rid = created['id']
        occs = created['upcoming_occurrences']
        self.assertGreaterEqual(len(occs), 2)

        # Complete first occurrence; second stays Pending & routine remains active
        comp = self.client.post(f"/api/scheduler/occurrences/{occs[0]['id']}/complete")
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.get_json()['status'], 'Completed')

        skip = self.client.post(f"/api/scheduler/occurrences/{occs[1]['id']}/skip")
        self.assertEqual(skip.status_code, 200)
        self.assertEqual(skip.get_json()['status'], 'Skipped')

        # Pause routine
        paused = self.client.post(f'/api/scheduler/routines/{rid}/pause')
        self.assertEqual(paused.status_code, 200)
        self.assertFalse(paused.get_json()['is_active'])

        # Paused routines are excluded from default occurrences query
        start_s = today.isoformat()
        end_s = (today + timedelta(days=7)).isoformat()
        hidden = self.client.get(f'/api/scheduler/occurrences?start={start_s}&end={end_s}').get_json()
        self.assertEqual(hidden, [])

        # Resume routine
        resumed = self.client.post(f'/api/scheduler/routines/{rid}/resume')
        self.assertEqual(resumed.status_code, 200)
        self.assertTrue(resumed.get_json()['is_active'])

        # Edit routine preserves Completed and Skipped history
        edited = self.client.patch(f'/api/scheduler/routines/{rid}', json={
            'title': 'Brisk Walk',
            'start_time': '18:30',
            'apply_scope': 'future',
        })
        self.assertEqual(edited.status_code, 200)
        updated_occs = edited.get_json()['upcoming_occurrences']
        statuses = {o['id']: o['status'] for o in updated_occs}
        self.assertEqual(statuses.get(occs[0]['id']), 'Completed')
        self.assertEqual(statuses.get(occs[1]['id']), 'Skipped')

        # Delete routine cascades occurrences
        deleted = self.client.delete(f'/api/scheduler/routines/{rid}')
        self.assertEqual(deleted.status_code, 200)
        with self.app.app_context():
            self.assertEqual(RoutineOccurrence.query.filter_by(routine_id=rid).count(), 0)

    def test_bulk_creation_and_conflict_detection(self):
        self._register_and_login()
        today_s = date.today().isoformat()

        # Conflict rejected with 409
        conflict_resp = self.client.post('/api/scheduler/routines/bulk', json={
            'items': [
                {
                    'title': 'Yoga',
                    'category': 'Health & Fitness',
                    'recurrence_type': 'weekly',
                    'recurrence_config': {'weekdays': [0, 2], 'interval_weeks': 1},
                    'start_time': '07:00',
                    'end_time': '08:00',
                    'start_date': today_s,
                },
                {
                    'title': 'Jogging',
                    'category': 'Health & Fitness',
                    'recurrence_type': 'weekly',
                    'recurrence_config': {'weekdays': [0], 'interval_weeks': 1},
                    'start_time': '07:30',
                    'end_time': '08:30',
                    'start_date': today_s,
                },
            ],
        })
        self.assertEqual(conflict_resp.status_code, 409)
        self.assertIn('conflicts', conflict_resp.get_json().get('details', {}))

        # Non-overlapping succeeds
        ok_resp = self.client.post('/api/scheduler/routines/bulk', json={
            'items': [
                {
                    'title': 'Yoga',
                    'category': 'Health & Fitness',
                    'recurrence_type': 'weekly',
                    'recurrence_config': {'weekdays': [0, 2], 'interval_weeks': 1},
                    'start_time': '07:00',
                    'end_time': '08:00',
                    'start_date': today_s,
                },
                {
                    'title': 'Study Block',
                    'category': 'Academics',
                    'recurrence_type': 'weekly',
                    'recurrence_config': {'weekdays': [0, 2], 'interval_weeks': 1},
                    'start_time': '09:00',
                    'end_time': '10:30',
                    'start_date': today_s,
                },
            ],
        })
        self.assertEqual(ok_resp.status_code, 201)
        self.assertEqual(ok_resp.get_json()['created_count'], 2)

    def test_meal_planner_calendar_dashboard_and_notifications(self):
        self._register_and_login()
        today = date.today()
        ws = today - timedelta(days=today.weekday())

        # Create a recurring meal and a weekly routine
        meal = self.client.post('/api/scheduler/routines', json={
            'entry_type': 'meal',
            'title': 'Oats & Berries',
            'meal_type': 'Breakfast',
            'recurrence_type': 'weekly',
            'recurrence_config': {'weekdays': [today.weekday()], 'interval_weeks': 1},
            'start_time': '08:00',
            'start_date': ws.isoformat(),
            'reminder_enabled': True,
            'reminder_minutes': 15,
        })
        self.assertEqual(meal.status_code, 201)

        # Weekly meal matrix contains it
        matrix = self.client.get(f'/api/scheduler/meals/weekly?week_start={ws.isoformat()}').get_json()
        today_entry = next(d for d in matrix['days'] if d['date'] == today.isoformat())
        self.assertEqual(len(today_entry['by_type']['Breakfast']), 1)

        # Calendar integration includes meal without duplicating Tasks
        cal_items = self.client.get(
            f'/api/calendar/events?start={today.isoformat()}&end={today.isoformat()}'
        ).get_json()
        self.assertTrue(any(i.get('source') == 'meal' and i['title'] == 'Oats & Berries' for i in cal_items))
        with self.app.app_context():
            self.assertEqual(Task.query.count(), 0)

        # Dashboard summary includes scheduler stats
        summary = self.client.get('/summary').get_json()
        self.assertIn('scheduler', summary)
        self.assertEqual(summary['scheduler']['active_routines'], 1)
        self.assertEqual(len(summary['scheduler']['todays_meals']), 1)

        # Scheduler UI page renders cleanly
        page = self.client.get('/scheduler')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'Scheduler &amp; Routines', page.data)

    def test_authorization_isolation_and_validation(self):
        self._register_and_login('alice', 'alice@example.com')
        created = self.client.post('/api/scheduler/routines', json={
            'title': 'Alice Routine',
            'category': 'Personal',
            'recurrence_type': 'weekly',
            'recurrence_config': {'weekdays': [0], 'interval_weeks': 1},
            'start_date': date.today().isoformat(),
        }).get_json()
        rid = created['id']
        occ_id = created['upcoming_occurrences'][0]['id']

        # Invalid payloads return 400
        self.assertEqual(self.client.post('/api/scheduler/routines', json={
            'title': '',
            'recurrence_type': 'weekly',
            'recurrence_config': {'weekdays': [0]},
        }).status_code, 400)
        self.assertEqual(self.client.post('/api/scheduler/routines', json={
            'title': 'Bad Time',
            'recurrence_type': 'weekly',
            'recurrence_config': {'weekdays': [0]},
            'start_time': '10:00',
            'end_time': '09:00',
        }).status_code, 400)
        self.assertEqual(self.client.post('/api/scheduler/routines', json={
            'title': 'Bad Dates',
            'recurrence_type': 'weekly',
            'recurrence_config': {'weekdays': [0]},
            'start_date': '2026-12-20',
            'end_date': '2026-12-10',
        }).status_code, 400)

        # Switch to Bob and verify strict isolation
        self.client.get('/api/auth/logout')
        self._register_and_login('bob', 'bob@example.com')
        self.assertEqual(self.client.get(f'/api/scheduler/routines/{rid}').status_code, 404)
        self.assertEqual(self.client.patch(f'/api/scheduler/routines/{rid}', json={'title': 'Hacked'}).status_code, 404)
        self.assertEqual(self.client.delete(f'/api/scheduler/routines/{rid}').status_code, 404)
        self.assertEqual(self.client.post(f'/api/scheduler/occurrences/{occ_id}/complete').status_code, 404)

    def test_routine_notification_dedupe(self):
        self._register_and_login()
        now = datetime.now()
        today = now.date()
        # Schedule a routine 2 hours earlier today so it triggers a missed reminder
        earlier = (now - timedelta(hours=2)).strftime('%H:%M')
        if now.hour >= 2:
            self.client.post('/api/scheduler/routines', json={
                'title': 'Morning Stretch',
                'category': 'Health & Fitness',
                'recurrence_type': 'weekly',
                'recurrence_config': {'weekdays': [today.weekday()], 'interval_weeks': 1},
                'start_time': earlier,
                'start_date': today.isoformat(),
                'reminder_enabled': True,
                'reminder_minutes': 15,
            })
            with self.app.app_context():
                uid = Routine.query.first().user_id
                first = sync_routine_notifications(uid)
                second = sync_routine_notifications(uid)
                self.assertGreaterEqual(first, 1)
                self.assertEqual(second, 0)
                self.assertEqual(Notification.query.filter_by(user_id=uid, category='routine').count(), 1)


if __name__ == '__main__':
    unittest.main()
