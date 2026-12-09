"""SQLite connection used by the application."""
from . import config  # Load configuration before creating the connection.
from .sqlite_database import SQLiteDatabase

db = SQLiteDatabase()
client = db


def ensure_indexes():
    return db.ensure_indexes()
