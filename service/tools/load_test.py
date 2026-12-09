"""Load test with temporary accounts in a test database."""
import argparse
import math
import os
import secrets
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import httpx
from argon2 import PasswordHasher
from dotenv import load_dotenv
from backend.config_paths import environment_path
from backend.errors import DatabaseError
from backend.sqlite_database import SQLiteDatabase, database_path
from backend.serialization import new_id


def origin_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username
            or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
        raise argparse.ArgumentTypeError('Use only the origin, for example http://127.0.0.1:8081')
    try:
        parsed.port
    except ValueError as exc:
        raise argparse.ArgumentTypeError('Invalid port') from exc
    return value.rstrip('/')


def positive(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('Enter a positive integer') from exc
    if number < 1:
        raise argparse.ArgumentTypeError('Enter a positive integer')
    return number


def percentile(values, percent):
    # Nearest-rank percentile; we do not invent times between requests.
    values = sorted(values)
    return values[max(0, math.ceil(len(values) * percent / 100) - 1)]


def cleanup(db, run_id):
    # Only accounts marked by this run, and their sessions, are eligible for deletion.
    selector = {'load_test_run': run_id}
    ids = [user['_id'] for user in db.users.find(selector, {'_id': 1})]
    sessions = db.sessions.delete_many({'user_id': {'$in': ids}}).deleted_count
    users = db.users.delete_many({'_id': {'$in': ids}, **selector}).deleted_count
    return users, sessions


def simulate_user(base_url, username, password, expected_id, requests_per_user, timeout):
    results = []

    def request(client, method, path, **kwargs):
        start = time.perf_counter()
        try:
            response = client.request(method, base_url + path, **kwargs)
            results.append((path, response.status_code, time.perf_counter() - start))
            return response
        except httpx.RequestError:
            results.append((path, 'connection error', time.perf_counter() - start))
            return None

    with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        # Each simulated user has its own client and therefore its own session.
        response = request(client, 'POST', '/api/login', headers={'Origin': base_url},
                           json={'username': username, 'password': password})
        if response is None or response.status_code != 200:
            return results
        for index in range(requests_per_user):
            response = request(client, 'GET', '/api/me')
            if response is None or response.status_code != 200:
                break
            if index == 0:
                try:
                    matches = response.json().get('id') == str(expected_id)
                except (ValueError, AttributeError):
                    matches = False
                if not matches:
                    results.append(('/api/me', 'unexpected account', 0))
                    break
        request(client, 'POST', '/api/logout', headers={'Origin': base_url})
    return results


def print_report(results, elapsed):
    print(f'\nTest duration: {elapsed:.2f} s')
    for path in ('/api/login', '/api/me', '/api/logout'):
        entries = [(status, duration) for endpoint, status, duration in results if endpoint == path]
        if not entries:
            continue
        times = [duration * 1000 for status, duration in entries if isinstance(status, int)]
        statuses = Counter(str(status) for status, _ in entries)
        print(f'\n{path}: {len(entries)} requests; results: {dict(statuses)}')
        if times:
            print(f'  Response time in ms: mean {statistics.mean(times):.1f}, '
                  f'median {statistics.median(times):.1f}, p95 {percentile(times, 95):.1f}, '
                  f'p99 {percentile(times, 99):.1f}, max {max(times):.1f}')
    print(f'Completed requests per second: {len(results) / elapsed:.2f}' if elapsed else '')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True, help='Isolated file whose name ends in _loadtest.db')
    parser.add_argument('--url', type=origin_url, help='Exact origin of the test server')
    parser.add_argument('--users', type=positive, default=5, help='Temporary accounts (default: 5)')
    parser.add_argument('--concurrency', type=positive, default=5, help='Concurrent users (default: 5)')
    parser.add_argument('--requests', type=positive, default=5, help='/api/me requests per user')
    parser.add_argument('--timeout', type=positive, default=10, help='Per-request timeout in seconds')
    parser.add_argument('--confirm-test-db', action='store_true', help='Confirm that the database and server are for testing')
    parser.add_argument('--cleanup-run', help='Clean up accounts left by a previous run using its ID')
    args = parser.parse_args(argv)
    if not args.database.endswith('_loadtest.db') or not args.confirm_test_db:
        parser.error('An isolated file ending in _loadtest.db and --confirm-test-db are required')
    if not args.cleanup_run and not args.url:
        parser.error('--url is required to run the test')
    if args.cleanup_run and (len(args.cleanup_run) != 32 or any(c not in '0123456789abcdef' for c in args.cleanup_run)):
        parser.error('Invalid run ID')

    try:
        load_dotenv(environment_path())
    except RuntimeError as exc:
        parser.error(str(exc))
    db = SQLiteDatabase(args.database, create=not bool(args.cleanup_run))
    if db.path == database_path():
        parser.error('The test database cannot be the application\'s active database.')
    client = db
    db.ensure_indexes()
    run_id = args.cleanup_run or secrets.token_hex(16)
    print(f'Test database: {args.database}; run ID: {run_id}', flush=True)
    if args.cleanup_run:
        try:
            users, sessions = cleanup(db, run_id)
            print(f'Cleanup complete: {users} accounts and {sessions} sessions removed.')
            return 0
        finally:
            client.close()

    print('Use an isolated server connected to the same database; login limits remain active.')
    password = secrets.token_urlsafe(24)
    hashed = PasswordHasher().hash(password)
    accounts = [{'_id': new_id(), 'username': f'loadtest_{run_id}_{i}',
                 'password_hash': hashed, 'first_name': 'Test', 'last_name': 'Load',
                 'role': 'aluno', 'is_active': True, 'load_test_run': run_id}
                for i in range(args.users)]
    results = []
    cleanup_failed = False
    try:
        db.users.insert_many(accounts)
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=min(args.concurrency, args.users)) as executor:
            futures = [executor.submit(simulate_user, args.url, account['username'], password,
                                       account['_id'], args.requests, args.timeout)
                       for account in accounts]
            for future in futures:
                results.extend(future.result())
        print_report(results, time.perf_counter() - start)
    finally:
        try:
            users, sessions = cleanup(db, run_id)
            print(f'\nCleanup complete: {users} accounts and {sessions} sessions removed.')
        except DatabaseError:
            cleanup_failed = True
            print(f'Cleanup failed. Retry with --cleanup-run {run_id} and the same database.', file=sys.stderr)
        finally:
            client.close()
    return int(cleanup_failed or any(status != 200 for _, status, _ in results))


if __name__ == '__main__':
    sys.exit(main())
