"""Encryption for the logins of connected game accounts (PSN token, RetroAchievements key).

They are encrypted with CONNECTIONS_KEY from .env (any long random text), so the database alone is
not enough to use them. Changing the key simply means connecting those accounts again.
"""
import base64
import hashlib
import json
import os
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Optional[Fernet]:
    key = os.getenv("CONNECTIONS_KEY", "").strip()
    if len(key) < 16:
        return None
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def can_encrypt() -> bool:
    return _fernet() is not None


def encrypt(data: dict) -> str:
    fernet = _fernet()
    if not fernet:
        raise RuntimeError("CONNECTIONS_KEY is not set")
    return fernet.encrypt(json.dumps(data).encode()).decode()


def decrypt(token: Optional[str]) -> Optional[dict]:
    """None if there is nothing stored, or the key has changed since."""
    fernet = _fernet()
    if not token or not fernet:
        return None
    try:
        return json.loads(fernet.decrypt(token.encode()))
    except InvalidToken:
        return None
