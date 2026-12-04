"""Armazenamento MySQL para a API existente.

Os documentos preservam IDs e datas existentes; as chaves de consulta e
ordenação são colunas indexadas em tabelas InnoDB.
"""
import os
import secrets
from contextlib import contextmanager
from datetime import timedelta

import pymysql
from pymysql.constants import CLIENT
from .errors import DatabaseError, DuplicateKeyError
from .serialization import dumps, loads, new_id
from .storage_helpers import Result, matches, utc_naive


def _set_nested(document, key, value):
    parts = key.split('.')
    node = document
    for part in parts[:-1]:
        node = node.setdefault(part, {})
        if not isinstance(node, dict):
            raise ValueError('Campo de documento inválido')
    node[parts[-1]] = value


class MySQLDatabase:
    def __init__(self, settings=None):
        self.settings = settings or {
            'host': os.getenv('MYSQL_HOST', '127.0.0.1'),
            'port': int(os.getenv('MYSQL_PORT', '3306')),
            'user': os.getenv('MYSQL_USER', 'schoolcore'),
            'password': os.getenv('MYSQL_PASSWORD', ''),
            'database': os.getenv('MYSQL_DATABASE', 'schoolcore'),
        }
        self.users = Collection(self, 'users')
        self.sessions = Collection(self, 'sessions')
        self.posts = Collection(self, 'posts')
        self.login_rate_limits = Collection(self, 'login_rate_limits')

    @contextmanager
    def transaction(self):
        connection = None
        try:
            connection = pymysql.connect(**self.settings, charset='utf8mb4', connect_timeout=5,
                                         read_timeout=10, write_timeout=10, autocommit=False,
                                         cursorclass=pymysql.cursors.DictCursor, client_flag=CLIENT.FOUND_ROWS)
            with connection.cursor() as cursor:
                yield cursor
            connection.commit()
        except pymysql.err.IntegrityError as error:
            if connection:
                connection.rollback()
            if error.args and error.args[0] == 1062:
                raise DuplicateKeyError('Registo duplicado') from error
            raise DatabaseError('Erro de integridade MySQL') from error
        except pymysql.MySQLError as error:
            if connection:
                connection.rollback()
            raise DatabaseError('Base de dados MySQL indisponível') from error
        except Exception:
            if connection:
                connection.rollback()
            raise
        finally:
            if connection:
                connection.close()

    def ensure_indexes(self):
        statements = (
            """CREATE TABLE IF NOT EXISTS users (
                id VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
                username VARBINARY(400) NOT NULL UNIQUE,
                document LONGTEXT CHARACTER SET utf8mb4 NOT NULL
            ) ENGINE=InnoDB""",
            """CREATE TABLE IF NOT EXISTS sessions (
                id VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
                user_id VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
                expires_at DATETIME(6) NOT NULL,
                document LONGTEXT CHARACTER SET utf8mb4 NOT NULL,
                INDEX sessions_user (user_id), INDEX sessions_expiry (expires_at)
            ) ENGINE=InnoDB""",
            """CREATE TABLE IF NOT EXISTS posts (
                id VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
                created_at DATETIME(6) NOT NULL,
                document LONGTEXT CHARACTER SET utf8mb4 NOT NULL,
                INDEX posts_order (created_at DESC, id DESC)
            ) ENGINE=InnoDB""",
            """CREATE TABLE IF NOT EXISTS login_rate_limits (
                id VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
                expires_at DATETIME(6) NOT NULL,
                document LONGTEXT CHARACTER SET utf8mb4 NOT NULL,
                INDEX rate_expiry (expires_at)
            ) ENGINE=InnoDB""",
        )
        with self.transaction() as cursor:
            for statement in statements:
                cursor.execute(statement)

    def close(self):
        pass


