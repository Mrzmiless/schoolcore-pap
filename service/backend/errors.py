"""Storage errors independent of the MySQL driver."""


class DatabaseError(Exception):
    """The storage operation could not be completed."""


class DuplicateKeyError(DatabaseError):
    """An identifier or username already exists."""
