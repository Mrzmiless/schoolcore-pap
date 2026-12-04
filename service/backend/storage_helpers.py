"""Utilitários partilhados pelos armazenamentos SQLite e MySQL."""
from datetime import datetime, timezone


def utc_naive(value):
    """Converte datas (com fuso ou em texto) para UTC sem fuso."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def matches(document, query):
    """Verifica localmente os operadores de consulta suportados."""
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
                    raise ValueError('Operador de consulta não suportado')
        elif value != expected:
            return False
    return True


class Result:
    """Resultado simples compatível com os atributos usados pelos controladores."""

    def __init__(self, **values):
        self.__dict__.update(values)
