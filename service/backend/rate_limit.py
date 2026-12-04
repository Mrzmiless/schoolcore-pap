"""Shared security helpers for the SchoolCore API."""
import hashlib
import time
from datetime import datetime, timedelta, timezone


LOGIN_WINDOW_SECONDS = 300
LOGIN_ATTEMPTS_PER_WINDOW = 15


def _window_key(client_ip, timestamp):
    window = int(timestamp // LOGIN_WINDOW_SECONDS)
    return hashlib.sha256(f'{client_ip}:{window}'.encode()).hexdigest(), window


def check_login_rate(collection, client_ip, now=None):
    """Atomically count failed attempts per client in a fixed five-minute window.

    A expiração é verificada ao consultar; a limpeza ocorre separadamente.
    """
    timestamp = time.time() if now is None else now
    key, window = _window_key(client_ip, timestamp)
    expiry = datetime.fromtimestamp((window + 1) * LOGIN_WINDOW_SECONDS, timezone.utc)
    record = collection.find_one_and_update(
        {'_id': key},
        {'$inc': {'count': 1}, '$setOnInsert': {'expires_at': expiry + timedelta(minutes=5)}},
        upsert=True,
    )
    return record['count'] <= LOGIN_ATTEMPTS_PER_WINDOW, max(1, int((window + 1) * LOGIN_WINDOW_SECONDS - timestamp))


def clear_login_rate(collection, client_ip, now=None):
    """Remove o contador depois de uma autenticação bem-sucedida."""
    timestamp = time.time() if now is None else now
    key, _ = _window_key(client_ip, timestamp)
    collection.delete_one({'_id': key})
