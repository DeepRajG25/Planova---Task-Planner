import unittest

from backend import create_app, db
from backend.models import User


class LoginTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            'TESTING': True,
            'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:',
        })
        with self.app.app_context():
            db.create_all()
        self.client = self.app.test_client()

    def register(self, username='example', email='example@example.com'):
        response = self.client.post('/api/auth/register', json={
            'full_name': 'Example User',
            'username': username,
            'email': email,
            'password': 'original-password',
        })
        self.assertEqual(response.status_code, 201)

    def login(self, identifier, password='original-password'):
        return self.client.post('/api/auth/login', data={
            'username': identifier,
            'password': password,
        })

    def test_login_with_username_or_email(self):
        self.register()
        for identifier in ('example', ' Example ', 'EXAMPLE', 'EXAMPLE@example.com'):
            with self.subTest(identifier=identifier):
                self.assertEqual(self.login(identifier).status_code, 200)
                self.assertEqual(self.client.get('/').status_code, 200)
                self.client.get('/api/auth/logout')
        self.assertEqual(self.login('example', 'wrong-password').status_code, 401)
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_ambiguous_case_insensitive_username_is_rejected(self):
        self.register('example', 'one@example.com')
        self.register('Example', 'two@example.com')
        self.assertEqual(self.login('EXAMPLE').status_code, 401)
        self.assertEqual(self.login('example').status_code, 200)
        self.client.get('/api/auth/logout')
        self.assertEqual(self.login('Example').status_code, 200)

    def test_local_password_reset_preserves_account(self):
        self.register()
        with self.app.app_context():
            user_id = User.query.filter_by(username='example').one().id
        result = self.app.test_cli_runner().invoke(
            args=['reset-password', 'example'],
            input='new-password\nnew-password\n',
        )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.login('example', 'original-password').status_code, 401)
        self.assertEqual(self.login('example', 'new-password').status_code, 200)
        with self.app.app_context():
            self.assertEqual(User.query.filter_by(username='example').one().id, user_id)

    def test_session_survives_navigation_and_unrelated_flask_cookie(self):
        self.register()
        response = self.login('example')
        self.assertEqual(response.status_code, 200)
        session_cookie = self.client.get_cookie('planova_session')
        self.assertIsNotNone(session_cookie)
        self.assertEqual(session_cookie.path, '/')
        self.assertTrue(session_cookie.http_only)
        # A different Flask app on localhost can write its own default cookie.
        self.client.set_cookie('session', 'unrelated-app-cookie')
        for path in ('/', '/tasks', '/calendar', '/feedback', '/profile', '/'):
            with self.subTest(path=path):
                page = self.client.get(path)
                self.assertEqual(page.status_code, 200)
                self.assertIn('no-store', page.headers['Cache-Control'])
        self.assertEqual(self.client.get('/api/auth/logout').status_code, 302)
        protected = self.client.get('/tasks')
        self.assertEqual(protected.status_code, 302)
        self.assertIn('/api/auth/login', protected.headers['Location'])
        self.assertIn('no-store', protected.headers['Cache-Control'])


if __name__ == '__main__':
    unittest.main()
