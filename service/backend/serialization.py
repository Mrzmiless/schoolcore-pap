"""JSON para os documentos guardados no MySQL, incluindo registos antigos."""
import json
import re
import secrets
from datetime import datetime, timedelta, timezone

ID_PATTERN = re.compile(r'^[0-9a-f]{24}$')


def new_id():
    """Cria um identificador aleatório compatível com os IDs já existentes."""
    return secrets.token_hex(12)


def _encode(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(timezone.utc)
        return {'$date': value.isoformat(timespec='milliseconds').replace('+00:00', 'Z')}
    raise TypeError(f'Tipo não suportado: {type(value).__name__}')


def _decode(value):
    # Os registos migrados podem conter identificadores e datas em objetos especiais.
    if set(value) == {'$oid'} and isinstance(value['$oid'], str) and ID_PATTERN.fullmatch(value['$oid']):
        return value['$oid']
    if set(value) == {'$date'}:
        date = value['$date']
        if isinstance(date, dict) and set(date) == {'$numberLong'}:
            date = int(date['$numberLong'])
        if isinstance(date, int) and not isinstance(date, bool):
            return (datetime(1970, 1, 1) + timedelta(milliseconds=date))
        if isinstance(date, str):
            parsed = datetime.fromisoformat(date.replace('Z', '+00:00'))
            return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed
    return value


def dumps(document):
    return json.dumps(document, default=_encode, ensure_ascii=False)


def loads(document):
    return json.loads(document, object_hook=_decode)
