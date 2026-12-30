import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from flask_migrate import upgrade
from sqlalchemy.engine import make_url

from backend.config import configure_deployment
from backend import create_app, db


class DeploymentConfigTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SECRET_KEY='test-secret-for-deployment-config-only-123456',
            SQLALCHEMY_DATABASE_URI='postgresql://postgres:password@localhost/planova',
            MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        )

    @patch.dict(os.environ, {'VERCEL': '1'})
    def test_vercel_requires_postgres_tls_and_small_connection_pool(self):
        configure_deployment(self.app)
        self.assertEqual(make_url(self.app.config['SQLALCHEMY_DATABASE_URI']).query['sslmode'], 'require')
        self.assertEqual(self.app.config['SQLALCHEMY_ENGINE_OPTIONS']['pool_size'], 1)
        self.assertEqual(self.app.config['SQLALCHEMY_ENGINE_OPTIONS']['max_overflow'], 0)
        self.assertTrue(self.app.config['SESSION_COOKIE_SECURE'])
        self.assertLess(self.app.config['MAX_CONTENT_LENGTH'], 4_500_000)

    @patch.dict(os.environ, {'VERCEL': '1'})
    def test_vercel_rejects_insecure_config(self):
        for key, value in (
            ('SQLALCHEMY_DATABASE_URI', 'sqlite:///local.db'),
            ('SQLALCHEMY_DATABASE_URI', 'postgresql://postgres:password@localhost/planova?sslmode=disable'),
            ('SECRET_KEY', 'change-this-to-a-random-secret-key'),
        ):
            with self.subTest(key=key, value=value), patch.dict(self.app.config, {key: value}):
                with self.assertRaises(RuntimeError):
                    configure_deployment(self.app)


class DeploymentMigrationTests(unittest.TestCase):
    def test_fresh_migration_readiness_and_login(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, 'fresh.db').as_posix()
            app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': f'sqlite:///{path}'})
            try:
                client = app.test_client()
                self.assertEqual(client.get('/api/ready').status_code, 503)
                with app.app_context():
                    upgrade(directory=str(Path(__file__).resolve().parents[1] / 'migrations'))
                self.assertEqual(client.get('/api/ready').get_json(), {'status': 'ready'})
                self.assertEqual(client.post('/api/auth/register', json={
                    'full_name': 'Deployment Check', 'username': 'deploycheck',
                    'email': 'deploycheck@example.com', 'password': 'test-password',
                }).status_code, 201)
                self.assertEqual(client.post('/api/auth/login', json={
                    'username': 'deploycheck', 'password': 'test-password',
                }).status_code, 200)
            finally:
                with app.app_context():
                    db.session.remove()
                    db.engine.dispose()
