"""Sessions, origin validation, and account access rules."""
import hashlib
import os
from datetime import datetime, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request

from .config import COOKIE, ROLES
from .database import db

hasher = PasswordHasher()
# Valid hash used when the account does not exist, so response time does not reveal a username.
DUMMY_HASH = '$argon2id$v=19$m=65536,t=3,p=4$xQYE9ta/ghRl0qYjBf0t9A$RYUlED7xZXwQ3Y6ScaapVIsK8/tKxDVZ2+SsQNQKpiM'


def token_hash(token):
    # If the sessions collection is read, real tokens are not stored there in plain text.
    return hashlib.sha256(token.encode()).hexdigest()


def verify_dummy_password(password):
    # The result is ignored; it only preserves the Argon2 cost for nonexistent accounts.
    try:
        hasher.verify(DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        pass


def account_allowed(user):
    # Legacy accounts without these fields keep student access.
    return bool(user and user.get('is_active', True) and user.get('role', 'aluno') in ROLES)


def current_user(request):
    token = request.cookies.get(COOKIE)
    session = db.sessions.find_one({'_id': token_hash(token), 'expires_at': {'$gt': datetime.now(timezone.utc)}}) if token else None
    user = db.users.find_one({'_id': session['user_id']}) if session else None
    # Disabled account or old version: the session immediately stops granting access.
    if (not account_allowed(user) or
            session.get('auth_version', 0) != user.get('auth_version', 0)):
        raise HTTPException(401, 'Invalid session')
    return user


def require_same_origin(request: Request):
    # Protection against requests from other origins; APP_ORIGIN includes scheme and port.
    origin = request.headers.get('origin')
    expected = os.getenv('APP_ORIGIN')
    if not origin or (expected and origin.rstrip('/') != expected.rstrip('/')):
        raise HTTPException(403, 'Invalid origin')
    if not expected and origin.rstrip('/') != str(request.base_url).rstrip('/'):
        raise HTTPException(403, 'Invalid origin')
