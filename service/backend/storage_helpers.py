"""Utilities shared by the SQLite and MySQL stores."""
from datetime import datetime, timezone


def utc_naive(value):
    """Convert dates (timezone-aware or text) to naive UTC."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def matches(document, query):
    """Check the supported query operators locally."""
    for key, expected in query.items():
        value = document.get(key)
        if isinstance(expected, dict):
            for operator, operand in expected.items():
                left, right = value, operand
                if isinstance(left, datetime) and isinstance(right, datetime):
                    left, right = utc_naive(left), utc_naive(right)
                if operator == '$ne' and left == right:
                    return False
                if operator == '$eq' and left != right:
                    return False
                if operator == '$gt' and (left is None or left <= right):
                    return False
                if operator not in ('$ne', '$eq', '$gt'):
                    raise ValueError('Unsupported query operator')
        elif value != expected:
            return False
    return True


class Result:
    """Simple result compatible with the attributes used by the drivers."""

    def __init__(self, **values):
        self.__dict__.update(values)
