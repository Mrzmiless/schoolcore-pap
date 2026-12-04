import os
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import api, auth
from backend.app import app
from backend.errors import DuplicateKeyError
from backend.mysql_database import MySQLDatabase
from backend.rate_limit import check_login_rate
from backend.serialization import new_id
from tools.load_test import cleanup


@unittest.skipUnless(os.getenv('MYSQL_TEST_DATABASE', '').endswith('_test'), 'Requer uma base MySQL isolada terminada em _test')
class MySQLIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db = MySQLDatabase({
            'host': os.getenv('MYSQL_TEST_HOST', '127.0.0.1'),
            'port': int(os.getenv('MYSQL_TEST_PORT', '3306')),
            'user': os.environ['MYSQL_TEST_USER'],
            'password': os.environ['MYSQL_TEST_PASSWORD'],
            'database': os.environ['MYSQL_TEST_DATABASE'],
        })
        self.db.ensure_indexes()
        with self.db.transaction() as cursor:
            for table in ('sessions', 'login_rate_limits', 'posts', 'users'):
                cursor.execute(f'DELETE FROM {table}')

    def test_login_preferences_and_logout_against_mysql(self):
        user_id = self.db.users.insert_one({
            'username': 'test', 'password_hash': api.hasher.hash('correct-password'),
            'is_active': True, 'is_first_login_done': True,
        }).inserted_id
        values = {'theme': 'light', 'navbar_blur': True, 'motion': 'system',
                  'text_size': 'normal', 'language': 'pt-PT'}
        with patch.object(api, 'db', self.db), patch.object(auth, 'db', self.db), \
                patch.dict(os.environ, {'APP_ORIGIN': 'https://localhost'}), \
                TestClient(app, base_url='https://localhost') as client:
            origin = {'Origin': 'https://localhost'}
            self.assertEqual(client.post('/api/login', headers=origin,
                                         json={'username': 'test', 'password': 'correct-password'}).status_code, 200)
            self.assertEqual(client.get('/api/me').json()['id'], str(user_id))
            self.assertEqual(client.post('/api/preferences', headers=origin, json=values).json(), values)
            self.assertEqual(client.get('/api/preferences').json(), values)
            self.assertEqual(client.post('/api/logout', headers=origin).status_code, 200)
            self.assertEqual(client.get('/api/me').status_code, 401)

    def test_unique_names_updates_and_rate_limit(self):
        identifier = self.db.users.insert_one({'username': 'Test', 'is_active': True}).inserted_id
        self.db.users.insert_one({'username': 'test', 'is_active': True})
        with self.assertRaises(DuplicateKeyError):
            self.db.users.insert_one({'username': 'Test'})
        result = self.db.users.update_one({'_id': identifier, 'is_active': {'$ne': False}},
                                          {'$set': {'preferences.theme': 'amoled'}})
        self.assertEqual(result.matched_count, 1)
        self.assertEqual(self.db.users.find_one({'_id': identifier})['preferences']['theme'], 'amoled')
        for _ in range(15):
            self.assertTrue(check_login_rate(self.db.login_rate_limits, 'ip', now=10)[0])
        self.assertFalse(check_login_rate(self.db.login_rate_limits, 'ip', now=10)[0])

    def test_rate_limit_is_atomic_under_concurrency(self):
        with ThreadPoolExecutor(max_workers=12) as executor:
            allowed = list(executor.map(lambda _: check_login_rate(self.db.login_rate_limits, 'shared', now=10)[0], range(30)))
        self.assertEqual(sum(allowed), 15)

    def test_reauthentication_password_change_and_session_expiry(self):
        self.db.users.insert_one({'username': 'test', 'password_hash': api.hasher.hash('correct-password'),
                                  'is_active': True})
        with patch.object(api, 'db', self.db), patch.object(auth, 'db', self.db), \
                patch.dict(os.environ, {'APP_ORIGIN': 'https://localhost'}), \
                TestClient(app, base_url='https://localhost') as client:
            origin = {'Origin': 'https://localhost'}
            self.assertEqual(client.post('/api/login', headers=origin,
                                         json={'username': 'test', 'password': 'correct-password'}).status_code, 200)
            self.assertEqual(client.post('/api/security/email', headers=origin,
                                         json={'email': 'test@example.test'}).status_code, 403)
            self.assertEqual(client.post('/api/security/unlock', headers=origin,
                                         json={'password': 'correct-password'}).status_code, 200)
            self.assertEqual(client.post('/api/security/email', headers=origin,
                                         json={'email': 'test@example.test'}).status_code, 200)
            self.assertEqual(client.post('/api/security/password', headers=origin,
                                         json={'password': 'new-correct-password'}).status_code, 200)
            self.assertEqual(client.get('/api/me').status_code, 401)
            self.assertEqual(client.post('/api/login', headers=origin,
                                         json={'username': 'test', 'password': 'new-correct-password'}).status_code, 200)
            token = client.cookies.get('schoolcore_session')
            self.db.sessions.update_one({'_id': auth.token_hash(token)},
                                        {'$set': {'expires_at': datetime.now(timezone.utc) - timedelta(seconds=1)}})
            self.assertEqual(client.get('/api/me').status_code, 401)

    def test_posts_cursor(self):
        now = datetime.now(timezone.utc)
        user = {'_id': new_id(), 'username': 'copy', 'password_hash': 'hash'}
        posts = [{'_id': new_id(), 'title': str(index), 'body': 'text',
                  'created_at': now + timedelta(seconds=index)} for index in range(3)]
        self.db.users.insert_one(user)
        self.db.posts.insert_many(posts)
        with patch.object(api, 'db', self.db), patch.object(api, 'current_user', return_value=user), \
                TestClient(app) as client:
            first = client.get('/api/posts', params={'limit': 2}).json()
            last = client.get('/api/posts', params={'limit': 2, 'cursor': first['next_cursor']}).json()
            self.assertEqual([post['title'] for post in first['posts'] + last['posts']], ['2', '1', '0'])

    def test_existing_documents_keep_ids_and_dates_after_update(self):
        identifier = new_id()
        document = {'_id': {'$oid': identifier}, 'username': 'old-user', 'is_active': True,
                    'created_at': {'$date': '2020-01-02T03:04:05Z'}, 'preferences': {'theme': 'normal'}}
        with self.db.transaction() as cursor:
            cursor.execute('INSERT INTO users (id, username, document) VALUES (%s, %s, %s)',
                           (identifier, b'old-user', json.dumps(document)))
        user = self.db.users.find_one({'_id': identifier})
        self.assertEqual(user['_id'], identifier)
        self.assertEqual(user['created_at'], datetime(2020, 1, 2, 3, 4, 5))
        self.db.users.update_one({'_id': identifier}, {'$set': {'preferences.theme': 'amoled'}})
        updated = self.db.users.find_one({'_id': identifier})
        self.assertEqual(updated['created_at'], user['created_at'])
        self.assertEqual(updated['preferences']['theme'], 'amoled')

    def test_load_test_cleanup_only_removes_matching_accounts(self):
        target = self.db.users.insert_one({'username': 'temporary', 'load_test_run': 'run-1'}).inserted_id
        other = self.db.users.insert_one({'username': 'other', 'load_test_run': 'run-2'}).inserted_id
        expiry = datetime.now(timezone.utc) + timedelta(hours=1)
        self.db.sessions.insert_one({'_id': 's1', 'user_id': target, 'expires_at': expiry})
        self.db.sessions.insert_one({'_id': 's2', 'user_id': other, 'expires_at': expiry})
        self.assertEqual(cleanup(self.db, 'run-1'), (1, 1))
        self.assertIsNotNone(self.db.users.find_one({'_id': other}))
        self.assertIsNotNone(self.db.sessions.find_one({'_id': 's2'}))
