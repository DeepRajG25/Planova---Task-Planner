import io
import os
import tempfile
import unittest
from datetime import date, timedelta

from backend import create_app, db
from backend.models import CollabSpaceFile, Notification, Task, User


class CollabSpaceTestCase(unittest.TestCase):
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

    def _register_and_login(self, username, email, password='secret'):
        self.client.post('/api/auth/register', json={
            'full_name': username.title(),
            'username': username,
            'email': email,
            'password': password,
        })
        resp = self.client.post('/api/auth/login', json={'username': username, 'password': password})
        self.assertEqual(resp.status_code, 200)
        with self.app.app_context():
            return User.query.filter_by(username=username).one().id

    def test_space_lifecycle_join_workflow_roles_and_isolation(self):
        alice_id = self._register_and_login('alice', 'alice@example.com')

        # Create space
        created = self.client.post('/api/collabspace/spaces', json={
            'name': 'MCA Batch 2026',
            'category': 'Academic',
            'description': 'Unified classroom space',
            'tags': 'mca, exams',
        })
        self.assertEqual(created.status_code, 201)
        sid = created.get_json()['id']
        self.assertEqual(created.get_json()['my_role'], 'owner')

        # Bob registers, discovers space, cannot access private space before approval
        self.client.get('/api/auth/logout')
        bob_id = self._register_and_login('bob', 'bob@example.com')
        found = self.client.get('/api/collabspace/discover?q=MCA').get_json()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['join_status'], 'none')
        self.assertEqual(self.client.get(f'/api/collabspace/spaces/{sid}').status_code, 403)

        # Bob requests to join
        req = self.client.post(f'/api/collabspace/spaces/{sid}/join-requests', json={'message': 'Classmate here'})
        self.assertEqual(req.status_code, 201)
        req_id = req.get_json()['id']
        self.assertEqual(self.client.get(f'/api/collabspace/spaces/{sid}/posts').status_code, 403)

        # Alice receives notification and approves Bob
        with self.app.app_context():
            self.assertGreaterEqual(Notification.query.filter_by(user_id=alice_id, category='collabspace').count(), 1)
        self.client.get('/api/auth/logout')
        self.client.post('/api/auth/login', json={'username': 'alice', 'password': 'secret'})
        approved = self.client.post(f'/api/collabspace/spaces/{sid}/join-requests/{req_id}/approve')
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.get_json()['status'], 'Approved')

        # Promote Bob to moderator, verify Bob can access space
        role_upd = self.client.patch(f'/api/collabspace/spaces/{sid}/members/{bob_id}/role', json={'role': 'moderator'})
        self.assertEqual(role_upd.status_code, 200)
        self.assertEqual(role_upd.get_json()['role'], 'moderator')

        self.client.get('/api/auth/logout')
        self.client.post('/api/auth/login', json={'username': 'bob', 'password': 'secret'})
        self.assertEqual(self.client.get(f'/api/collabspace/spaces/{sid}').status_code, 200)
        # Moderator cannot delete space
        self.assertEqual(self.client.delete(f'/api/collabspace/spaces/{sid}').status_code, 403)

    def test_posts_acknowledgements_comments_and_moderation(self):
        self._register_and_login('alice', 'alice@example.com')
        sid = self.client.post('/api/collabspace/spaces', json={
            'name': 'Study Group',
            'category': 'Study Group',
        }).get_json()['id']

        post = self.client.post(f'/api/collabspace/spaces/{sid}/posts', json={
            'category': 'Exam',
            'title': 'Data Structures Internal Exam',
            'content': 'Units 1 to 3.',
            'metadata': {'subject': 'DS', 'exam_date': '2026-12-30'},
        })
        self.assertEqual(post.status_code, 201)
        pid = post.get_json()['id']

        # Pin and acknowledge + undo
        pinned = self.client.post(f'/api/collabspace/spaces/{sid}/posts/{pid}/pin', json={'pin': True})
        self.assertTrue(pinned.get_json()['is_pinned'])
        acked = self.client.post(f'/api/collabspace/spaces/{sid}/posts/{pid}/acknowledge')
        self.assertEqual(acked.get_json()['ack_count'], 1)
        self.assertTrue(acked.get_json()['acked_by_me'])
        unacked = self.client.post(f'/api/collabspace/spaces/{sid}/posts/{pid}/acknowledge')
        self.assertEqual(unacked.get_json()['ack_count'], 0)

        # Comments & one-level reply
        c1 = self.client.post(f'/api/collabspace/spaces/{sid}/posts/{pid}/comments', json={'content': 'What about AVL trees?'})
        self.assertEqual(c1.status_code, 201)
        cid = c1.get_json()['id']
        r1 = self.client.post(f'/api/collabspace/spaces/{sid}/posts/{pid}/comments', json={'content': 'Included!', 'parent_comment_id': cid})
        self.assertEqual(r1.status_code, 201)
        thread = self.client.get(f'/api/collabspace/spaces/{sid}/posts/{pid}/comments').get_json()
        self.assertEqual(len(thread), 1)
        self.assertEqual(len(thread[0]['replies']), 1)

        # Report & hide post
        rep = self.client.post(f'/api/collabspace/spaces/{sid}/reports', json={'target_type': 'post', 'target_id': pid, 'reason': 'Outdated'})
        self.assertEqual(rep.status_code, 201)
        resolved = self.client.post(f'/api/collabspace/spaces/{sid}/reports/{rep.get_json()["id"]}/resolve', json={'action': 'hide'})
        self.assertEqual(resolved.get_json()['status'], 'Actioned')
        self.assertEqual(self.client.get(f'/api/collabspace/spaces/{sid}/posts').get_json(), [])

    def test_files_polls_projects_shared_tasks_and_integrations(self):
        self._register_and_login('alice', 'alice@example.com')
        sid = self.client.post('/api/collabspace/spaces', json={
            'name': 'Capstone Team',
            'category': 'Project Team',
        }).get_json()['id']

        # Upload valid PDF & reject invalid exe
        bad = self.client.post(
            f'/api/collabspace/spaces/{sid}/files',
            data={'file': (io.BytesIO(b'MZ'), 'malware.exe')},
            content_type='multipart/form-data',
        )
        self.assertEqual(bad.status_code, 400)

        good = self.client.post(
            f'/api/collabspace/spaces/{sid}/files',
            data={'file': (io.BytesIO(b'%PDF-1.4 sample'), 'notes.pdf')},
            content_type='multipart/form-data',
        )
        self.assertEqual(good.status_code, 201)
        fid = good.get_json()['id']
        with self.app.app_context():
            self.assertEqual(db.session.get(CollabSpaceFile, fid).file_data, b'%PDF-1.4 sample')
        dl = self.client.get(f'/api/collabspace/files/{fid}/download')
        self.assertEqual(dl.status_code, 200)
        self.assertIn(b'%PDF-1.4', dl.data)

        # Anonymous poll
        poll = self.client.post(f'/api/collabspace/spaces/{sid}/polls', json={
            'question': 'Meeting day?',
            'options': ['Monday', 'Wednesday'],
        }).get_json()
        opt0, opt1 = poll['options'][0]['id'], poll['options'][1]['id']
        v1 = self.client.post(f'/api/collabspace/spaces/{sid}/polls/{poll["id"]}/vote', json={'option_id': opt0}).get_json()
        self.assertEqual(v1['total_votes'], 1)
        # Changing vote does not duplicate count
        v2 = self.client.post(f'/api/collabspace/spaces/{sid}/polls/{poll["id"]}/vote', json={'option_id': opt1}).get_json()
        self.assertEqual(v2['total_votes'], 1)
        self.assertEqual(v2['my_vote_option_id'], opt1)
        # Close poll blocks further voting
        self.client.post(f'/api/collabspace/spaces/{sid}/polls/{poll["id"]}/close')
        self.assertEqual(
            self.client.post(f'/api/collabspace/spaces/{sid}/polls/{poll["id"]}/vote', json={'option_id': opt0}).status_code,
            400,
        )

        # Project & shared task + progress + Add to My Tasks
        proj = self.client.post(f'/api/collabspace/spaces/{sid}/projects', json={
            'name': 'Backend API',
            'priority': 'High',
        }).get_json()
        due = (date.today() + timedelta(days=3)).isoformat()
        task = self.client.post(f'/api/collabspace/spaces/{sid}/tasks', json={
            'title': 'Write API docs',
            'project_id': proj['id'],
            'priority': 'High',
            'due_date': due,
        }).get_json()
        self.client.patch(f'/api/collabspace/spaces/{sid}/tasks/{task["id"]}', json={'status': 'Completed'})
        proj_list = self.client.get(f'/api/collabspace/spaces/{sid}/projects').get_json()
        self.assertEqual(proj_list[0]['progress_pct'], 100)

        # Add to My Tasks creates personal task only when explicitly requested
        added = self.client.post(f'/api/collabspace/spaces/{sid}/tasks/{task["id"]}/add-to-my-tasks')
        self.assertEqual(added.status_code, 201)
        self.assertFalse(added.get_json()['already_added'])
        added_again = self.client.post(f'/api/collabspace/spaces/{sid}/tasks/{task["id"]}/add-to-my-tasks')
        self.assertTrue(added_again.get_json()['already_added'])
        with self.app.app_context():
            self.assertEqual(Task.query.count(), 1)

        # Pages render cleanly
        self.assertEqual(self.client.get('/collabspace').status_code, 200)
        self.assertEqual(self.client.get(f'/collabspace/{sid}').status_code, 200)

        # Dashboard summary includes collabspace overview
        summary = self.client.get('/summary').get_json()
        self.assertIn('collabspace', summary)
        self.assertEqual(summary['collabspace']['joined_count'], 1)


if __name__ == '__main__':
    unittest.main()
