import io
import os
import tempfile
import unittest

from backend import create_app, db


class ConnectionsFeatureTestCase(unittest.TestCase):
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

    def register_and_login(self, full_name, username, email, password='secret'):
        reg = self.client.post('/api/auth/register', json={
            'full_name': full_name,
            'username': username,
            'email': email,
            'password': password,
        })
        self.assertEqual(reg.status_code, 201)
        login = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(login.status_code, 200)
        return reg.get_json()['user']

    def login_as(self, username, password='secret'):
        self.client.get('/api/auth/logout')
        resp = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(resp.status_code, 200)

    def test_unauthenticated_connections_endpoints_return_401(self):
        self.assertEqual(self.client.get('/api/connections/').status_code, 401)
        self.assertEqual(self.client.get('/api/connections/search?q=a').status_code, 401)
        self.assertEqual(self.client.post('/api/connections/requests', json={'recipient_id': 1}).status_code, 401)

    def test_search_privacy_requests_accept_notifications_and_removal(self):
        alice = self.register_and_login('Alice Morgan', 'alice_m', 'alice.private@example.com')
        # Upload custom avatar for Alice
        valid_png = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32
        self.assertEqual(
            self.client.post(
                '/api/profile/avatar',
                data={'avatar_file': (io.BytesIO(valid_png), 'alice.png')},
                content_type='multipart/form-data',
            ).status_code,
            200,
        )

        self.client.get('/api/auth/logout')
        bob = self.register_and_login('Bob Carter', 'bob_c', 'bob.private@example.com')
        self.client.get('/api/auth/logout')
        charlie = self.register_and_login('Charlie Evans', 'charlie_e', 'charlie@example.com')

        # Search as Charlie -> finds Alice by display name/username, excludes self, hides private email/DOB
        self.login_as('charlie_e')
        search_alice = self.client.get('/api/connections/search?q=Alice').get_json()
        self.assertEqual(len(search_alice), 1)
        a_pub = search_alice[0]
        self.assertEqual(a_pub['username'], 'alice_m')
        self.assertNotIn('email', a_pub)
        self.assertNotIn('date_of_birth', a_pub)
        self.assertNotIn('alice.private@example.com', str(a_pub))
        # Unconnected stranger does not get Alice's custom avatar endpoint
        self.assertIn('/static/img/avatars/', a_pub['avatar_url'])
        self.assertEqual(self.client.get(f"/api/profile/avatar/{alice['id']}").status_code, 404)

        # Self-request rejected
        self_req = self.client.post('/api/connections/requests', json={'recipient_id': charlie['id']})
        self.assertEqual(self_req.status_code, 400)

        # Alice sends request to Bob (1)
        self.login_as('alice_m')
        req_resp = self.client.post('/api/connections/requests', json={'recipient_id': bob['id']})
        self.assertEqual(req_resp.status_code, 201)
        req_id = req_resp.get_json()['request']['id']

        # Duplicate request A->B prevented
        dup = self.client.post('/api/connections/requests', json={'recipient_id': bob['id']})
        self.assertEqual(dup.status_code, 409)

        # Alice cannot accept her own sent request (403)
        self.assertEqual(self.client.post(f'/api/connections/requests/{req_id}/accept').status_code, 403)

        # Charlie cannot accept/decline/cancel Alice->Bob request (403)
        self.login_as('charlie_e')
        self.assertEqual(self.client.post(f'/api/connections/requests/{req_id}/accept').status_code, 403)
        self.assertEqual(self.client.post(f'/api/connections/requests/{req_id}/decline').status_code, 403)
        self.assertEqual(self.client.post(f'/api/connections/requests/{req_id}/cancel').status_code, 403)

        # Bob checks incoming requests & receives notification ("wants to connect")
        self.login_as('bob_c')
        bob_over = self.client.get('/api/connections/').get_json()
        self.assertEqual(len(bob_over['incoming_requests']), 1)
        self.assertEqual(bob_over['incoming_requests'][0]['user']['username'], 'alice_m')
        # Reverse duplicate request B->A while pending rejected
        self.assertEqual(self.client.post('/api/connections/requests', json={'recipient_id': alice['id']}).status_code, 409)

        bob_notifs = self.client.get('/api/notifications/').get_json()['notifications']
        self.assertTrue(any('wants to connect' in (n['description'] or '').lower() for n in bob_notifs))
        self.assertTrue(any(n['link'] == '/connections' for n in bob_notifs))

        # Bob accepts request -> connection established on both sides!
        acc = self.client.post(f'/api/connections/requests/{req_id}/accept')
        self.assertEqual(acc.status_code, 200)
        self.assertEqual(acc.get_json()['status'], 'Accepted')

        # Re-accepting or declining same request returns 409
        self.assertEqual(self.client.post(f'/api/connections/requests/{req_id}/accept').status_code, 409)

        # Both Bob & Alice see each other in My Connections (and connected Bob can view Alice's custom avatar & public profile)
        bob_after = self.client.get('/api/connections/?q=Alice').get_json()
        self.assertEqual(len(bob_after['connections']), 1)
        self.assertEqual(bob_after['connections'][0]['connection_status'], 'connected')
        self.assertIsNotNone(bob_after['connections'][0]['connected_at'])
        self.assertIn(f"/api/profile/avatar/{alice['id']}", bob_after['connections'][0]['avatar_url'])
        self.assertEqual(self.client.get(bob_after['connections'][0]['avatar_url']).status_code, 200)

        pub_alice = self.client.get(f"/api/connections/users/{alice['id']}").get_json()
        self.assertEqual(pub_alice['connection_status'], 'connected')
        self.assertNotIn('email', pub_alice)

        # Alice receives acceptance notification & sees Bob in her My Connections
        self.login_as('alice_m')
        alice_notifs = self.client.get('/api/notifications/').get_json()['notifications']
        self.assertTrue(any('Accepted Your Connection Request' in n['title'] for n in alice_notifs))
        alice_conns = self.client.get('/api/connections/').get_json()['connections']
        self.assertEqual([c['username'] for c in alice_conns], ['bob_c'])

        # Remove connection -> removed from both sides and custom avatar access revoked again
        rem = self.client.delete(f"/api/connections/{bob['id']}")
        self.assertEqual(rem.status_code, 200)
        self.assertEqual(self.client.get('/api/connections/').get_json()['connections'], [])

        self.login_as('bob_c')
        self.assertEqual(self.client.get('/api/connections/').get_json()['connections'], [])
        self.assertEqual(self.client.get(f"/api/profile/avatar/{alice['id']}").status_code, 404)

    def test_decline_cancel_and_account_deletion_cleanup(self):
        self.register_and_login('Alice Two', 'alice2', 'alice2@example.com')
        self.client.get('/api/auth/logout')
        bob = self.register_and_login('Bob Two', 'bob2', 'bob2@example.com')

        # 1. Decline flow + re-request allowed after decline
        self.login_as('alice2')
        r1 = self.client.post('/api/connections/requests', json={'recipient_id': bob['id']}).get_json()['request']['id']

        self.login_as('bob2')
        dec = self.client.post(f'/api/connections/requests/{r1}/decline')
        self.assertEqual(dec.status_code, 200)
        self.assertEqual(dec.get_json()['status'], 'Declined')
        self.assertEqual(self.client.get('/api/connections/').get_json()['incoming_requests'], [])

        # 2. Cancel flow by sender
        self.login_as('alice2')
        r2 = self.client.post('/api/connections/requests', json={'recipient_id': bob['id']}).get_json()['request']['id']
        self.assertEqual(len(self.client.get('/api/connections/').get_json()['outgoing_requests']), 1)

        can = self.client.post(f'/api/connections/requests/{r2}/cancel')
        self.assertEqual(can.status_code, 200)
        self.assertEqual(can.get_json()['status'], 'Cancelled')
        self.assertEqual(self.client.get('/api/connections/').get_json()['outgoing_requests'], [])

        # 3. Connect and verify account deletion cleans up Connections safely
        r3 = self.client.post('/api/connections/requests', json={'recipient_id': bob['id']}).get_json()['request']['id']
        self.login_as('bob2')
        self.assertEqual(self.client.post(f'/api/connections/requests/{r3}/accept').status_code, 200)

        self.login_as('alice2')
        del_resp = self.client.delete('/api/profile/', json={'password': 'secret'})
        self.assertEqual(del_resp.status_code, 200)

        self.login_as('bob2')
        self.assertEqual(self.client.get('/api/connections/').get_json()['connections'], [])
        self.assertEqual(self.client.get('/api/connections/search?q=alice2').get_json(), [])


if __name__ == '__main__':
    unittest.main()
