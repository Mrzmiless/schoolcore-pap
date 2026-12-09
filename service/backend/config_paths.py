"""Configuration location, including compatibility with legacy installations."""
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def environment_path(base=BASE):
    current = base / 'config' / '.env'
    legacy = base / '.env'
    # Two files could point to different databases: do not guess which one to use.
    if current.exists() and legacy.exists():
        raise RuntimeError('Two .env files exist: keep only config/.env or the legacy .env.')
    return legacy if legacy.exists() else current
