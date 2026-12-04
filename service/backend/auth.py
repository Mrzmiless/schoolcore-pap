"""Sessões, validação de origem e regras de acesso às contas."""
import hashlib
import os
from datetime import datetime, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request

from .config import COOKIE, ROLES
from .database import db

hasher = PasswordHasher()
# Hash válido usado quando a conta não existe, para o tempo de resposta não revelar um nome de utilizador.
DUMMY_HASH = '$argon2id$v=19$m=65536,t=3,p=4$xQYE9ta/ghRl0qYjBf0t9A$RYUlED7xZXwQ3Y6ScaapVIsK8/tKxDVZ2+SsQNQKpiM'


def token_hash(token):
    # Se a coleção de sessões for lida, os tokens reais não ficam lá em texto simples.
    return hashlib.sha256(token.encode()).hexdigest()


def verify_dummy_password(password):
    # O resultado é ignorado; só mantém o custo do Argon2 para contas inexistentes.
    try:
        hasher.verify(DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        pass


def account_allowed(user):
    # Contas antigas sem estes campos mantêm o acesso de aluno.
    return bool(user and user.get('is_active', True) and user.get('role', 'aluno') in ROLES)


def current_user(request):
    token = request.cookies.get(COOKIE)
    session = db.sessions.find_one({'_id': token_hash(token), 'expires_at': {'$gt': datetime.now(timezone.utc)}}) if token else None
    user = db.users.find_one({'_id': session['user_id']}) if session else None
    # Conta desativada ou versão antiga: a sessão deixa de dar acesso imediatamente.
    if (not account_allowed(user) or
            session.get('auth_version', 0) != user.get('auth_version', 0)):
        raise HTTPException(401, 'Invalid session')
    return user


def require_same_origin(request: Request):
    # Proteção contra pedidos de outras origens; APP_ORIGIN inclui esquema e porta.
    origin = request.headers.get('origin')
    expected = os.getenv('APP_ORIGIN')
    if not origin or (expected and origin.rstrip('/') != expected.rstrip('/')):
        raise HTTPException(403, 'Invalid origin')
    if not expected and origin.rstrip('/') != str(request.base_url).rstrip('/'):
        raise HTTPException(403, 'Invalid origin')
