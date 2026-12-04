"""Erros de armazenamento independentes do controlador MySQL."""


class DatabaseError(Exception):
    """A operação de armazenamento não pôde ser concluída."""


class DuplicateKeyError(DatabaseError):
    """Um identificador ou nome de utilizador já existe."""
