import contextlib
import hashlib
import io
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import api, auth, cli
from backend.app import app
from backend.errors import DatabaseError, DuplicateKeyError
from backend.rate_limit import check_login_rate
from backend.serialization import new_id
from backend.sqlite_database import SQLiteDatabase
from tools.load_test import cleanup


class SQLiteIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'schoolcore_test.db'
        self.db = SQLiteDatabase(self.path, create=True)
        self.db.ensure_indexes()

    def test_missing_database_is_not_silently_created(self):
        missing = self.path.parent / 'missing.db'
        with self.assertRaises(DatabaseError):
            SQLiteDatabase(missing).ensure_indexes()
        self.assertFalse(missing.exists())

    def test_initialization_creates_new_file_but_never_overwrites(self):
        path = self.path.parent / 'new.db'
        db = SQLiteDatabase(path)
        with patch.object(cli, 'db', db), patch.object(cli, 'ensure_indexes', db.ensure_indexes), \
                patch('sys.argv', ['launch.py', 'init-db']), contextlib.redirect_stdout(io.StringIO()):
            cli.main()
            self.assertTrue(path.exists())
            before = hashlib.sha256(path.read_bytes()).digest()
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.main()
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)

    def test_login_preferences_security_and_logout(self):
        identifier = self.db.users.insert_one({'username': 'test', 'password_hash': api.hasher.hash('correct-password'),
                                               'is_active': True, 'is_first_login_done': True}).inserted_id
        values = {'theme': 'light', 'navbar_blur': True, 'motion': 'system',
                  'text_size': 'normal', 'language': 'pt-PT'}
        with patch.object(api, 'db', self.db), patch.object(auth, 'db', self.db), \
                patch.dict('os.environ', {'APP_ORIGIN': 'https://localhost'}), \
                TestClient(app, base_url='https://localhost') as client:
            origin = {'Origin': 'https://localhost'}
            self.assertEqual(client.post('/api/login', headers=origin,
                                         json={'username': 'test', 'password': 'correct-password'}).status_code, 200)
            self.assertEqual(client.get('/api/me').json()['id'], identifier)
            self.assertEqual(client.post('/api/preferences', headers=origin, json=values).json(), values)
            self.assertEqual(client.get('/api/preferences').json(), values)
            self.assertEqual(client.post('/api/security/unlock', headers=origin,
                                         json={'password': 'correct-password'}).status_code, 200)
            self.assertEqual(client.post('/api/security/email', headers=origin,
                                         json={'email': 'test@example.test'}).status_code, 200)
            self.assertEqual(client.post('/api/logout', headers=origin).status_code, 200)
            self.assertEqual(client.get('/api/me').status_code, 401)

    def test_password_change_invalidates_sessions(self):
        self.db.users.insert_one({'username': 'test', 'password_hash': api.hasher.hash('correct-password')})
        with patch.object(api, 'db', self.db), patch.object(auth, 'db', self.db), \
                patch.dict('os.environ', {'APP_ORIGIN': 'https://localhost'}), \
                TestClient(app, base_url='https://localhost') as client:
            origin = {'Origin': 'https://localhost'}
            client.post('/api/login', headers=origin, json={'username': 'test', 'password': 'correct-password'})
            client.post('/api/security/unlock', headers=origin, json={'password': 'correct-password'})
            self.assertEqual(client.post('/api/security/password', headers=origin,
                                         json={'password': 'new-correct-password'}).status_code, 200)
            self.assertEqual(client.get('/api/me').status_code, 401)
            self.assertEqual(client.post('/api/login', headers=origin,
                                         json={'username': 'test', 'password': 'new-correct-password'}).status_code, 200)

    def test_unique_names_and_atomic_rate_limit(self):
        self.db.users.insert_one({'username': 'Test'})
        self.db.users.insert_one({'username': 'test'})
        with self.assertRaises(DuplicateKeyError):
            self.db.users.insert_one({'username': 'Test'})
        with ThreadPoolExecutor(max_workers=12) as executor:
            allowed = list(executor.map(lambda _: check_login_rate(self.db.login_rate_limits, 'shared', now=10)[0], range(30)))
        self.assertEqual(sum(allowed), 15)

    def test_posts_cursor_preserves_same_timestamp_order(self):
        now = datetime.now(timezone.utc).replace(microsecond=0)
        identifiers = sorted(new_id() for _ in range(3))
        self.db.posts.insert_many([{'_id': item, 'title': item, 'body': 'text', 'created_at': now}
                                   for item in identifiers])
        with patch.object(api, 'db', self.db), patch.object(api, 'current_user', return_value={'username': 'test'}), \
                TestClient(app) as client:
            first = client.get('/api/posts', params={'limit': 2}).json()
            last = client.get('/api/posts', params={'limit': 2, 'cursor': first['next_cursor']}).json()
            self.assertEqual([post['id'] for post in first['posts'] + last['posts']], list(reversed(identifiers)))

    def test_schema_has_organized_columns_and_default_preferences(self):
        identifier = self.db.users.insert_one({'username': 'example'}).inserted_id
        with self.db.transaction() as cursor:
            cursor.execute('PRAGMA table_info(users)')
            columns = {row['name'] for row in cursor.fetchall()}
        self.assertIn('username', columns)
        self.assertIn('password_hash', columns)
        self.assertNotIn('document', columns)
        user = self.db.users.find_one({'_id': identifier})
        self.assertEqual(user['preferences']['theme'], 'normal')
        self.assertTrue(user['preferences']['navbar_blur'])

    def test_new_database_is_empty_and_has_separate_tables(self):
        with self.db.transaction() as cursor:
            for table in ('users', 'preferences', 'sessions', 'posts', 'login_rate_limits'):
                cursor.execute(f'SELECT COUNT(*) FROM {table}')
                self.assertEqual(cursor.fetchone()[0], 0, table)
            cursor.execute('PRAGMA foreign_key_list(preferences)')
            self.assertTrue(cursor.fetchall())

    def test_missing_preference_row_is_recreated_on_update(self):
        identifier = self.db.users.insert_one({'username': 'example'}).inserted_id
        with self.db.transaction() as cursor:
            cursor.execute('DELETE FROM preferences WHERE user_id = %s', (identifier,))
        self.db.users.update_one({'_id': identifier}, {'$set': {'preferences.theme': 'amoled'}})
        self.assertEqual(self.db.users.find_one({'_id': identifier})['preferences']['theme'], 'amoled')

    def test_create_user_command_writes_to_sqlite(self):
        answers = ['example', 'Ana', 'Silva', 'ana@example.test', '123456789',
                   '12', 'A', 'aluno', '01/01/2008']
        with patch.object(cli, 'db', self.db), patch.object(cli, 'ensure_indexes', self.db.ensure_indexes), \
                patch('builtins.input', side_effect=answers), \
                patch.object(cli.getpass, 'getpass', side_effect=['strong-password', 'strong-password']), \
                contextlib.redirect_stdout(io.StringIO()):
            cli.main(['create-user'])
        user = self.db.users.find_one({'username': 'example'})
        self.assertEqual(user['first_name'], 'Ana')
        self.assertEqual(user['grade'], 12)
        self.assertEqual(user['class'], 'A')
        self.assertTrue(api.hasher.verify(user['password_hash'], 'strong-password'))

    def test_load_test_cleanup_is_limited_to_its_run(self):
        first = self.db.users.insert_one({'username': 'first', 'load_test_run': 'one'}).inserted_id
        other = self.db.users.insert_one({'username': 'other', 'load_test_run': 'two'}).inserted_id
        expires = datetime.now(timezone.utc) + timedelta(hours=1)
        self.db.sessions.insert_one({'_id': 's1', 'user_id': first, 'expires_at': expires})
        self.db.sessions.insert_one({'_id': 's2', 'user_id': other, 'expires_at': expires})
        self.assertEqual(cleanup(self.db, 'one'), (1, 1))
        self.assertIsNotNone(self.db.users.find_one({'_id': other}))
        self.assertIsNotNone(self.db.sessions.find_one({'_id': 's2'}))
