"""Ligação SQLite usada pela aplicação."""
from . import config  # Carrega a configuração antes de criar a ligação.
from .sqlite_database import SQLiteDatabase

db = SQLiteDatabase()
client = db


def ensure_indexes():
    return db.ensure_indexes()