class Collection:
    def __init__(self, database, name):
        self.database = database
        self.name = name

    def _select(self, cursor, query, lock=False):
        if '_id' in query and not isinstance(query['_id'], dict):
            clause, value = 'id = %s', str(query['_id'])
        elif self.name == 'users' and 'username' in query:
            clause, value = 'username = %s', query['username'].encode('utf-8')
        else:
            raise ValueError('Consulta sem chave indexada')
        cursor.execute(f'SELECT document FROM {self.name} WHERE {clause}' + (' FOR UPDATE' if lock else ''), (value,))
        row = cursor.fetchone()
        if not row:
            return None
        document = loads(row['document'])
        return document if matches(document, query) else None

    def find_one(self, query):
        with self.database.transaction() as cursor:
            return self._select(cursor, query)

    def _insert(self, cursor, document):
        document = dict(document)
        document.setdefault('_id', new_id())
        raw = dumps(document)
        # O índice usa a mesma precisão de milissegundos que o documento.
        normalized = loads(raw)
        columns = ['id', 'document']
        values = [str(document['_id']), raw]
        if self.name == 'users':
            columns.append('username')
            values.append(document['username'].encode('utf-8'))
        elif self.name == 'sessions':
            columns.extend(['user_id', 'expires_at'])
            values.extend([str(document['user_id']), utc_naive(normalized['expires_at'])])
        elif self.name == 'posts':
            columns.append('created_at')
            values.append(utc_naive(normalized['created_at']))
        elif self.name == 'login_rate_limits':
            columns.append('expires_at')
            values.append(utc_naive(normalized['expires_at']))
        placeholders = ', '.join(['%s'] * len(values))
        cursor.execute(f'INSERT INTO {self.name} ({", ".join(columns)}) VALUES ({placeholders})', values)
        return document['_id']

    def insert_one(self, document):
        with self.database.transaction() as cursor:
            return Result(inserted_id=self._insert(cursor, document))

    def insert_many(self, documents):
        with self.database.transaction() as cursor:
            return Result(inserted_ids=[self._insert(cursor, document) for document in documents])

    def update_one(self, query, update):
        with self.database.transaction() as cursor:
            document = self._select(cursor, query, lock=True)
            if document is None:
                return Result(matched_count=0)
            for key, value in update.get('$set', {}).items():
                _set_nested(document, key, value)
            for key, value in update.get('$inc', {}).items():
                document[key] = document.get(key, 0) + value
            for key in update.get('$unset', {}):
                document.pop(key, None)
            raw = dumps(document)
            normalized = loads(raw)
            assignments, values = ['document = %s'], [raw]
            if self.name == 'users':
                assignments.append('username = %s')
                values.append(document['username'].encode('utf-8'))
            elif self.name == 'sessions':
                assignments.extend(['user_id = %s', 'expires_at = %s'])
                values.extend([str(document['user_id']), utc_naive(normalized['expires_at'])])
            elif self.name == 'posts':
                assignments.append('created_at = %s')
                values.append(utc_naive(normalized['created_at']))
            elif self.name == 'login_rate_limits':
                assignments.append('expires_at = %s')
                values.append(utc_naive(normalized['expires_at']))
            cursor.execute(f'UPDATE {self.name} SET {", ".join(assignments)} WHERE id = %s',
                           (*values, str(document['_id'])))
            return Result(matched_count=1)

    def delete_one(self, query):
        with self.database.transaction() as cursor:
            document = self._select(cursor, query, lock=True)
            if document is None:
                return Result(deleted_count=0)
            cursor.execute(f'DELETE FROM {self.name} WHERE id = %s', (str(document['_id']),))
            return Result(deleted_count=cursor.rowcount)

    def find_one_and_update(self, query, update, **kwargs):
        if self.name != 'login_rate_limits':
            raise ValueError('Operação não suportada')
        document = {'_id': query['_id'], 'count': 0, 'expires_at': update['$setOnInsert']['expires_at']}
        with self.database.transaction() as cursor:
            # Um upsert e um bloqueio de linha mantêm a contagem partilhada entre processos.
            cursor.execute('INSERT INTO login_rate_limits (id, expires_at, document) VALUES (%s, %s, %s) '
                           'ON DUPLICATE KEY UPDATE id = id',
                           (document['_id'], utc_naive(document['expires_at']), dumps(document)))
            document = self._select(cursor, query, lock=True)
            document['count'] += update['$inc']['count']
            cursor.execute('UPDATE login_rate_limits SET document = %s WHERE id = %s',
                           (dumps(document), document['_id']))
        if secrets.randbelow(64) == 0:
            # A expiração é sempre verificada no acesso; esta limpeza apenas liberta espaço.
            cutoff = utc_naive(update['$setOnInsert']['expires_at'] - timedelta(minutes=10))
            try:
                with self.database.transaction() as cursor:
                    cursor.execute('DELETE FROM sessions WHERE expires_at < %s LIMIT 1000', (cutoff,))
                    cursor.execute('DELETE FROM login_rate_limits WHERE expires_at < %s LIMIT 1000', (cutoff,))
            except DatabaseError:
                pass
        return document

    def find(self, query=None, projection=None):
        if self.name == 'posts':
            return PostsCursor(self.database, query)
        if self.name == 'users' and query and set(query) == {'load_test_run'}:
            with self.database.transaction() as cursor:
                cursor.execute('SELECT document FROM users')
                documents = [loads(row['document']) for row in cursor.fetchall()]
            return [{'_id': item['_id']} for item in documents if matches(item, query)]
        raise ValueError('Consulta de lista não suportada')

    def delete_many(self, query):
        if self.name == 'sessions' and set(query) == {'user_id'}:
            identifiers = query['user_id'].get('$in', [])
            if not identifiers:
                return Result(deleted_count=0)
            placeholders = ', '.join(['%s'] * len(identifiers))
            with self.database.transaction() as cursor:
                cursor.execute(f'DELETE FROM sessions WHERE user_id IN ({placeholders})',
                               tuple(str(value) for value in identifiers))
                return Result(deleted_count=cursor.rowcount)
        if self.name == 'users' and set(query) == {'_id', 'load_test_run'}:
            identifiers = query['_id'].get('$in', [])
            removed = 0
            with self.database.transaction() as cursor:
                for identifier in identifiers:
                    document = self._select(cursor, {'_id': identifier, 'load_test_run': query['load_test_run']}, lock=True)
                    if document is not None:
                        cursor.execute('DELETE FROM users WHERE id = %s', (str(identifier),))
                        removed += cursor.rowcount
            return Result(deleted_count=removed)
        raise ValueError('Eliminação em lote não suportada')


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
        with self.database.transaction() as cursor:
            cursor.execute(f'SELECT document FROM posts {clause} ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s',
                           (*params, limit, self.offset))
            return iter([loads(row['document']) for row in cursor.fetchall()])
