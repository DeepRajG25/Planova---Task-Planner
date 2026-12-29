import io
import struct
import unittest
import zlib

from backend import create_app, db
from backend.models import ProfilePhoto, User
from werkzeug.security import generate_password_hash


def png(color):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    header = struct.pack('>IIBBBBB', 256, 256, 8, 2, 0, 0, 0)
    pixels = (b'\0' + bytes(color) * 256) * 256
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'tEXt', b'Comment\0private metadata') + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b'')


class PhotoTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:'})
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()
            user = User(username='photo_user', email='photo@example.com', password_hash=generate_password_hash('secret'))
            other = User(username='other_photo_user', email='other@example.com', password_hash='unused')
            db.session.add_all([user, other])
            db.session.commit()
            self.uid, self.other_id = user.id, other.id

    def login(self, uid):
        with self.client.session_transaction() as session:
            session['user_id'] = uid

    def upload(self, raw):
        return self.client.post('/api/profile/photo', data={'photo': (io.BytesIO(raw), 'profile.png')}, content_type='multipart/form-data')

    def test_upload_replace_and_isolation(self):
        self.assertEqual(self.upload(png((50, 100, 200))).status_code, 401)
        self.login(self.uid)
        self.assertEqual(self.upload(b'not an image').status_code, 400)
        self.assertEqual(self.upload(png((1, 2, 3))[:-3]).status_code, 400)
        response = self.upload(png((50, 100, 200)))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['user']['avatar'], 'custom')
        self.assertEqual(self.client.get('/api/profile').json['avatar_url'], '/api/profile/photo')
        photo = self.client.get('/api/profile/photo')
        self.assertEqual(photo.mimetype, 'image/png')
        self.assertNotIn(b'private metadata', photo.data)
        self.assertIn('no-store', photo.headers['Cache-Control'])
        self.assertIn(b'/api/profile/photo', self.client.get('/').data)
        self.assertIn(b'id="profile-photo-form"', self.client.get('/profile').data)
        self.assertEqual(self.upload(png((200, 10, 20))).status_code, 200)
        self.assertNotEqual(self.client.get('/api/profile/photo').data, photo.data)
        self.login(self.other_id)
        self.assertEqual(self.client.get('/api/profile/photo').status_code, 404)
        self.login(self.uid)
        self.assertEqual(self.client.patch('/api/profile/', json={'avatar': 'avatar-01'}).status_code, 200)
        self.assertEqual(self.client.get('/api/profile/photo').status_code, 404)
        with self.app.app_context():
            self.assertIsNone(db.session.get(ProfilePhoto, self.uid))

    def test_account_delete_removes_photo(self):
        self.login(self.uid)
        self.assertEqual(self.upload(png((30, 40, 50))).status_code, 200)
        self.assertEqual(self.client.delete('/api/profile/', json={'password': 'secret'}).status_code, 200)
        with self.app.app_context():
            self.assertIsNone(db.session.get(ProfilePhoto, self.uid))
