"""Encryption of the connector secrets kept in the database (OIDC, SMTP).

It protects a copy of the database alone: the key is derived from SECRET_KEY,
which is not in the database. Changing SECRET_KEY makes the stored secrets
unreadable: they must be typed again.
"""

import base64
import logging
from functools import lru_cache
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import Text
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.config import settings

logger = logging.getLogger(__name__)

# Marks an encrypted value; anything else was stored in clear by an older version.
ENCRYPTED_PREFIX = "enc:v1:"


@lru_cache(maxsize=4)
def _cipher(secret_key: str) -> Fernet:
    """Return the cipher of a signing key; the context keeps its key apart from the JWTs."""
    hkdf = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"powerdns-ui/connector-secrets/v1")
    return Fernet(base64.urlsafe_b64encode(hkdf.derive(secret_key.encode())))


def encrypt(value: str) -> str:
    """Encrypt a secret, unless it is empty or the key would be lost at the next restart."""
    if not value or not settings.secret_key_is_durable:
        return value
    token = _cipher(settings.secret_key.get_secret_value()).encrypt(value.encode())
    return ENCRYPTED_PREFIX + token.decode()


def decrypt(value: str) -> str:
    """Return a stored secret in clear; empty, as if it were not set, when unreadable."""
    if not value.startswith(ENCRYPTED_PREFIX):
        return value
    token = value.removeprefix(ENCRYPTED_PREFIX)
    try:
        return _cipher(settings.secret_key.get_secret_value()).decrypt(token).decode()
    except InvalidToken:
        logger.error(
            "A stored connector secret (OIDC or SMTP) cannot be decrypted: SECRET_KEY has "
            "changed. Type it again in the settings, or set it in the environment."
        )
        return ""


class EncryptedText(TypeDecorator[str]):
    """Text column encrypted in the database and in clear in the application."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> Any:
        """Encrypt the value written."""
        return None if value is None else encrypt(value)

    def process_result_value(self, value: Any | None, dialect: Dialect) -> str | None:
        """Decrypt the value read."""
        return None if value is None else decrypt(value)
