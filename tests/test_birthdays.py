import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from backend import create_app, db
from backend.models import BirthdayReminder, Notification, User
from backend.services.calendar_service import birthday_date_for_year


class BirthdayReminderTestCase(unittest.TestCase):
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

    def register_and_login(self, username='alice', email='alice@example.com', password='secret', timezone='UTC'):
        reg = self.client.post('/api/auth/register', json={
            'full_name': username.title(),
            'username': username,
            'email': email,
            'password': password,
        })
        self.assertEqual(reg.status_code, 201)
        if timezone != 'UTC':
            with self.app.app_context():
                u = User.query.filter_by(username=username).first()
                u.timezone = timezone
                db.session.commit()
        login = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(login.status_code, 200)

    def test_1_to_4_add_multiple_edit_delete_and_validation(self):
        self.register_and_login()

        # Future DOB rejected
        future = (datetime.now().date() + timedelta(days=5)).isoformat()
        bad_future = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Future Baby',
            'date_of_birth': future,
            'reminder_days': [0],
        })
        self.assertEqual(bad_future.status_code, 400)

        # Invalid reminder offset rejected
        bad_offset = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Bad Offset',
            'date_of_birth': '1995-04-10',
            'reminder_days': [14],
        })
        self.assertEqual(bad_offset.status_code, 400)

        # 1. Add a birthday
        b1 = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Priya Sharma',
            'date_of_birth': '1998-06-15',
            'reminder_days': [0, 1, 7],
            'notes': 'Loves dark chocolate',
        })
        self.assertEqual(b1.status_code, 201)
        b1_data = b1.get_json()
        self.assertEqual(b1_data['person_name'], 'Priya Sharma')
        self.assertEqual(b1_data['reminder_days'], [0, 1, 7])
        self.assertEqual(b1_data['recurring'], 'Yearly')

        # Duplicate person + DOB rejected
        dup = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'priya sharma',
            'date_of_birth': '1998-06-15',
            'reminder_days': [0],
        })
        self.assertEqual(dup.status_code, 409)

        # 2. Add multiple birthdays
        b2 = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Rohan Verma',
            'date_of_birth': '1994-11-20',
            'reminder_days': [0, 3],
        })
        self.assertEqual(b2.status_code, 201)
        all_bdays = self.client.get('/api/calendar/birthdays').get_json()
        self.assertEqual(len(all_bdays), 2)

        # 3. Edit birthday
        upd = self.client.patch(f"/api/calendar/birthdays/{b1_data['id']}", json={
            'person_name': 'Priya K. Sharma',
            'reminder_days': [0, 3],
            'notes': 'Updated note',
        })
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.get_json()['person_name'], 'Priya K. Sharma')
        self.assertEqual(upd.get_json()['reminder_days'], [0, 3])

        # 4. Delete birthday
        d_resp = self.client.delete(f"/api/calendar/birthdays/{b2.get_json()['id']}")
        self.assertEqual(d_resp.status_code, 200)
        self.assertEqual(len(self.client.get('/api/calendar/birthdays').get_json()), 1)

    def test_5_and_6_yearly_recurrence_and_leap_year_handling(self):
        self.register_and_login()

        # Pure helper check for leap vs non-leap year
        leap_dob = date(2000, 2, 29)
        self.assertEqual(birthday_date_for_year(leap_dob, 2026), date(2026, 2, 28))
        self.assertEqual(birthday_date_for_year(leap_dob, 2028), date(2028, 2, 29))

        resp = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Leap Year Friend',
            'date_of_birth': '2000-02-29',
            'reminder_days': [0],
        })
        self.assertEqual(resp.status_code, 201)

        # Appears on Feb 28 in non-leap year 2027 and Feb 29 in leap year 2028
        y2027 = self.client.get('/api/calendar/events?start=2027-02-01&end=2027-03-05').get_json()
        y2028 = self.client.get('/api/calendar/events?start=2028-02-01&end=2028-03-05').get_json()
        self.assertEqual(len(y2027), 1)
        self.assertEqual(y2027[0]['source'], 'birthday')
        self.assertEqual(y2027[0]['occurrence_date'], '2027-02-28')
        self.assertEqual(len(y2028), 1)
        self.assertEqual(y2028[0]['occurrence_date'], '2028-02-29')

    def test_7_8_12_calendar_integration_upcoming_display_and_existing_items(self):
        self.register_and_login()
        from backend.services.calendar_service import get_user_today
        with self.app.app_context():
            u = User.query.filter_by(username='alice').first()
            today = get_user_today(u.id)
        in_two_days = today + timedelta(days=2)
        in_five_days = today + timedelta(days=5)

        # Create birthday in 2 days (from a past birth year)
        b_dob = date(1995, in_two_days.month, in_two_days.day)
        if in_two_days.month == 2 and in_two_days.day == 29:
            b_dob = date(2000, 2, 29)
        self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Ananya',
            'date_of_birth': b_dob.isoformat(),
            'reminder_days': [0, 1, 3],
        })

        # Also create an existing standalone event and task deadline
        self.client.post('/api/calendar/events', json={
            'title': 'Sprint Demo',
            'start': f'{today}T14:00:00',
            'end': f'{today}T15:00:00',
        })
        self.client.post('/api/tasks/', json={
            'title': 'Submit Proposal',
            'priority': 'High',
            'deadline': in_five_days.isoformat(),
        })

        # 8. Calendar events endpoint includes all 3 sources
        cal_items = self.client.get(
            f'/api/calendar/events?start={today}&end={in_five_days}'
        ).get_json()
        sources = {i['source'] for i in cal_items}
        self.assertEqual(sources, {'event', 'task', 'birthday'})

        bday_item = next(i for i in cal_items if i['source'] == 'birthday')
        self.assertEqual(bday_item['color'], '#eab308')
        self.assertEqual(bday_item['person_name'], 'Ananya')
        self.assertEqual(bday_item['recurring'], 'Yearly')

        # 7. Upcoming endpoint returns birthdays chronologically with days_remaining & recurring
        upcoming = self.client.get('/api/calendar/upcoming').get_json()
        up_bday = next(i for i in upcoming if i['source'] == 'birthday')
        self.assertEqual(up_bday['person_name'], 'Ananya')
        self.assertEqual(up_bday['days_remaining'], 2)
        self.assertEqual(up_bday['recurring'], 'Yearly')

        # Verify chronological ordering
        starts = [i['start'] for i in upcoming]
        self.assertEqual(starts, sorted(starts))

    def test_9_and_10_birthday_notifications_dedupe_and_deleted_cleanup(self):
        self.register_and_login(timezone='Asia/Kolkata')
        from backend.services.calendar_service import get_user_today
        with self.app.app_context():
            u = User.query.filter_by(username='alice').first()
            user_today = get_user_today(u.id)

        # Birthday today (0 days) and birthday in 3 days
        today_dob = date(1996, user_today.month, user_today.day)
        in_3_days = user_today + timedelta(days=3)
        three_day_dob = date(1997, in_3_days.month, in_3_days.day)

        b_today = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Today Friend',
            'date_of_birth': today_dob.isoformat(),
            'reminder_days': [0],
        }).get_json()
        b_soon = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Three Day Friend',
            'date_of_birth': three_day_dob.isoformat(),
            'reminder_days': [3],
        }).get_json()

        # 9. Poll notifications -> generates 2 birthday notifications
        n1 = self.client.get('/api/notifications/').get_json()
        self.assertEqual(n1['unread_count'], 2)
        titles = [n['title'] for n in n1['notifications']]
        self.assertTrue(any('Today Friend' in t for t in titles))
        self.assertTrue(any('Three Day Friend' in t for t in titles))

        # 10. Second poll does NOT duplicate notifications
        n2 = self.client.get('/api/notifications/').get_json()
        self.assertEqual(n2['unread_count'], 2)
        self.assertEqual(len(n2['notifications']), 2)

        # Deleting a birthday cleans up its notifications and never re-emits them
        self.client.delete(f"/api/calendar/birthdays/{b_soon['id']}")
        n3 = self.client.get('/api/notifications/').get_json()
        self.assertEqual(n3['unread_count'], 1)
        self.assertFalse(any('Three Day Friend' in n['title'] for n in n3['notifications']))

        with self.app.app_context():
            self.assertEqual(BirthdayReminder.query.count(), 1)
            self.assertEqual(Notification.query.filter_by(category='birthday').count(), 1)
            self.assertTrue(Notification.query.filter(Notification.dedupe_key.like(f"birthday-{b_today['id']}-%")).first())

    def test_11_user_specific_access_restrictions(self):
        self.register_and_login(username='user1', email='u1@example.com')
        b = self.client.post('/api/calendar/birthdays', json={
            'person_name': 'Private Birthday',
            'date_of_birth': '1992-08-12',
            'reminder_days': [0, 1],
        }).get_json()

        self.client.get('/api/auth/logout')
        self.register_and_login(username='user2', email='u2@example.com')

        self.assertEqual(self.client.get('/api/calendar/birthdays').get_json(), [])
        self.assertEqual(
            self.client.patch(f"/api/calendar/birthdays/{b['id']}", json={'person_name': 'Hacked'}).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/api/calendar/birthdays/{b['id']}").status_code,
            404,
        )


if __name__ == '__main__':
    unittest.main()
