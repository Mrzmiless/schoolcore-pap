"""Base de dados SQLite da SchoolCore."""
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from .config_paths import BASE
from .errors import DatabaseError, DuplicateKeyError
from .preferences import Preferences
from .serialization import new_id
from .storage_helpers import Result, matches, utc_naive

SCHEMA_VERSION = 2


def database_path(value=None):
    path = Path(value or os.getenv('SQLITE_PATH', 'database/schoolcore.db')).expanduser()
    return (path if path.is_absolute() else BASE / path).resolve()


class SQLiteCursor:
    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, sql, params=()):
        values = tuple(utc_naive(value).strftime('%Y-%m-%d %H:%M:%S.%f') if isinstance(value, datetime) else value
                       for value in params)
        self.cursor.execute(sql.replace('%s', '?'), values)
        return self

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()

    @property
    def rowcount(self):
        return self.cursor.rowcount


class SQLiteDatabase:
    def __init__(self, path=None, *, create=False):
        self.path = database_path(path)
        self.create = create
        self.users = Users(self)
        self.sessions = Sessions(self)
        self.posts = Posts(self)
        self.login_rate_limits = RateLimits(self)

    @contextmanager
    def transaction(self, write=True):
        connection = None
        try:
            # Não criar uma base vazia silenciosamente se o ficheiro desaparecer.
            uri = self.path.as_uri() + ('?mode=rwc' if self.create else '?mode=rw')
            connection = sqlite3.connect(uri, uri=True, timeout=10, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute('PRAGMA foreign_keys = ON')
            connection.execute('PRAGMA busy_timeout = 10000')
            # As leituras usam um bloqueio diferido para não bloquear escritas.
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield SQLiteCursor(connection.cursor())
            connection.commit()
        except sqlite3.IntegrityError as error:
            if connection:
                connection.rollback()
            if getattr(error, 'sqlite_errorname', '') in ('SQLITE_CONSTRAINT_UNIQUE', 'SQLITE_CONSTRAINT_PRIMARYKEY'):
                raise DuplicateKeyError('Registo duplicado') from error
            raise DatabaseError('Erro de integridade SQLite') from error
        except sqlite3.Error as error:
            if connection:
                connection.rollback()
            raise DatabaseError('Base de dados SQLite indisponível') from error
        except Exception:
            if connection:
                connection.rollback()
            raise
        finally:
            if connection:
                connection.close()

    def ensure_indexes(self):
        with self.transaction() as cursor:
            cursor.execute('PRAGMA user_version')
            version = cursor.fetchone()[0]
            if version == SCHEMA_VERSION:
                return
            if version != 0:
                raise DatabaseError('Versão da base de dados não suportada.')
            cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
            if cursor.fetchone():
                raise DatabaseError('A base existente tem um formato anterior e não será alterada.')
            statements = (
                """CREATE TABLE users (
                    id TEXT PRIMARY KEY NOT NULL,
                    username TEXT COLLATE BINARY NOT NULL UNIQUE,
                    password_hash TEXT,
                    first_name TEXT NOT NULL DEFAULT '',
                    last_name TEXT NOT NULL DEFAULT '',
                    email TEXT,
                    phone_number TEXT,
                    grade INTEGER,
                    school_class TEXT,
                    date_of_birth TEXT,
                    created_at TEXT,
                    role TEXT NOT NULL DEFAULT 'aluno' CHECK(role IN ('aluno', 'professor', 'admin')),
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
                    is_first_login_done INTEGER NOT NULL DEFAULT 0 CHECK(is_first_login_done IN (0, 1)),
                    auth_version INTEGER NOT NULL DEFAULT 0,
                    load_test_run TEXT
                )""",
                """CREATE TABLE preferences (
                    user_id TEXT PRIMARY KEY NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    theme TEXT NOT NULL DEFAULT 'normal' CHECK(theme IN ('normal', 'light', 'amoled')),
                    navbar_blur INTEGER NOT NULL DEFAULT 1 CHECK(navbar_blur IN (0, 1)),
                    motion TEXT NOT NULL DEFAULT 'system' CHECK(motion IN ('system', 'reduced')),
                    text_size TEXT NOT NULL DEFAULT 'normal' CHECK(text_size IN ('normal', 'large')),
                    language TEXT NOT NULL DEFAULT 'en' CHECK(language IN ('pt-PT', 'en'))
                )""",
                """CREATE TABLE sessions (
                    id TEXT PRIMARY KEY NOT NULL,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at TEXT NOT NULL,
                    auth_version INTEGER NOT NULL DEFAULT 0,
                    security_until TEXT
                )""",
                'CREATE INDEX sessions_user ON sessions (user_id)',
                'CREATE INDEX sessions_expiry ON sessions (expires_at)',
                """CREATE TABLE posts (
                    id TEXT PRIMARY KEY NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    author TEXT,
                    created_at TEXT NOT NULL
                )""",
                'CREATE INDEX posts_order ON posts (created_at DESC, id DESC)',
                """CREATE TABLE login_rate_limits (
                    id TEXT PRIMARY KEY NOT NULL,
                    attempts INTEGER NOT NULL,
                    expires_at TEXT NOT NULL
                )""",
                'CREATE INDEX rate_expiry ON login_rate_limits (expires_at)',
            )
            for statement in statements:
                cursor.execute(statement)
            cursor.execute(f'PRAGMA user_version = {SCHEMA_VERSION}')

    def close(self):
        pass


class Users:
    FIELDS = {
        'password_hash': 'password_hash', 'first_name': 'first_name', 'last_name': 'last_name',
        'email': 'email', 'phone_number': 'phone_number', 'grade': 'grade', 'class': 'school_class',
        'date_of_birth': 'date_of_birth', 'created_at': 'created_at', 'role': 'role',
        'is_active': 'is_active', 'is_first_login_done': 'is_first_login_done',
        'auth_version': 'auth_version', 'load_test_run': 'load_test_run',
    }
    PREFERENCE_FIELDS = {'theme', 'navbar_blur', 'motion', 'text_size', 'language'}

    def __init__(self, database):
        self.database = database

    def _select(self, cursor, query):
        if '_id' in query and not isinstance(query['_id'], dict):
            cursor.execute('SELECT * FROM users WHERE id = %s', (str(query['_id']),))
        elif 'username' in query:
            cursor.execute('SELECT * FROM users WHERE username = %s', (query['username'],))
        else:
            raise ValueError('Consulta sem chave indexada')
        row = cursor.fetchone()
        if not row:
            return None
        user = {'_id': row['id'], 'username': row['username']}
        for name, column in self.FIELDS.items():
            value = row[column]
            if name in ('is_active', 'is_first_login_done'):
                value = bool(value)
            elif name in ('date_of_birth', 'created_at') and value is not None:
                value = utc_naive(value)
            user[name] = value
        cursor.execute('SELECT theme, navbar_blur, motion, text_size, language FROM preferences WHERE user_id = %s',
                       (row['id'],))
        preferences = cursor.fetchone()
        if preferences:
            user['preferences'] = dict(preferences)
            user['preferences']['navbar_blur'] = bool(user['preferences']['navbar_blur'])
        return user if matches(user, query) else None

    def find_one(self, query):
        with self.database.transaction(write=False) as cursor:
            return self._select(cursor, query)

    def _insert(self, cursor, document):
        identifier = document.get('_id') or new_id()
        names = ['username', *self.FIELDS]
        columns = ['id', 'username', *self.FIELDS.values()]
        values = [identifier, document['username']]
        defaults = {'first_name': '', 'last_name': '', 'role': 'aluno', 'is_active': True,
                    'is_first_login_done': False, 'auth_version': 0}
        values.extend(document.get(name, defaults.get(name)) for name in names[1:])
        cursor.execute(f'INSERT INTO users ({", ".join(columns)}) VALUES ({", ".join(["%s"] * len(values))})', values)
        preferences = Preferences().model_dump()
        preferences.update(document.get('preferences') or {})
        cursor.execute('INSERT INTO preferences (user_id, theme, navbar_blur, motion, text_size, language) '
                       'VALUES (%s, %s, %s, %s, %s, %s)',
                       (identifier, preferences['theme'], preferences['navbar_blur'], preferences['motion'],
                        preferences['text_size'], preferences['language']))
        return identifier

    def insert_one(self, document):
        with self.database.transaction() as cursor:
            return Result(inserted_id=self._insert(cursor, document))

    def insert_many(self, documents):
        with self.database.transaction() as cursor:
            return Result(inserted_ids=[self._insert(cursor, document) for document in documents])

    def update_one(self, query, update):
        with self.database.transaction() as cursor:
            user = self._select(cursor, query)
            if user is None:
                return Result(matched_count=0)
            fields, prefs = {}, {}
            for name, value in update.get('$set', {}).items():
                if name.startswith('preferences.') and name[12:] in self.PREFERENCE_FIELDS:
                    prefs[name[12:]] = value
                elif name == 'preferences' and isinstance(value, dict):
                    if set(value) - self.PREFERENCE_FIELDS:
                        raise ValueError('Preferência não suportada')
                    prefs.update(value)
                elif name in self.FIELDS:
                    fields[self.FIELDS[name]] = value
                else:
                    raise ValueError('Campo de conta não suportado')
            for name, increment in update.get('$inc', {}).items():
                if name != 'auth_version':
                    raise ValueError('Incremento não suportado')
                fields['auth_version'] = user.get('auth_version', 0) + increment
            if fields:
                cursor.execute(f'UPDATE users SET {", ".join(f"{name} = %s" for name in fields)} WHERE id = %s',
                               (*fields.values(), user['_id']))
            if prefs:
                cursor.execute('INSERT INTO preferences (user_id) VALUES (%s) ON CONFLICT(user_id) DO NOTHING',
                               (user['_id'],))
                cursor.execute(f'UPDATE preferences SET {", ".join(f"{name} = %s" for name in prefs)} WHERE user_id = %s',
                               (*prefs.values(), user['_id']))
            return Result(matched_count=1)

    def find(self, query, projection=None):
        if set(query) != {'load_test_run'}:
            raise ValueError('Consulta de lista não suportada')
        with self.database.transaction() as cursor:
            cursor.execute('SELECT id FROM users WHERE load_test_run = %s', (query['load_test_run'],))
            return [{'_id': row['id']} for row in cursor.fetchall()]

    def delete_many(self, query):
        if set(query) != {'_id', 'load_test_run'}:
            raise ValueError('Eliminação em lote não suportada')
        identifiers = query['_id'].get('$in', [])
        if not identifiers:
            return Result(deleted_count=0)
        with self.database.transaction() as cursor:
            placeholders = ', '.join(['%s'] * len(identifiers))
            cursor.execute(f'DELETE FROM users WHERE load_test_run = %s AND id IN ({placeholders})',
                           (query['load_test_run'], *map(str, identifiers)))
            return Result(deleted_count=cursor.rowcount)


class Sessions:
    def __init__(self, database):
        self.database = database

    def _select(self, cursor, query):
        cursor.execute('SELECT id, user_id, expires_at, auth_version, security_until FROM sessions WHERE id = %s',
                       (str(query['_id']),))
        row = cursor.fetchone()
        if not row:
            return None
        session = {'_id': row['id'], 'user_id': row['user_id'], 'expires_at': utc_naive(row['expires_at']),
                   'auth_version': row['auth_version']}
        if row['security_until'] is not None:
            session['security_until'] = utc_naive(row['security_until'])
        return session if matches(session, query) else None

    def find_one(self, query):
        with self.database.transaction(write=False) as cursor:
            return self._select(cursor, query)

    def insert_one(self, document):
        with self.database.transaction() as cursor:
            cursor.execute('INSERT INTO sessions (id, user_id, expires_at, auth_version, security_until) '
                           'VALUES (%s, %s, %s, %s, %s)',
                           (document['_id'], str(document['user_id']), document['expires_at'],
                            document.get('auth_version', 0), document.get('security_until')))
            return Result(inserted_id=document['_id'])

    def update_one(self, query, update):
        with self.database.transaction() as cursor:
            session = self._select(cursor, query)
            if session is None:
                return Result(matched_count=0)
            fields = dict(update.get('$set', {}))
            fields.update({key: None for key in update.get('$unset', {})})
            if set(fields) - {'expires_at', 'security_until', 'auth_version'}:
                raise ValueError('Campo de sessão não suportado')
            if fields:
                cursor.execute(f'UPDATE sessions SET {", ".join(f"{name} = %s" for name in fields)} WHERE id = %s',
                               (*fields.values(), session['_id']))
            return Result(matched_count=1)

    def delete_one(self, query):
        with self.database.transaction() as cursor:
            session = self._select(cursor, query)
            if session is None:
                return Result(deleted_count=0)
            cursor.execute('DELETE FROM sessions WHERE id = %s', (session['_id'],))
            return Result(deleted_count=cursor.rowcount)

    def delete_many(self, query):
        if set(query) != {'user_id'}:
            raise ValueError('Eliminação em lote não suportada')
        identifiers = query['user_id'].get('$in', [])
        if not identifiers:
            return Result(deleted_count=0)
        with self.database.transaction() as cursor:
            placeholders = ', '.join(['%s'] * len(identifiers))
            cursor.execute(f'DELETE FROM sessions WHERE user_id IN ({placeholders})', tuple(map(str, identifiers)))
            return Result(deleted_count=cursor.rowcount)


class Posts:
    def __init__(self, database):
        self.database = database

    def _insert(self, cursor, document):
        identifier = document.get('_id') or new_id()
        cursor.execute('INSERT INTO posts (id, title, body, author, created_at) VALUES (%s, %s, %s, %s, %s)',
                       (identifier, document['title'], document['body'], document.get('author'), document['created_at']))
        return identifier

    def insert_one(self, document):
        with self.database.transaction() as cursor:
            return Result(inserted_id=self._insert(cursor, document))

    def insert_many(self, documents):
        with self.database.transaction() as cursor:
            return Result(inserted_ids=[self._insert(cursor, document) for document in documents])

    def find(self, query=None):
        return PostsCursor(self.database, query)


class PostsCursor:
    def __init__(self, database, query):
        self.database = database
        self.query = query
        self.offset = 0

    def sort(self, fields):
        if fields != [('created_at', -1), ('_id', -1)]:
            raise ValueError('Ordenação não suportada')
        return self

    def skip(self, offset):
        self.offset = offset
        return self

    def limit(self, limit):
        clause, params = '', []
        if self.query:
            first, second = self.query['$or']
            date = utc_naive(first['created_at']['$lt'])
            clause = 'WHERE (created_at < %s OR (created_at = %s AND id < %s))'
            params = [date, date, str(second['_id']['$lt'])]
        with self.database.transaction(write=False) as cursor:
            cursor.execute(f'SELECT id, title, body, author, created_at FROM posts {clause} '
                           'ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s',
                           (*params, limit, self.offset))
            return iter([{'_id': row['id'], 'title': row['title'], 'body': row['body'],
                          'author': row['author'], 'created_at': utc_naive(row['created_at'])}
                         for row in cursor.fetchall()])


class RateLimits:
    def __init__(self, database):
        self.database = database

    def find_one_and_update(self, query, update, **kwargs):
        identifier = query['_id']
        expiry = update['$setOnInsert']['expires_at']
        increment = update['$inc']['count']
        with self.database.transaction() as cursor:
            cursor.execute('INSERT INTO login_rate_limits (id, attempts, expires_at) VALUES (%s, %s, %s) '
                           'ON CONFLICT(id) DO UPDATE SET attempts = attempts + excluded.attempts',
                           (identifier, increment, expiry))
            cursor.execute('SELECT attempts FROM login_rate_limits WHERE id = %s', (identifier,))
            result = {'count': cursor.fetchone()['attempts']}
        if secrets.randbelow(64) == 0:
            cutoff = utc_naive(expiry) - timedelta(minutes=10)
            try:
                with self.database.transaction() as cursor:
                    cursor.execute('DELETE FROM sessions WHERE id IN '
                                   '(SELECT id FROM sessions WHERE expires_at < %s LIMIT 1000)', (cutoff,))
                    cursor.execute('DELETE FROM login_rate_limits WHERE id IN '
                                   '(SELECT id FROM login_rate_limits WHERE expires_at < %s LIMIT 1000)', (cutoff,))
            except DatabaseError:
                pass
        return result

    def delete_one(self, query):
        with self.database.transaction() as cursor:
            cursor.execute('DELETE FROM login_rate_limits WHERE id = %s', (query['_id'],))
